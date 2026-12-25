"""API routes for Samir Pilot Mode (وضع الطيار) and Hands-Free Mode (بلا يدين)."""

from __future__ import annotations

import asyncio
from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.tools import pilot_mode

router = APIRouter(prefix="/pilot", tags=["Pilot & Hands-Free Mode"])


class ToggleRequest(BaseModel):
    on: bool


class RunRequest(BaseModel):
    task: str = Field(..., min_length=1, max_length=1000)
    max_steps: int = Field(default=10, ge=1, le=25)


@router.get("/status")
async def get_pilot_status():
    return pilot_mode.get_status()


@router.post("/toggle")
async def toggle_pilot(req: ToggleRequest):
    return pilot_mode.set_enabled(req.on)


@router.post("/handsfree")
async def toggle_handsfree(req: ToggleRequest):
    return pilot_mode.set_handsfree(req.on)


@router.post("/stop")
async def stop_pilot():
    return pilot_mode.stop_pilot()


@router.post("/test-cursor")
async def test_cursor():
    from app.tools import pilot_cursor

    await asyncio.to_thread(pilot_cursor.demo_glide)
    return {"status": "ok", "visible": True}


@router.post("/cursor/toggle")
async def toggle_cursor(req: ToggleRequest):
    from app.tools import pilot_cursor

    if req.on:
        pilot_cursor.show(label="Freefall • سمير", color="#00d4ff")
        pilot_cursor.pulse(label="Freefall • نشط", color="#00d4ff")
    else:
        pilot_cursor.hide()
    return {"status": "ok", "visible": bool(req.on)}


@router.post("/run")
async def run_pilot(req: RunRequest):
    return await asyncio.to_thread(pilot_mode.run_pilot_sync, req.task, req.max_steps)


@router.get("/freefall-status")
async def get_freefall_status():
    from app.tools import freefall_engine

    return freefall_engine.get_status()


@router.post("/freefall/reset")
async def reset_freefall_kill_switch():
    from app.tools import freefall_engine

    freefall_engine.get_interrupt_monitor().reset_kill()
    return {"status": "ok", "kill_switch_active": False}


class InstantCommandRequest(BaseModel):
    command: str = Field(..., min_length=1, max_length=200)


@router.post("/freefall/instant")
async def run_freefall_instant(req: InstantCommandRequest):
    from app.tools import freefall_engine, pilot_cursor

    matched = freefall_engine.match_instant_command(req.command)
    if not matched:
        return {"matched": False, "executed": False, "message": "لم يطابق أمراً فورياً — أرسله للمساعد الذكي."}
    backend = freefall_engine.get_backend()
    action = matched["action"]
    pilot_cursor.show(label=f"Freefall • {req.command[:14]}", color="#00d4ff")
    pilot_cursor.pulse(label=req.command[:16], color="#00d4ff")
    if action == "scroll":
        await asyncio.to_thread(backend.scroll, matched.get("dy", -3))
    elif action == "press":
        await asyncio.to_thread(backend.press_combo, matched["keys"])
    elif action == "click":
        cx, cy = backend.cursor_pos()
        pilot_cursor.glide_mouse(cx, cy, label="Freefall • نقر", color="#00d4ff")
        await asyncio.to_thread(backend.click, cx, cy, matched.get("button", "left"), matched.get("double", False), False)
    return {"matched": True, "executed": True, "plan": matched}


@router.get("/freefall/app-status")
async def get_freefall_app_status():
    from app.tools import freefall_app_bridge

    return freefall_app_bridge.get_app_status()


class FreefallBrainRequest(BaseModel):
    provider: str = Field(default="fake:demo", max_length=120)
    port: int = Field(default=8765, ge=1024, le=65535)


@router.post("/freefall/app-start")
async def start_freefall_app_brain(req: FreefallBrainRequest):
    from app.tools import freefall_app_bridge

    return await asyncio.to_thread(freefall_app_bridge.start_brain, req.provider, "127.0.0.1", req.port)


@router.post("/freefall/app-stop")
async def stop_freefall_app_brain():
    from app.tools import freefall_app_bridge

    return await asyncio.to_thread(freefall_app_bridge.stop_brain)


class FreefallTaskRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=800)
    mode: str = Field(default="dry-run")
    private_app: str = Field(default="")
    fake: bool = Field(default=False)
    seconds: int = Field(default=30, ge=5, le=180)


@router.post("/freefall/app-run")
async def run_freefall_app_task(req: FreefallTaskRequest):
    from app.tools import freefall_app_bridge

    return await asyncio.to_thread(
        freefall_app_bridge.run_task,
        req.text,
        req.mode,
        req.private_app.strip() or None,
        req.fake,
        req.seconds,
    )


@router.get("/freefall/drop-status")
async def get_freefall_drop_status():
    from app.tools import freefall_drop_bridge

    return freefall_drop_bridge.status()
