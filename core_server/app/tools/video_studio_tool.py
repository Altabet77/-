import os
import time
import asyncio
import logging
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional
import numpy as np
from PIL import Image

from app.tools.base_tool import tool_registry
from app.core.config import settings

logger = logging.getLogger("samir.tools.video_studio")

BASE_DIR = Path(__file__).resolve().parent.parent.parent
GENERATED_DIR = BASE_DIR / "web_console" / "generated"
GENERATED_DIR.mkdir(parents=True, exist_ok=True)


def _get_ffmpeg() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _resolve_media_path(path_or_url: str) -> Optional[Path]:
    p = path_or_url.strip().replace("\\", "/")
    if "/generated/" in p:
        fn = p.split("/generated/")[-1].split("?")[0]
        cand = GENERATED_DIR / fn
        if cand.exists():
            return cand
    cand = Path(path_or_url)
    if cand.exists():
        return cand
    return None


def _aspect_dims(aspect_ratio: str) -> tuple[int, int]:
    ar = (aspect_ratio or "16:9").strip()
    if ar == "9:16":
        return (720, 1280)
    if ar == "1:1":
        return (720, 720)
    return (1280, 720)


def _render_ken_burns_mp4(
    image_paths: List[Path],
    output_mp4: Path,
    duration_seconds: int = 6,
    aspect_ratio: str = "16:9",
    audio_mp3_path: Optional[Path] = None,
) -> Path:
    """
    تحويل صور المشاهد إلى فيديو MP4 حقيقي (H.264 + AAC) بحركة كاميرا سينمائية (Ken Burns) وانتقالات ناعمة.
    """
    import imageio.v2 as imageio

    fps = 24
    target_w, target_h = _aspect_dims(aspect_ratio)
    total_frames = max(fps * 2, int(duration_seconds * fps))
    frames_per_scene = max(fps, total_frames // max(1, len(image_paths)))

    temp_silent = output_mp4.with_name(f"silent_{output_mp4.name}")
    writer = imageio.get_writer(
        str(temp_silent),
        fps=fps,
        codec="libx264",
        quality=8,
        pixelformat="yuv420p",
        macro_block_size=1,
    )

    try:
        prev_last_frame = None
        crossfade_len = min(8, frames_per_scene // 4)

        for scene_idx, img_path in enumerate(image_paths):
            src = Image.open(img_path).convert("RGB")
            sw, sh = src.size
            # تغطية الأبعاد المطلوبة مع الحفاظ على النسبة
            scale = max(target_w / sw, target_h / sh) * 1.18
            base_w, base_h = int(sw * scale), int(sh * scale)
            resized = src.resize((base_w, base_h), Image.Resampling.LANCZOS)

            direction = 1 if scene_idx % 2 == 0 else -1
            for f in range(frames_per_scene):
                t = f / max(1, frames_per_scene - 1)
                zoom = 1.0 + (0.12 * t if direction > 0 else 0.12 * (1.0 - t))
                cw, ch = int(target_w / zoom), int(target_h / zoom)
                max_x = max(0, base_w - cw)
                max_y = max(0, base_h - ch)
                cx = int(max_x * (0.2 + 0.6 * t))
                cy = int(max_y * 0.5)

                crop = resized.crop((cx, cy, cx + cw, cy + ch)).resize(
                    (target_w, target_h), Image.Resampling.LANCZOS
                )
                arr = np.asarray(crop, dtype=np.uint8)

                if prev_last_frame is not None and f < crossfade_len:
                    alpha = (f + 1) / (crossfade_len + 1)
                    arr = (prev_last_frame * (1.0 - alpha) + arr * alpha).astype(np.uint8)

                writer.append_data(arr)
                if f == frames_per_scene - 1:
                    prev_last_frame = arr
    finally:
        writer.close()

    # دمج الصوت البشري مع الفيديو عبر FFmpeg
    if audio_mp3_path and audio_mp3_path.exists() and audio_mp3_path.stat().st_size > 0:
        ffmpeg = _get_ffmpeg()
        cmd = [
            ffmpeg, "-y",
            "-i", str(temp_silent),
            "-i", str(audio_mp3_path),
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            str(output_mp4),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0 and output_mp4.exists():
            temp_silent.unlink(missing_ok=True)
            return output_mp4

    if temp_silent.exists():
        temp_silent.replace(output_mp4)
    return output_mp4


async def tool_create_ai_video(
    prompt: str,
    script: Optional[str] = None,
    style: str = "cinematic",
    duration_seconds: int = 6,
    aspect_ratio: str = "16:9",
    voice_narration: bool = True,
) -> Dict[str, Any]:
    """
    إنشاء وإنتاج فيديو MP4 متكامل بالذكاء الاصطناعي (مشاهد مرسومة + حركة كاميرا + تعليق صوتي بشري).
    """
    from app.tools.image_generation_tool import tool_generate_image, _enrich_prompt_with_qwen_or_gemini
    from app.voice.tts_service import tts_service

    ts = int(time.time())
    output_mp4 = GENERATED_DIR / f"samir_video_{ts}.mp4"

    # 1. محاولة Google Veo 2.0 أولاً إذا كان مفعلاً على المفتاح
    if settings.GEMINI_API_KEY and not script:
        try:
            from google import genai
            enriched = await _enrich_prompt_with_qwen_or_gemini(prompt, style)
            client = genai.Client(api_key=settings.GEMINI_API_KEY)
            op = await asyncio.to_thread(
                client.models.generate_videos,
                model="veo-2.0-generate-001",
                prompt=enriched,
            )
            for _ in range(15):
                if getattr(op, "done", False):
                    break
                await asyncio.sleep(3)
                op = await asyncio.to_thread(client.operations.get, op)
            if getattr(op, "done", False) and getattr(op, "response", None):
                vids = getattr(op.response, "generated_videos", None) or []
                if vids:
                    vid_file = vids[0].video
                    await asyncio.to_thread(client.files.download, file=vid_file)
                    await asyncio.to_thread(vid_file.save, str(output_mp4))
                    return {
                        "generated": True,
                        "media_type": "video",
                        "video_url": f"/static/generated/{output_mp4.name}",
                        "local_path": str(output_mp4),
                        "engine": "Google Veo 2.0",
                        "message": f"تم توليد الفيديو السينمائي عبر Veo 2.0 بنجاح! 🎬",
                    }
        except Exception as e:
            logger.info(f"Veo 2.0 skipped/unavailable ({e}) — using Samir AI Video Studio (FFmpeg + ElevenLabs).")

    # 2. استوديو سمير المتكامل: توليد مشهدين + تعليق صوتي + مونتاج MP4
    scene_prompts = [
        f"{prompt}, wide establishing shot, {style}",
        f"{prompt}, dramatic close-up angle, dynamic lighting, {style}",
    ]
    img_tasks = [tool_generate_image(prompt=sp, style=style) for sp in scene_prompts]
    img_results = await asyncio.gather(*img_tasks, return_exceptions=True)

    image_paths: List[Path] = []
    for r in img_results:
        if isinstance(r, dict) and r.get("image_url"):
            p = _resolve_media_path(r["image_url"])
            if p:
                image_paths.append(p)

    if not image_paths:
        return {"generated": False, "message": "تعذر توليد مشاهد الفيديو حالياً."}

    audio_path: Optional[Path] = None
    narration_text = (script or "").strip()
    if voice_narration and not narration_text:
        narration_text = prompt

    if voice_narration and narration_text:
        try:
            audio_bytes = await tts_service.generate_speech_bytes(narration_text[:400])
            if audio_bytes:
                audio_path = GENERATED_DIR / f"tmp_vo_{ts}.mp3"
                audio_path.write_bytes(audio_bytes)
        except Exception as e:
            logger.warning(f"Voiceover generation skipped: {e}")

    try:
        final_path = await asyncio.to_thread(
            _render_ken_burns_mp4,
            image_paths,
            output_mp4,
            max(4, min(30, int(duration_seconds))),
            aspect_ratio,
            audio_path,
        )
    finally:
        if audio_path and audio_path.exists():
            audio_path.unlink(missing_ok=True)

    return {
        "generated": True,
        "media_type": "video",
        "video_url": f"/static/generated/{final_path.name}",
        "local_path": str(final_path),
        "engine": "Samir Video Studio (FFmpeg + ElevenLabs)",
        "message": f"تم إنتاج ومونتاج الفيديو بنجاح! 🎬\nرابط الفيديو: /static/generated/{final_path.name}",
    }


async def tool_edit_and_montage_video(
    action: str,
    input_files: List[str],
    output_name: Optional[str] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    speed: float = 1.0,
    filter_style: Optional[str] = None,
    add_voiceover_text: Optional[str] = None,
    aspect_ratio: Optional[str] = None,
) -> Dict[str, Any]:
    """
    مونتاج وتحرير الفيديو احترافياً عبر FFmpeg:
    - trim: قص جزء من الفيديو (start_time -> end_time)
    - merge: دمج عدة مقاطع أو صور في فيديو واحد
    - speed: تسريع أو تبطيء المقطع
    - filter: إضافة فلتر لوني سينمائي (cinematic, bw, vintage, vibrant, warm)
    - add_voiceover: تركيب تعليق صوتي بشري (ElevenLabs) على الفيديو
    - resize: تغيير المقاس (9:16 تيك توك/ريلز، 16:9 يوتيوب، 1:1 مربع)
    """
    ffmpeg = _get_ffmpeg()
    resolved = [p for p in (_resolve_media_path(f) for f in input_files) if p is not None]
    if not resolved:
        return {"edited": False, "message": "لم يتم العثور على ملفات الفيديو أو الصور المحددة."}

    ts = int(time.time())
    out_name = output_name or f"samir_montage_{ts}.mp4"
    if not out_name.endswith(".mp4"):
        out_name += ".mp4"
    out_path = GENERATED_DIR / out_name

    act = (action or "").strip().lower()
    src = resolved[0]
    cmd: List[str] = [ffmpeg, "-y"]

    if act == "trim":
        if start_time:
            cmd += ["-ss", str(start_time)]
        cmd += ["-i", str(src)]
        if end_time:
            cmd += ["-to", str(end_time)]
        cmd += ["-c:v", "libx264", "-c:a", "aac", str(out_path)]

    elif act == "merge":
        if all(p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") for p in resolved):
            await asyncio.to_thread(_render_ken_burns_mp4, resolved, out_path, len(resolved) * 3, aspect_ratio or "16:9", None)
            return {
                "edited": True,
                "media_type": "video",
                "video_url": f"/static/generated/{out_path.name}",
                "message": f"تم دمج {len(resolved)} صور في فيديو واحد بنجاح! 🎬",
            }
        list_file = GENERATED_DIR / f"concat_{ts}.txt"
        list_file.write_text("\n".join(f"file '{p.as_posix()}'" for p in resolved), encoding="utf-8")
        cmd += ["-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", str(out_path)]

    elif act == "speed":
        spd = max(0.25, min(4.0, float(speed or 1.0)))
        pts = 1.0 / spd
        cmd += ["-i", str(src), "-filter:v", f"setpts={pts:.3f}*PTS", "-filter:a", f"atempo={spd:.2f}", str(out_path)]

    elif act == "filter":
        flt_map = {
            "bw": "hue=s=0",
            "vintage": "curves=vintage",
            "vibrant": "eq=saturation=1.45:contrast=1.12",
            "warm": "colorbalance=rs=0.12:gs=0.04:bs=-0.10",
            "cinematic": "eq=contrast=1.15:saturation=1.18:brightness=-0.03",
        }
        vf = flt_map.get((filter_style or "cinematic").lower(), flt_map["cinematic"])
        cmd += ["-i", str(src), "-vf", vf, "-c:a", "copy", str(out_path)]

    elif act == "resize":
        w, h = _aspect_dims(aspect_ratio or "9:16")
        vf = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black"
        cmd += ["-i", str(src), "-vf", vf, "-c:a", "copy", str(out_path)]

    elif act == "add_voiceover":
        if not add_voiceover_text:
            return {"edited": False, "message": "يرجى كتابة نص التعليق الصوتي المطلوب إضافته."}
        from app.voice.tts_service import tts_service
        audio_bytes = await tts_service.generate_speech_bytes(add_voiceover_text)
        if not audio_bytes:
            return {"edited": False, "message": "تعذر توليد الصوت للتعليق."}
        vo_path = GENERATED_DIR / f"vo_{ts}.mp3"
        vo_path.write_bytes(audio_bytes)
        cmd += ["-i", str(src), "-i", str(vo_path), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-shortest", str(out_path)]

    else:
        return {"edited": False, "message": f"إجراء المونتاج غير معروف: {action}"}

    proc = await asyncio.to_thread(subprocess.run, cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not out_path.exists():
        logger.error(f"FFmpeg montage error: {proc.stderr[:300]}")
        return {"edited": False, "message": "حدث خطأ أثناء تنفيذ المونتاج عبر FFmpeg."}

    return {
        "edited": True,
        "media_type": "video",
        "video_url": f"/static/generated/{out_path.name}",
        "local_path": str(out_path),
        "message": f"تم تنفيذ المونتاج ({act}) بنجاح! 🎬",
    }


def register_video_studio_tools():
    tool_registry.register_tool(
        name="generate_video",
        description="إنتاج وتوليد فيديو MP4 بالذكاء الاصطناعي مع مشاهد متحركة وتعليق صوتي بشري.",
        parameters={
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "وصف فكرة الفيديو والمشاهد"},
                "script": {"type": "string", "description": "نص التعليق الصوتي الاختياري بالعربية أو الإنجليزية"},
                "style": {"type": "string", "description": "الأسلوب الفني (cinematic, anime, cyberpunk, photorealistic)"},
                "duration_seconds": {"type": "integer", "description": "المدة بالثواني (4 إلى 30)", "default": 6},
                "aspect_ratio": {"type": "string", "enum": ["16:9", "9:16", "1:1"], "default": "16:9"},
                "voice_narration": {"type": "boolean", "description": "إضافة تعليق صوتي بشري", "default": True},
            },
            "required": ["prompt"],
        },
        handler=tool_create_ai_video,
    )

    tool_registry.register_tool(
        name="edit_and_montage_video",
        description="مونتاج وتحرير مقاطع الفيديو (قص trim، دمج merge، تسريع speed، فلاتر filter، تغيير مقاس ريلز/يوتيوب resize، وتركيب تعليق صوتي add_voiceover).",
        parameters={
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["trim", "merge", "speed", "filter", "resize", "add_voiceover"]},
                "input_files": {"type": "array", "items": {"type": "string"}, "description": "مسارات أو روابط الملفات"},
                "output_name": {"type": "string", "description": "اسم الملف الناتج"},
                "start_time": {"type": "string", "description": "وقت البداية للقص مثل 00:00:02"},
                "end_time": {"type": "string", "description": "وقت النهاية للقص مثل 00:00:08"},
                "speed": {"type": "number", "description": "معامل السرعة مثل 1.5 أو 0.5"},
                "filter_style": {"type": "string", "enum": ["cinematic", "bw", "vintage", "vibrant", "warm"]},
                "add_voiceover_text": {"type": "string", "description": "نص التعليق الصوتي المراد تركيبه"},
                "aspect_ratio": {"type": "string", "enum": ["16:9", "9:16", "1:1"]},
            },
            "required": ["action", "input_files"],
        },
        handler=tool_edit_and_montage_video,
    )


register_video_studio_tools()
