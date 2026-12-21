/**
 * Arabic UI strings (النسخة العربية).
 *
 * `t('key')` returns the Arabic text; English is the fallback for any key
 * that has not been translated yet, so partially translated screens still
 * render. `ultron.uiLang` in localStorage ('ar' | 'en') switches at runtime.
 */

import { arByText } from './i18n.ar';

export type UiLang = 'ar' | 'en';

const KEY = 'ultron.uiLang';

export function getUiLang(): UiLang {
  // Outside a browser (server rendering, unit tests) keep the English source text.
  if (typeof localStorage === 'undefined') return 'en';
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === 'en' || saved === 'ar') return saved;
  } catch {
    /* no storage */
  }
  return 'ar';
}

export function setUiLang(lang: UiLang): void {
  try {
    localStorage.setItem(KEY, lang);
  } catch {
    /* no storage */
  }
  applyDocumentDirection(lang);
  window.location.reload();
}

export function isRtl(): boolean {
  return getUiLang() === 'ar';
}

/** Sets <html lang dir> so the whole app flips to right-to-left. */
export function applyDocumentDirection(lang: UiLang = getUiLang()): void {
  const root = document.documentElement;
  root.lang = lang;
  root.dir = lang === 'ar' ? 'rtl' : 'ltr';
  root.classList.toggle('rtl', lang === 'ar');
}

const ar: Record<string, string> = {
  // -- navigation ---------------------------------------------------------
  'nav.chat': 'الدردشة',
  'nav.voice': 'الوضع الصوتي',
  'nav.dashboard': 'لوحة التحكم',
  'nav.dataSources': 'مصادر البيانات',
  'nav.agents': 'الوكلاء',
  'nav.logs': 'السجلات',
  'nav.settings': 'الإعدادات',
  'nav.getStarted': 'ابدأ الآن',

  // -- layout -------------------------------------------------------------
  'layout.backendUnreachable': 'تعذّر الوصول إلى خادم ألترون',
  'layout.changeUrl': 'تغيير العنوان',

  // -- sidebar ------------------------------------------------------------
  'sidebar.newChat': 'محادثة جديدة',
  'sidebar.theme': 'السمة',
  'sidebar.theme.light': 'فاتحة',
  'sidebar.theme.dark': 'داكنة',
  'sidebar.theme.system': 'النظام',
  'sidebar.deepResearch': 'بحث معمّق',
  'sidebar.selectModel': 'اختر نموذجًا',
  'sidebar.loadingModel': 'جارٍ تحميل النموذج...',
  'sidebar.searchChats': 'ابحث في المحادثات...',
  'sidebar.noMatching': 'لا توجد محادثات مطابقة',
  'sidebar.noConversations': 'لا توجد محادثات بعد',
  'sidebar.deleteConversation': 'حذف المحادثة',
  'sidebar.stopBeforeDelete': 'أوقف التوليد قبل حذف هذه المحادثة',
  'sidebar.justNow': 'الآن',
  'sidebar.minutesAgo': 'منذ {n} د',
  'sidebar.hoursAgo': 'منذ {n} س',
  'sidebar.daysAgo': 'منذ {n} ي',
  'sidebar.language': 'اللغة',

  // -- chat ---------------------------------------------------------------
  'chat.goodMorning': 'صباح الخير',
  'chat.goodAfternoon': 'مساء الخير',
  'chat.goodEvening': 'مساء الخير',
  'chat.tagline': 'اسأل أي شيء. ذكاؤك الاصطناعي يعمل محليًا — خاص، سريع، ومتاح دائمًا.',
  'chat.connectDataSources': 'ربط مصادر البيانات',
  'chat.setupMessaging': 'إعداد قنوات المراسلة',
  'chat.connectBanner': 'اربط مصادر بياناتك (Gmail، iMessage، Slack، وغيرها) للحصول على إجابات مخصّصة.',
  'chat.connect': 'ربط',
  'chat.showPanel': 'إظهار لوحة النظام',
  'chat.hidePanel': 'إخفاء لوحة النظام',
  'chat.placeholder': 'اكتب رسالة إلى ألترون...',
  'chat.pickModelFirst': 'اختر نموذجًا أولًا (⌘K)',
  'chat.pickModelPlaceholder': 'اختر نموذجًا أولًا (⌘K)...',
  'chat.send': 'إرسال الرسالة',
  'chat.stop': 'إيقاف التوليد',
  'chat.generating': 'جارٍ التوليد...',
  'chat.researching': 'جارٍ البحث...',
  'chat.agentThinking': 'الوكيل يفكّر...',
  'chat.noResponse': 'لم يتم توليد أي رد. حاول مرة أخرى.',
  'chat.researchFailed': 'فشل البحث (بدون تفاصيل)',
  'chat.enterToSend': 'للإرسال،',
  'chat.shiftEnterNewline': 'لسطر جديد',
  'chat.deepResearchOn': 'البحث المعمّق: مفعّل',
  'chat.deepResearchOff': 'البحث المعمّق: معطّل',
  'chat.copy': 'نسخ',
  'chat.copied': 'تم النسخ',
  'chat.copyMessage': 'نسخ الرسالة',
  'chat.readAloud': 'قراءة بصوت عالٍ',
  'chat.stopReading': 'إيقاف القراءة',
  'chat.you': 'أنت',
  'chat.ultron': 'ألترون',
  'chat.attach': 'إرفاق ملف',
  'chat.voiceInput': 'إدخال صوتي',
  'chat.thinking': 'يفكّر',
  'chat.searchingOver': 'البحث ضمن',
  'chat.itemsSyncing': 'عنصر — المزامنة جارية، وستتحسن النتائج كلما فُهرست بيانات أكثر.',

  // -- command palette ----------------------------------------------------
  'palette.placeholder': 'ابحث عن نموذج أو أمر...',
  'palette.noResults': 'لا توجد نتائج',
  'palette.models': 'النماذج',
  'palette.commands': 'الأوامر',

  // -- settings -----------------------------------------------------------
  'settings.title': 'الإعدادات',
  'settings.language': 'لغة الواجهة',
  'settings.language.ar': 'العربية',
  'settings.language.en': 'English',
  'settings.language.help': 'تُطبّق على الواجهة فقط؛ ألترون يرد بالعربية دائمًا (ULTRON_LANG=ar).',
  'settings.saved': 'تم الحفظ',
  'settings.subtitle': 'تفضيلات التطبيق — المظهر، النماذج الافتراضية، اختصارات لوحة المفاتيح، وإدارة البيانات.',
  'settings.appearance': 'المظهر',
  'settings.theme': 'السمة',
  'settings.themeHelp': 'اختر شكل ألترون',
  'settings.fontSize': 'حجم الخط',
  'settings.connection': 'الاتصال',
  'settings.inferenceSource': 'مصدر الاستدلال',
  'settings.models': 'النماذج',
  'settings.apiKeys': 'مفاتيح API',
  'settings.tools': 'الأدوات',
  'settings.memory': 'الذاكرة',
  'settings.modelDefaults': 'إعدادات النموذج الافتراضية',
  'settings.speech': 'الصوت والكلام',
  'settings.data': 'البيانات',
  'settings.updates': 'التحديثات',
  'settings.about': 'حول',

  // -- voice page (HUD) ---------------------------------------------------
  'voice.listening': 'أستمع...',
  'voice.thinking': 'أفكّر...',
  'voice.speaking': 'أتحدث',
  'voice.idle': 'جاهز',
  'voice.tapToTalk': 'اضغط للتحدث',
  'voice.sayUltron': 'قل «ألترون» ثم اطلب ما تريد',
  'voice.settings': 'الإعدادات',
  'voice.back': 'رجوع',
  'voice.lang.ar': 'العربية (ألترون يرد بالعربية)',
  'voice.callMe': 'سيدي',
  // -- HUD (voice page) ---------------------------------------------------
  'hud.standby': 'في وضع الاستعداد',
  'hud.listeningWake': 'بانتظار كلمة «ألترون»',
  'hud.listeningFollow': 'أستمع · متابعة',
  'hud.listening': 'أستمع',
  'hud.processing': 'أعالج الطلب',
  'hud.speaking': 'أتحدث',
  'hud.handsFree': 'بدون يدين',
  'hud.handsFreeOn': 'بدون يدين: مفعّل',
  'hud.handsFreeTip': 'وضع بدون يدين: يبدأ الاستماع تلقائيًا دون الضغط على مسافة.',
  'hud.vision': 'وضع الرؤية',
  'hud.exitVision': 'إنهاء الرؤية',
  'hud.pilot': 'الطيار',
  'hud.pilotMode': 'وضع الطيار',
  'hud.pilotTip': 'وضع الطيار: قل لألترون ما تريد وهو يحرّك الفأرة ولوحة المفاتيح. اضغط Esc مرتين للإيقاف.',
  'hud.transcript': 'النص',
  'hud.noMessages': 'لا رسائل بعد',
  'hud.system': 'النظام',
  'hud.model': 'النموذج',
  'hud.graphics': 'كرت الشاشة',
  'hud.speed': 'السرعة',
  'hud.ears': 'السمع',
  'hud.voice': 'الصوت',
  'hud.uptime': 'مدة التشغيل',
  'hud.connecting': 'جارٍ الاتصال…',
  'hud.sToFirstWord': 'ث حتى أول كلمة',
  'hud.noReplyYet': 'لا رد بعد',
  'hud.now': 'الآن',
  'hud.nothingYetAsk': 'لا شيء بعد. اطلب مني شيئًا.',
  'hud.nothingYet': 'لا شيء بعد.',
  'hud.stopListening': 'إيقاف الاستماع',
  'hud.startListening': 'بدء الاستماع',
  'hud.typeCommand': 'اكتب أمرًا…',
  'hud.activity': 'النشاط',
  'hud.activityHint': 'كل أداة استخدمها ألترون، الأحدث أولًا. الأسرار والرموز مخفية.',
  'hud.theme': 'اللون',
  'hud.look': 'المظهر',
  'hud.core': 'النواة',
  'hud.brain': 'العقل',
  'hud.speechRecognition': 'التعرّف على الكلام',
  'hud.languageYouSpeak': 'اللغة التي تتحدث بها',
  'hud.voiceEngine': 'محرك الصوت',
  'hud.speakingSpeed': 'سرعة الكلام',
  'hud.replies': 'الردود',
  'hud.callsYou': 'ألترون يناديك بـ',
  'hud.createdBy': 'صنعه (يبقى على هذا الجهاز)',
  'hud.pauseBefore': 'التوقف قبل أن يجيب ألترون',
  'hud.micSensitivity': 'حساسية الميكروفون',
  'hud.yourVoice': 'صوتك',
  'hud.ownerLock': 'قفل المالك',
  'hud.phone': 'الهاتف',
  'hud.short': 'قصيرة ومباشرة',
  'hud.detailed': 'مفصّلة',
};

const en: Record<string, string> = {
  'nav.chat': 'Chat',
  'nav.voice': 'Voice Mode',
  'nav.dashboard': 'Dashboard',
  'nav.dataSources': 'Data Sources',
  'nav.agents': 'Agents',
  'nav.logs': 'Logs',
  'nav.settings': 'Settings',
  'nav.getStarted': 'Get Started',
  'layout.backendUnreachable': 'Cannot reach Ultron backend',
  'layout.changeUrl': 'Change URL',
  'sidebar.newChat': 'New chat',
  'sidebar.theme': 'Theme',
  'sidebar.theme.light': 'light',
  'sidebar.theme.dark': 'dark',
  'sidebar.theme.system': 'system',
  'sidebar.deepResearch': 'Deep Research',
  'sidebar.selectModel': 'Select model',
  'sidebar.loadingModel': 'Loading model...',
  'sidebar.searchChats': 'Search chats...',
  'sidebar.noMatching': 'No matching chats',
  'sidebar.noConversations': 'No conversations yet',
  'sidebar.deleteConversation': 'Delete conversation',
  'sidebar.stopBeforeDelete': 'Stop generating before deleting this conversation',
  'sidebar.justNow': 'Just now',
  'sidebar.minutesAgo': '{n}m ago',
  'sidebar.hoursAgo': '{n}h ago',
  'sidebar.daysAgo': '{n}d ago',
  'sidebar.language': 'Language',
  'chat.goodMorning': 'Good morning',
  'chat.goodAfternoon': 'Good afternoon',
  'chat.goodEvening': 'Good evening',
  'chat.tagline': 'Ask anything. Your AI runs locally — private, fast, and always available.',
  'chat.connectDataSources': 'Connect Data Sources',
  'chat.setupMessaging': 'Set Up Messaging Channels',
  'chat.connectBanner': 'Connect your data sources (Gmail, iMessage, Slack, etc.) to get personalized answers.',
  'chat.connect': 'Connect',
  'chat.showPanel': 'Show system panel',
  'chat.hidePanel': 'Hide system panel',
  'chat.placeholder': 'Message Ultron...',
  'chat.pickModelFirst': 'Pick a model first (⌘K)',
  'chat.pickModelPlaceholder': 'Pick a model first (⌘K)...',
  'chat.send': 'Send message',
  'chat.stop': 'Stop generating',
  'chat.generating': 'Generating...',
  'chat.researching': 'Researching...',
  'chat.agentThinking': 'Agent thinking...',
  'chat.noResponse': 'No response was generated. Please try again.',
  'chat.researchFailed': 'Research failed (no detail provided)',
  'chat.enterToSend': 'to send,',
  'chat.shiftEnterNewline': 'for new line',
  'chat.deepResearchOn': 'Deep Research: on',
  'chat.deepResearchOff': 'Deep Research: off',
  'chat.copy': 'Copy',
  'chat.copied': 'Copied',
  'chat.copyMessage': 'Copy message',
  'chat.readAloud': 'Read aloud',
  'chat.stopReading': 'Stop reading',
  'chat.you': 'You',
  'chat.ultron': 'Ultron',
  'chat.attach': 'Attach file',
  'chat.voiceInput': 'Voice input',
  'chat.thinking': 'Thinking',
  'chat.searchingOver': 'Searching over',
  'chat.itemsSyncing': 'items — sync in progress, results will improve as more data is indexed.',
  'palette.placeholder': 'Search models or commands...',
  'palette.noResults': 'No results',
  'palette.models': 'Models',
  'palette.commands': 'Commands',
  'settings.title': 'Settings',
  'settings.language': 'Interface language',
  'settings.language.ar': 'العربية',
  'settings.language.en': 'English',
  'settings.language.help': 'Applies to the UI only; Ultron always replies in Arabic (ULTRON_LANG=ar).',
  'settings.saved': 'Saved',
  'settings.subtitle': 'App preferences — appearance, model defaults, keyboard shortcuts, and data management.',
  'settings.appearance': 'Appearance',
  'settings.theme': 'Theme',
  'settings.themeHelp': 'Choose how Ultron looks',
  'settings.fontSize': 'Font size',
  'settings.connection': 'Connection',
  'settings.inferenceSource': 'Inference source',
  'settings.models': 'Models',
  'settings.apiKeys': 'API Keys',
  'settings.tools': 'Tools',
  'settings.memory': 'Memory',
  'settings.modelDefaults': 'Model Defaults',
  'settings.speech': 'Speech',
  'settings.data': 'Data',
  'settings.updates': 'Updates',
  'settings.about': 'About',
  'voice.listening': 'Listening...',
  'voice.thinking': 'Thinking...',
  'voice.speaking': 'Speaking',
  'voice.idle': 'Ready',
  'voice.tapToTalk': 'Tap to talk',
  'voice.sayUltron': 'Say "Ultron", then ask',
  'voice.settings': 'Settings',
  'voice.back': 'Back',
  'voice.lang.ar': 'Arabic (Ultron replies in Arabic)',
  'voice.callMe': 'sir',
  'hud.standby': 'Standby',
  'hud.listeningWake': 'Listening for “Ultron”',
  'hud.listeningFollow': 'Listening · follow-up',
  'hud.listening': 'Listening',
  'hud.processing': 'Processing',
  'hud.speaking': 'Speaking',
  'hud.handsFree': 'Hands-free',
  'hud.handsFreeOn': 'Hands-free on',
  'hud.handsFreeTip': 'Hands-free mode: start listening automatically without pressing Space.',
  'hud.vision': 'Vision mode',
  'hud.exitVision': 'Exit vision',
  'hud.pilot': 'Pilot',
  'hud.pilotMode': 'Pilot mode',
  'hud.pilotTip': 'Pilot mode: tell Ultron what to do and it drives your mouse and keyboard. Esc twice stops it.',
  'hud.transcript': 'Transcript',
  'hud.noMessages': 'No messages yet',
  'hud.system': 'System',
  'hud.model': 'Model',
  'hud.graphics': 'Graphics',
  'hud.speed': 'Speed',
  'hud.ears': 'Ears',
  'hud.voice': 'Voice',
  'hud.uptime': 'Uptime',
  'hud.connecting': 'connecting…',
  'hud.sToFirstWord': 's to first word',
  'hud.noReplyYet': 'no reply yet',
  'hud.now': 'Now',
  'hud.nothingYetAsk': 'Nothing yet. Ask me to do something.',
  'hud.nothingYet': 'Nothing yet.',
  'hud.stopListening': 'Stop listening',
  'hud.startListening': 'Start listening',
  'hud.typeCommand': 'Type a command…',
  'hud.activity': 'Activity',
  'hud.activityHint': 'Every tool Ultron used, newest first. Secrets and codes are hidden.',
  'hud.theme': 'Theme',
  'hud.look': 'Look',
  'hud.core': 'Core',
  'hud.brain': 'Brain',
  'hud.speechRecognition': 'Speech recognition',
  'hud.languageYouSpeak': 'Language you speak',
  'hud.voiceEngine': 'Voice engine',
  'hud.speakingSpeed': 'Speaking speed',
  'hud.replies': 'Replies',
  'hud.callsYou': 'Ultron calls you',
  'hud.createdBy': 'Created by (stays on this PC)',
  'hud.pauseBefore': 'Pause before Ultron answers',
  'hud.micSensitivity': 'Mic sensitivity',
  'hud.yourVoice': 'Your voice',
  'hud.ownerLock': 'Owner lock',
  'hud.phone': 'Phone',
  'hud.short': 'Short and snappy',
  'hud.detailed': 'Detailed',
};

/**
 * Translate by English source text (gettext style). Used by the screens that
 * were translated in bulk: `tx('Save')` looks the English text up in
 * `i18n.ar.ts` and returns it unchanged when no Arabic text exists yet.
 */
export function tx(text: string): string {
  if (getUiLang() !== 'ar') return text;
  return arByText[text] ?? text;
}

/** Like tx() but with `{name}` placeholders: txf('Last run {when}', { when }). */
export function txf(text: string, vars: Record<string, string | number>): string {
  let out = tx(text);
  for (const [k, v] of Object.entries(vars)) out = out.split(`{${k}}`).join(String(v));
  return out;
}

export function t(key: string, vars?: Record<string, string | number>): string {
  const table = getUiLang() === 'ar' ? ar : en;
  let out = table[key] ?? en[key] ?? key;
  if (vars) {
    for (const [k, v] of Object.entries(vars)) out = out.replace(`{${k}}`, String(v));
  }
  return out;
}
