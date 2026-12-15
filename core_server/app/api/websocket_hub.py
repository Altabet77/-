import json
import re
import base64
import asyncio
import logging
import aiosqlite
from typing import Dict, Set, Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.ai.orchestrator import orchestrator
from app.voice.stt_service import stt_service
from app.voice.tts_service import tts_service
from app.memory.memory_manager import memory_manager
from app.memory.long_term import current_user_var
from app.tools.base_tool import tool_registry
from app.core.config import settings

logger = logging.getLogger("samir.ws")
router = APIRouter()


def _detect_audio_filename(audio_bytes: bytes) -> str:
    """كشف نوع الملف الصوتي تلقائياً من رأس البيانات (Magic Bytes)"""
    if len(audio_bytes) >= 4 and audio_bytes[:4] == b"\x1a\x45\xdf\xa3":
        return "user_voice.webm"
    if len(audio_bytes) >= 8 and audio_bytes[4:8] in (b"ftyp", b"isom", b"mp42", b"M4A "):
        return "user_voice.mp4"
    if len(audio_bytes) >= 4 and audio_bytes[:4] == b"RIFF":
        return "user_voice.wav"
    if len(audio_bytes) >= 3 and (audio_bytes[:3] == b"ID3" or (audio_bytes[0] == 0xFF and audio_bytes[1] & 0xE0 == 0xE0)):
        return "user_voice.mp3"
    if len(audio_bytes) >= 4 and audio_bytes[:4] == b"OggS":
        return "user_voice.ogg"
    if len(audio_bytes) >= 4 and audio_bytes[:4] == b"fLaC":
        return "user_voice.flac"
    return "user_voice.webm"


def _has_wake_word(text: str) -> bool:
    """فحص وجود كلمة النداء (سمير / يا سمير) بعد تطبيع النص العربي"""
    if not text:
        return False
    norm = re.sub(r"[\u064B-\u065F\u0610-\u061A\u0670\u06D6-\u06ED]", "", text.lower())
    norm = norm.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    keywords = ("سمير", "ياسمير", "يا سمير", "سامير", "سميره", "سميري", "samir", "sameer")
    return any(kw in norm for kw in keywords)


def _strip_wake_word(text: str) -> str:
    """إزالة كلمة النداء لمعرفة إن كان المستخدم قد أرفق أمراً أم نادى الاسم فقط"""
    if not text:
        return ""
    norm = re.sub(r"[\u064B-\u065F\u0610-\u061A\u0670\u06D6-\u06ED]", "", text.lower())
    norm = norm.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    for kw in ("يا سمير", "ياسمير", "hey samir", "سمير", "سامير", "سميره", "سميري", "samir", "sameer"):
        norm = norm.replace(kw, "")
    norm = re.sub(r"[،,.!?؟]+", " ", norm).strip()
    return norm


class ConnectionHub:
    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self.device_connections: Dict[str, WebSocket] = {}

    async def connect(self, websocket: WebSocket, device_id: str = "web_console"):
        await websocket.accept()
        self.active_connections.add(websocket)
        self.device_connections[device_id] = websocket
        logger.info(f"WebSocket connected: {device_id} (Total: {len(self.active_connections)})")

    def disconnect(self, websocket: WebSocket, device_id: str = "web_console"):
        self.active_connections.discard(websocket)
        if device_id in self.device_connections and self.device_connections[device_id] == websocket:
            del self.device_connections[device_id]
        logger.info(f"WebSocket disconnected: {device_id}")

    async def broadcast(self, message: dict):
        for conn in list(self.active_connections):
            try:
                await conn.send_json(message)
            except Exception:
                pass


hub = ConnectionHub()
session_voices: Dict[str, str] = {}
session_users: Dict[str, dict] = {}  # session_id -> {user_id, name, ...}
session_voice_mode: Dict[str, bool] = {}  # session_id -> True=voice, False=text
session_device_ids: Dict[str, str] = {}  # session_id -> device_id


async def _send_tts_streaming(websocket: WebSocket, text: str, voice: Optional[str] = None):
    """بث وتوليد الصوت على التوازي (Prefetch) لأقل تأخر ممكن بين الجمل."""
    try:
        await websocket.send_json({"type": "state", "state": "speaking"})

        import re
        clean_full = text.strip()
        if len(clean_full) <= 85:
            sentences = [clean_full] if clean_full else []
        else:
            raw_sentences = re.split(r'(?<=[.!?؟\n])\s+', clean_full)
            # إذا كانت الجملة الأولى طويلة جداً (> 110)، نقسمها عند أول فاصلة مريحة للبدء الفوري
            if len(raw_sentences) == 1 and len(raw_sentences[0]) > 110:
                raw_sentences = re.split(r'(?<=[،,])\s+', clean_full, maxsplit=1)

            sentences = []
            buf = ""
            for s in raw_sentences:
                s = s.strip()
                if not s:
                    continue
                buf = f"{buf} {s}".strip() if buf else s
                # أول مقطع سريع (>= 22 حرفاً) ليبدأ الكلام فوراً، والباقي مقاطع متماسكة (~170 حرف)
                threshold = 22 if not sentences else 170
                if len(buf) >= threshold:
                    sentences.append(buf)
                    buf = ""
            if buf:
                if sentences and len(buf) < 25:
                    sentences[-1] = f"{sentences[-1]} {buf}"
                else:
                    sentences.append(buf)
            if not sentences:
                sentences = [clean_full]

        # إطلاق توليد جميع المقاطع بالتوازي (Prefetch) حتى لا ينتظر المستمع بين مقطع وآخر
        tasks = [
            asyncio.create_task(tts_service.generate_speech_bytes(s, voice=voice))
            for s in sentences if s
        ]
        for sentence, task in zip([s for s in sentences if s], tasks):
            try:
                audio_bytes = await task
                if audio_bytes:
                    audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")
                    await websocket.send_json({
                        "type": "audio_chunk",
                        "audio": audio_b64,
                        "text_chunk": sentence,
                    })
            except Exception as chunk_err:
                logger.warning(f"TTS chunk error for sentence: {chunk_err}")
                continue

    except Exception as e:
        logger.error(f"Streaming TTS error: {e}")
    finally:
        try:
            await websocket.send_json({"type": "state", "state": "idle"})
        except Exception:
            pass


async def _send_tts_and_idle(websocket: WebSocket, text: str, voice: Optional[str] = None):
    """إرسال صوت كامل للجمل القصيرة (Fallback)"""
    try:
        await websocket.send_json({"type": "state", "state": "speaking"})
        audio_bytes = await tts_service.generate_speech_bytes(text, voice=voice)
        if audio_bytes:
            audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")
            await websocket.send_json({"type": "audio_data", "audio": audio_b64})
    except Exception as e:
        logger.error(f"TTS error: {e}")
    finally:
        try:
            await websocket.send_json({"type": "state", "state": "idle"})
        except Exception:
            pass


async def _process_text(websocket: WebSocket, user_text: str, session_id: str, attachments=None, provider=None, voice: Optional[str] = None, send_tts: bool = True):
    """معالجة نص المستخدم عبر Samir Core مع بث الرد تدريجياً فور توليده"""
    await websocket.send_json({"type": "state", "state": "thinking"})

    user_info = session_users.get(session_id)
    c_token = current_user_var.set(user_info)
    context = await memory_manager.get_full_context(session_id, user_text)
    # إضافة ذكريات المستخدم الشخصية إن وُجد مستخدم مسجل
    if user_info:
        user_id = user_info.get("id")
        if user_id:
            try:
                async with aiosqlite.connect(settings.DB_PATH) as _db:
                    _db.row_factory = aiosqlite.Row
                    _cur = await _db.execute(
                        "SELECT key, value FROM user_memories WHERE user_id = ? ORDER BY updated_at DESC LIMIT 30",
                        (user_id,)
                    )
                    user_facts = await _cur.fetchall()
                    for uf in user_facts:
                        context["facts"].insert(0, dict(uf))
            except Exception:
                pass
    available_tools = tool_registry.get_core_tool_schemas()

    await websocket.send_json({"type": "progress", "percent": 20, "label": "جاري التحليل والتفكير..."})

    try:
        ai_resp = await orchestrator.process_user_input(
            user_text=user_text,
            chat_history=context["history"],
            memory_facts=context["facts"],
            available_tools=available_tools,
            provider_name=provider,
            session_id=session_id,
            attachments=attachments,
        )
    except Exception as e:
        logger.error(f"Orchestrator error: {e}", exc_info=True)
        err_msg = "عذراً يا غالي، صار خطأ في المعالجة. جرب مرة ثانية."
        await websocket.send_json({"type": "response_text", "text": err_msg})
        if send_tts:
            await _send_tts_and_idle(websocket, err_msg)
        else:
            await websocket.send_json({"type": "state", "state": "idle"})
        return

    reply_text = ai_resp.get("content", "")
    tool_calls = ai_resp.get("tool_calls", [])
    needs_confirmation = ai_resp.get("needs_confirmation")

    # إرسال تفاصيل الأدوات المنفذة للواجهة
    if tool_calls:
        await websocket.send_json({
            "type": "tool_calls",
            "tool_calls": tool_calls,
        })
        for tc in tool_calls:
            tc_res = tc.get("result", {})
            if isinstance(tc_res, dict) and tc_res.get("action"):
                await websocket.send_json({
                    "type": "client_action",
                    "action": tc_res["action"],
                    "data": tc_res
                })

    # طلب تأكيد لأمر عالي الخطورة
    if needs_confirmation:
        await websocket.send_json({
            "type": "needs_confirmation",
            "confirmation_id": needs_confirmation.get("confirmation_id"),
            "tool_name": needs_confirmation.get("tool_name"),
            "message": reply_text or needs_confirmation.get("message"),
        })
        if send_tts:
            await _send_tts_and_idle(websocket, reply_text or needs_confirmation.get("message", ""))
        else:
            await websocket.send_json({"type": "state", "state": "idle"})
        return

    final_reply = reply_text or "حاضر، تم التنفيذ."

    # تنظيف وتحويل أي مسار ويندوز محلي في الرد إلى رابط ويب صحيح
    import re
    if final_reply:
        final_reply = re.sub(
            r'[a-zA-Z]:\\[^\s)]*web_console\\generated\\([^\s)]+\.(?:png|jpg|jpeg|webp))',
            r'/static/generated/\1',
            final_reply,
            flags=re.IGNORECASE
        )

    # تنظيف أي روابط خارجية وهمية للصور وإزالة التشكيل اللغوي
    if final_reply:
        import re
        final_reply = re.sub(r'https?://image\.pollinations\.ai/[^\s)]+', '', final_reply).strip()
        final_reply = re.sub(r'!\[.*?\]\(image_url\)', '', final_reply).strip()
        final_reply = re.sub(r'[\u0617-\u061A\u064B-\u0652\u0670]', '', final_reply)

    # التأكد من إظهار رابط الصورة المولدة أو المعدلة تلقائياً إذا تم استدعاء أداة الرسم/التعديل
    for tc in tool_calls:
        if tc.get("name") in ["generate_image", "generate_ai_image", "imagine_image", "edit_image"]:
            img_res = tc.get("result", {})
            img_url = img_res.get("image_url") or img_res.get("direct_url")
            prompt_used = img_res.get("prompt") or tc.get("arguments", {}).get("prompt", "صورة")
            if img_url and img_url not in final_reply:
                final_reply += f"\n\n![{prompt_used}]({img_url})"

    user_info = session_users.get(session_id)
    cur_user_id = user_info.get("id") if user_info else None
    cur_dev_id = session_device_ids.get(session_id, "")

    # إرسال الرد النصي فوراً قبل الحفظ في القاعدة لتسريع استجابة الواجهة وبداية الصوت
    await websocket.send_json({"type": "progress", "percent": 90 if send_tts else 100, "label": "جاري تجهيز الصوت..." if send_tts else "اكتمل التنفيذ"})
    await websocket.send_json({
        "type": "response_text",
        "text": final_reply,
        "provider": ai_resp.get("provider", "groq"),
        "model": ai_resp.get("model", ""),
        "routing_reason": ai_resp.get("routing_reason"),
        "tool_calls": tool_calls,
        "tool_results": ai_resp.get("tool_results", []),
    })

    # حفظ المحادثة في الخلفية بدون تأخير بدء النطق
    async def _bg_persist():
        try:
            await memory_manager.record_interaction(
                session_id=session_id,
                user_text=user_text,
                assistant_text=final_reply,
                provider=ai_resp.get("provider"),
                model=ai_resp.get("model"),
                routing_reason=ai_resp.get("routing_reason"),
                tool_calls=tool_calls,
                device_id=cur_dev_id,
                user_id=cur_user_id,
            )
        except Exception as _rec_err:
            logger.debug(f"Background record_interaction skipped: {_rec_err}")

    asyncio.create_task(_bg_persist())

    # بث الصوت فقط إذا كان وضع الصوت مفعلاً
    if send_tts:
        if len(final_reply) > 85:
            await _send_tts_streaming(websocket, final_reply, voice=voice)
        else:
            await _send_tts_and_idle(websocket, final_reply, voice=voice)
    else:
        # أرسل state=idle بدون صوت
        await websocket.send_json({"type": "state", "state": "idle"})


@router.websocket("/ws/voice")
async def voice_websocket_endpoint(websocket: WebSocket):
    query_sid = websocket.query_params.get("session_id")
    header_sid = websocket.headers.get("x-session-id")
    raw_sid = query_sid or header_sid or "default"
    session_id = "ws_voice_session_" + raw_sid
    device_id = websocket.query_params.get("device_id") or websocket.headers.get("x-device-id") or ""
    session_device_ids[session_id] = device_id
    await hub.connect(websocket, device_id=session_id)

    try:
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)
            msg_type = msg.get("type", "unknown")

            # ── مقاطعة الصوت ─────────────────────────────────────────────
            if msg_type == "abort":
                logger.info("Barge-in signal received.")
                await websocket.send_json({"type": "aborted"})

            # ── ping/pong للحفاظ على الاتصال ────────────────────────────
            elif msg_type == "ping":
                await websocket.send_json({"type": "pong"})

            # ── تسجيل دخول المستخدم (Google) ────────────────────────────
            elif msg_type == "set_auth":
                token = msg.get("token", "")
                if token:
                    try:
                        async with aiosqlite.connect(settings.DB_PATH) as _db:
                            _db.row_factory = aiosqlite.Row
                            _cur = await _db.execute(
                                "SELECT id, email, name, picture FROM users WHERE session_token = ?",
                                (token,)
                            )
                            user_row = await _cur.fetchone()
                        if user_row:
                            session_users[session_id] = dict(user_row)
                            await websocket.send_json({
                                "type": "auth_ok",
                                "user": dict(user_row)
                            })
                            logger.info(f"Session {session_id} authenticated as user: {user_row['email']}")
                        else:
                            await websocket.send_json({"type": "auth_error", "message": "Invalid token"})
                    except Exception as auth_err:
                        logger.error(f"Auth error: {auth_err}")
                        await websocket.send_json({"type": "auth_error", "message": str(auth_err)})

            # ── تغيير وضع الصوت ──────────────────────────────────────────
            elif msg_type == "set_voice_mode":
                is_voice = msg.get("enabled", False)
                session_voice_mode[session_id] = is_voice
                await websocket.send_json({"type": "voice_mode_updated", "enabled": is_voice})

            # ── تغيير الصوت المباشر للجلسة ──────────────────────────────
            elif msg_type == "select_voice":
                new_v = msg.get("voice", "")
                if new_v:
                    session_voices[session_id] = new_v
                    tts_service.set_voice(new_v)
                    logger.info(f"Session {session_id} voice updated to: {new_v}")
                    await websocket.send_json({"type": "voice_updated", "voice": new_v})

            # ── نص مباشر — بدون TTS ما لم يكن وضع الصوت مفعلاً أو طُلب صوتياً ────────
            elif msg_type == "text_input":
                user_text = msg.get("text", "").strip()
                attachments = msg.get("attachments", None)
                provider = msg.get("provider", None)
                voice = msg.get("voice") or session_voices.get(session_id) or tts_service.voice
                if voice:
                    session_voices[session_id] = voice
                tts_enabled = bool(msg.get("send_tts")) or session_voice_mode.get(session_id, False)
                if user_text:
                    await _process_text(websocket, user_text, session_id, attachments=attachments, provider=provider, voice=voice, send_tts=tts_enabled)

            # ── نداء صوتي مباشر ("سمير" / "يا سمير") ────────────────────
            elif msg_type == "wake_ping":
                wake_text = (msg.get("text") or "يا سمير").strip()
                voice = msg.get("voice") or session_voices.get(session_id) or tts_service.voice
                if voice:
                    session_voices[session_id] = voice
                await _process_text(websocket, wake_text, session_id, voice=voice, send_tts=True)

            # ── فحص مقطع صوتي للنداء التلقائي (Hybrid Wake Word Fallback) ──
            elif msg_type == "wake_check":
                audio_b64 = msg.get("audio") or msg.get("audio_b64") or ""
                voice = msg.get("voice") or session_voices.get(session_id) or tts_service.voice
                if voice:
                    session_voices[session_id] = voice
                if not audio_b64:
                    continue
                try:
                    audio_bytes = base64.b64decode(audio_b64)
                    if len(audio_bytes) < 500:
                        continue
                    audio_filename = _detect_audio_filename(audio_bytes)
                    transcribed_text = await stt_service.transcribe_audio(
                        audio_bytes=audio_bytes,
                        filename=audio_filename,
                    )
                    clean_trans = (transcribed_text or "").strip()
                    if clean_trans and _has_wake_word(clean_trans):
                        remaining_cmd = _strip_wake_word(clean_trans)
                        has_cmd = len(remaining_cmd) >= 2
                        logger.info(f"[WakeWord Backend] Detected wake word in: '{clean_trans}' (has_cmd={has_cmd})")
                        await websocket.send_json({"type": "wake_detected", "text": clean_trans, "has_command": has_cmd})
                        if has_cmd:
                            await websocket.send_json({"type": "transcription", "text": clean_trans})
                            await _process_text(websocket, clean_trans, session_id, voice=voice, send_tts=True)
                except Exception as e:
                    logger.debug(f"wake_check error: {e}")

            # ── صوت Base64 — دائماً مع TTS ────────────────────────────────
            elif msg_type == "audio_input":
                audio_b64 = msg.get("audio") or msg.get("audio_b64") or ""
                voice = msg.get("voice") or session_voices.get(session_id) or tts_service.voice
                if voice:
                    session_voices[session_id] = voice
                if not audio_b64:
                    await websocket.send_json({"type": "state", "state": "idle"})
                    continue

                await websocket.send_json({"type": "state", "state": "transcribing"})
                audio_bytes = base64.b64decode(audio_b64)
                audio_filename = _detect_audio_filename(audio_bytes)

                transcribed_text = await stt_service.transcribe_audio(
                    audio_bytes=audio_bytes,
                    filename=audio_filename,
                )

                clean_trans = (transcribed_text or "").strip()
                if clean_trans:
                    await websocket.send_json({
                        "type": "transcription",
                        "text": clean_trans,
                    })
                    await _process_text(websocket, clean_trans, session_id, voice=voice, send_tts=True)
                else:
                    await websocket.send_json({"type": "transcription_empty", "reason": "لم يُلتقط كلام واضح، جرب التحدث بصوت أوضح"})
                    await websocket.send_json({"type": "state", "state": "idle"})

            # ── تأكيد أمر عالي الخطورة ───────────────────────────────────
            elif msg_type == "confirm_action":
                confirmation_id = msg.get("confirmation_id", "")
                if not confirmation_id:
                    continue

                result = await tool_registry.confirm_and_execute(confirmation_id)
                status = result.get("status", "unknown")

                if status == "success":
                    reply = "تم تنفيذ الأمر بنجاح."
                elif status == "error":
                    reply = result.get("message", "حدث خطأ أثناء التنفيذ.")
                else:
                    reply = result.get("message", "تم.")

                await websocket.send_json({
                    "type": "response_text",
                    "text": reply,
                    "confirmation_result": result,
                })
                await _send_tts_and_idle(websocket, reply)

            # ── رفض أمر عالي الخطورة ─────────────────────────────────────
            elif msg_type == "reject_action":
                confirmation_id = msg.get("confirmation_id", "")
                if not confirmation_id:
                    continue

                result = await tool_registry.reject_confirmation(confirmation_id)
                reply = result.get("message", "تم إلغاء الأمر.")

                await websocket.send_json({
                    "type": "response_text",
                    "text": reply,
                })
                await _send_tts_and_idle(websocket, reply)

    except WebSocketDisconnect:
        session_voices.pop(session_id, None)
        session_users.pop(session_id, None)
        session_voice_mode.pop(session_id, None)
        hub.disconnect(websocket, device_id=session_id)
    except Exception as e:
        logger.error(f"WebSocket error: {e}", exc_info=True)
        session_voices.pop(session_id, None)
        session_users.pop(session_id, None)
        session_voice_mode.pop(session_id, None)
        hub.disconnect(websocket, device_id=session_id)
