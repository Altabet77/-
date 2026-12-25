"""
محرك الرسم الأصيل من الصفر داخل Adobe Photoshop (Native ExtendScript Bezier & Paint Engine).

يرسم المشهد أو شخصية الأنمي **بالكامل من لوحة بيضاء/فارغة داخل Photoshop**
باستخدام أدوات Photoshop الأصلية فقط (تدرجات لونية، مسارات Bezier، تعبئة،
تظليل سيلوليدي MULTIPLY، لمعان وRim Light بتقنية SCREEN، وضبابية Gaussian Blur)،
**بدون توليد أي صورة بالذكاء الاصطناعي وبدون استيراد أي صورة جاهزة**.
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Color & Style Palettes (each style has distinct mood, lighting, and FX)
# ---------------------------------------------------------------------------
NATIVE_STYLE_PALETTES: Dict[str, Dict[str, Any]] = {
    "anime_cinematic": {
        "label_ar": "أنمي سينمائي متكامل",
        "sky_top": "#0b132b",
        "sky_mid": "#1c2541",
        "sky_bot": "#3a506b",
        "moon_color": "#e0f2fe",
        "glow_a": "#38bdf8",
        "glow_b": "#f472b6",
        "shadow_tint": "#1e1b4b",
        "ink": "#0f172a",
        "rim_color": "#7dd3fc",
        "fx": "sparks",
        "cinema_bars": True,
    },
    "mappa": {
        "label_ar": "مابا / شونين سينمائي (Jujutsu Kaisen)",
        "sky_top": "#070913",
        "sky_mid": "#171430",
        "sky_bot": "#3b173c",
        "moon_color": "#93c5fd",
        "glow_a": "#22d3ee",
        "glow_b": "#f43f5e",
        "shadow_tint": "#140e2e",
        "ink": "#090b12",
        "rim_color": "#38bdf8",
        "fx": "lightning",
        "cinema_bars": True,
    },
    "shinkai": {
        "label_ar": "ماكوتو شينكاي (سماء وإضاءة حالمة)",
        "sky_top": "#0c2461",
        "sky_mid": "#5f4b8b",
        "sky_bot": "#ff9f7f",
        "moon_color": "#fff7ed",
        "glow_a": "#fde68a",
        "glow_b": "#fb7185",
        "shadow_tint": "#312e81",
        "ink": "#1e1b4b",
        "rim_color": "#fef08a",
        "fx": "petals_stars",
        "cinema_bars": True,
    },
    "ufotable": {
        "label_ar": "يوفوتيبل (أكشن وتأثيرات طاقة)",
        "sky_top": "#090d16",
        "sky_mid": "#1a1122",
        "sky_bot": "#4c1d18",
        "moon_color": "#fef3c7",
        "glow_a": "#f97316",
        "glow_b": "#38bdf8",
        "shadow_tint": "#1f1024",
        "ink": "#0b090c",
        "rim_color": "#fb923c",
        "fx": "embers_slash",
        "cinema_bars": True,
    },
    "ghibli": {
        "label_ar": "استوديو غيبلي (دافئ وحيوي)",
        "sky_top": "#1d6fa5",
        "sky_mid": "#56b4d3",
        "sky_bot": "#d8f3dc",
        "moon_color": "#fffbeb",
        "glow_a": "#fef08a",
        "glow_b": "#bbf7d0",
        "shadow_tint": "#2d6a4f",
        "ink": "#2f2a26",
        "rim_color": "#fef9c3",
        "fx": "clouds_petals",
        "cinema_bars": False,
    },
    "cyberpunk_anime": {
        "label_ar": "سايبربانك أنمي (Edgerunners)",
        "sky_top": "#090514",
        "sky_mid": "#210b3a",
        "sky_bot": "#083344",
        "moon_color": "#f0abfc",
        "glow_a": "#06b6d4",
        "glow_b": "#ec4899",
        "shadow_tint": "#1e0836",
        "ink": "#07030e",
        "rim_color": "#22d3ee",
        "fx": "rain_neon",
        "cinema_bars": True,
    },
    "dark_seinen": {
        "label_ar": "سينين مظلم (Attack on Titan / Berserk)",
        "sky_top": "#0a0d12",
        "sky_mid": "#1f2937",
        "sky_bot": "#451a1d",
        "moon_color": "#e5e7eb",
        "glow_a": "#ef4444",
        "glow_b": "#94a3b8",
        "shadow_tint": "#111827",
        "ink": "#05070a",
        "rim_color": "#cbd5e1",
        "fx": "embers_rain",
        "cinema_bars": True,
    },
    "retro_90s": {
        "label_ar": "أنمي التسعينات الكلاسيكي (90s Cel)",
        "sky_top": "#161b33",
        "sky_mid": "#474973",
        "sky_bot": "#a69cac",
        "moon_color": "#ffefd5",
        "glow_a": "#f59e0b",
        "glow_b": "#f472b6",
        "shadow_tint": "#2e294e",
        "ink": "#18151f",
        "rim_color": "#fcd34d",
        "fx": "stars",
        "cinema_bars": True,
    },
    "manga_ink": {
        "label_ar": "مانجا حبر سينمائية (Manga Ink)",
        "sky_top": "#f8fafc",
        "sky_mid": "#e2e8f0",
        "sky_bot": "#cbd5e1",
        "moon_color": "#ffffff",
        "glow_a": "#475569",
        "glow_b": "#0f172a",
        "shadow_tint": "#64748b",
        "ink": "#09090b",
        "rim_color": "#ffffff",
        "fx": "speedlines",
        "cinema_bars": True,
    },
}

_HAIR_COLOR_WORDS = {
    "وردي": ("#f28aa0", "#b84f69", "#ffd1dc"),
    "زهري": ("#f28aa0", "#b84f69", "#ffd1dc"),
    "pink": ("#f28aa0", "#b84f69", "#ffd1dc"),
    "أبيض": ("#eef2f7", "#b6c2d2", "#ffffff"),
    "ابيض": ("#eef2f7", "#b6c2d2", "#ffffff"),
    "فضي": ("#dce3ee", "#94a3b8", "#ffffff"),
    "white": ("#eef2f7", "#b6c2d2", "#ffffff"),
    "silver": ("#dce3ee", "#94a3b8", "#ffffff"),
    "أسود": ("#1e2230", "#0d1018", "#4f5b78"),
    "اسود": ("#1e2230", "#0d1018", "#4f5b78"),
    "black": ("#1e2230", "#0d1018", "#4f5b78"),
    "أزرق": ("#2563eb", "#172554", "#93c5fd"),
    "ازرق": ("#2563eb", "#172554", "#93c5fd"),
    "blue": ("#2563eb", "#172554", "#93c5fd"),
    "أحمر": ("#b91c1c", "#660f16", "#fca5a5"),
    "احمر": ("#b91c1c", "#660f16", "#fca5a5"),
    "red": ("#b91c1c", "#660f16", "#fca5a5"),
    "أشقر": ("#eab308", "#a16207", "#fef08a"),
    "اشقر": ("#eab308", "#a16207", "#fef08a"),
    "ذهبي": ("#eab308", "#a16207", "#fef08a"),
    "blonde": ("#eab308", "#a16207", "#fef08a"),
    "أخضر": ("#16a34a", "#14532d", "#86efac"),
    "اخضر": ("#16a34a", "#14532d", "#86efac"),
    "بنفسجي": ("#7e22ce", "#3b0764", "#d8b4fe"),
    "بني": ("#6b4423", "#3b2313", "#a47148"),
}

_EYE_COLOR_WORDS = {
    "زرقاء": ("#38bdf8", "#0369a1", "#e0f2fe"),
    "أزرق": ("#38bdf8", "#0369a1", "#e0f2fe"),
    "blue": ("#38bdf8", "#0369a1", "#e0f2fe"),
    "حمراء": ("#ef4444", "#7f1d1d", "#fecaca"),
    "أحمر": ("#ef4444", "#7f1d1d", "#fecaca"),
    "red": ("#ef4444", "#7f1d1d", "#fecaca"),
    "ذهبية": ("#f59e0b", "#92400e", "#fef3c7"),
    "عسلي": ("#d97706", "#78350f", "#fde68a"),
    "بني": ("#9a5b32", "#4a2511", "#f5cba7"),
    "خضراء": ("#22c55e", "#14532d", "#bbf7d0"),
    "أخضر": ("#22c55e", "#14532d", "#bbf7d0"),
    "بنفسجية": ("#a855f7", "#4c1d95", "#f3e8ff"),
    "وردية": ("#ec4899", "#831843", "#fbcfe8"),
}


def _hex_rgb(h: str) -> Tuple[int, int, int]:
    s = (h or "#000000").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except Exception:
        return (20, 24, 36)


def parse_native_scene_spec(
    prompt: str,
    style_key: str,
    width: int,
    height: int,
) -> Dict[str, Any]:
    """يحلل وصف المستخدم بدقة لاستخراج الشخصية والألوان والتعبير والعناصر المطلوبة."""
    low = (prompt or "").lower()
    pal = dict(NATIVE_STYLE_PALETTES.get(style_key, NATIVE_STYLE_PALETTES["anime_cinematic"]))

    # تحديد الشخصية / المشهد
    archetype = "hero_boy"
    char_label = "شخصية أنمي"
    hair_base, hair_dark, hair_hi = ("#252a3d", "#111520", "#64748b")
    eye_main, eye_deep, eye_glow = ("#38bdf8", "#0c4a6e", "#e0f2fe")
    outfit_main, outfit_accent = ("#161b2a", "#ef4444")
    skin_base, skin_shadow = ("#f8d8c2", "#d8a388")
    marks = False
    blindfold = False
    katana = False
    is_girl = False

    if any(k in low for k in ("ايتادوري", "إيتادوري", "يوجي", "itadori", "yuji")):
        archetype = "itadori"
        char_label = "ايتادوري يوجي (Itadori Yuji)"
        hair_base, hair_dark, hair_hi = ("#ec839a", "#a33f5b", "#ffd0db")
        eye_main, eye_deep, eye_glow = ("#d98a42", "#6e3814", "#fde68a")
        outfit_main, outfit_accent = ("#161b2c", "#d62839")
        marks = True
    elif any(k in low for k in ("غوجو", "جوجو", "ساتورو", "gojo", "satoru")):
        archetype = "gojo"
        char_label = "غوجو ساتورو (Gojo Satoru)"
        hair_base, hair_dark, hair_hi = ("#eaf0f8", "#a8b6cc", "#ffffff")
        eye_main, eye_deep, eye_glow = ("#38bdf8", "#0284c7", "#e0f2fe")
        outfit_main, outfit_accent = ("#111625", "#1e293b")
        blindfold = any(b in low for b in ("عصابة", "مغمض", "blindfold"))
    elif any(k in low for k in ("ساموراي", "سياف", "سيف", "كاتانا", "تانجيرو", "tanjiro", "samurai", "katana", "ليفاي", "levi")):
        archetype = "samurai"
        char_label = "سيّاف أنمي (Katana)"
        hair_base, hair_dark, hair_hi = ("#1c1926", "#0b0910", "#4b445e")
        eye_main, eye_deep, eye_glow = ("#b91c1c", "#450a0a", "#fca5a5")
        outfit_main, outfit_accent = ("#152229", "#ea580c")
        katana = True
    elif any(k in low for k in ("بنت", "فتاة", "ساكورا", "sakura", "girl", "أنمي بنت", "انمي بنت", "شعر طويل")):
        archetype = "anime_girl"
        char_label = "شخصية أنمي (فتاة)"
        hair_base, hair_dark, hair_hi = ("#f4a7b9", "#b55d75", "#ffe4ec")
        eye_main, eye_deep, eye_glow = ("#4ade80", "#14532d", "#dcfce7")
        outfit_main, outfit_accent = ("#1e293b", "#f43f5e")
        is_girl = True
    elif any(k in low for k in ("مدينة", "منظر", "طبيعة", "سماء", "غروب", "شروق", "قمر", "landscape", "city", "mountain", "جبل", "غابة")):
        if not any(c in low for c in ("شخصية", "ولد", "بنت", "فتاة", "شاب", "بطل", "قاتل", "محارب", "ساموراي")):
            archetype = "landscape"
            char_label = "مشهد أنمي طبيعي سينمائي"

    # احترام ألوان الشعر/العيون المذكورة صراحة في وصف المستخدم
    if "شعر" in low or "hair" in low:
        for w, cols in _HAIR_COLOR_WORDS.items():
            if w in low:
                hair_base, hair_dark, hair_hi = cols
                break
    if "عين" in low or "عيون" in low or "eye" in low:
        for w, cols in _EYE_COLOR_WORDS.items():
            if w in low:
                eye_main, eye_deep, eye_glow = cols
                break

    if style_key == "manga_ink":
        hair_base, hair_dark, hair_hi = ("#334155", "#09090b", "#f8fafc")
        eye_main, eye_deep, eye_glow = ("#475569", "#09090b", "#ffffff")
        skin_base, skin_shadow = ("#f8fafc", "#cbd5e1")
        outfit_main, outfit_accent = ("#18181b", "#52525b")

    # التعبير
    expression = "determined"
    if any(k in low for k in ("يبتسم", "مبتسم", "ضحك", "سعيد", "smile", "happy")):
        expression = "smirk"
    elif any(k in low for k in ("غاضب", "قتال", "معركة", "هجوم", "صرخ", "angry", "battle", "fight")):
        expression = "fierce"
    elif any(k in low for k in ("حزين", "هادئ", "calm", "sad")):
        expression = "calm"

    if any(k in low for k in ("سيف", "كاتانا", "katana", "sword")):
        katana = True

    if any(k in low for k in ("بدون إطار", "بدون اطار", "no bars")):
        pal["cinema_bars"] = False

    return {
        "prompt": prompt,
        "style_key": style_key,
        "palette": pal,
        "archetype": archetype,
        "char_label": char_label,
        "is_girl": is_girl,
        "marks": marks,
        "blindfold": blindfold,
        "katana": katana,
        "expression": expression,
        "hair": (hair_base, hair_dark, hair_hi),
        "eye": (eye_main, eye_deep, eye_glow),
        "skin": (skin_base, skin_shadow),
        "outfit": (outfit_main, outfit_accent),
        "width": int(width),
        "height": int(height),
    }


# ---------------------------------------------------------------------------
# ExtendScript Helper Primitives (Bezier, Gradients, Tapered Ink, Glows)
# ---------------------------------------------------------------------------
def _jsx_header() -> str:
    return r"""
function _col(hex) {
  var s = String(hex).replace('#','');
  if (s.length == 3) s = s[0]+s[0]+s[1]+s[1]+s[2]+s[2];
  var c = new SolidColor();
  c.rgb.red = parseInt(s.substr(0,2), 16) || 0;
  c.rgb.green = parseInt(s.substr(2,2), 16) || 0;
  c.rgb.blue = parseInt(s.substr(4,2), 16) || 0;
  return c;
}
function _fillPoly(pts, hex, featherPx) {
  if (!pts || pts.length < 3) return;
  try {
    doc.selection.deselect();
    doc.selection.select(pts, SelectionType.REPLACE, 0, true);
    if (featherPx && featherPx > 0) doc.selection.feather(featherPx);
    doc.selection.fill(_col(hex), ColorBlendMode.NORMAL, 100, false);
    doc.selection.deselect();
  } catch(e) { try { doc.selection.deselect(); } catch(_e) {} }
}
function _fillBezier(anchors, hex, closed, strokeWidth, strokeHex) {
  var sp = new SubPathInfo();
  sp.operation = ShapeOperation.SHAPEXOR;
  sp.closed = (closed !== false);
  var pps = [];
  for (var i = 0; i < anchors.length; i++) {
    var a = anchors[i];
    var pp = new PathPointInfo();
    pp.kind = PointKind.CORNERPOINT;
    pp.anchor = [a[0], a[1]];
    pp.leftDirection = a.length >= 6 ? [a[2], a[3]] : [a[0], a[1]];
    pp.rightDirection = a.length >= 6 ? [a[4], a[5]] : [a[0], a[1]];
    pps.push(pp);
  }
  sp.entireSubPath = pps;
  var pName = '_samir_p_' + Math.floor(Math.random()*999999);
  var pi = doc.pathItems.add(pName, [sp]);
  if (hex) {
    pi.makeSelection(0, true, SelectionType.REPLACE);
    doc.selection.fill(_col(hex), ColorBlendMode.NORMAL, 100, false);
    doc.selection.deselect();
  }
  if (strokeWidth && strokeWidth > 0 && strokeHex) {
    _setBrushSize(strokeWidth, 100);
    app.foregroundColor = _col(strokeHex);
    pi.strokePath(ToolType.BRUSH, true);
  }
  try { pi.remove(); } catch(e) {}
}
function _setBrushSize(diam, hardness) {
  try {
    var idsetd = charIDToTypeID('setd');
    var desc = new ActionDescriptor();
    var ref = new ActionReference();
    ref.putEnumerated(charIDToTypeID('Brsh'), charIDToTypeID('Ordn'), charIDToTypeID('Trgt'));
    desc.putReference(charIDToTypeID('null'), ref);
    var bDesc = new ActionDescriptor();
    bDesc.putUnitDouble(charIDToTypeID('Dmtr'), charIDToTypeID('#Pxl'), diam);
    bDesc.putUnitDouble(charIDToTypeID('Hrdn'), charIDToTypeID('#Prc'), hardness || 100);
    desc.putObject(charIDToTypeID('T   '), charIDToTypeID('Brsh'), bDesc);
    executeAction(idsetd, desc, DialogModes.NO);
  } catch(e) {}
}
function _fillEllipse(cx, cy, rx, ry, hex, op, featherPx) {
  if (rx <= 0.5 || ry <= 0.5) return;
  try {
    var segs = 16;
    var pts = [];
    for (var i = 0; i < segs; i++) {
      var a = (i / segs) * Math.PI * 2;
      pts.push([Math.max(0, Math.min(doc.width.value, cx + Math.cos(a) * rx)),
                Math.max(0, Math.min(doc.height.value, cy + Math.sin(a) * ry))]);
    }
    doc.selection.deselect();
    doc.selection.select(pts, SelectionType.REPLACE, 0, true);
    if (featherPx && featherPx > 0) doc.selection.feather(featherPx);
    doc.selection.fill(_col(hex), ColorBlendMode.NORMAL, Math.max(1, Math.min(100, op || 100)), false);
    doc.selection.deselect();
  } catch(e) { try { doc.selection.deselect(); } catch(_e) {} }
}
function _strokeLine(x1, y1, x2, y2, w, hex, op) {
  var dx = x2 - x1, dy = y2 - y1;
  var len = Math.sqrt(dx*dx + dy*dy) || 1;
  if (len < 1) return;
  var nx = -dy / len * (w / 2), ny = dx / len * (w / 2);
  var pts = [[x1+nx, y1+ny], [x2+nx, y2+ny], [x2-nx, y2-ny], [x1-nx, y1-ny]];
  try {
    doc.selection.deselect();
    doc.selection.select(pts, SelectionType.REPLACE, 0, true);
    doc.selection.fill(_col(hex), ColorBlendMode.NORMAL, Math.max(1, Math.min(100, op || 100)), false);
    doc.selection.deselect();
  } catch(e) { try { doc.selection.deselect(); } catch(_e) {} }
}
function _taperLine(x1, y1, x2, y2, wMid, hex, op) {
  var mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
  var dx = x2 - x1, dy = y2 - y1;
  var len = Math.sqrt(dx*dx + dy*dy) || 1;
  if (len < 1) return;
  var nx = -dy / len * (wMid / 2), ny = dx / len * (wMid / 2);
  var pts = [[x1, y1], [mx+nx, my+ny], [x2, y2], [mx-nx, my-ny]];
  try {
    doc.selection.deselect();
    doc.selection.select(pts, SelectionType.REPLACE, 0, true);
    doc.selection.fill(_col(hex), ColorBlendMode.NORMAL, Math.max(1, Math.min(100, op || 100)), false);
    doc.selection.deselect();
  } catch(e) { try { doc.selection.deselect(); } catch(_e) {} }
}
function _gradientV(cTop, cMid, cBot) {
  var d = new ActionDescriptor();
  var from = new ActionDescriptor();
  from.putUnitDouble(charIDToTypeID('Hrzn'), charIDToTypeID('#Pxl'), doc.width.value / 2);
  from.putUnitDouble(charIDToTypeID('Vrtc'), charIDToTypeID('#Pxl'), 0);
  d.putObject(charIDToTypeID('From'), charIDToTypeID('Pnt '), from);
  var to = new ActionDescriptor();
  to.putUnitDouble(charIDToTypeID('Hrzn'), charIDToTypeID('#Pxl'), doc.width.value / 2);
  to.putUnitDouble(charIDToTypeID('Vrtc'), charIDToTypeID('#Pxl'), doc.height.value);
  d.putObject(charIDToTypeID('T   '), charIDToTypeID('Pnt '), to);
  d.putEnumerated(charIDToTypeID('Type'), charIDToTypeID('GrdT'), charIDToTypeID('Lnr '));
  d.putBoolean(charIDToTypeID('Dthr'), true);
  var grad = new ActionDescriptor();
  grad.putString(charIDToTypeID('Nm  '), 'SamirSky');
  grad.putEnumerated(charIDToTypeID('GrdF'), charIDToTypeID('GrdF'), charIDToTypeID('CstS'));
  grad.putDouble(charIDToTypeID('Intr'), 4096);
  var colors = new ActionList();
  var stops = [[0, cTop], [2150, cMid], [4096, cBot]];
  for (var i = 0; i < stops.length; i++) {
    var cs = new ActionDescriptor();
    var clr = new ActionDescriptor();
    var sc = _col(stops[i][1]);
    clr.putDouble(charIDToTypeID('Rd  '), sc.rgb.red);
    clr.putDouble(charIDToTypeID('Grn '), sc.rgb.green);
    clr.putDouble(charIDToTypeID('Bl  '), sc.rgb.blue);
    cs.putObject(charIDToTypeID('Clr '), charIDToTypeID('RGBC'), clr);
    cs.putEnumerated(charIDToTypeID('Type'), charIDToTypeID('Clry'), charIDToTypeID('UsrS'));
    cs.putInteger(charIDToTypeID('Lctn'), stops[i][0]);
    cs.putInteger(charIDToTypeID('Mdpn'), 50);
    colors.putObject(charIDToTypeID('Clrt'), cs);
  }
  grad.putList(charIDToTypeID('Clrs'), colors);
  var trans = new ActionList();
  for (var t = 0; t < 2; t++) {
    var ts = new ActionDescriptor();
    ts.putUnitDouble(charIDToTypeID('Opct'), charIDToTypeID('#Prc'), 100);
    ts.putInteger(charIDToTypeID('Lctn'), t == 0 ? 0 : 4096);
    ts.putInteger(charIDToTypeID('Mdpn'), 50);
    trans.putObject(charIDToTypeID('TrnS'), ts);
  }
  grad.putList(charIDToTypeID('Trns'), trans);
  d.putObject(charIDToTypeID('Grad'), charIDToTypeID('Grdn'), grad);
  executeAction(charIDToTypeID('Grdn'), d, DialogModes.NO);
}
function _blur(r) {
  try { doc.activeLayer.applyGaussianBlur(r); } catch(e) {}
}
"""


def _wrap_stage(
    *,
    doc_name: str,
    width: int,
    height: int,
    layer_name: str,
    body_js: str,
    opacity: float = 100.0,
    blend_mode: str = "NORMAL",
    create_doc: bool = False,
    hide_sketch: bool = False,
    save_psd_path: Optional[str] = None,
    export_png_path: Optional[str] = None,
    done_marker: Optional[str] = None,
) -> str:
    blend_map = {
        "NORMAL": "BlendMode.NORMAL",
        "MULTIPLY": "BlendMode.MULTIPLY",
        "SCREEN": "BlendMode.SCREEN",
        "OVERLAY": "BlendMode.OVERLAY",
        "SOFTLIGHT": "BlendMode.SOFTLIGHT",
        "LINEARDODGE": "BlendMode.LINEARDODGE",
    }
    bm = blend_map.get(blend_mode.upper(), "BlendMode.NORMAL")
    doc_name_js = json.dumps(doc_name, ensure_ascii=True)
    layer_name_js = json.dumps(layer_name, ensure_ascii=True)

    lines = [
        "app.displayDialogs = DialogModes.NO;",
        "app.preferences.rulerUnits = Units.PIXELS;",
        "var doc = null;",
    ]
    if create_doc:
        lines.append(
            f"doc = app.documents.add({width}, {height}, 72, {doc_name_js}, NewDocumentMode.RGB, DocumentFill.WHITE);"
        )
    else:
        lines.extend([
            "for (var _di=0; _di<app.documents.length; _di++) {",
            f"  if (app.documents[_di].name == {doc_name_js}) {{ doc = app.documents[_di]; break; }}",
            "}",
            "if (!doc && app.documents.length > 0) doc = app.activeDocument;",
            f"if (!doc) doc = app.documents.add({width}, {height}, 72, {doc_name_js}, NewDocumentMode.RGB, DocumentFill.WHITE);",
            "app.activeDocument = doc;",
        ])

    lines.extend([
        _jsx_header(),
        "var lyr = doc.artLayers.add();",
        f"lyr.name = {layer_name_js};",
        f"lyr.opacity = {max(0.0, min(100.0, opacity)):.1f};",
        f"try {{ lyr.blendMode = {bm}; }} catch(e) {{}}",
        "doc.activeLayer = lyr;",
        body_js,
    ])

    if hide_sketch:
        lines.extend([
            "try {",
            "  for (var _si=0; _si<doc.artLayers.length; _si++) {",
            "    if (doc.artLayers[_si].name.indexOf('Sketch') !== -1) { doc.artLayers[_si].visible = false; }",
            "  }",
            "} catch(e) {}",
        ])

    lines.append("try{app.runMenuItem(stringIDToTypeID('fitOnScreen'));}catch(e){}")

    if save_psd_path:
        p = json.dumps(str(save_psd_path), ensure_ascii=True)
        lines.append(
            "var psdOpt = new PhotoshopSaveOptions(); psdOpt.layers = true; psdOpt.embedColorProfile = true;"
            f"doc.saveAs(new File({p}), psdOpt, true, Extension.LOWERCASE);"
        )
    if export_png_path:
        p = json.dumps(str(export_png_path), ensure_ascii=True)
        lines.append(
            "var pngOpt = new PNGSaveOptions(); pngOpt.compression = 4;"
            f"doc.saveAs(new File({p}), pngOpt, true, Extension.LOWERCASE);"
        )
    if done_marker:
        m = json.dumps(str(done_marker), ensure_ascii=True)
        lines.append(
            f"var _ok = new File({m}); _ok.open('w'); _ok.write('OK:'+{layer_name_js}); _ok.close();"
        )
    return "\n".join(lines)


def _hair_spike_poly(
    x0: float, y0: float, x_tip: float, y_tip: float, width: float
) -> List[List[float]]:
    dx, dy = x_tip - x0, y_tip - y0
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln, dx / ln
    # Smooth curved spike polygon (looks like real anime hair clump!)
    c1x, c1y = x0 + dx * 0.35 + nx * (width * 0.52), y0 + dy * 0.35 + ny * (width * 0.52)
    c2x, c2y = x0 + dx * 0.35 - nx * (width * 0.48), y0 + dy * 0.35 - ny * (width * 0.48)
    m1x, m1y = x0 + dx * 0.72 + nx * (width * 0.25), y0 + dy * 0.72 + ny * (width * 0.25)
    m2x, m2y = x0 + dx * 0.72 - nx * (width * 0.22), y0 + dy * 0.72 - ny * (width * 0.22)
    return [
        [round(x0 + nx * width * 0.42, 1), round(y0 + ny * width * 0.42, 1)],
        [round(c1x, 1), round(c1y, 1)],
        [round(m1x, 1), round(m1y, 1)],
        [round(x_tip, 1), round(y_tip, 1)],
        [round(m2x, 1), round(m2y, 1)],
        [round(c2x, 1), round(c2y, 1)],
        [round(x0 - nx * width * 0.42, 1), round(y0 - ny * width * 0.42, 1)],
    ]


def _poly_js(pts: List[List[float]], color: str, feather: int = 0) -> str:
    return f"_fillPoly({json.dumps(pts)}, {json.dumps(color)}, {feather});"


def _build_background_js(spec: Dict[str, Any]) -> str:
    w, h = spec["width"], spec["height"]
    pal = spec["palette"]
    rng = random.Random(hash(spec["prompt"]) & 0xFFFFFFFF)
    js: List[str] = []
    # Smooth 3-stop sky built from deterministic bands + fast Gaussian blur
    c_top = _hex_rgb(pal["sky_top"])
    c_mid = _hex_rgb(pal["sky_mid"])
    c_bot = _hex_rgb(pal["sky_bot"])
    bands = 24
    for i in range(bands):
        t = i / max(1, bands - 1)
        if t < 0.5:
            k = t * 2.0
            rgb = [int(c_top[c] + (c_mid[c] - c_top[c]) * k) for c in range(3)]
        else:
            k = (t - 0.5) * 2.0
            rgb = [int(c_mid[c] + (c_bot[c] - c_mid[c]) * k) for c in range(3)]
        hex_c = f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
        y1 = int(h * i / bands)
        y2 = int(h * (i + 1) / bands) + 3
        js.append(_poly_js([[0, y1], [w, y1], [w, y2], [0, y2]], hex_c))
    js.append("_blur(18);")

    # Ambient colored atmospheric glows (subtle opacity on dark sky so neon pops!)
    cx, cy = int(w * 0.50), int(h * 0.44)
    r_main = int(min(w, h) * 0.36)
    js.append(f"_fillEllipse({int(w*0.24)}, {int(h*0.50)}, {int(r_main*0.85)}, {int(r_main*0.65)}, {json.dumps(pal['glow_a'])}, 20, 14);")
    js.append(f"_fillEllipse({int(w*0.76)}, {int(h*0.42)}, {int(r_main*0.80)}, {int(r_main*0.60)}, {json.dumps(pal['glow_b'])}, 18, 14);")
    js.append(f"_fillEllipse({cx}, {cy}, {int(r_main*0.60)}, {int(r_main*0.45)}, {json.dumps(pal['glow_a'])}, 12, 12);")

    # Moon / Sun disc with soft halo
    mx, my = int(w * 0.72), int(h * 0.25)
    mr = int(min(w, h) * 0.082)
    js.append(f"_fillEllipse({mx}, {my}, {int(mr*1.9)}, {int(mr*1.9)}, {json.dumps(pal['glow_a'])}, 22, 12);")
    js.append(f"_fillEllipse({mx}, {my}, {mr}, {mr}, {json.dumps(pal['moon_color'])}, 92, 1);")

    # Clouds or Cityscape silhouette
    if spec["style_key"] in ("shinkai", "ghibli", "anime_cinematic"):
        for _ in range(7):
            ccx = rng.randint(int(w * 0.05), int(w * 0.95))
            ccy = rng.randint(int(h * 0.52), int(h * 0.78))
            crx = rng.randint(int(w * 0.08), int(w * 0.18))
            cry = rng.randint(int(h * 0.05), int(h * 0.11))
            js.append(f"_fillEllipse({ccx}, {ccy}, {crx}, {cry}, {json.dumps(pal['moon_color'])}, 20, 18);")
    if spec["archetype"] in ("landscape", "itadori", "gojo") or spec["style_key"] in ("cyberpunk_anime", "mappa", "dark_seinen"):
        # Distant moody anime skyline silhouette
        x = 0
        while x < w:
            bw = rng.randint(int(w * 0.035), int(w * 0.085))
            bh = rng.randint(int(h * 0.12), int(h * 0.34))
            b_pts = [[x, h], [x, h - bh], [x + bw, h - bh], [x + bw, h]]
            js.append(_poly_js(b_pts, pal["shadow_tint"]))
            # Tiny glowing city windows
            for _ in range(rng.randint(2, 6)):
                wx = x + rng.randint(6, max(7, bw - 10))
                wy = h - bh + rng.randint(10, max(12, bh - 20))
                js.append(f"_fillEllipse({wx}, {wy}, 3, 2, {json.dumps(pal['glow_a'])}, 62, 0);")
            x += bw - rng.randint(0, 8)
    return "\n".join(js)


def _build_landscape_layers(spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    """مشهد أنمي سينمائي كامل (جبال، غيوم، انعكاس ماء، شهاب، إضاءة شينكاي/غيبلي)."""
    w, h = spec["width"], spec["height"]
    pal = spec["palette"]
    rng = random.Random(101 + (hash(spec["prompt"]) & 0xFFFF))

    # Mountains mid & near
    mtn_back = [[0, h]]
    mtn_front = [[0, h]]
    steps = 10
    for i in range(steps + 1):
        px = int(w * i / steps)
        py_b = int(h * (0.56 + rng.uniform(-0.08, 0.07)))
        py_f = int(h * (0.68 + rng.uniform(-0.07, 0.06)))
        mtn_back.append([px, py_b])
        mtn_front.append([px, py_f])
    mtn_back.append([w, h])
    mtn_front.append([w, h])

    horizon_y = int(h * 0.72)
    water_js = [
        _poly_js([[0, horizon_y], [w, horizon_y], [w, h], [0, h]], pal["sky_top"]),
        f"_fillEllipse({int(w*0.72)}, {int(h*0.80)}, {int(w*0.14)}, {int(h*0.035)}, {json.dumps(pal['moon_color'])}, 55, 16);",
        f"_fillEllipse({int(w*0.72)}, {int(h*0.85)}, {int(w*0.10)}, {int(h*0.02)}, {json.dumps(pal['glow_a'])}, 45, 10);",
    ]
    # Shooting star + sparkles
    fx_js = [
        f"_taperLine({int(w*0.18)}, {int(h*0.12)}, {int(w*0.48)}, {int(h*0.30)}, 8, {json.dumps(pal['moon_color'])}, 95);",
        f"_fillEllipse({int(w*0.48)}, {int(h*0.30)}, 14, 14, {json.dumps(pal['glow_a'])}, 85, 8);",
    ]
    for _ in range(45):
        sx, sy = rng.randint(20, w - 20), rng.randint(20, int(h * 0.6))
        sr = rng.randint(2, 5)
        fx_js.append(f"_fillEllipse({sx}, {sy}, {sr}, {sr}, {json.dumps(pal['moon_color'])}, {rng.randint(40,95)}, 1);")

    layers = [
        {"name": "01 - الخلفية والسماء السينمائية", "blend": "NORMAL", "opacity": 100, "js": _build_background_js(spec)},
        {"name": "02 - الجبال البعيدة (Depth)", "blend": "NORMAL", "opacity": 92, "js": _poly_js(mtn_back, pal["sky_mid"])},
        {"name": "03 - التلال الأمامية والظلال", "blend": "NORMAL", "opacity": 100, "js": _poly_js(mtn_front, pal["shadow_tint"])},
        {"name": "04 - سطح الماء والانعكاس", "blend": "NORMAL", "opacity": 95, "js": "\n".join(water_js)},
        {"name": "05 - الشهاب والنجوم والوهج", "blend": "SCREEN", "opacity": 90, "js": "\n".join(fx_js)},
    ]
    if pal.get("cinema_bars"):
        bh = int(h * 0.085)
        bars_js = _poly_js([[0, 0], [w, 0], [w, bh], [0, bh]], "#000000") + "\n" + _poly_js([[0, h - bh], [w, h - bh], [w, h], [0, h]], "#000000")
        layers.append({"name": "06 - الإطار السينمائي (2.39:1)", "blend": "NORMAL", "opacity": 100, "js": bars_js})
    return layers


def _build_character_layers(spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    يبني شخصية أنمي سينمائية كاملة من الصفر بـ 8 طبقات احترافية:
    خلفية ← سكيتش تخطيطي ← ألوان أساسية ← تظليل سيلوليدي ← عيون وملامح ← حبر ← إضاءة حواف ← مؤثرات طاقة وإطار سينمائي.
    """
    w, h = spec["width"], spec["height"]
    pal = spec["palette"]
    hair_base, hair_dark, hair_hi = spec["hair"]
    eye_main, eye_deep, eye_glow = spec["eye"]
    skin_base, skin_shadow = spec["skin"]
    outfit_main, outfit_accent = spec["outfit"]
    ink = pal["ink"]

    cx = w * 0.50
    head_y = h * 0.43
    u = min(w, h) * 0.00205  # وحدة قياس نسبية متناسقة لأي دقة (1920x1080 / 1080x1500 / 1440x1440)

    # --- Geometry points (Anime Face, Jaw, Neck, Shoulders, Ears) ---
    jaw_pts = [
        [cx - 88 * u, head_y - 45 * u],
        [cx + 88 * u, head_y - 45 * u],
        [cx + 84 * u, head_y + 22 * u],
        [cx + 66 * u, head_y + 68 * u],
        [cx + 30 * u, head_y + 102 * u],
        [cx, head_y + 114 * u],
        [cx - 30 * u, head_y + 102 * u],
        [cx - 66 * u, head_y + 68 * u],
        [cx - 84 * u, head_y + 22 * u],
    ]
    ear_l = [[cx - 82 * u, head_y + 4 * u], [cx - 95 * u, head_y + 6 * u], [cx - 92 * u, head_y + 34 * u], [cx - 78 * u, head_y + 40 * u]]
    ear_r = [[cx + 82 * u, head_y + 4 * u], [cx + 95 * u, head_y + 6 * u], [cx + 92 * u, head_y + 34 * u], [cx + 78 * u, head_y + 40 * u]]
    neck_pts = [
        [cx - 36 * u, head_y + 92 * u],
        [cx + 36 * u, head_y + 92 * u],
        [cx + 42 * u, head_y + 165 * u],
        [cx - 42 * u, head_y + 165 * u],
    ]
    torso_pts = [
        [cx - 195 * u, h + 10],
        [cx - 175 * u, head_y + 195 * u],
        [cx - 82 * u, head_y + 148 * u],
        [cx, head_y + 178 * u],
        [cx + 82 * u, head_y + 148 * u],
        [cx + 175 * u, head_y + 195 * u],
        [cx + 195 * u, h + 10],
    ]
    collar_pts = [
        [cx - 88 * u, head_y + 150 * u],
        [cx - 68 * u, head_y + 102 * u],
        [cx, head_y + 132 * u],
        [cx + 68 * u, head_y + 102 * u],
        [cx + 88 * u, head_y + 150 * u],
        [cx, head_y + 192 * u],
    ]
    hood_pts = [
        [cx - 105 * u, head_y + 158 * u],
        [cx - 82 * u, head_y + 128 * u],
        [cx, head_y + 152 * u],
        [cx + 82 * u, head_y + 128 * u],
        [cx + 105 * u, head_y + 158 * u],
        [cx + 60 * u, head_y + 188 * u],
        [cx, head_y + 196 * u],
        [cx - 60 * u, head_y + 188 * u],
    ]

    # --- Dynamic Anime Hair Spikes (back + crown + bangs) ---
    back_hair: List[List[List[float]]] = []
    front_bangs: List[List[List[float]]] = []
    if spec["is_girl"]:
        # Long flowing layered hair
        back_hair.append(_hair_spike_poly(cx - 75 * u, head_y - 45 * u, cx - 145 * u, head_y + 220 * u, 95 * u))
        back_hair.append(_hair_spike_poly(cx + 75 * u, head_y - 45 * u, cx + 145 * u, head_y + 220 * u, 95 * u))
        back_hair.append(_hair_spike_poly(cx, head_y - 110 * u, cx - 120 * u, head_y + 110 * u, 130 * u))
        back_hair.append(_hair_spike_poly(cx, head_y - 110 * u, cx + 120 * u, head_y + 110 * u, 130 * u))
        front_bangs = [
            _hair_spike_poly(cx - 68 * u, head_y - 88 * u, cx - 95 * u, head_y + 72 * u, 38 * u),
            _hair_spike_poly(cx - 42 * u, head_y - 98 * u, cx - 48 * u, head_y + 24 * u, 34 * u),
            _hair_spike_poly(cx - 14 * u, head_y - 102 * u, cx - 8 * u, head_y + 18 * u, 30 * u),
            _hair_spike_poly(cx + 16 * u, head_y - 100 * u, cx + 18 * u, head_y + 22 * u, 30 * u),
            _hair_spike_poly(cx + 46 * u, head_y - 95 * u, cx + 52 * u, head_y + 28 * u, 34 * u),
            _hair_spike_poly(cx + 70 * u, head_y - 86 * u, cx + 96 * u, head_y + 76 * u, 38 * u),
        ]
    else:
        # Shonen / Jujutsu spiky crown (Itadori / Gojo / Hero)
        crown_spikes = [
            (-82, -38, -148, -98, 52),
            (-64, -76, -124, -158, 56),
            (-36, -98, -68, -196, 58),
            (-4, -108, -12, -214, 62),
            (28, -102, 54, -200, 60),
            (58, -82, 122, -162, 58),
            (80, -42, 152, -102, 52),
            (-86, -8, -138, -28, 42),
            (86, -8, 138, -28, 42),
        ]
        for x0, y0, xt, yt, wd in crown_spikes:
            back_hair.append(_hair_spike_poly(cx + x0 * u, head_y + y0 * u, cx + xt * u, head_y + yt * u, wd * u))

        bang_specs = [
            (-76, -78, -92, 18, 36),
            (-52, -88, -56, 26, 34),
            (-26, -96, -18, 14, 30),
            (2, -98, 8, 22, 32),
            (30, -94, 36, 12, 30),
            (56, -86, 62, 24, 34),
            (76, -76, 92, 18, 36),
        ]
        for x0, y0, xt, yt, wd in bang_specs:
            front_bangs.append(_hair_spike_poly(cx + x0 * u, head_y + y0 * u, cx + xt * u, head_y + yt * u, wd * u))

    # --- Layer 2: Sketch Construction Guidelines (real anime artist drafting step) ---
    sketch_js = [
        f"_strokeLine({cx:.1f}, {head_y-140*u:.1f}, {cx:.1f}, {head_y+145*u:.1f}, 2, '#38bdf8', 75);",
        f"_strokeLine({cx-125*u:.1f}, {head_y+16*u:.1f}, {cx+125*u:.1f}, {head_y+16*u:.1f}, 2, '#38bdf8', 75);",
        f"_strokeLine({cx-100*u:.1f}, {head_y+56*u:.1f}, {cx+100*u:.1f}, {head_y+56*u:.1f}, 1.5, '#f472b6', 55);",
        f"_fillEllipse({cx:.1f}, {head_y-15*u:.1f}, {86*u:.1f}, {92*u:.1f}, '#38bdf8', 18, 0);",
    ]
    for i in range(len(jaw_pts)):
        p1, p2 = jaw_pts[i], jaw_pts[(i + 1) % len(jaw_pts)]
        sketch_js.append(f"_strokeLine({p1[0]:.1f}, {p1[1]:.1f}, {p2[0]:.1f}, {p2[1]:.1f}, 2, '#0ea5e9', 70);")

    # --- Layer 3: Flat Base Colors ---
    base_js: List[str] = []
    # Hair back
    for sp in back_hair:
        base_js.append(_poly_js(sp, hair_dark))
    base_js.append(f"_fillEllipse({cx:.1f}, {head_y-38*u:.1f}, {94*u:.1f}, {78*u:.1f}, {json.dumps(hair_base)}, 100, 0);")
    # Body / Jacket / Collar / Neck / Face / Ears
    base_js.append(_poly_js(torso_pts, outfit_main))
    if spec["archetype"] == "itadori":
        base_js.append(_poly_js(hood_pts, outfit_accent))
    base_js.append(_poly_js(neck_pts, skin_base))
    base_js.append(_poly_js(collar_pts, outfit_main))
    if spec["archetype"] in ("itadori", "gojo"):
        # Gold/metallic uniform button
        base_js.append(f"_fillEllipse({cx:.1f}, {head_y+146*u:.1f}, {7*u:.1f}, {7*u:.1f}, '#fbbf24', 100, 0);")
    base_js.append(_poly_js(ear_l, skin_base))
    base_js.append(_poly_js(ear_r, skin_base))
    base_js.append(_poly_js(jaw_pts, skin_base))
    # Front hair base + bangs
    for sp in front_bangs:
        base_js.append(_poly_js(sp, hair_base))

    # --- Layer 4: Cel Shading & Depth (MULTIPLY) ---
    shd_js: List[str] = [
        # Neck shadow under chin
        _poly_js([
            [cx - 38 * u, head_y + 92 * u],
            [cx + 38 * u, head_y + 92 * u],
            [cx + 36 * u, head_y + 132 * u],
            [cx, head_y + 148 * u],
            [cx - 36 * u, head_y + 132 * u],
        ], skin_shadow),
        # Side jaw cel shadow (dramatic anime lighting from top-left)
        _poly_js([
            [cx + 42 * u, head_y - 20 * u],
            [cx + 88 * u, head_y - 40 * u],
            [cx + 84 * u, head_y + 22 * u],
            [cx + 66 * u, head_y + 68 * u],
            [cx + 30 * u, head_y + 102 * u],
            [cx, head_y + 114 * u],
            [cx + 12 * u, head_y + 92 * u],
            [cx + 48 * u, head_y + 58 * u],
        ], skin_shadow),
        # Under-bang shadow band
        _poly_js([
            [cx - 86 * u, head_y - 36 * u],
            [cx + 86 * u, head_y - 36 * u],
            [cx + 82 * u, head_y + 12 * u],
            [cx + 34 * u, head_y - 2 * u],
            [cx, head_y + 16 * u],
            [cx - 34 * u, head_y - 2 * u],
            [cx - 82 * u, head_y + 12 * u],
        ], skin_shadow),
    ]
    # Hair spike dark cel shading
    for sp in front_bangs:
        tip = sp[3]
        shd_js.append(f"_fillEllipse({tip[0]:.1f}, {tip[1]-22*u:.1f}, {16*u:.1f}, {22*u:.1f}, {json.dumps(hair_dark)}, 52, 2);")

    # --- Layer 5: Anime Eyes, Brows, Nose, Mouth ---
    face_js: List[str] = []
    if spec["blindfold"]:
        bf_pts = [
            [cx - 92 * u, head_y - 24 * u],
            [cx + 92 * u, head_y - 24 * u],
            [cx + 90 * u, head_y + 38 * u],
            [cx - 90 * u, head_y + 38 * u],
        ]
        face_js.append(_poly_js(bf_pts, "#0f172a"))
        face_js.append(f"_strokeLine({cx-86*u:.1f}, {head_y+8*u:.1f}, {cx+86*u:.1f}, {head_y+8*u:.1f}, {3*u:.1f}, '#334155', 70);")
    else:
        for side in (-1, 1):
            ex = cx + side * 38 * u
            ey = head_y + 18 * u
            ew = 26 * u
            eh = 15 * u if not spec["is_girl"] else 18 * u
            # Sclera
            face_js.append(f"_fillEllipse({ex:.1f}, {ey:.1f}, {ew:.1f}, {eh:.1f}, '#f8fafc', 100, 0);")
            # Iris deep + main + luminous crescent
            face_js.append(f"_fillEllipse({ex:.1f}, {ey+1*u:.1f}, {12.5*u:.1f}, {13.5*u:.1f}, {json.dumps(eye_deep)}, 100, 0);")
            face_js.append(f"_fillEllipse({ex:.1f}, {ey+3*u:.1f}, {10.5*u:.1f}, {10*u:.1f}, {json.dumps(eye_main)}, 100, 0);")
            face_js.append(f"_fillEllipse({ex:.1f}, {ey+6*u:.1f}, {7*u:.1f}, {4.5*u:.1f}, {json.dumps(eye_glow)}, 90, 1);")
            # Pupil
            face_js.append(f"_fillEllipse({ex:.1f}, {ey+1.5*u:.1f}, {4.8*u:.1f}, {5.4*u:.1f}, '#090b10', 100, 0);")
            # Double anime catchlights
            face_js.append(f"_fillEllipse({ex-4.5*u:.1f}, {ey-4.5*u:.1f}, {3.6*u:.1f}, {3.0*u:.1f}, '#ffffff', 100, 0);")
            face_js.append(f"_fillEllipse({ex+4.8*u:.1f}, {ey+4.8*u:.1f}, {2.0*u:.1f}, {1.8*u:.1f}, '#ffffff', 95, 0);")
            # Thick anime upper eyelash
            lash = [
                [ex - side * 28 * u, ey - 1 * u],
                [ex - side * 12 * u, ey - eh - 2 * u],
                [ex + side * 18 * u, ey - eh - 1 * u],
                [ex + side * 30 * u, ey + 2 * u],
                [ex + side * 16 * u, ey - eh + 5 * u],
                [ex - side * 12 * u, ey - eh + 4 * u],
            ]
            face_js.append(_poly_js(lash, ink))
            # Eyebrow tilt by expression
            tilt = -5 if spec["expression"] == "fierce" else (3 if spec["expression"] == "calm" else -2)
            face_js.append(f"_taperLine({ex-side*26*u:.1f}, {ey-24*u+tilt*u:.1f}, {ex+side*28*u:.1f}, {ey-21*u-tilt*u:.1f}, {5.2*u:.1f}, {json.dumps(hair_dark)}, 100);")
            # Itadori signature under-eye Sukuna marks
            if spec["marks"]:
                face_js.append(f"_taperLine({ex-side*10*u:.1f}, {ey+20*u:.1f}, {ex+side*12*u:.1f}, {ey+20*u:.1f}, {2.6*u:.1f}, '#3f1d28', 85);")
                face_js.append(f"_taperLine({ex:.1f}, {ey+18*u:.1f}, {ex:.1f}, {ey+28*u:.1f}, {2.2*u:.1f}, '#3f1d28', 80);")

    # Subtle blush for girl or soft scene
    if spec["is_girl"]:
        face_js.append(f"_fillEllipse({cx-48*u:.1f}, {head_y+46*u:.1f}, {16*u:.1f}, {7*u:.1f}, '#fb7185', 38, 4);")
        face_js.append(f"_fillEllipse({cx+48*u:.1f}, {head_y+46*u:.1f}, {16*u:.1f}, {7*u:.1f}, '#fb7185', 38, 4);")

    # Nose shadow + expressive mouth
    face_js.append(f"_taperLine({cx:.1f}, {head_y+36*u:.1f}, {cx-3*u:.1f}, {head_y+56*u:.1f}, {3.0*u:.1f}, {json.dumps(skin_shadow)}, 95);")
    if spec["expression"] == "smirk":
        face_js.append(f"_taperLine({cx-18*u:.1f}, {head_y+78*u:.1f}, {cx+22*u:.1f}, {head_y+72*u:.1f}, {3.4*u:.1f}, {json.dumps(ink)}, 95);")
    elif spec["expression"] == "fierce":
        face_js.append(_poly_js([[cx - 20 * u, head_y + 79 * u], [cx, head_y + 74 * u], [cx + 20 * u, head_y + 79 * u], [cx + 12 * u, head_y + 84 * u], [cx - 12 * u, head_y + 84 * u]], "#f8fafc"))
        face_js.append(f"_taperLine({cx-22*u:.1f}, {head_y+79*u:.1f}, {cx+22*u:.1f}, {head_y+79*u:.1f}, {3.2*u:.1f}, {json.dumps(ink)}, 95);")
    else:
        face_js.append(f"_taperLine({cx-16*u:.1f}, {head_y+77*u:.1f}, {cx+16*u:.1f}, {head_y+76*u:.1f}, {3.0*u:.1f}, {json.dumps(ink)}, 92);")

    # --- Layer 6: Clean Tapered Ink Lineart ---
    ink_js: List[str] = []
    for i in range(len(jaw_pts) - 1):
        p1, p2 = jaw_pts[i], jaw_pts[i + 1]
        if i in (0,):  # skip top edge hidden by hair
            continue
        ink_js.append(f"_taperLine({p1[0]:.1f}, {p1[1]:.1f}, {p2[0]:.1f}, {p2[1]:.1f}, {4.2*u:.1f}, {json.dumps(ink)}, 100);")
    # Collar / shoulder ink lines
    for i in range(len(collar_pts) - 1):
        p1, p2 = collar_pts[i], collar_pts[i + 1]
        ink_js.append(f"_strokeLine({p1[0]:.1f}, {p1[1]:.1f}, {p2[0]:.1f}, {p2[1]:.1f}, {3.4*u:.1f}, {json.dumps(ink)}, 95);")
    # Hair spike crisp edges
    for sp in front_bangs + back_hair:
        for i in (0, 1, 2, 3, 4):
            p1, p2 = sp[i], sp[(i + 1) % len(sp)]
            ink_js.append(f"_taperLine({p1[0]:.1f}, {p1[1]:.1f}, {p2[0]:.1f}, {p2[1]:.1f}, {3.2*u:.1f}, {json.dumps(ink)}, 92);")

    # --- Layer 7: Anime Hair Gloss & Rim Light (SCREEN) ---
    hi_js: List[str] = [
        # Angel ring hair highlights (stay cleanly above bangs!)
        f"_taperLine({cx-72*u:.1f}, {head_y-72*u:.1f}, {cx-24*u:.1f}, {head_y-86*u:.1f}, {9*u:.1f}, {json.dumps(hair_hi)}, 78);",
        f"_taperLine({cx-16*u:.1f}, {head_y-88*u:.1f}, {cx+36*u:.1f}, {head_y-82*u:.1f}, {8.5*u:.1f}, {json.dumps(hair_hi)}, 74);",
        f"_taperLine({cx+42*u:.1f}, {head_y-78*u:.1f}, {cx+74*u:.1f}, {head_y-64*u:.1f}, {7.5*u:.1f}, {json.dumps(hair_hi)}, 68);",
        # Colored cinematic rim light hugging left & right shoulder/hair edge
        f"_taperLine({cx-175*u:.1f}, {head_y+195*u:.1f}, {cx-82*u:.1f}, {head_y+148*u:.1f}, {8*u:.1f}, {json.dumps(pal['rim_color'])}, 90);",
        f"_taperLine({cx+175*u:.1f}, {head_y+195*u:.1f}, {cx+82*u:.1f}, {head_y+148*u:.1f}, {7*u:.1f}, {json.dumps(pal['glow_b'])}, 85);",
        f"_fillEllipse({cx-78*u:.1f}, {head_y-38*u:.1f}, {12*u:.1f}, {32*u:.1f}, {json.dumps(pal['rim_color'])}, 48, 8);",
        f"_fillEllipse({cx+80*u:.1f}, {head_y-36*u:.1f}, {11*u:.1f}, {30*u:.1f}, {json.dumps(pal['glow_b'])}, 45, 8);",
    ]

    # --- Layer 8: Dynamic FX (Lightning / Katana Slash / Petals / Neon Rain / Speedlines) ---
    rng = random.Random(42 + (hash(spec["prompt"]) & 0xFFFF))
    fx_glow_js: List[str] = []
    fx_core_js: List[str] = []
    if spec["katana"]:
        fx_glow_js.append(f"_taperLine({cx+190*u:.1f}, {head_y-130*u:.1f}, {cx-240*u:.1f}, {head_y+210*u:.1f}, {28*u:.1f}, {json.dumps(pal['glow_a'])}, 75);")
        fx_core_js.append(f"_taperLine({cx+190*u:.1f}, {head_y-130*u:.1f}, {cx-240*u:.1f}, {head_y+210*u:.1f}, {14*u:.1f}, '#e2e8f0', 98);")

    fx_type = pal.get("fx", "sparks")
    if fx_type in ("lightning", "embers_slash"):
        for s_side in (-1, 1):
            col = pal["glow_a"] if s_side == -1 else pal["glow_b"]
            for _ in range(4):
                x = cx + s_side * rng.uniform(125, 290) * u
                y = head_y + rng.uniform(-160, 140) * u
                for _seg in range(4):
                    nx = x + rng.uniform(-65, 65) * u
                    ny = y + rng.uniform(-75, 75) * u
                    w_bolt = rng.uniform(3.5, 9.0) * u
                    fx_glow_js.append(f"_taperLine({x:.1f}, {y:.1f}, {nx:.1f}, {ny:.1f}, {w_bolt*2.8:.1f}, {json.dumps(col)}, 90);")
                    fx_core_js.append(f"_taperLine({x:.1f}, {y:.1f}, {nx:.1f}, {ny:.1f}, {w_bolt*0.9:.1f}, '#ffffff', 95);")
                    x, y = nx, ny
    if fx_type in ("petals_stars", "clouds_petals") or spec["is_girl"]:
        for _ in range(18):
            px, py = rng.randint(20, w - 20), rng.randint(20, h - 20)
            pr = rng.uniform(6, 15) * u
            fx_core_js.append(f"_fillEllipse({px}, {py}, {pr:.1f}, {pr*0.5:.1f}, '#fbcfe8', {rng.randint(55,90)}, 1);")
    if fx_type in ("rain_neon", "embers_rain"):
        for _ in range(36):
            rx = rng.randint(0, w)
            ry = rng.randint(0, h)
            fx_core_js.append(f"_taperLine({rx}, {ry}, {rx-24}, {ry+90}, {rng.uniform(1.5, 3.0):.1f}, {json.dumps(pal['glow_a'])}, {rng.randint(35,75)});")
    if fx_type == "speedlines":
        for _ in range(38):
            ang = rng.uniform(0, math.tau)
            r1 = min(w, h) * rng.uniform(0.32, 0.44)
            r2 = max(w, h) * 0.72
            fx_core_js.append(f"_taperLine({cx+math.cos(ang)*r1:.1f}, {head_y+math.sin(ang)*r1:.1f}, {cx+math.cos(ang)*r2:.1f}, {head_y+math.sin(ang)*r2:.1f}, {rng.uniform(3,9):.1f}, '#09090b', 85);")
    # Floating anime energy bokeh sparks
    for _ in range(28):
        bx = rng.randint(20, w - 20)
        by = rng.randint(20, h - 20)
        br = rng.uniform(2.5, 9.5) * u
        bcol = pal["glow_a"] if rng.random() > 0.4 else pal["glow_b"]
        fx_glow_js.append(f"_fillEllipse({bx}, {by}, {br*2.2:.1f}, {br*2.2:.1f}, {json.dumps(bcol)}, {rng.randint(45,85)}, 2);")
        fx_core_js.append(f"_fillEllipse({bx}, {by}, {br*0.75:.1f}, {br*0.75:.1f}, '#ffffff', {rng.randint(60,95)}, 0);")

    if fx_glow_js:
        fx_glow_js.append("_blur(10);")

    layers = [
        {"name": "01 - الخلفية والإضاءة الجوية", "blend": "NORMAL", "opacity": 100, "js": _build_background_js(spec)},
        {"name": "02 - التخطيط المبدئي (Sketch)", "blend": "NORMAL", "opacity": 38, "js": "\n".join(sketch_js)},
        {"name": "03 - الألوان الأساسية (Base Colors)", "blend": "NORMAL", "opacity": 100, "js": "\n".join(base_js)},
        {"name": "04 - الظلال والتظليل السيلوليدي (Cel Shadows)", "blend": "MULTIPLY", "opacity": 68, "js": "\n".join(shd_js)},
        {"name": "05 - العيون والملامح (Anime Eyes)", "blend": "NORMAL", "opacity": 100, "js": "\n".join(face_js)},
        {"name": "06 - خطوط الحبر (Ink Lineart)", "blend": "NORMAL", "opacity": 100, "js": "\n".join(ink_js)},
        {"name": "07 - اللمعة وإضاءة الحواف (Rim Light)", "blend": "SCREEN", "opacity": 88, "js": "\n".join(hi_js)},
        {"name": "08 - توهج الطاقة السينمائي (FX Glow)", "blend": "SCREEN" if fx_type != "speedlines" else "NORMAL", "opacity": 92, "js": "\n".join(fx_glow_js)},
        {"name": "09 - شرارات ومؤثرات (FX Core)", "blend": "SCREEN" if fx_type != "speedlines" else "NORMAL", "opacity": 96, "js": "\n".join(fx_core_js)},
    ]

    if pal.get("cinema_bars"):
        bh = int(h * 0.085)
        bars_js = (
            _poly_js([[0, 0], [w, 0], [w, bh], [0, bh]], "#000000")
            + "\n"
            + _poly_js([[0, h - bh], [w, h - bh], [w, h], [0, h]], "#000000")
        )
        layers.append({"name": "10 - الإطار السينمائي (2.39:1)", "blend": "NORMAL", "opacity": 100, "js": bars_js})

    return layers


def build_native_drawing_stages(
    prompt: str,
    style_key: str,
    width: int,
    height: int,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """يُرجع مواصفات الرسمة وقائمة مراحل الرسم الأصلية داخل Adobe Photoshop (من الصفر بدون توليد صور)."""
    spec = parse_native_scene_spec(prompt, style_key, width, height)
    if spec["archetype"] == "landscape":
        layers = _build_landscape_layers(spec)
    else:
        layers = _build_character_layers(spec)
    return spec, layers


def render_stage_jsx(
    *,
    doc_name: str,
    width: int,
    height: int,
    layer: Dict[str, Any],
    create_doc: bool = False,
    hide_sketch: bool = False,
    save_psd_path: Optional[str] = None,
    export_png_path: Optional[str] = None,
    done_marker: Optional[str] = None,
) -> str:
    """يبني كود ExtendScript الكامل لمرحلة واحدة من الرسم الأصيل داخل Photoshop."""
    return _wrap_stage(
        doc_name=doc_name,
        width=width,
        height=height,
        layer_name=layer["name"],
        body_js=layer["js"],
        opacity=float(layer.get("opacity", 100)),
        blend_mode=str(layer.get("blend", "NORMAL")),
        create_doc=create_doc,
        hide_sketch=hide_sketch,
        save_psd_path=save_psd_path,
        export_png_path=export_png_path,
        done_marker=done_marker,
    )


def render_all_stages_jsx(
    *,
    doc_name: str,
    width: int,
    height: int,
    layers: List[Dict[str, Any]],
    save_psd_path: Optional[str] = None,
    export_png_path: Optional[str] = None,
    progress_file: Optional[str] = None,
    done_marker: Optional[str] = None,
) -> str:
    """
    يبني سكربت ExtendScript واحد متكامل يرسم جميع الطبقات مباشرةً من الصفر داخل Photoshop
    مع تحديث الشاشة حيّاً (`app.refresh()`) بعد كل طبقة، وكتابة تقدم كل مرحلة في ملف نصي،
    وحفظ PSD و PNG النهائيين في نفس التشغيل بدون تكرار تشغيل Photoshop.exe -r.
    """
    blend_map = {
        "NORMAL": "BlendMode.NORMAL",
        "MULTIPLY": "BlendMode.MULTIPLY",
        "SCREEN": "BlendMode.SCREEN",
        "OVERLAY": "BlendMode.OVERLAY",
        "SOFTLIGHT": "BlendMode.SOFTLIGHT",
        "LINEARDODGE": "BlendMode.LINEARDODGE",
    }
    doc_name_js = json.dumps(doc_name, ensure_ascii=True)
    lines: List[str] = [
        "app.displayDialogs = DialogModes.NO;",
        "app.preferences.rulerUnits = Units.PIXELS;",
        f"var doc = app.documents.add({int(width)}, {int(height)}, 72, {doc_name_js}, NewDocumentMode.RGB, DocumentFill.WHITE);",
        "app.activeDocument = doc;",
        _jsx_header(),
        "try{app.runMenuItem(stringIDToTypeID('fitOnScreen'));}catch(e){}",
    ]
    if progress_file:
        pf = json.dumps(str(progress_file), ensure_ascii=True)
        lines.append(f"function _logStep(idx) {{ try {{ var f = new File({pf}); f.open('w'); f.write(String(idx)); f.close(); }} catch(e) {{}} }}")
    else:
        lines.append("function _logStep(idx) {}")

    for idx, layer in enumerate(layers):
        bm = blend_map.get(str(layer.get("blend", "NORMAL")).upper(), "BlendMode.NORMAL")
        op = max(0.0, min(100.0, float(layer.get("opacity", 100))))
        lname_js = json.dumps(layer["name"], ensure_ascii=True)
        lines.extend([
            "try {",
            "  var lyr = doc.artLayers.add();",
            f"  lyr.name = {lname_js};",
            f"  lyr.opacity = {op:.1f};",
            f"  try {{ lyr.blendMode = {bm}; }} catch(e) {{}}",
            "  doc.activeLayer = lyr;",
            layer["js"],
            f"  _logStep({idx + 1});",
            "  try { app.refresh(); } catch(e) {}",
            "  $.sleep(60);",
            "} catch(_le) {}",
        ])

    # Hide Sketch construction layer at the end so final artwork is clean (still editable in Layers!)
    lines.extend([
        "try {",
        "  for (var _si=0; _si<doc.artLayers.length; _si++) {",
        "    if (doc.artLayers[_si].name.indexOf('Sketch') !== -1) { doc.artLayers[_si].visible = false; }",
        "  }",
        "} catch(e) {}",
        "try{app.runMenuItem(stringIDToTypeID('fitOnScreen'));}catch(e){}",
        "try{app.refresh();}catch(e){}",
    ])

    if save_psd_path:
        p = json.dumps(str(save_psd_path), ensure_ascii=True)
        lines.append(
            "var psdOpt = new PhotoshopSaveOptions(); psdOpt.layers = true; psdOpt.embedColorProfile = true;"
            f"doc.saveAs(new File({p}), psdOpt, true, Extension.LOWERCASE);"
        )
    if export_png_path:
        p = json.dumps(str(export_png_path), ensure_ascii=True)
        lines.append(
            "var pngOpt = new PNGSaveOptions(); pngOpt.compression = 4;"
            f"doc.saveAs(new File({p}), pngOpt, true, Extension.LOWERCASE);"
        )
    if done_marker:
        m = json.dumps(str(done_marker), ensure_ascii=True)
        lines.append(
            f"var _ok = new File({m}); _ok.encoding = 'UTF-8'; _ok.open('w'); _ok.write('OK'); _ok.close();"
        )
    return "\n".join(lines)
