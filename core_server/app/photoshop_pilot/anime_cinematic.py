"""Cinematic Anime Multi-Layer Decomposition Engine for Adobe Photoshop 2020+.

Transforms high-resolution anime artwork into authentic editable Photoshop artist layers:
  01. Backdrop / Depth Wash
  02. Color-Graded Base Anime Art
  03. Extracted Anime Ink Lineart (MULTIPLY)
  04. Cinematic Shadows & Depth Vignette (MULTIPLY)
  05. Luminous Anime Bloom & Halation (SCREEN)
  06. Rim Light & Atmospheric Particles (SCREEN)
  07. Cinematic Framing Matte / Letterbox (NORMAL)
"""

from __future__ import annotations

import logging
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

logger = logging.getLogger("samir.photoshop.anime")


ANIME_CINEMATIC_STYLES: Dict[str, Dict[str, Any]] = {
    "anime_cinematic": {
        "label_ar": "أنمي سينمائي (Theatrical Film)",
        "gen_style": "anime_cinematic",
        "prompt_suffix": (
            "theatrical anime movie key visual, dramatic 3-point lighting, luminous rim light, "
            "volumetric atmosphere, crisp cel shading blended with painterly depth, sakuga quality"
        ),
        "backdrop_rgb": (10, 14, 24),
        "shadow_rgb": (14, 18, 38),
        "bloom_tint": (125, 210, 255),
        "particle_rgb": (180, 230, 255),
        "bloom_opacity": 46,
        "lineart_opacity": 34,
        "shadow_opacity": 38,
        "particles_opacity": 48,
        "warm_shift": 0.0,
        "cool_shadows": 1.0,
        "contrast": 1.12,
        "saturation": 1.14,
        "grain": 0.0,
        "cinema_bars": True,
    },
    "shinkai": {
        "label_ar": "ماكوتو شينكاي (Your Name / Suzume)",
        "gen_style": "shinkai",
        "prompt_suffix": (
            "Makoto Shinkai CoMix Wave anime film style, hyper-detailed radiant sky and clouds, "
            "volumetric golden god rays, vivid cyan-violet atmospheric contrast, cinematic lens bloom"
        ),
        "backdrop_rgb": (12, 20, 44),
        "shadow_rgb": (28, 22, 62),
        "bloom_tint": (255, 205, 165),
        "particle_rgb": (255, 235, 195),
        "bloom_opacity": 56,
        "lineart_opacity": 28,
        "shadow_opacity": 34,
        "particles_opacity": 54,
        "warm_shift": 0.35,
        "cool_shadows": 1.2,
        "contrast": 1.10,
        "saturation": 1.24,
        "grain": 0.0,
        "cinema_bars": True,
    },
    "ufotable": {
        "label_ar": "يوفوتابل (Demon Slayer / Fate)",
        "gen_style": "ufotable",
        "prompt_suffix": (
            "Ufotable theatrical sakuga anime style, dazzling glowing elemental energy particles, "
            "razor-sharp cel shading, intense rim light against deep dramatic dark background"
        ),
        "backdrop_rgb": (8, 9, 16),
        "shadow_rgb": (12, 10, 28),
        "bloom_tint": (100, 215, 255),
        "particle_rgb": (255, 175, 90),
        "bloom_opacity": 58,
        "lineart_opacity": 42,
        "shadow_opacity": 44,
        "particles_opacity": 65,
        "warm_shift": 0.10,
        "cool_shadows": 1.15,
        "contrast": 1.20,
        "saturation": 1.20,
        "grain": 0.0,
        "cinema_bars": True,
    },
    "mappa": {
        "label_ar": "مابا / شونين سينمائي (Jujutsu Kaisen)",
        "gen_style": "mappa",
        "prompt_suffix": (
            "MAPPA anime movie cinematography, dramatic low-angle action perspective, moody shadows, "
            "cursed energy aura glow, crisp studio ink linework, deep cinematic color grading"
        ),
        "backdrop_rgb": (9, 11, 20),
        "shadow_rgb": (15, 18, 34),
        "bloom_tint": (115, 175, 255),
        "particle_rgb": (140, 210, 255),
        "bloom_opacity": 48,
        "lineart_opacity": 42,
        "shadow_opacity": 42,
        "particles_opacity": 52,
        "warm_shift": -0.1,
        "cool_shadows": 1.25,
        "contrast": 1.18,
        "saturation": 1.12,
        "grain": 0.0,
        "cinema_bars": True,
    },
    "ghibli": {
        "label_ar": "ستوديو غيبلي (Miyazaki)",
        "gen_style": "ghibli",
        "prompt_suffix": (
            "Studio Ghibli theatrical anime painting, Hayao Miyazaki aesthetic, hand-painted gouache clouds and scenery, "
            "warm nostalgic sunlight, lush organic textures, soft cel character shading"
        ),
        "backdrop_rgb": (24, 32, 26),
        "shadow_rgb": (42, 46, 36),
        "bloom_tint": (255, 232, 175),
        "particle_rgb": (255, 245, 205),
        "bloom_opacity": 38,
        "lineart_opacity": 32,
        "shadow_opacity": 28,
        "particles_opacity": 38,
        "warm_shift": 0.45,
        "cool_shadows": 0.6,
        "contrast": 1.06,
        "saturation": 1.15,
        "grain": 0.015,
        "cinema_bars": False,
    },
    "cyberpunk_anime": {
        "label_ar": "سايبربانك أنمي (Edgerunners / Akira)",
        "gen_style": "cyberpunk_anime",
        "prompt_suffix": (
            "Trigger cyberpunk anime style, neon cyan and electric magenta rain reflections, "
            "dark futuristic cityscape, anamorphic lens streaks, intense neon rim light"
        ),
        "backdrop_rgb": (8, 6, 18),
        "shadow_rgb": (16, 8, 36),
        "bloom_tint": (255, 95, 215),
        "particle_rgb": (70, 245, 255),
        "bloom_opacity": 60,
        "lineart_opacity": 38,
        "shadow_opacity": 46,
        "particles_opacity": 62,
        "warm_shift": -0.2,
        "cool_shadows": 1.35,
        "contrast": 1.22,
        "saturation": 1.28,
        "grain": 0.02,
        "cinema_bars": True,
    },
    "dark_seinen": {
        "label_ar": "سينين مظلم (Attack on Titan / Berserk)",
        "gen_style": "dark_seinen",
        "prompt_suffix": (
            "dark seinen anime film aesthetic, heavy chiaroscuro dramatic shadows, desaturated steel-blue and crimson palette, "
            "intricate ink linework, stormy atmospheric lighting, epic serious tone"
        ),
        "backdrop_rgb": (10, 12, 16),
        "shadow_rgb": (14, 16, 22),
        "bloom_tint": (220, 160, 120),
        "particle_rgb": (255, 190, 145),
        "bloom_opacity": 34,
        "lineart_opacity": 52,
        "shadow_opacity": 52,
        "particles_opacity": 42,
        "warm_shift": -0.15,
        "cool_shadows": 1.3,
        "contrast": 1.25,
        "saturation": 0.88,
        "grain": 0.03,
        "cinema_bars": True,
    },
    "retro_90s": {
        "label_ar": "أنمي التسعينات الكلاسيكي (90s Cel)",
        "gen_style": "retro_anime",
        "prompt_suffix": (
            "1990s classic theatrical cel anime aesthetic, Cowboy Bebop and Evangelion mood, "
            "warm analog halation glow, hand-drawn ink outlines, nostalgic 35mm film atmosphere"
        ),
        "backdrop_rgb": (16, 14, 22),
        "shadow_rgb": (28, 20, 38),
        "bloom_tint": (255, 195, 150),
        "particle_rgb": (255, 220, 180),
        "bloom_opacity": 42,
        "lineart_opacity": 44,
        "shadow_opacity": 38,
        "particles_opacity": 32,
        "warm_shift": 0.30,
        "cool_shadows": 0.85,
        "contrast": 1.12,
        "saturation": 0.96,
        "grain": 0.045,
        "cinema_bars": True,
    },
    "manga_ink": {
        "label_ar": "مانجا حبر سينمائية (Manga Ink)",
        "gen_style": "manga",
        "prompt_suffix": (
            "cinematic black and white Japanese manga illustration, crisp G-pen ink lineart, "
            "dramatic screentone shading gradients, intense rim highlights, high contrast monochrome art"
        ),
        "backdrop_rgb": (18, 18, 20),
        "shadow_rgb": (20, 20, 24),
        "bloom_tint": (245, 245, 255),
        "particle_rgb": (255, 255, 255),
        "bloom_opacity": 26,
        "lineart_opacity": 65,
        "shadow_opacity": 40,
        "particles_opacity": 30,
        "warm_shift": 0.0,
        "cool_shadows": 0.0,
        "contrast": 1.32,
        "saturation": 0.05,
        "grain": 0.02,
        "cinema_bars": True,
    },
}


def detect_anime_style_and_canvas(
    prompt: str,
    requested_style: str = "auto",
    requested_aspect: str = "auto",
) -> Dict[str, Any]:
    """تحديد ستايل الأنمي السينمائي وأبعاد اللوحة ودقة التوليد المناسبة تلقائياً."""
    low = f"{requested_style or ''} {prompt or ''}".lower()

    req_s = (requested_style or "auto").strip().lower()
    if req_s in ANIME_CINEMATIC_STYLES:
        style_key = req_s
    elif any(k in low for k in ("شينكاي", "shinkai", "your name", "suzume", "كيمي نو نا")):
        style_key = "shinkai"
    elif any(k in low for k in ("يوفوتابل", "ufotable", "قاتل الشياطين", "demon slayer", "kimetsu", "tanjiro", "تانجيرو", "fate")):
        style_key = "ufotable"
    elif any(k in low for k in ("مابا", "mappa", "جوجوتسو", "jujutsu", "ايتادوري", "itadori", "غوجو", "gojo", "سوكونا", "chainsaw", "شونين", "shonen")):
        style_key = "mappa"
    elif any(k in low for k in ("غيبلي", "جيبلي", "ghibli", "ميازاكي", "miyazaki")):
        style_key = "ghibli"
    elif any(k in low for k in ("سايبربانك", "cyberpunk", "نيون", "edgerunners", "akira")):
        style_key = "cyberpunk_anime"
    elif any(k in low for k in ("سينين", "seinen", "هجوم العمالقة", "attack on titan", "ليفاي", "levi", "berserk", "مظلم", "ملحمي")):
        style_key = "dark_seinen"
    elif any(k in low for k in ("تسعينات", "retro", "90s", "كلاسيك", "سبيستون", "cowboy bebop", "evangelion")):
        style_key = "retro_90s"
    elif any(k in low for k in ("مانجا", "manga", "حبر", "أبيض وأسود", "ابيض واسود")):
        style_key = "manga_ink"
    else:
        style_key = "anime_cinematic"

    asp = (requested_aspect or "auto").strip().lower()
    if asp in ("wide", "16:9", "landscape", "cinema") or (
        asp == "auto"
        and any(k in low for k in ("سينمائ", "مشهد", "خلفية", "منظر", "مدينة", "غلاف", "يوتيوب", "16:9", "عريض", "wide", "wallpaper", "معركة", "سماء"))
    ):
        # 1920x1080 widescreen cinema canvas; generated at native 16:9 1344x768
        target_w, target_h = 1920, 1080
        gen_w, gen_h = 1344, 768
        aspect_key = "16:9"
        aspect_label = "سينمائي عريض 16:9 (1920×1080)"
    elif asp in ("portrait", "9:16", "3:4", "poster") or (
        asp == "auto"
        and any(k in low for k in ("بورتريه", "طولي", "بوستر", "جوال", "هاتف", "كامل الجسم", "portrait", "poster", "9:16", "3:4"))
    ):
        target_w, target_h = 1080, 1500
        gen_w, gen_h = 768, 1088
        aspect_key = "3:4"
        aspect_label = "بوستر طولي (1080×1500)"
    else:
        target_w, target_h = 1440, 1440
        gen_w, gen_h = 1024, 1024
        aspect_key = "1:1"
        aspect_label = "استوديو فائق الدقة (1440×1440)"

    return {
        "style_key": style_key,
        "style_cfg": ANIME_CINEMATIC_STYLES[style_key],
        "target_w": target_w,
        "target_h": target_h,
        "gen_w": gen_w,
        "gen_h": gen_h,
        "aspect_key": aspect_key,
        "aspect_label": aspect_label,
    }


def _apply_cinematic_grade(img_rgb: Image.Image, cfg: Dict[str, Any]) -> Image.Image:
    """تطبيق تدرج لوني سينمائي خاص بكل ستايل أنمي مع الحفاظ على نقاء الخطوط."""
    arr = np.asarray(img_rgb, dtype=np.float32) / 255.0

    # Split-tone: cool shadows + warm highlights
    lum = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
    shadow_mask = np.clip((0.45 - lum) * 2.0, 0.0, 1.0)
    highlight_mask = np.clip((lum - 0.55) * 2.0, 0.0, 1.0)

    cool = float(cfg.get("cool_shadows", 1.0))
    warm = float(cfg.get("warm_shift", 0.0))

    if cool > 0:
        arr[:, :, 0] -= shadow_mask * (0.04 * cool)
        arr[:, :, 2] += shadow_mask * (0.06 * cool)
    if abs(warm) > 0.01:
        arr[:, :, 0] += highlight_mask * (0.06 * warm)
        arr[:, :, 2] -= highlight_mask * (0.05 * warm)

    # Optional subtle film grain for 90s/Ghibli/Seinen feel
    grain_amt = float(cfg.get("grain", 0.0))
    if grain_amt > 0:
        rng = np.random.default_rng(42)
        noise = rng.normal(0.0, grain_amt, size=(arr.shape[0], arr.shape[1], 1)).astype(np.float32)
        arr = arr + noise

    arr = np.clip(arr * 255.0, 0, 255).astype(np.uint8)
    graded = Image.fromarray(arr, mode="RGB")

    sat = float(cfg.get("saturation", 1.1))
    con = float(cfg.get("contrast", 1.1))
    if abs(sat - 1.0) > 0.01:
        graded = ImageEnhance.Color(graded).enhance(sat)
    if abs(con - 1.0) > 0.01:
        graded = ImageEnhance.Contrast(graded).enhance(con)
    graded = ImageEnhance.Sharpness(graded).enhance(1.18)
    return graded


def decompose_cinematic_anime_layers(
    source_img_path: Path,
    out_dir: Path,
    target_w: int,
    target_h: int,
    style_key: str,
) -> List[Dict[str, Any]]:
    """
    تحليل وفصل اللوحة الأنمي عالية الدقة إلى 7 طبقات احترافية منفصلة لبرنامج Photoshop:
    كل طبقة تُحفظ كملف PNG شفاف بمقاس اللوحة الكامل ليتم استيرادها حيّاً داخل Photoshop.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = ANIME_CINEMATIC_STYLES.get(style_key, ANIME_CINEMATIC_STYLES["anime_cinematic"])

    src = Image.open(source_img_path).convert("RGB")
    # Center-crop cleanly to target aspect ratio before Lanczos upscale (prevents stretching)
    src_w, src_h = src.size
    target_ratio = target_w / float(target_h)
    src_ratio = src_w / float(src_h)
    if abs(src_ratio - target_ratio) > 0.02:
        if src_ratio > target_ratio:
            new_w = int(src_h * target_ratio)
            left = (src_w - new_w) // 2
            src = src.crop((left, 0, left + new_w, src_h))
        else:
            new_h = int(src_w / target_ratio)
            top = (src_h - new_h) // 2
            src = src.crop((0, top, src_w, top + new_h))

    base_rgb = src.resize((target_w, target_h), Image.Resampling.LANCZOS)
    base_graded = _apply_cinematic_grade(base_rgb, cfg)

    layers_plan: List[Dict[str, Any]] = []

    # ── Layer 1: Backdrop ────────────────────────────────────────────────────
    bg_rgb = tuple(cfg["backdrop_rgb"])
    bg_img = Image.new("RGBA", (target_w, target_h), bg_rgb + (255,))
    p1 = out_dir / "01_backdrop.png"
    bg_img.save(p1, "PNG")
    layers_plan.append({
        "stage": "backdrop",
        "name": "01 - الخلفية السينمائية",
        "file_path": p1,
        "opacity": 100,
        "blend_mode": "NORMAL",
    })

    # ── Layer 2: Base Graded Anime Art ───────────────────────────────────────
    p2 = out_dir / "02_base_anime_art.png"
    base_graded.convert("RGBA").save(p2, "PNG")
    layers_plan.append({
        "stage": "base_art",
        "name": "02 - اللوحة الأساسية (Anime Art)",
        "file_path": p2,
        "opacity": 100,
        "blend_mode": "NORMAL",
    })

    # ── Layer 3: Ink Lineart (Difference-of-Gaussians on alpha) ──────────────
    gray = base_rgb.convert("L")
    blur_soft = gray.filter(ImageFilter.GaussianBlur(radius=2.2))
    g_arr = np.asarray(gray, dtype=np.float32)
    b_arr = np.asarray(blur_soft, dtype=np.float32)
    # Dark valleys relative to local neighborhood = crisp ink lines
    dog = np.clip((b_arr - g_arr - 2.5) * 8.5, 0, 235).astype(np.uint8)
    ink_rgba = np.zeros((target_h, target_w, 4), dtype=np.uint8)
    ink_rgba[:, :, 0] = 16
    ink_rgba[:, :, 1] = 14
    ink_rgba[:, :, 2] = 24
    ink_rgba[:, :, 3] = dog
    p3 = out_dir / "03_anime_lineart.png"
    Image.fromarray(ink_rgba, mode="RGBA").save(p3, "PNG")
    layers_plan.append({
        "stage": "lineart",
        "name": "03 - خطوط الحبر (Ink Lineart)",
        "file_path": p3,
        "opacity": int(cfg["lineart_opacity"]),
        "blend_mode": "MULTIPLY",
    })

    # ── Layer 4: Cinematic Shadows & Depth Vignette ──────────────────────────
    yy, xx = np.mgrid[0:target_h, 0:target_w].astype(np.float32)
    nx = (xx / max(1, target_w - 1)) * 2.0 - 1.0
    ny = (yy / max(1, target_h - 1)) * 2.0 - 1.0
    dist = np.sqrt((nx * 0.92) ** 2 + (ny * 1.08) ** 2)
    vig_alpha = np.clip((dist - 0.42) / 0.85, 0.0, 1.0) ** 1.65
    sr, sg, sb = cfg["shadow_rgb"]
    shad_rgba = np.zeros((target_h, target_w, 4), dtype=np.uint8)
    shad_rgba[:, :, 0] = sr
    shad_rgba[:, :, 1] = sg
    shad_rgba[:, :, 2] = sb
    shad_rgba[:, :, 3] = np.clip(vig_alpha * 220.0, 0, 220).astype(np.uint8)
    p4 = out_dir / "04_cinematic_shadows.png"
    Image.fromarray(shad_rgba, mode="RGBA").save(p4, "PNG")
    layers_plan.append({
        "stage": "shadows",
        "name": "04 - الظلال والعمق (Cinematic Depth)",
        "file_path": p4,
        "opacity": int(cfg["shadow_opacity"]),
        "blend_mode": "MULTIPLY",
    })

    # ── Layer 5: Luminous Anime Bloom & Halation ─────────────────────────────
    bg_arr = np.asarray(base_graded, dtype=np.float32)
    lum_2d = 0.2126 * bg_arr[:, :, 0] + 0.7152 * bg_arr[:, :, 1] + 0.0722 * bg_arr[:, :, 2]
    hi_mask = np.clip((lum_2d - 165.0) / 90.0, 0.0, 1.0)[:, :, None]
    tr, tg, tb = cfg["bloom_tint"]
    tint_rgb = np.array([tr, tg, tb], dtype=np.float32)[None, None, :]
    bloom_src = np.clip((bg_arr * 0.55 + tint_rgb * 0.45) * hi_mask, 0, 255).astype(np.uint8)
    bloom_img = Image.fromarray(bloom_src, mode="RGB").filter(ImageFilter.GaussianBlur(radius=max(14, target_w // 65)))
    bloom_rgba = bloom_img.convert("RGBA")
    p5 = out_dir / "05_anime_bloom.png"
    bloom_rgba.save(p5, "PNG")
    layers_plan.append({
        "stage": "bloom",
        "name": "05 - توهج الإضاءة (Anime Bloom)",
        "file_path": p5,
        "opacity": int(cfg["bloom_opacity"]),
        "blend_mode": "SCREEN",
    })

    # ── Layer 6: Atmospheric Rim Glow & Particles ────────────────────────────
    part_img = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(part_img)
    pr, pg, pb = cfg["particle_rgb"]
    rng = random.Random(hash((style_key, target_w, target_h)) & 0xFFFFFFFF)
    # Soft off-center upper-left/right cinematic light leak flare
    lx = int(target_w * 0.18)
    ly = int(target_h * 0.16)
    rad = int(min(target_w, target_h) * 0.38)
    draw.ellipse([lx - rad, ly - rad, lx + rad, ly + rad], fill=(tr, tg, tb, 52))
    for _ in range(38):
        px = rng.randint(0, target_w)
        py = rng.randint(0, target_h)
        sz = rng.randint(2, max(4, target_w // 170))
        al = rng.randint(45, 165)
        draw.ellipse([px - sz, py - sz, px + sz, py + sz], fill=(pr, pg, pb, al))
    part_img = part_img.filter(ImageFilter.GaussianBlur(radius=2.5))
    p6 = out_dir / "06_rim_particles.png"
    part_img.save(p6, "PNG")
    layers_plan.append({
        "stage": "particles",
        "name": "06 - الجزيئات وإضاءة الحواف",
        "file_path": p6,
        "opacity": int(cfg["particles_opacity"]),
        "blend_mode": "SCREEN",
    })

    # ── Layer 7: Cinematic Letterbox Framing ─────────────────────────────────
    bar_img = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(bar_img)
    if cfg.get("cinema_bars", True) and target_w >= target_h:
        # Authentic 2.39:1 theatrical aspect bars on 16:9 / wide framing
        bar_h = max(36, int(target_h * 0.085))
        bdraw.rectangle([0, 0, target_w, bar_h], fill=(4, 6, 12, 245))
        bdraw.rectangle([0, target_h - bar_h, target_w, target_h], fill=(4, 6, 12, 245))
        b_name = "07 - الإطار السينمائي (2.39:1)"
    else:
        # Crisp subtle dark frame border for portrait / Ghibli
        border = max(8, target_w // 140)
        bdraw.rectangle([0, 0, target_w - 1, border], fill=(8, 10, 16, 180))
        bdraw.rectangle([0, target_h - border, target_w - 1, target_h - 1], fill=(8, 10, 16, 180))
        b_name = "07 - إطار اللوحة السينمائي"
    p7 = out_dir / "07_cinema_frame.png"
    bar_img.save(p7, "PNG")
    layers_plan.append({
        "stage": "cinema_frame",
        "name": b_name,
        "file_path": p7,
        "opacity": 92,
        "blend_mode": "NORMAL",
    })

    return layers_plan


def render_cinematic_composite_preview(layers_plan: List[Dict[str, Any]], out_png_path: Path) -> Path:
    """تركيب معاينة PNG دقيقة تطابق طبقات Photoshop تماماً (للعرض في الشات أو عند غياب Photoshop محلياً)."""
    base = Image.open(layers_plan[0]["file_path"]).convert("RGB")
    base_arr = np.asarray(base, dtype=np.float32) / 255.0

    for lyr in layers_plan[1:]:
        overlay = Image.open(lyr["file_path"]).convert("RGBA")
        ov_arr = np.asarray(overlay, dtype=np.float32) / 255.0
        alpha = ov_arr[:, :, 3:4] * (float(lyr.get("opacity", 100)) / 100.0)
        ov_rgb = ov_arr[:, :, :3]
        bm = str(lyr.get("blend_mode", "NORMAL")).upper()

        if bm == "MULTIPLY":
            blended = base_arr * ov_rgb
        elif bm == "SCREEN":
            blended = 1.0 - (1.0 - base_arr) * (1.0 - ov_rgb)
        else:
            blended = ov_rgb

        base_arr = base_arr * (1.0 - alpha) + blended * alpha

    out_rgb = np.clip(base_arr * 255.0, 0, 255).astype(np.uint8)
    out_png_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out_rgb, mode="RGB").save(out_png_path, "PNG", optimize=True)
    return out_png_path
