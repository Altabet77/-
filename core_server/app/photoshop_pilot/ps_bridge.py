"""Adobe Photoshop bridge using native ExtendScript (.jsx) + Vision & Control feedback.

Zero extra Python packages required: communicates directly with Adobe Photoshop 2020+
via safe generated ExtendScript files, keeping layers intact and exporting layered PSDs.
"""

from __future__ import annotations

import ctypes
import json
import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.tools import pilot_cursor
from app.vision_control import controller, screen_vision

logger = logging.getLogger("samir.photoshop.bridge")

BASE_OUT_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "photoshop_projects"
SCRIPTS_DIR = BASE_OUT_DIR / "_scripts"
BASE_OUT_DIR.mkdir(parents=True, exist_ok=True)
SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)

_COMMON_PS_PATHS = [
    Path(r"C:\Program Files\Adobe\Adobe Photoshop 2020\photoshop.exe"),
    Path(r"C:\Program Files\Adobe\Adobe Photoshop 2021\photoshop.exe"),
    Path(r"C:\Program Files\Adobe\Adobe Photoshop 2022\photoshop.exe"),
    Path(r"C:\Program Files\Adobe\Adobe Photoshop 2023\photoshop.exe"),
    Path(r"C:\Program Files\Adobe\Adobe Photoshop 2024\photoshop.exe"),
    Path(r"C:\Program Files\Adobe\Adobe Photoshop 2025\photoshop.exe"),
]


def find_photoshop_exe() -> Optional[Path]:
    for p in _COMMON_PS_PATHS:
        if p.exists():
            return p
    adobe_root = Path(r"C:\Program Files\Adobe")
    if adobe_root.exists():
        for exe in adobe_root.glob("*Photoshop*/photoshop.exe"):
            return exe
    return None


def is_photoshop_running() -> bool:
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq Photoshop.exe", "/NH"],
            text=True,
            creationflags=0x08000000,
        )
        return "photoshop.exe" in out.lower()
    except Exception:
        return False


def ensure_photoshop_open(wait_s: int = 25) -> bool:
    if is_photoshop_running():
        controller.focus_window("Photoshop")
        return True
    exe = find_photoshop_exe()
    if not exe:
        return False
    pilot_cursor.show(label="فتح Photoshop 🎨", color="#31A8FF")
    subprocess.Popen([str(exe)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(wait_s):
        time.sleep(1.0)
        if is_photoshop_running():
            time.sleep(2.0)
            controller.focus_window("Photoshop")
            return True
    return False


def inspect_photoshop() -> Dict[str, Any]:
    """Inspect Photoshop installation, running state, open window, and UIA elements."""
    exe = find_photoshop_exe()
    running = is_photoshop_running()
    ui = screen_vision.inspect_active_ui(max_elements=45) if running else {"window_title": "", "elements": []}
    return {
        "installed": exe is not None,
        "executable": str(exe) if exe else "",
        "running": running,
        "window_title": ui.get("window_title", ""),
        "ui_elements_count": len(ui.get("elements", [])),
        "elements_sample": ui.get("elements", [])[:15],
        "projects_dir": str(BASE_OUT_DIR),
    }


def _js_str(val: str) -> str:
    return json.dumps(str(val), ensure_ascii=True)


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    s = (hex_color or "#3366ff").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return (51, 102, 255)
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except ValueError:
        return (51, 102, 255)


def run_jsx(code: str, label: str = "Photoshop Script", wait_marker: Optional[Path] = None, timeout_s: int = 25) -> Dict[str, Any]:
    """Write an ExtendScript (.jsx) file and execute it inside Photoshop."""
    exe = find_photoshop_exe()
    if not exe:
        return {"ok": False, "error": "Adobe Photoshop غير مثبّت على هذا الجهاز."}
    if not is_photoshop_running():
        if not ensure_photoshop_open():
            return {"ok": False, "error": "تعذّر تشغيل Adobe Photoshop."}

    script_path = SCRIPTS_DIR / f"samir_ps_{int(time.time() * 1000)}.jsx"
    wrapped = (
        "#target photoshop\n"
        "app.displayDialogs = DialogModes.NO;\n"
        "app.preferences.rulerUnits = Units.PIXELS;\n"
        "try {\n"
        + code
        + "\n} catch (e) {\n"
        + (f'  var _ef = new File({_js_str(str(wait_marker.with_suffix(".err")))}); _ef.open("w"); _ef.write(String(e)); _ef.close();\n' if wait_marker else "")
        + "}\n"
    )
    script_path.write_text(wrapped, encoding="utf-8")

    pilot_cursor.pulse(label=label[:22], color="#31A8FF")
    subprocess.Popen([str(exe), "-r", str(script_path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    if wait_marker:
        err_file = wait_marker.with_suffix(".err")
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if wait_marker.exists():
                return {"ok": True, "script": str(script_path), "marker": str(wait_marker)}
            if err_file.exists():
                err_txt = err_file.read_text(encoding="utf-8", errors="replace")
                return {"ok": False, "error": err_txt, "script": str(script_path)}
            time.sleep(0.35)
        return {"ok": True, "warning": "timeout_waiting_marker", "script": str(script_path)}

    return {"ok": True, "script": str(script_path)}


def build_stage_jsx(
    *,
    doc_name: str,
    width: int,
    height: int,
    stage_name: str,
    layer_name: str,
    shapes: List[Dict[str, Any]],
    opacity: int = 100,
    blend_mode: str = "NORMAL",
    create_doc: bool = False,
    save_psd_path: Optional[Path] = None,
    export_png_path: Optional[Path] = None,
    done_marker: Optional[Path] = None,
) -> str:
    """Generate clean ExtendScript that builds a named layer with vector/raster shapes & shading."""
    lines: List[str] = []
    if create_doc:
        lines.append(
            f"var doc = app.documents.add({int(width)}, {int(height)}, 72, {_js_str(doc_name)}, NewDocumentMode.RGB, DocumentFill.WHITE);"
        )
    else:
        lines.append("var doc = app.documents.length > 0 ? app.activeDocument : app.documents.add("
                     f"{int(width)}, {int(height)}, 72, {_js_str(doc_name)}, NewDocumentMode.RGB, DocumentFill.WHITE);")

    lines.append("var lyr = doc.artLayers.add();")
    lines.append(f"lyr.name = {_js_str(layer_name)};")
    lines.append(f"lyr.opacity = {max(1, min(100, int(opacity)))};")

    blend_map = {
        "NORMAL": "BlendMode.NORMAL",
        "MULTIPLY": "BlendMode.MULTIPLY",
        "SCREEN": "BlendMode.SCREEN",
        "OVERLAY": "BlendMode.OVERLAY",
        "SOFTLIGHT": "BlendMode.SOFTLIGHT",
    }
    bm = blend_map.get((blend_mode or "NORMAL").upper(), "BlendMode.NORMAL")
    lines.append(f"lyr.blendMode = {bm};")
    lines.append("doc.activeLayer = lyr;")
    lines.append("function _col(r,g,b){var c=new SolidColor();c.rgb.red=r;c.rgb.green=g;c.rgb.blue=b;return c;}")
    lines.append("function _ellipse(x1,y1,x2,y2,r,g,b,sw,sr,sg,sb){"
                 "var idsetd=charIDToTypeID('setd'),desc=new ActionDescriptor(),ref=new ActionReference();"
                 "ref.putProperty(charIDToTypeID('Chnl'),charIDToTypeID('fsel'));desc.putReference(charIDToTypeID('null'),ref);"
                 "var d2=new ActionDescriptor();d2.putUnitDouble(charIDToTypeID('Top '),charIDToTypeID('#Pxl'),y1);"
                 "d2.putUnitDouble(charIDToTypeID('Left'),charIDToTypeID('#Pxl'),x1);"
                 "d2.putUnitDouble(charIDToTypeID('Btom'),charIDToTypeID('#Pxl'),y2);"
                 "d2.putUnitDouble(charIDToTypeID('Rght'),charIDToTypeID('#Pxl'),x2);"
                 "desc.putObject(charIDToTypeID('T   '),charIDToTypeID('Elps'),d2);executeAction(idsetd,desc,DialogModes.NO);"
                 "doc.selection.fill(_col(r,g,b));"
                 "if(sw>0){doc.selection.stroke(_col(sr,sg,sb),sw,StrokeLocation.OUTSIDE);}"
                 "doc.selection.deselect();}")
    lines.append("function _rect(x1,y1,x2,y2,r,g,b,sw,sr,sg,sb){"
                 "var reg=[[x1,y1],[x2,y1],[x2,y2],[x1,y2]];doc.selection.select(reg);"
                 "doc.selection.fill(_col(r,g,b));"
                 "if(sw>0){doc.selection.stroke(_col(sr,sg,sb),sw,StrokeLocation.OUTSIDE);}"
                 "doc.selection.deselect();}")
    lines.append("function _poly(pts,r,g,b,sw,sr,sg,sb){"
                 "doc.selection.select(pts);doc.selection.fill(_col(r,g,b));"
                 "if(sw>0){doc.selection.stroke(_col(sr,sg,sb),sw,StrokeLocation.OUTSIDE);}"
                 "doc.selection.deselect();}")

    for sh in shapes or []:
        kind = str(sh.get("type") or "ellipse").lower()
        r, g, b = _hex_to_rgb(str(sh.get("color") or "#4a90e2"))
        sw = int(sh.get("stroke_width") or 0)
        sr, sg, sb = _hex_to_rgb(str(sh.get("stroke_color") or "#1a1a1a"))
        if kind == "background":
            lines.append(f"doc.selection.selectAll(); doc.selection.fill(_col({r},{g},{b})); doc.selection.deselect();")
        elif kind == "ellipse":
            x1, y1 = int(sh.get("x1", 200)), int(sh.get("y1", 200))
            x2, y2 = int(sh.get("x2", 400)), int(sh.get("y2", 400))
            lines.append(f"_ellipse({x1},{y1},{x2},{y2},{r},{g},{b},{sw},{sr},{sg},{sb});")
        elif kind == "rect":
            x1, y1 = int(sh.get("x1", 100)), int(sh.get("y1", 100))
            x2, y2 = int(sh.get("x2", 300)), int(sh.get("y2", 300))
            lines.append(f"_rect({x1},{y1},{x2},{y2},{r},{g},{b},{sw},{sr},{sg},{sb});")
        elif kind == "polygon" and isinstance(sh.get("points"), list) and len(sh["points"]) >= 3:
            pts = [[int(p[0]), int(p[1])] for p in sh["points"]]
            lines.append(f"_poly({json.dumps(pts)},{r},{g},{b},{sw},{sr},{sg},{sb});")
        elif kind == "text":
            txt = _js_str(str(sh.get("text") or ""))
            tx, ty = int(sh.get("x1", 120)), int(sh.get("y1", 120))
            sz = int(sh.get("size", 42))
            lines.append(
                f"var tl=doc.artLayers.add();tl.kind=LayerKind.TEXT;tl.name={_js_str(layer_name + '_text')};"
                f"tl.textItem.contents={txt};tl.textItem.size={sz};"
                f"tl.textItem.position=[{tx},{ty}];tl.textItem.color=_col({r},{g},{b});"
            )

    # Fit canvas on screen (Ctrl+0)
    lines.append("try{app.runMenuItem(stringIDToTypeID('fitOnScreen'));}catch(e){}")

    if save_psd_path:
        lines.append(
            "var psdOpt = new PhotoshopSaveOptions(); psdOpt.layers = true; psdOpt.embedColorProfile = true;"
            f"doc.saveAs(new File({_js_str(str(save_psd_path))}), psdOpt, true, Extension.LOWERCASE);"
        )
    if export_png_path:
        lines.append(
            "var pngOpt = new PNGSaveOptions(); pngOpt.compression = 4;"
            f"doc.saveAs(new File({_js_str(str(export_png_path))}), pngOpt, true, Extension.LOWERCASE);"
        )
    if done_marker:
        lines.append(
            f"var _ok = new File({_js_str(str(done_marker))}); _ok.open('w'); _ok.write('OK:'+{_js_str(stage_name)}); _ok.close();"
        )
    return "\n".join(lines)


_PS_BLEND_MODE_MAP = {
    "NORMAL": "BlendMode.NORMAL",
    "MULTIPLY": "BlendMode.MULTIPLY",
    "SCREEN": "BlendMode.SCREEN",
    "OVERLAY": "BlendMode.OVERLAY",
    "SOFTLIGHT": "BlendMode.SOFTLIGHT",
    "COLORDODGE": "BlendMode.COLORDODGE",
    "LINEARLIGHT": "BlendMode.LINEARLIGHT",
    "DARKEN": "BlendMode.DARKEN",
    "LIGHTEN": "BlendMode.LIGHTEN",
}


def build_raster_layer_jsx(
    *,
    doc_name: str,
    width: int,
    height: int,
    layer_name: str,
    png_path: str,
    opacity: float = 100.0,
    blend_mode: str = "NORMAL",
    create_doc: bool = False,
    apply_polish: bool = False,
    save_psd_path: Optional[str] = None,
    export_png_path: Optional[str] = None,
    done_marker: Optional[str] = None,
) -> str:
    """
    يبني كود ExtendScript (JSX) لإضافة طبقة PNG شفافة حقيقية إلى مستند Photoshop
    مع ضبط الشفافية ونمط المزج (Multiply / Screen / Normal) وحفظ PSD و PNG.
    """
    blend_expr = _PS_BLEND_MODE_MAP.get(str(blend_mode).upper(), "BlendMode.NORMAL")
    op_val = max(0.0, min(100.0, float(opacity)))
    lines: List[str] = [
        "app.displayDialogs = DialogModes.NO;",
        "app.preferences.rulerUnits = Units.PIXELS;",
        "var doc = null;",
    ]
    if create_doc:
        lines.extend([
            f"doc = app.documents.add({int(width)}, {int(height)}, 72, {_js_str(doc_name)}, NewDocumentMode.RGB, DocumentFill.TRANSPARENT);",
        ])
    else:
        lines.extend([
            "for (var i=0; i<app.documents.length; i++) {",
            f"  if (app.documents[i].name == {_js_str(doc_name)}) {{ doc = app.documents[i]; break; }}",
            "}",
            "if (!doc && app.documents.length > 0) { doc = app.activeDocument; }",
            f"if (!doc) {{ doc = app.documents.add({int(width)}, {int(height)}, 72, {_js_str(doc_name)}, NewDocumentMode.RGB, DocumentFill.TRANSPARENT); }}",
            "app.activeDocument = doc;",
        ])

    lines.extend([
        f"var _srcFile = new File({_js_str(str(png_path))});",
        "if (_srcFile.exists) {",
        "  var _srcDoc = app.open(_srcFile);",
        "  var _dupLayer = _srcDoc.artLayers[0].duplicate(doc, ElementPlacement.PLACEATBEGINNING);",
        "  _srcDoc.close(SaveOptions.DONOTSAVECHANGES);",
        "  app.activeDocument = doc;",
        f"  _dupLayer.name = {_js_str(layer_name)};",
        f"  _dupLayer.opacity = {op_val:.1f};",
        f"  try {{ _dupLayer.blendMode = {blend_expr}; }} catch(e) {{}}",
        "  doc.activeLayer = _dupLayer;",
        "}",
    ])

    if apply_polish:
        lines.extend([
            "try {",
            "  for (var _pi=0; _pi<doc.artLayers.length; _pi++) {",
            "    if (doc.artLayers[_pi].name.indexOf('Anime Art') !== -1) {",
            "      doc.artLayers[_pi].applyUnSharpMask(38, 1.1, 2); break;",
            "    }",
            "  }",
            "} catch(e) {}",
        ])

    lines.append("try{app.runMenuItem(stringIDToTypeID('fitOnScreen'));}catch(e){}")

    if save_psd_path:
        lines.append(
            "var psdOpt = new PhotoshopSaveOptions(); psdOpt.layers = true; psdOpt.embedColorProfile = true;"
            f"doc.saveAs(new File({_js_str(str(save_psd_path))}), psdOpt, true, Extension.LOWERCASE);"
        )
    if export_png_path:
        lines.append(
            "var pngOpt = new PNGSaveOptions(); pngOpt.compression = 4;"
            f"doc.saveAs(new File({_js_str(str(export_png_path))}), pngOpt, true, Extension.LOWERCASE);"
        )
    if done_marker:
        lines.append(
            f"var _ok = new File({_js_str(str(done_marker))}); _ok.open('w'); _ok.write('OK:'+{_js_str(layer_name)}); _ok.close();"
        )
    return "\n".join(lines)


def build_layer_tweak_jsx(
    *,
    doc_name: str,
    target_layers: List[str],
    visible: Optional[bool] = None,
    opacity: Optional[float] = None,
    fill_hex: Optional[str] = None,
    save_psd_path: Optional[str] = None,
    export_png_path: Optional[str] = None,
    done_marker: Optional[str] = None,
) -> str:
    """
    يعدل خصائص طبقة أو أكثر داخل مستند Photoshop المفتوح (الإظهار/الإخفاء، الشفافية، أو لون الخلفية).
    """
    lines: List[str] = [
        "app.displayDialogs = DialogModes.NO;",
        "var doc = null;",
        "for (var i=0; i<app.documents.length; i++) {",
        f"  if (app.documents[i].name == {_js_str(doc_name)}) {{ doc = app.documents[i]; break; }}",
        "}",
        "if (!doc && app.documents.length > 0) { doc = app.activeDocument; }",
        "if (doc) {",
        "  app.activeDocument = doc;",
    ]
    for lname in target_layers:
        lines.extend([
            "  for (var li=0; li<doc.artLayers.length; li++) {",
            f"    if (doc.artLayers[li].name.toLowerCase().indexOf({_js_str(lname.lower())}) !== -1) {{",
            "      var _tl = doc.artLayers[li];",
        ])
        if visible is not None:
            lines.append(f"      _tl.visible = {'true' if visible else 'false'};")
        if opacity is not None:
            op_val = max(0.0, min(100.0, float(opacity)))
            lines.append(f"      _tl.opacity = {op_val:.1f};")
        if fill_hex:
            r, g, b = _hex_to_rgb(fill_hex)
            lines.extend([
                "      doc.activeLayer = _tl;",
                "      doc.selection.selectAll();",
                f"      var _fc = new SolidColor(); _fc.rgb.red={r}; _fc.rgb.green={g}; _fc.rgb.blue={b};",
                "      doc.selection.fill(_fc, ColorBlendMode.NORMAL, 100, false);",
                "      doc.selection.deselect();",
            ])
        lines.extend([
            "    }",
            "  }",
        ])

    if save_psd_path:
        lines.append(
            "  var psdOpt = new PhotoshopSaveOptions(); psdOpt.layers = true; psdOpt.embedColorProfile = true;"
            f"  doc.saveAs(new File({_js_str(str(save_psd_path))}), psdOpt, true, Extension.LOWERCASE);"
        )
    if export_png_path:
        lines.append(
            "  var pngOpt = new PNGSaveOptions(); pngOpt.compression = 4;"
            f"  doc.saveAs(new File({_js_str(str(export_png_path))}), pngOpt, true, Extension.LOWERCASE);"
        )
    lines.append("}")
    if done_marker:
        lines.append(
            f"var _ok = new File({_js_str(str(done_marker))}); _ok.open('w'); _ok.write('OK:tweak'); _ok.close();"
        )
    return "\n".join(lines)


def send_ps_shortcut(action: str) -> str:
    """Quick Photoshop UI actions via Vision & Control keyboard shortcuts."""
    controller.focus_window("Photoshop")
    a = (action or "").strip().lower()
    if a == "undo":
        controller.send_hotkey_vk(0x11, 0x5A)  # Ctrl+Z
        return "تم التراجع عن آخر خطوة في Photoshop (Ctrl+Z)."
    if a == "redo":
        controller.send_hotkey_vk(0x11, 0x10, 0x5A)  # Ctrl+Shift+Z
        return "تمت إعادة الخطوة في Photoshop (Ctrl+Shift+Z)."
    if a == "zoom_fit":
        controller.send_hotkey_vk(0x11, 0x30)  # Ctrl+0
        return "تم ضبط التكبير لملء الشاشة."
    if a == "brush":
        controller.press_vk(0x42, 1)  # B
        return "تم اختيار أداة الفرشاة (B)."
    if a == "eraser":
        controller.press_vk(0x45, 1)  # E
        return "تم اختيار الممحاة (E)."
    if a == "move":
        controller.press_vk(0x56, 1)  # V
        return "تم اختيار أداة التحريك (V)."
    if a == "brush_bigger":
        controller.press_vk(0xDD, 2)  # ]
        return "تم تكبير حجم الفرشاة."
    if a == "brush_smaller":
        controller.press_vk(0xDB, 2)  # [
        return "تم تصغير حجم الفرشاة."
    return f"اختصار غير معروف: {action}"
