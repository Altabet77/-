"""Hybrid Screen Vision for Samir Vision & Control.

Layer 1: Fast Windows UI Automation (UIA) tree with real element names & pixel centers.
Layer 2: High-speed mss full-screen capture + pluggable Vision LLM adapter (Gemini / OpenAI / Groq).
"""

from __future__ import annotations

import base64
import ctypes
import io
import json
import logging
import os
import re
from typing import Any, Dict, List

import httpx
from PIL import Image, ImageDraw

from app.core.config import settings

logger = logging.getLogger("samir.vision_control.vision")


def _ensure_dpi() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


def capture_screen_jpeg(with_grid: bool = True, max_w: int = 1600, quality: int = 80) -> tuple[str, int, int]:
    """Fast full-screen capture via mss (fallback to Pillow ImageGrab)."""
    _ensure_dpi()
    u32 = ctypes.windll.user32
    real_w = int(u32.GetSystemMetrics(0)) or 1360
    real_h = int(u32.GetSystemMetrics(1)) or 768
    img = None

    origin_x, origin_y = 0, 0
    try:
        import mss

        with mss.mss() as sct:
            mon = sct.monitors[0]  # all monitors combined
            origin_x = int(mon.get("left", 0))
            origin_y = int(mon.get("top", 0))
            real_w = int(mon["width"]) or real_w
            real_h = int(mon["height"]) or real_h
            raw = sct.grab(mon)
            img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
    except Exception as exc:
        logger.debug("mss capture fallback to ImageGrab: %s", exc)
        from PIL import ImageGrab

        img = ImageGrab.grab(all_screens=True).convert("RGB")
        real_w, real_h = img.size

    if img.size[0] > max_w:
        scale = max_w / img.size[0]
        img = img.resize((max_w, int(img.size[1] * scale)))

    if with_grid:
        img = _draw_grid(img, real_w, real_h, origin_x, origin_y)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return base64.b64encode(buf.getvalue()).decode("utf-8"), real_w, real_h


def _draw_grid(
    img: Image.Image,
    real_w: int,
    real_h: int,
    origin_x: int = 0,
    origin_y: int = 0,
) -> Image.Image:
    base = img.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    iw, ih = base.size
    for rx in range(0, real_w + 1, 100):
        px = int(round(rx * iw / real_w))
        major = (rx % 200 == 0)
        draw.line([(px, 0), (px, ih)], fill=(0, 220, 255, 80 if major else 34), width=1)
        if major and 0 < rx < real_w:
            draw.rectangle([px + 2, 2, px + 40, 16], fill=(0, 0, 0, 175))
            draw.text((px + 4, 3), str(origin_x + rx), fill=(0, 240, 255, 255))
    for ry in range(0, real_h + 1, 100):
        py = int(round(ry * ih / real_h))
        major = (ry % 200 == 0)
        draw.line([(0, py), (iw, py)], fill=(0, 220, 255, 80 if major else 34), width=1)
        if major and 0 < ry < real_h:
            draw.rectangle([2, py + 2, 40, py + 16], fill=(0, 0, 0, 175))
            draw.text((4, py + 3), str(origin_y + ry), fill=(255, 220, 0, 255))
    return Image.alpha_composite(base, overlay).convert("RGB")


def _walk_uia_elements(root_ctrl, elements: List[Dict[str, Any]], seen: set, max_elements: int, max_depth: int = 7) -> bool:
    """Breadth-first walk over a UIA control tree; returns True if a password field is detected."""
    has_pwd = False
    stack = [(root_ctrl, 0)]
    while stack and len(elements) < max_elements:
        ctrl, depth = stack.pop(0)
        if depth > max_depth:
            continue
        try:
            ctype = ctrl.ControlTypeName or ""
            if ctype == "EditControl" and getattr(ctrl, "IsPassword", False):
                has_pwd = True
            name = (ctrl.Name or "").strip()
            if name and ctype in (
                "ButtonControl", "EditControl", "TabItemControl",
                "ListItemControl", "MenuItemControl", "HyperlinkControl",
                "TextControl", "CheckBoxControl", "ComboBoxControl",
            ):
                rect = ctrl.BoundingRectangle
                if rect and rect.width() > 6 and rect.height() > 6:
                    cx = int((rect.left + rect.right) / 2)
                    cy = int((rect.top + rect.bottom) / 2)
                    key = (name[:30], cx // 8, cy // 8)
                    if key not in seen:
                        seen.add(key)
                        elements.append(
                            {
                                "name": name[:60],
                                "type": ctype.replace("Control", ""),
                                "x": cx,
                                "y": cy,
                            }
                        )
            for child in (ctrl.GetChildren() or [])[:35]:
                stack.append((child, depth + 1))
        except Exception:
            continue
    return has_pwd


def inspect_active_ui(max_elements: int = 80) -> Dict[str, Any]:
    """Read real UIA elements from the foreground window AND the Windows taskbar (Shell_TrayWnd)."""
    result: Dict[str, Any] = {"window_title": "", "elements": [], "has_password_field": False}
    try:
        import uiautomation as auto

        seen = set()
        win = auto.GetForegroundControl()
        if win:
            result["window_title"] = (win.Name or "").strip()
            if _walk_uia_elements(win, result["elements"], seen, max_elements, max_depth=7):
                result["has_password_field"] = True

        # Also inspect Windows taskbar so Start button, clock, and pinned apps are accurately mapped
        if len(result["elements"]) < max_elements:
            try:
                taskbar = auto.WindowControl(searchDepth=1, ClassName="Shell_TrayWnd")
                if taskbar.Exists(0, 0):
                    _walk_uia_elements(taskbar, result["elements"], seen, max_elements, max_depth=5)
            except Exception:
                pass
    except Exception as exc:
        logger.debug("UIA inspect skipped: %s", exc)
    return result


def _extract_json(raw: str) -> Dict[str, Any]:
    m = re.search(r"\{[\s\S]*\}", (raw or "").strip())
    if not m:
        raise ValueError(f"Invalid JSON from vision model: {(raw or '')[:140]}")
    return json.loads(m.group(0))


def ask_vision_planner(
    system_prompt: str,
    user_prompt: str,
    image_b64: str,
) -> Dict[str, Any]:
    """Pluggable vision LLM call: Gemini (primary) -> OpenAI (if set) -> Groq text fallback."""
    gemini_key = (settings.GEMINI_API_KEY or os.environ.get("GEMINI_API_KEY") or "").strip()
    if gemini_key:
        model = (settings.GEMINI_MODEL or "gemini-3.5-flash-lite").strip()
        try:
            r = httpx.post(
                "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                headers={"Authorization": f"Bearer {gemini_key}"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": user_prompt},
                                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
                            ],
                        },
                    ],
                    "temperature": 0.1,
                    "max_tokens": 420,
                },
                timeout=30.0,
            )
            r.raise_for_status()
            return _extract_json(r.json()["choices"][0]["message"]["content"])
        except Exception as exc:
            logger.warning("Vision Gemini call failed (%s); trying fallback", exc)

    openai_key = (settings.OPENAI_API_KEY or os.environ.get("OPENAI_API_KEY") or "").strip()
    if openai_key:
        try:
            r = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {openai_key}"},
                json={
                    "model": settings.OPENAI_MODEL or "gpt-4o-mini",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": user_prompt},
                                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
                            ],
                        },
                    ],
                    "temperature": 0.1,
                    "max_tokens": 420,
                },
                timeout=30.0,
            )
            r.raise_for_status()
            return _extract_json(r.json()["choices"][0]["message"]["content"])
        except Exception as exc:
            logger.warning("Vision OpenAI fallback failed (%s)", exc)

    groq_key = (settings.GROQ_API_KEY or os.environ.get("GROQ_API_KEY") or "").strip()
    if groq_key:
        r = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {groq_key}"},
            json={
                "model": "qwen/qwen3.8-27b",
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.1,
                "max_tokens": 350,
                "reasoning_effort": "none",
            },
            timeout=20.0,
        )
        r.raise_for_status()
        return _extract_json(r.json()["choices"][0]["message"]["content"])

    raise RuntimeError("لا يوجد مزوّد ذكاء اصطناعي متاح حالياً لـ Samir Vision & Control.")
