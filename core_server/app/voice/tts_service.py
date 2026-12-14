import io
import re
import wave
import base64
import logging
import httpx
import edge_tts
from typing import Optional, AsyncGenerator, Dict, Any, List
from app.core.config import settings

logger = logging.getLogger("samir.voice.tts")

# ─── مكتبة أصوات سمير المتاحة: 16 صوت Fish Audio نقي (عربي + إنجليزي) مع أصوات عميقة بدون ضوضاء ───
AVAILABLE_VOICES: Dict[str, Dict[str, Any]] = {
    "fish:10c5c2a37a284a81bb0cf3c53955d795": {
        "id": "fish:10c5c2a37a284a81bb0cf3c53955d795",
        "name": "سلطان — بشري نقي وهادئ (الافتراضي 🎙️)",
        "language": "عربي / English",
        "gender": "male",
        "accent": "صوت بشري نقي جداً بدون ضوضاء خلفية، متزن وطبيعي",
        "flag": "🐟",
        "description": "الصوت الرئيسي لسمير — هادئ وطبيعي وبثبات نبرة مريح",
        "is_default": True,
        "is_free": True,
        "engine": "fish_audio"
    },
    "fish:fd176117735446968cca7911ee4da42b": {
        "id": "fish:fd176117735446968cca7911ee4da42b",
        "name": "راشد — عميق ستوديو نقي جداً",
        "language": "عربي / English",
        "gender": "male",
        "accent": "صوت رجالي عميق (115Hz) بنقاء استوديو فائق (SNR 57.7dB) بدون أي ضوضاء",
        "flag": "🎙️",
        "description": "بديل ماجد — عميق ونقي وثابت النبرة للحديث الجاد والشرح",
        "is_default": False,
        "is_free": True,
        "engine": "fish_audio"
    },
    "fish:c533f6b72d144c79a4101e6aeafec105": {
        "id": "fish:c533f6b72d144c79a4101e6aeafec105",
        "name": "طارق — عميق جداً وواثق",
        "language": "عربي / English",
        "gender": "male",
        "accent": "صوت عميق جداً (99Hz) بنبرة متزنة ونقاء عالٍ",
        "flag": "🎙️",
        "description": "صوت رجالي عميق ورصين خالٍ من التشويش",
        "is_default": False,
        "is_free": True,
        "engine": "fish_audio"
    },
    "fish:b9a79210c4ac4ae79a1e261b08c24c53": {
        "id": "fish:b9a79210c4ac4ae79a1e261b08c24c53",
        "name": "عمران — عميق سردي ووقور",
        "language": "عربي / English",
        "gender": "male",
        "accent": "صوت عميق (95.8Hz) دافئ ومناسب للسرد والمحادثة الهادئة",
        "flag": "🎙️",
        "description": "عمق صوتي واضح بدون ضوضاء خلفية",
        "is_default": False,
        "is_free": True,
        "engine": "fish_audio"
    },
    "fish:f2abb5a820ea4680bd66302e2fcae4d4": {
        "id": "fish:f2abb5a820ea4680bd66302e2fcae4d4",
        "name": "وليد — جهوري عميق للغاية",
        "language": "عربي / English",
        "gender": "male",
        "accent": "أعمق صوت رجالي (87.7Hz) بنبرة جهورية فخمة",
        "flag": "🎙️",
        "description": "عمق صوتي قوي ومتزن",
        "is_default": False,
        "is_free": True,
        "engine": "fish_audio"
    },
    "fish:c5e29b662aa34473b289946d2c7345f6": {
        "id": "fish:c5e29b662aa34473b289946d2c7345f6",
        "name": "باسل — عميق وموزون",
        "language": "عربي / English",
        "gender": "male",
        "accent": "صوت عميق (97.6Hz) بإيقاع هادئ وموزون",
        "flag": "🎙️",
        "description": "مناسب للمكالمات الطويلة والشرح الهادئ",
        "is_default": False,
        "is_free": True,
        "engine": "fish_audio"
    },
    "fish:3e5728b4258441a691ebcdb3b28fa921": {
        "id": "fish:3e5728b4258441a691ebcdb3b28fa921",
        "name": "آدم — تعليمي واضح ودافئ",
        "language": "عربي / English",
        "gender": "male",
        "accent": "صوت رجالي واضح ونقي (SNR 57dB) بمخارج حروف متزنة",
        "flag": "🐟",
        "description": "ممتاز للشرح والمحادثة بنبرة دافئة وثابتة",
        "is_default": False,
        "is_free": True,
        "engine": "fish_audio"
    },
    "fish:4ae8035412204244b482d33a642a7c46": {
        "id": "fish:4ae8035412204244b482d33a642a7c46",
        "name": "كريم — رجالي سلس ونقي",
        "language": "عربي / English",
        "gender": "male",
        "accent": "صوت سلس بنقاء عالٍ جداً (SNR 50.2dB)",
        "flag": "🐟",
        "description": "واضح وعصري في العربية والإنجليزية",
        "is_default": False,
        "is_free": True,
        "engine": "fish_audio"
    },
    "fish:e82e453034a84376a14bb8438fafe9a3": {
        "id": "fish:e82e453034a84376a14bb8438fafe9a3",
        "name": "أحمد — تعليمي حيوي (أسلوب الدحيح)",
        "language": "عربي / English",
        "gender": "male",
        "accent": "صوت تعليمي حيوي ونقي (SNR 48.1dB) للشرح والتبسيط",
        "flag": "🐟",
        "description": "رائع للشرح المشوّق والأفكار العلمية",
        "is_default": False,
        "is_free": True,
        "engine": "fish_audio"
    },
    "fish:97fc56d653504dbdab60624563726bab": {
        "id": "fish:97fc56d653504dbdab60624563726bab",
        "name": "يوسف — شبابي طبيعي ومتزن",
        "language": "عربي / English",
        "gender": "male",
        "accent": "صوت شاب طبيعي وسلس بدون تقلبات حادة في النبرة",
        "flag": "🐟",
        "description": "صوت شبابي عفوي وهادئ للمحادثات اليومية",
        "is_default": False,
        "is_free": True,
        "engine": "fish_audio"
    },
    "fish:5d4de7399b2a467a9ef610f1902fee2d": {
        "id": "fish:5d4de7399b2a467a9ef610f1902fee2d",
        "name": "فيصل — ستوديو دافئ وودود",
        "language": "عربي / English",
        "gender": "male",
        "accent": "صوت استوديو دافئ ونقي (SNR 45.7dB)",
        "flag": "🐟",
        "description": "محادثة ودودة بنقاء عالٍ",
        "is_default": False,
        "is_free": True,
        "engine": "fish_audio"
    },
    "fish:4ac8915eb1e04bb5a46d1e1889222f75": {
        "id": "fish:4ac8915eb1e04bb5a46d1e1889222f75",
        "name": "شام — ناعمة وعفوية (شامي / أبيض)",
        "language": "عربي / English",
        "gender": "female",
        "accent": "أنقى صوت نسائي (SNR 63.6dB) بلهجة شامية لطيفة",
        "flag": "🌸",
        "description": "نقية جداً وطبيعية في الحوار اليومي",
        "is_default": False,
        "is_free": True,
        "engine": "fish_audio"
    },
    "fish:17570988ac824a41906c75f1cb0c4fd8": {
        "id": "fish:17570988ac824a41906c75f1cb0c4fd8",
        "name": "سارة — هادئة وثابتة (خليجي / أبيض)",
        "language": "عربي / English",
        "gender": "female",
        "accent": "صوت نسائي هادئ جداً وبأعلى ثبات في النبرة",
        "flag": "🌸",
        "description": "صوت متزن ولطيف بدون ارتفاع أو انخفاض مفاجئ",
        "is_default": False,
        "is_free": True,
        "engine": "fish_audio"
    },
    "fish:8c476d81a36a40d68975b5cd6640f028": {
        "id": "fish:8c476d81a36a40d68975b5cd6640f028",
        "name": "عبير — دافئة وواضحة (خليجي / أبيض)",
        "language": "عربي / English",
        "gender": "female",
        "accent": "صوت نسائي دافئ ونقي (SNR 44.6dB)",
        "flag": "🌸",
        "description": "مناسبة للحوار الودي والشرح الواضح",
        "is_default": False,
        "is_free": True,
        "engine": "fish_audio"
    },
    "fish:1d785d369dbf41589e421f4c72713629": {
        "id": "fish:1d785d369dbf41589e421f4c72713629",
        "name": "ليلى — دافئة ومريحة",
        "language": "عربي / English",
        "gender": "female",
        "accent": "صوت نسائي ناعم ودافئ ونقي (SNR 50dB)",
        "flag": "🌸",
        "description": "نبرة دافئة ومريحة للمحادثة الودية",
        "is_default": False,
        "is_free": True,
        "engine": "fish_audio"
    },
    "fish:866bfff1e980487f8daddca208e920be": {
        "id": "fish:866bfff1e980487f8daddca208e920be",
        "name": "ميرا — ناعمة وشبابية",
        "language": "عربي / English",
        "gender": "female",
        "accent": "صوت أنثوي ناعم وخفيف ونقي",
        "flag": "🌸",
        "description": "نبرة شبابية لطيفة وسلسة",
        "is_default": False,
        "is_free": True,
        "engine": "fish_audio"
    },
}

DEFAULT_VOICE_ID = "fish:10c5c2a37a284a81bb0cf3c53955d795"

VOICE_ALIASES: Dict[str, str] = {
    "سلطان": "fish:10c5c2a37a284a81bb0cf3c53955d795",
    "شاب": "fish:10c5c2a37a284a81bb0cf3c53955d795",
    "ليبي": "fish:10c5c2a37a284a81bb0cf3c53955d795",
    "راشد": "fish:fd176117735446968cca7911ee4da42b",
    "عميق": "fish:fd176117735446968cca7911ee4da42b",
    "طارق": "fish:c533f6b72d144c79a4101e6aeafec105",
    "عمران": "fish:b9a79210c4ac4ae79a1e261b08c24c53",
    "وليد": "fish:f2abb5a820ea4680bd66302e2fcae4d4",
    "باسل": "fish:c5e29b662aa34473b289946d2c7345f6",
    "آدم": "fish:3e5728b4258441a691ebcdb3b28fa921",
    "ادم": "fish:3e5728b4258441a691ebcdb3b28fa921",
    "adam": "fish:3e5728b4258441a691ebcdb3b28fa921",
    "كريم": "fish:4ae8035412204244b482d33a642a7c46",
    "أحمد": "fish:e82e453034a84376a14bb8438fafe9a3",
    "الدحيح": "fish:e82e453034a84376a14bb8438fafe9a3",
    "يوسف": "fish:97fc56d653504dbdab60624563726bab",
    "فيصل": "fish:5d4de7399b2a467a9ef610f1902fee2d",
    "شام": "fish:4ac8915eb1e04bb5a46d1e1889222f75",
    "شامي": "fish:4ac8915eb1e04bb5a46d1e1889222f75",
    "سارة": "fish:17570988ac824a41906c75f1cb0c4fd8",
    "ساره": "fish:17570988ac824a41906c75f1cb0c4fd8",
    "عبير": "fish:8c476d81a36a40d68975b5cd6640f028",
    "ليلى": "fish:1d785d369dbf41589e421f4c72713629",
    "ميرا": "fish:866bfff1e980487f8daddca208e920be",
    "fish": "fish:10c5c2a37a284a81bb0cf3c53955d795",
    "عربي": "fish:10c5c2a37a284a81bb0cf3c53955d795",
    "عربية": "fish:17570988ac824a41906c75f1cb0c4fd8",
    "arabic": "fish:10c5c2a37a284a81bb0cf3c53955d795",
    "رجل": "fish:10c5c2a37a284a81bb0cf3c53955d795",
    "رجالي": "fish:10c5c2a37a284a81bb0cf3c53955d795",
    "male": "fish:10c5c2a37a284a81bb0cf3c53955d795",
    "بنت": "fish:17570988ac824a41906c75f1cb0c4fd8",
    "أنثى": "fish:17570988ac824a41906c75f1cb0c4fd8",
    "نسائي": "fish:17570988ac824a41906c75f1cb0c4fd8",
    "female": "fish:17570988ac824a41906c75f1cb0c4fd8",
}

# ─── خريطة التبديل الذكي: عند نفاد رصيد ElevenLabs، يتم تحويل كل صوت لصوت عصبي مجاني مميز مختلف تماماً ───
ELEVENLABS_FALLBACK_MAP: Dict[str, str] = {
    "pNInz6obpgDQGcFmaJgB": "ar-SA-HamedNeural",      # Adam -> Hamed (سعودي فخم وواثق)
    "EXAVITQu4vr4xnSDxMaL": "ar-SA-ZariyahNeural",    # Sarah -> Zariyah (سعودية ناعمة)
    "nPczCjzI2devNBz1zQrb": "ar-AE-HamdanNeural",     # Brian -> Hamdan (إماراتي وقور ورسمي)
    "hpp4J3VqNfWAUOO0d1Us": "ar-LB-LaylaNeural",      # Bella -> Layla (لبنانية ناعمة ولطيفة)
    "Xb7hH8MSUJpSbSDYk0k2": "ar-EG-SalmaNeural",      # Alice -> Salma (مصرية ذكية ومشرقة)
    "JBFqnCBsd6RMkjVDRZzb": "ar-MA-JamalNeural",      # George -> Jamal (مغربي هادئ ومتقن)
    "onwK4e9ZLuTAKqWW03F9": "ar-IQ-BasselNeural",     # Daniel -> Bassel (عراقي عميق وثائقي)
    "pFZP5JQG7iQjIQuC4Bku": "ar-AE-FatimaNeural",     # Lily -> Fatima (إماراتية راقية وهادئة)
    "TX3LPaxmHKxFdv7VOQHJ": "ar-LB-RamiNeural",       # Liam -> Rami (لبناني شبابي تقني)
    "IKne3meq5aSn9XLyUdCD": "ar-JO-TaimNeural",       # Charlie -> Taim (أردني حماسي واثق)
    "cgSgspJ2msm6clMCkdW9": "ar-JO-SanaNeural",       # Jessica -> Sana (أردنية وقورة)
    "cjVigY5qzO86Huf0OWal": "ar-EG-ShakirNeural",     # Eric -> Shakir (مصري سريع وحيوي)
}


# ─── معجم التشكيل اللغوي الفونيتيكي للنطق الطبيعي الفصيح (Arabic Phonetic Diacritizer) ───
ARABIC_DIACRITICS_DICT: Dict[str, str] = {
    # التحيات والتواصل الدافئ
    "سمير": "سَمِيرْ",
    "يا سمير": "يَا سَمِيرْ",
    "اهلاً": "أَهْلًا",
    "أهلا": "أَهْلًا",
    "أهلاً": "أَهْلًا",
    "اهلاً وسهلاً": "أَهْلًا وَسَهْلًا",
    "مرحبا": "مَرْحَبًا",
    "مرحباً": "مَرْحَبًا",
    "تفضل": "تَفَضَّلْ",
    "اتفضل": "اِتْفَضَّلْ",
    "ابشر": "أَبْشِرْ",
    "أبشر": "أَبْشِرْ",
    "شكرا": "شُكْرًا",
    "شكراً": "شُكْرًا",
    "عفوا": "عَفْوًا",
    "عفواً": "عَفْوًا",
    "يا غالي": "يَا غَالِي",
    "يا طيب": "يَا طَيِّبْ",
    "حبيبي": "حَبِيبِي",
    "من عيوني": "مِنْ عُيُونِي",
    "على راسي": "عَلَى رَاسِي",
    "ولا يهمك": "وَلَا يَهُمَّكْ",
    "بخير": "بِخَيْرٍ",
    "تمام": "تَمَامْ",
    "الحمد لله": "الْحَمْدُ لِلَّه",
    "ان شاء الله": "إِنْ شَاءَ اللَّه",
    "إن شاء الله": "إِنْ شَاءَ اللَّه",
    "والله": "وَاللَّهِ",
    "جاهز": "جَاهِزْ",
    "الآن": "الْآنَ",
    "الان": "الْآنَ",
    "اليوم": "الْيَوْمَ",

    # الأفعال المنجزة الشائعة
    "فتحت": "فَتَحْتُ",
    "فتحتلك": "فَتَحْتُ لَكَ",
    "شغلت": "شَغَّلْتُ",
    "شغلتلك": "شَغَّلْتُ لَكَ",
    "حفظت": "حَفِظْتُ",
    "حفظتلك": "حَفِظْتُ لَكَ",
    "عدلت": "عَدَّلْتُ",
    "عدلتلك": "عَدَّلْتُ لَكَ",
    "لقيت": "لَقِيتُ",
    "لقيتلك": "لَقِيتُ لَكَ",
    "جبت": "جِبْتُ",
    "جبتلك": "جِبْتُ لَكَ",
    "كتبت": "كَتَبْتُ",
    "نفذت": "نَفَّذْتُ",
    "اغلقت": "أَغْلَقْتُ",
    "أغلقت": "أَغْلَقْتُ",
    "قفلت": "قَفَلْتُ",
    "صورت": "صَوَّرْتُ",
    "ترجمت": "تَرْجَمْتُ",
    "سويت": "سَوَّيْتُ",
    "عملت": "عَمِلْتُ",
    "تم": "تَمَّ",

    # الكلمات التقنية والأسماء
    "المتصفح": "الْمُتَصَفِّح",
    "متصفح": "مُتَصَفِّح",
    "البرنامج": "الْبَرْنَامَج",
    "برنامج": "بَرْنَامَج",
    "التطبيق": "التَّطْبِيق",
    "تطبيق": "تَطْبِيق",
    "يوتيوب": "يُوتِيُوب",
    "الملف": "الْمِلَفّ",
    "ملف": "مِلَفّ",
    "المجلد": "الْمُجَلَّد",
    "مجلد": "مُجَلَّد",
    "الرابط": "الرَّابِط",
    "رابط": "رَابِط",
    "الشاشة": "الشَّاشَة",
    "شاشة": "شَاشَة",
    "الصوت": "الصَّوْت",
    "صوت": "صَوْت",
    "الصورة": "الصُّورَة",
    "صورة": "صُورَة",
    "فيديو": "فِيدْيُو",
    "الفيديو": "الْفِيدْيُو",
    "صفحة": "صَفْحَة",
    "الصفحة": "الصَّفْحَة",
    "بحث": "بَحْث",
    "البحث": "الْبَحْث",

    # خطوات الترتيب
    "اولا": "أَوَّلًا",
    "أولا": "أَوَّلًا",
    "أولاً": "أَوَّلًا",
    "ثانيا": "ثَانِيًا",
    "ثانياً": "ثَانِيًا",
    "ثالثا": "ثَالِثًا",
    "ثالثاً": "ثَالِثًا",
    "رابعا": "رَابِعًا",
    "رابعاً": "رَابِعًا",
    "خامسا": "خَامِسًا",
    "خامساً": "خَامِسًا",
    "اخيرا": "أَخِيرًا",
    "أخيراً": "أَخِيرًا",
    "خطوة": "خَطْوَة",

    # كلمات اللهجة الشائعة (ليبيا والخليج / السعودية)
    # ── اللهجة الليبية ──
    "شن": "شِنْ",
    "شنو": "شِنُو",
    "شن الجو": "شِنْ الْجَوّ",
    "الجو": "الْجَوّ",
    "باهي": "بَاهِي",
    "باهي تمام": "بَاهِي تَمَامْ",
    "ديرلي": "دِيرْلِي",
    "دير": "دِيرْ",
    "نديرلك": "نَدِيرْلِكْ",
    "ندير": "نَدِيرْ",
    "درتلك": "دِرْتْلِكْ",
    "درت": "دِرْتْ",
    "شوفلي": "شُوفْلِي",
    "شن تبي": "شِنْ تَبِي",
    "تبي": "تَبِي",
    "منور": "مُنَوِّرْ",
    "صحيت": "صَحِّيتْ",
    "بارك الله فيك": "بَارَكَ اللَّهُ فِيكْ",
    "هكي": "هَكِي",
    "توا": "تَوَّا",
    "قداش": "قَدَّاشْ",
    "شن صار": "شِنْ صَارْ",
    "خود راحتك": "خُودْ رَاحْتِكْ",
    "مية مية": "مِيَّة مِيَّة",
    "يا غالي": "يَا غَالِي",
    "يا طيب": "يَا طَيِّبْ",
    "هيا": "هَيَّا",
    "قاعد": "قَاعِدْ",
    "مش": "مِشْ",
    "علاش": "عَلَاشْ",
    "امتى": "اِمْتَى",
    "ساهل": "سَاهِلْ",
    "واعر": "وَاعِرْ",
    "هلبا": "هَلْبَا",

    # ── اللهجة السعودية ──
    "وين": "وِينْ",
    "كيف": "كَيْف",
    "ايش": "إِيشْ",
    "وش": "وِشْ",
    "وش تبغى": "وِشْ تَبْغَى",
    "وش تبي": "وِشْ تَبِي",
    "تبغى": "تَبْغَى",
    "أبشر": "أَبْشِرْ",
    "ابشر": "أَبْشِرْ",
    "سم": "سَمْ",
    "يا بعد راسي": "يَا بَعْدَ رَاسِي",
    "يا بعد حيي": "يَا بَعْدَ حَيِّي",
    "وش علومك": "وِشْ عُلُومِكْ",
    "وش سويت": "وِشْ سَوَّيْتْ",
    "سويتلك": "سَوَّيْتْ لِكْ",
    "سويته": "سَوَّيْتَهْ",
    "ضبطته": "ضَبَطْتَهْ",
    "ضبطتلك": "ضَبَطْتْ لِكْ",
    "الحين": "الْحِينْ",
    "حياك": "حَيَّاكْ",
    "حياك الله": "حَيَّاكَ اللَّهْ",
    "تسلم": "تِسْلَمْ",
    "ما قصرت": "مَا قَصَّرْتْ",
    "لاهنت": "لَا هِنْتْ",
    "لا هنت": "لَا هِنْتْ",
    "هلا": "هَلَا",
    "ياهلا": "يَا هَلَا",
    "يا هلا": "يَا هَلَا",
    "هلا والله": "هَلَا وَاللَّهْ",
    "يارجال": "يَا رَجَّالْ",
    "يا رجال": "يَا رَجَّالْ",
    "زين": "زَيْنْ",
    "كذا": "كِذَا",
    "مو كذا": "مُو كِذَا",
    "ما عليه": "مَا عَلَيْهْ",
    "شلونك": "شْلُونِكْ",
    "علومك": "عُلُومِكْ",
}


def diacritize_arabic_text(text: str) -> str:
    """
    تشكيل وضبط النص العربي بالحركات الفونيتيكية الدقيقة (الفتحة والضمة والكسرة والشدة والسكون)
    لتحسين نطق محركات ElevenLabs وEdge TTS بشكل احترافي وبشري طبيعي.
    """
    if not text:
        return ""

    diacritized = text

    # 1. تشكيل العبارات المركبة أولاً
    for phrase, voweled in sorted(ARABIC_DIACRITICS_DICT.items(), key=lambda x: -len(x[0])):
        if " " in phrase:
            diacritized = diacritized.replace(phrase, voweled)

    # 2. تشكيل الكلمات الفردية بدقة وسرعة
    def repl_word(m):
        w = m.group(0)
        return ARABIC_DIACRITICS_DICT.get(w, w)

    diacritized = re.sub(r'[\u0600-\u06FF]+', repl_word, diacritized)

    # 3. إضافة فواصل تنفس طبيعية عند حروف العطف الطويلة
    diacritized = re.sub(r'(\s+)(وَلَكِنْ|وَبَعْدَ ذَلِكَ|ثُمَّ|لِذَلِكَ)(\s+)', r'، \2\3', diacritized)

    return diacritized


def clean_text_for_speech(text: str, apply_tashkeel: bool = False) -> str:
    """
    تنظيف النص بذكاء وتشكيله لغوياً لتحويله إلى كلام بشري طبيعي ودافئ:
    1. استبدال كتل الأكواد البرمجية الطويلة بعبارة بشرية لطيفة حتى لا ينطق الرموز.
    2. إزالة علامات Markdown والترقيم المزعج والرموز التقنية.
    3. تطبيق التشكيل اللغوي الفونيتيكي لتحسين النطق ومخارج الحروف.
    4. إضافة فواصل طبيعية ليأخذ الصوت نفساً بشرياً في الجمل الطويلة.
    """
    if not text:
        return ""

    # 1. معالجة كتل الأكواد البرمجية (```...```) — لا نقرأ الأكواد حرفياً بالصوت
    text = re.sub(r'```[\s\S]*?```', '، الكود جاهز ومكتوب أمامك يا غالي، ', text)
    text = re.sub(r'`[^`\n]+`', ' ', text)  # الأكواد المضمنة القصيرة

    # 1.5. معالجة روابط الصور المضمنة في الرد
    text = re.sub(r'!\[.*?\]\(.*?\)', '، تم رسم الصورة وعرضها أمامك، ', text)

    # 2. إزالة روابط الويب
    text = re.sub(r'https?://\S+|www\.\S+', 'رابط', text)

    # 3. إزالة رؤوس Markdown والقوائم الرقمية مثل (1. 2. 3.) أو (- *)
    text = re.sub(r'^\s*[-*#]+\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\s*\d+\.\s*', '', text, flags=re.MULTILINE)

    # 4. إزالة رموز التنسيق البرمجية والإيموجيات بالكامل حتى لا تُقرأ صوتياً
    text = re.sub(r'[\*\_#~\[\]\(\)\<\>\{\}\|\/\\]', ' ', text)
    emoji_pattern = re.compile(
        "["
        "\U0001F1E6-\U0001F1FF"  # flags
        "\U0001F300-\U0001F5FF"  # symbols & pictographs
        "\U0001F600-\U0001F64F"  # emoticons
        "\U0001F680-\U0001F6FF"  # transport & map symbols
        "\U0001F700-\U0001F77F"
        "\U0001F780-\U0001F7FF"
        "\U0001F800-\U0001F8FF"
        "\U0001F900-\U0001F9FF"  # supplemental symbols & pictographs
        "\U0001FA00-\U0001FAFF"  # chess, extended pictographs
        "\u2600-\u26FF"          # misc symbols
        "\u2700-\u27BF"          # dingbats
        "\u2300-\u23FF"          # misc technical
        "\uFE0E\uFE0F\u200D"     # variation selectors & ZWJ
        "\U0001F3FB-\U0001F3FF"  # skin tone modifiers
        "]+",
        flags=re.UNICODE,
    )
    text = emoji_pattern.sub(' ', text)

    # 5. تنظيف الترقيم المتتالي وجعل الفواصل مريحة للنطق
    text = re.sub(r'\.{2,}', '، ', text)
    text = re.sub(r'!{2,}', '! ', text)
    text = re.sub(r'\?{2,}', '؟ ', text)

    # 6. تنظيف المسافات والأسطر الفارغة
    text = re.sub(r'\s+', ' ', text).strip()

    # 7. تطبيق التشكيل الفصيح فقط للأصوات الفصيحة القديمة، وترك العامية الليبية طبيعية لـ Gemini
    if apply_tashkeel:
        text = diacritize_arabic_text(text)

    return text


class TTSService:
    def __init__(
        self,
        voice: Optional[str] = None,
        rate: Optional[str] = None,
        pitch: Optional[str] = None,
        volume: Optional[str] = None
    ):
        self.voice = voice or getattr(settings, "DEFAULT_TTS_VOICE", None) or DEFAULT_VOICE_ID
        if self.voice not in AVAILABLE_VOICES:
            self.voice = DEFAULT_VOICE_ID
        self.rate = rate or getattr(settings, "TTS_RATE", None) or "+0%"
        self.pitch = pitch or getattr(settings, "TTS_PITCH", None) or "+0Hz"
        self.volume = volume or getattr(settings, "TTS_VOLUME", None) or "+0%"
        self.api_key = getattr(settings, "ELEVENLABS_API_KEY", "").strip()
        self.fish_api_key = getattr(settings, "FISH_AUDIO_API_KEY", "").strip()

    def update_api_key(self, new_key: str):
        """تحديث مفتاح Fish Audio أو ElevenLabs ديناميكياً أثناء تشغيل السيرفر"""
        clean_key = new_key.strip()
        if clean_key.startswith("sk-fish-"):
            self.fish_api_key = clean_key
            settings.FISH_AUDIO_API_KEY = clean_key
            logger.info("Fish Audio API key updated in TTSService.")
        else:
            self.api_key = clean_key
            settings.ELEVENLABS_API_KEY = clean_key
            logger.info("ElevenLabs API key updated in TTSService.")

    async def get_quota_status(self) -> Dict[str, Any]:
        """فحص حالة الحصة والرصيد لمحرك Fish Audio (أو ElevenLabs إن وُجد)"""
        fish_key = (getattr(self, "fish_api_key", "") or getattr(settings, "FISH_AUDIO_API_KEY", "")).strip()
        if fish_key:
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    r = await client.get(
                        "https://api.fish.audio/wallet/self/api-credit",
                        headers={"Authorization": f"Bearer {fish_key}"},
                    )
                    if r.status_code == 200:
                        data = r.json()
                        credit = data.get("credit", 0)
                        return {
                            "status": "ok",
                            "provider": "fish_audio",
                            "remaining_characters": credit,
                            "remaining_formatted": f"{credit} رصيد Fish Audio",
                            "message": f"✅ حساب Fish Audio نشط (الرصيد: {credit}).",
                        }
                    elif r.status_code == 403:
                        return {
                            "status": "scope_limited",
                            "provider": "fish_audio",
                            "remaining_characters": 0,
                            "message": "⚠️ مفتاح Fish Audio مسجّل، لكنه يفتقر لصلاحية القراءة/التوليد (tts / billing:read) في لوحة Fish Audio. يعمل سمير بالبديل التلقائي (Gemini / Neural) حتى تفعيل الصلاحية.",
                        }
            except Exception as e:
                logger.warning(f"Fish Audio quota check error: {e}")

        key = (self.api_key or getattr(settings, "ELEVENLABS_API_KEY", "")).strip()
        if not key:
            return {
                "status": "no_key",
                "message": "لا يوجد مفتاح ElevenLabs مسجل حالياً. يعمل سمير بالصوت العصبي الفصيح المجاني 100%.",
                "remaining_characters": 0,
                "total_characters": 0,
            }

        # التحقق إذا كان المستخدم ألصق Key ID (الذي لا يبدأ بـ sk_)
        if not key.startswith("sk_"):
            return {
                "status": "key_id_entered",
                "remaining_characters": 0,
                "total_characters": 0,
                "message": f"⚠️ الرمز الحالي ({key[:10]}...) هو معرّف المفتاح (Key ID) وليس المفتاح السري! مفاتيح ElevenLabs تبدأ دائماً بـ 'sk_'. يعمل سمير حالياً بالأصوات العصبية الفصيحة المجانية 100%.",
            }

        try:
            url = "https://api.elevenlabs.io/v1/user/subscription"
            headers = {"xi-api-key": key}
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    used = data.get("character_count", 0)
                    limit = data.get("character_limit", 10000)
                    remaining = max(0, limit - used)
                    tier = data.get("tier", "free")
                    if remaining <= 0:
                        return {
                            "status": "exhausted",
                            "tier": tier,
                            "character_count": used,
                            "character_limit": limit,
                            "remaining_characters": 0,
                            "remaining_formatted": "0 حرف (الحصة منتهية)",
                            "total_formatted": f"{limit:,} حرف",
                            "message": f"⚠️ انتهت الحصة المجانية ({used:,}/{limit:,} حرف). يعمل سمير تلقائياً بالأصوات العصبية الفصيحة المجانية 100%.",
                        }
                    return {
                        "status": "ok",
                        "tier": tier,
                        "character_count": used,
                        "character_limit": limit,
                        "remaining_characters": remaining,
                        "remaining_formatted": f"{remaining:,} حرف",
                        "total_formatted": f"{limit:,} حرف",
                        "message": f"✅ حساب ElevenLabs نشط. متبقي {remaining:,} حرف من أصل {limit:,}.",
                    }
                elif resp.status_code in (400, 401):
                    err_json = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
                    detail = err_json.get("detail", {})
                    detail_status = detail.get("status") if isinstance(detail, dict) else str(detail)
                    detail_msg = detail.get("message", "") if isinstance(detail, dict) else str(detail)
                    if detail_status == "quota_exceeded" or "quota" in str(detail_msg).lower():
                        return {
                            "status": "exhausted",
                            "remaining_characters": 0,
                            "message": "⚠️ انتهت الحصة المجانية لحساب ElevenLabs بالكامل (0 متبقي). يعمل سمير حالياً بالصوت العصبي الفصيح المجاني.",
                        }
                    elif "api_key_id" in detail_status or "key id" in str(detail_msg).lower():
                        return {
                            "status": "key_id_entered",
                            "remaining_characters": 0,
                            "message": "⚠️ تم إدخال معرّف المفتاح (Key ID) بدلاً من المفتاح السري! مفاتيح ElevenLabs تبدأ دائماً بـ 'sk_'.",
                        }
                    return {
                        "status": "invalid_key",
                        "remaining_characters": 0,
                        "message": "مفتاح ElevenLabs غير صالح أو انتهت صلاحيته.",
                    }
                else:
                    return {
                        "status": "error",
                        "code": resp.status_code,
                        "message": f"تعذر التحقق من ElevenLabs (رمز {resp.status_code}).",
                    }
        except Exception as e:
            logger.error(f"Error checking ElevenLabs quota: {e}")
            return {
                "status": "error",
                "message": f"خطأ اتصال بـ ElevenLabs: {str(e)}",
            }

    def set_voice(self, voice_or_alias: str) -> Dict[str, Any]:
        """تغيير الصوت الحالي عبر اسم الصوت أو معرّفه من ElevenLabs"""
        v_clean = voice_or_alias.strip().lower()

        # 1. مطابقة مباشرة بالمعرف
        resolved_voice = None
        for vid in AVAILABLE_VOICES:
            if vid.lower() == v_clean:
                resolved_voice = vid
                break

        # 2. مطابقة عبر الأسماء المستعارة (آدم، سارة، برايان، عربي، إنجليزي...)
        if not resolved_voice:
            for alias, vid in VOICE_ALIASES.items():
                if alias.lower() in v_clean:
                    resolved_voice = vid
                    break

        # 3. مطابقة جزئية باسم الصوت
        if not resolved_voice:
            for vid, info in AVAILABLE_VOICES.items():
                if v_clean in info["name"].lower():
                    resolved_voice = vid
                    break

        if resolved_voice and resolved_voice in AVAILABLE_VOICES:
            self.voice = resolved_voice
            voice_info = AVAILABLE_VOICES[resolved_voice]
            logger.info(f"TTS Voice switched to ElevenLabs: {resolved_voice} ({voice_info['name']})")
            return {
                "success": True,
                "voice_id": resolved_voice,
                "voice_info": voice_info,
                "message": f"تم تفعيل صوت ElevenLabs: {voice_info['name']} بنجاح! 🎙️"
            }

        return {
            "success": False,
            "message": f"لم يتم العثور على الصوت '{voice_or_alias}'. الأصوات المتاحة: آدم (Adam)، سارة (Sarah)، برايان (Brian)، بيلا (Bella)، أليس (Alice)، جورج (George)، دانيال (Daniel)، ليلي (Lily)، ليام (Liam)، تشارلي (Charlie)، جيسيكا (Jessica)، إريك (Eric)، كريس (Chris)، ويل (Will)، ماتيلدا (Matilda)، روجر (Roger)، لورا (Laura)، بيل (Bill)."
        }

    def get_voice_info(self) -> Dict[str, Any]:
        """معلومات صوت ElevenLabs المفعل حالياً"""
        return AVAILABLE_VOICES.get(self.voice, AVAILABLE_VOICES[DEFAULT_VOICE_ID])

    def list_voices(self) -> List[Dict[str, Any]]:
        """قائمة بجميع أصوات ElevenLabs المتاحة لسمير"""
        result = []
        for vid, info in AVAILABLE_VOICES.items():
            item = dict(info)
            item["is_active"] = (vid == self.voice)
            result.append(item)
        return result

    def _build_gemini_delivery_style(self, text: str) -> str:
        """تحديد النبرة وسرعة الكلام والوقفات تلقائياً حسب سياق الجملة."""
        t = (text or "").strip()
        mood = "warm, friendly, casual, and spontaneous"
        if "؟" in t or "?" in t:
            mood = "curious, warm, and engaging with a natural rising inflection on the question"
        elif "!" in t or any(w in t for w in ("هه", "والله", "يا سيدي", "ما شاء الله", "رائع", "ممتاز")):
            mood = "upbeat, smiling, expressive, and genuinely enthusiastic"
        elif len(t) > 120:
            mood = "calm, clear, and conversational with natural breathing pauses between ideas"

        pace = "natural conversational pace"
        rate_str = str(getattr(self, "rate", "+0%") or "+0%")
        if rate_str.startswith("-") or rate_str in ("0.75", "0.8"):
            pace = "relaxed, slightly slower pace"
        elif any(x in rate_str for x in ("+30", "+40", "+50", "+60", "+80", "+100", "2.0", "3.0")):
            pace = "brisk, energetic pace"

        return (
            f"Audio Profile: A friendly, natural Libyan Arab speaker chatting warmly like a close friend on a voice call. "
            f"Delivery: {mood}; {pace}; vary pitch naturally, emphasize key words, and pause briefly at commas and periods. "
            f"Pronounce Libyan/Arabic dialect words naturally without stiff classical newsreader cadence. "
            f"Read ONLY the exact transcript below verbatim without adding or answering anything:"
        )

    async def _generate_gemini_tts(self, clean_text: str, voice_name: str = "Orus") -> bytes:
        """توليد صوت استوديو طبيعي مع تنغيم عاطفي عبر Gemini TTS وتحويل PCM إلى WAV"""
        gemini_key = getattr(settings, "GEMINI_API_KEY", "").strip()
        if not gemini_key or not clean_text:
            return b""

        try:
            from app.voice.speech_preprocessor import speech_preprocessor

            prep = speech_preprocessor.prepare(clean_text, rate_setting=self.rate)
            style_notes = prep.style_instruction
            speech_text = prep.speech_text
            logger.debug(
                f"SpeechPreprocessor: intent={prep.intent}, emphasis={prep.emphasis_words}"
            )
        except Exception as prep_err:
            logger.warning(f"SpeechPreprocessor fallback: {prep_err}")
            style_notes = self._build_gemini_delivery_style(clean_text)
            speech_text = clean_text

        tts_prompt = f"{style_notes}\n\n{speech_text}"
        payload = {
            "contents": [{"parts": [{"text": tts_prompt}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {"voiceName": voice_name}
                    }
                },
            },
        }

        import time
        cooldowns = getattr(self, "_gemini_model_cooldowns", None)
        if cooldowns is None:
            cooldowns = {}
            self._gemini_model_cooldowns = cooldowns

        now = time.time()
        tts_models = [
            "gemini-2.5-flash-preview-tts",
            "gemini-3.1-flash-tts-preview",
            "gemini-3.8-flash-tts",
            "gemini-2.5-pro-preview-tts",
        ]
        for model_id in tts_models:
            if cooldowns.get(model_id, 0) > now:
                continue
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={gemini_key}"
            try:
                async with httpx.AsyncClient(timeout=25.0) as client:
                    resp = await client.post(url, json=payload)
                    if resp.status_code != 200:
                        if resp.status_code == 429:
                            cooldowns[model_id] = time.time() + 300
                        logger.warning(f"Gemini TTS ({model_id}/{voice_name}) returned {resp.status_code}: {resp.text[:140]}")
                        continue
                    data = resp.json()
                    b64_pcm = (
                        data.get("candidates", [{}])[0]
                        .get("content", {})
                        .get("parts", [{}])[0]
                        .get("inlineData", {})
                        .get("data", "")
                    )
                    if not b64_pcm:
                        continue
                    pcm_bytes = base64.b64decode(b64_pcm)
                    # حارس ضد هلوسة الموديلات الخفيفة (مدة غير منطقية لنص قصير)
                    dur_sec = len(pcm_bytes) / (24000 * 2)
                    max_expected = max(12.0, len(speech_text) * 0.28)
                    if dur_sec > max_expected:
                        logger.warning(
                            f"Gemini TTS ({model_id}/{voice_name}) hallucinated long audio ({dur_sec:.1f}s > {max_expected:.1f}s); skipping."
                        )
                        continue
                    buf = io.BytesIO()
                    with wave.open(buf, "wb") as wf:
                        wf.setnchannels(1)
                        wf.setsampwidth(2)
                        wf.setframerate(24000)
                        wf.writeframes(pcm_bytes)
                    wav_data = buf.getvalue()
                    logger.info(f"Gemini TTS ({model_id}/{voice_name}) generated {len(wav_data)} WAV bytes.")
                    return wav_data
            except Exception as e:
                logger.warning(f"Gemini TTS ({model_id}/{voice_name}) error: {e}")
        return b""

    async def _generate_fish_audio_tts(self, clean_text: str, reference_id: str) -> bytes:
        """توليد صوت طبيعي عبر Fish Audio API (MP3) مع معالجة النصوص العربية الليبية."""
        fish_key = (getattr(self, "fish_api_key", "") or getattr(settings, "FISH_AUDIO_API_KEY", "")).strip()
        if not fish_key or not clean_text or not reference_id:
            return b""

        try:
            from app.voice.speech_preprocessor import speech_preprocessor
            speech_text = speech_preprocessor.prepare(clean_text, rate_setting=self.rate).speech_text
        except Exception:
            speech_text = clean_text

        model_name = getattr(settings, "FISH_AUDIO_MODEL", "s2.1-pro-free") or "s2.1-pro-free"
        url = "https://api.fish.audio/v1/tts"
        payload = {
            "text": speech_text,
            "reference_id": reference_id,
            "format": "mp3",
            "normalize": True,
            "latency": "balanced",
            "chunk_length": 150,
            "temperature": 0.35,
            "top_p": 0.5,
            "repetition_penalty": 1.1,
            "prosody": {"speed": 0.98, "volume": 0},
        }
        # إعادة استخدام اتصال HTTP (Keep-Alive) لتفادي زمن المصافحة في كل جملة
        client = getattr(self, "_fish_http_client", None)
        if client is None or client.is_closed:
            client = httpx.AsyncClient(timeout=20.0)
            self._fish_http_client = client

        models_to_try = [model_name] if model_name == "s2.1-pro-free" else [model_name, "s2.1-pro-free"]
        for m in models_to_try:
            headers = {
                "Authorization": f"Bearer {fish_key}",
                "Content-Type": "application/json",
                "model": m,
            }
            try:
                resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code == 200 and resp.content:
                    logger.info(
                        f"Fish Audio TTS ({m}/{reference_id[:8]}) generated {len(resp.content)} MP3 bytes."
                    )
                    return resp.content
                logger.warning(
                    f"Fish Audio TTS ({m}/{reference_id[:8]}) returned {resp.status_code}: {resp.text[:160]}"
                )
            except Exception as e:
                logger.warning(f"Fish Audio TTS ({m}) error: {e}")
        return b""

    async def generate_speech_bytes(
        self,
        text: str,
        voice: Optional[str] = None,
        rate: Optional[str] = None
    ) -> bytes:
        """
        توليد ملف صوتي كامل عبر Fish Audio / Gemini Studio TTS / OpenAI / Edge-TTS
        مع fallback آمن في حال عدم توفر المفتاح أو انتهاء الحصة
        """
        clean_text = clean_text_for_speech(text, apply_tashkeel=False)
        if not clean_text:
            return b""

        selected_voice = voice or self.voice
        if selected_voice not in AVAILABLE_VOICES:
            for alias, vid in VOICE_ALIASES.items():
                if alias in selected_voice.lower():
                    selected_voice = vid
                    break
            if selected_voice not in AVAILABLE_VOICES:
                selected_voice = DEFAULT_VOICE_ID

        if selected_voice.startswith("fish:"):
            fish_ref_id = selected_voice.split(":", 1)[1].strip()
            fish_bytes = await self._generate_fish_audio_tts(clean_text, fish_ref_id)
            if fish_bytes:
                return fish_bytes
            # Fallback تلقائي إلى Gemini Orus ثم الصوت العصبي المجاني عند تعذر Fish Audio
            if getattr(settings, "GEMINI_API_KEY", "").strip():
                wav_bytes = await self._generate_gemini_tts(clean_text, "Orus")
                if wav_bytes:
                    return wav_bytes
            gender = AVAILABLE_VOICES.get(selected_voice, {}).get("gender", "male")
            selected_voice = "ar-SA-ZariyahNeural" if gender == "female" else "ar-LY-OmarNeural"

        if selected_voice.startswith("gemini:"):
            gemini_voice = selected_voice.split(":", 1)[1].strip() or "Orus"
            wav_bytes = await self._generate_gemini_tts(clean_text, gemini_voice)
            if wav_bytes:
                return wav_bytes
            gender = AVAILABLE_VOICES.get(selected_voice, {}).get("gender", "male")
            selected_voice = "ar-SA-ZariyahNeural" if gender == "female" else "ar-LY-OmarNeural"

        # ── 0. أصوات شات جي بي تي (OpenAI TTS: gpt-4o-mini-tts / tts-1) ──
        if selected_voice.startswith("openai:"):
            openai_voice = selected_voice.split(":", 1)[1].strip() or "ash"
            openai_key = getattr(settings, "OPENAI_API_KEY", "").strip()
            if openai_key:
                base_url = (getattr(settings, "OPENAI_BASE_URL", "") or "https://api.openai.com/v1").rstrip("/")
                tts_url = f"{base_url}/audio/speech"
                headers = {
                    "Authorization": f"Bearer {openai_key}",
                    "Content-Type": "application/json",
                }
                for tts_model in ("gpt-4o-mini-tts", "tts-1"):
                    try:
                        payload: Dict[str, Any] = {
                            "model": tts_model,
                            "input": clean_text,
                            "voice": openai_voice,
                            "response_format": "mp3",
                        }
                        if tts_model == "gpt-4o-mini-tts":
                            payload["instructions"] = (
                                "Speak naturally, warmly, and clearly like ChatGPT Voice Mode, "
                                "with fluent Arabic pronunciation and natural conversational pacing."
                            )
                        async with httpx.AsyncClient(timeout=25.0) as client:
                            resp = await client.post(tts_url, headers=headers, json=payload)
                            if resp.status_code == 200 and resp.content:
                                logger.info(f"OpenAI ChatGPT TTS ({tts_model}/{openai_voice}) generated {len(resp.content)} bytes.")
                                return resp.content
                            logger.warning(f"OpenAI TTS ({tts_model}) returned {resp.status_code}: {resp.text[:120]}")
                    except Exception as e:
                        logger.warning(f"OpenAI TTS ({tts_model}) error: {e}")
            # Fallback to free neural voice if OpenAI TTS unavailable
            gender = AVAILABLE_VOICES.get(selected_voice, {}).get("gender", "male")
            selected_voice = "ar-SA-ZariyahNeural" if gender == "female" else "ar-SA-HamedNeural"

        # ── 1. الأصوات الفصيحة والعصبية المجانية (0 كريدت - مجانية وسريعة 100%) ──
        is_free_voice = selected_voice.startswith("ar-") or ("Neural" in selected_voice) or AVAILABLE_VOICES.get(selected_voice, {}).get("is_free", False)
        if is_free_voice:
            try:
                edge_voice = selected_voice if ("Neural" in selected_voice) else "ar-LY-OmarNeural"
                communicate = edge_tts.Communicate(
                    text=clean_text,
                    voice=edge_voice,
                    rate=self.rate,
                    pitch=self.pitch,
                    volume=self.volume
                )
                audio_buffer = io.BytesIO()
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        audio_buffer.write(chunk["data"])
                val = audio_buffer.getvalue()
                if val:
                    return val
            except Exception as e:
                logger.error(f"Free Edge-TTS error for {selected_voice}: {e}")

        api_key = getattr(self, "api_key", None) or getattr(settings, "ELEVENLABS_API_KEY", "").strip()
        model_id = getattr(settings, "ELEVENLABS_MODEL_ID", "eleven_multilingual_v2")

        # ── 2. التوليد عبر ElevenLabs API للأصوات المدفوعة (عند توفر مفتاح sk_ ورصيد) ──
        if api_key and api_key.startswith("sk_"):
            try:
                url = f"https://api.elevenlabs.io/v1/text-to-speech/{selected_voice}?output_format=mp3_44100_128"
                headers = {
                    "xi-api-key": api_key,
                    "Content-Type": "application/json",
                    "Accept": "audio/mpeg"
                }
                payload = {
                    "text": clean_text,
                    "model_id": model_id,
                    "voice_settings": {
                        "stability": 0.5,
                        "similarity_boost": 0.8,
                        "style": 0.0,
                        "use_speaker_boost": True
                    }
                }
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.post(url, headers=headers, json=payload)
                    if resp.status_code == 200 and resp.content:
                        logger.info(f"ElevenLabs speech generated successfully ({len(resp.content)} bytes, voice: {selected_voice})")
                        return resp.content
                    else:
                        logger.warning(f"ElevenLabs TTS status {resp.status_code} - Falling back to free neural voice.")
            except Exception as e:
                logger.error(f"Error calling ElevenLabs TTS API: {e}")
        else:
            logger.info("Using high quality free Arabic Neural TTS (0 credits consumed).")

        # ── 3. محرك بديل فصيح مجاني فائق التنوع في حال نفاد رصيد ElevenLabs ──
        try:
            fallback_edge_voice = ELEVENLABS_FALLBACK_MAP.get(selected_voice)
            if not fallback_edge_voice:
                gender = AVAILABLE_VOICES.get(selected_voice, {}).get("gender", "male")
                fallback_edge_voice = "ar-SA-ZariyahNeural" if gender == "female" else "ar-SA-HamedNeural"

            communicate = edge_tts.Communicate(
                text=clean_text,
                voice=fallback_edge_voice,
                rate=self.rate,
                pitch=self.pitch,
                volume=self.volume
            )
            audio_buffer = io.BytesIO()
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_buffer.write(chunk["data"])
            return audio_buffer.getvalue()
        except Exception as e:
            logger.error(f"Fallback TTS error: {e}")
            return b""

    async def stream_speech_chunks(
        self,
        text: str,
        voice: Optional[str] = None
    ) -> AsyncGenerator[bytes, None]:
        """
        دفق الصوت كـ Chunks للـ Realtime Streaming عبر ElevenLabs
        """
        clean_text = clean_text_for_speech(text, apply_tashkeel=False)
        if not clean_text:
            return

        selected_voice = voice or self.voice
        if selected_voice not in AVAILABLE_VOICES:
            selected_voice = DEFAULT_VOICE_ID

        if selected_voice.startswith("fish:"):
            fish_ref_id = selected_voice.split(":", 1)[1].strip()
            fish_bytes = await self._generate_fish_audio_tts(clean_text, fish_ref_id)
            if fish_bytes:
                yield fish_bytes
                return
            if getattr(settings, "GEMINI_API_KEY", "").strip():
                wav_bytes = await self._generate_gemini_tts(clean_text, "Orus")
                if wav_bytes:
                    yield wav_bytes
                    return
            gender = AVAILABLE_VOICES.get(selected_voice, {}).get("gender", "male")
            selected_voice = "ar-SA-ZariyahNeural" if gender == "female" else "ar-LY-OmarNeural"

        # ── 0. دفق صوت شات جي بي تي (OpenAI TTS Streaming) ──
        if selected_voice.startswith("openai:"):
            openai_voice = selected_voice.split(":", 1)[1].strip() or "ash"
            openai_key = getattr(settings, "OPENAI_API_KEY", "").strip()
            if openai_key:
                base_url = (getattr(settings, "OPENAI_BASE_URL", "") or "https://api.openai.com/v1").rstrip("/")
                tts_url = f"{base_url}/audio/speech"
                headers = {
                    "Authorization": f"Bearer {openai_key}",
                    "Content-Type": "application/json",
                }
                for tts_model in ("gpt-4o-mini-tts", "tts-1"):
                    try:
                        payload: Dict[str, Any] = {
                            "model": tts_model,
                            "input": clean_text,
                            "voice": openai_voice,
                            "response_format": "mp3",
                        }
                        async with httpx.AsyncClient(timeout=25.0) as client:
                            async with client.stream("POST", tts_url, headers=headers, json=payload) as resp:
                                if resp.status_code == 200:
                                    async for chunk in resp.aiter_bytes():
                                        if chunk:
                                            yield chunk
                                    return
                                logger.warning(f"OpenAI TTS stream ({tts_model}) returned {resp.status_code}")
                    except Exception as e:
                        logger.warning(f"OpenAI TTS stream ({tts_model}) error: {e}")

        api_key = getattr(self, "api_key", None) or getattr(settings, "ELEVENLABS_API_KEY", "").strip()
        model_id = getattr(settings, "ELEVENLABS_MODEL_ID", "eleven_multilingual_v2")

        if api_key:
            try:
                url = f"https://api.elevenlabs.io/v1/text-to-speech/{selected_voice}/stream?output_format=mp3_44100_128"
                headers = {
                    "xi-api-key": api_key,
                    "Content-Type": "application/json",
                    "Accept": "audio/mpeg"
                }
                payload = {
                    "text": clean_text,
                    "model_id": model_id,
                    "voice_settings": {
                        "stability": 0.5,
                        "similarity_boost": 0.8,
                        "style": 0.0,
                        "use_speaker_boost": True
                    }
                }
                async with httpx.AsyncClient(timeout=30.0) as client:
                    async with client.stream("POST", url, headers=headers, json=payload) as resp:
                        if resp.status_code == 200:
                            async for chunk in resp.aiter_bytes():
                                if chunk:
                                    yield chunk
                            return
                        else:
                            logger.error(f"ElevenLabs stream returned {resp.status_code}")
            except Exception as e:
                logger.error(f"ElevenLabs stream error: {e}")

        # Fallback stream
        try:
            fallback_edge_voice = ELEVENLABS_FALLBACK_MAP.get(selected_voice)
            if not fallback_edge_voice:
                gender = AVAILABLE_VOICES.get(selected_voice, {}).get("gender", "male")
                fallback_edge_voice = "ar-SA-ZariyahNeural" if gender == "female" else "ar-SA-HamedNeural"
            communicate = edge_tts.Communicate(
                text=clean_text,
                voice=fallback_edge_voice,
                rate=self.rate,
                pitch=self.pitch,
                volume=self.volume
            )
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    yield chunk["data"]
        except Exception as e:
            logger.error(f"Fallback stream error: {e}")


tts_service = TTSService()
