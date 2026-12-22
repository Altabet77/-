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
        pilot_cursor.show(label="سمير • ماوسي الخاص", color="#ff3b2e")
    else:
        pilot_cursor.hide()
    return {"status": "ok", "visible": bool(req.on)}


@router.post("/run")
async def run_pilot(req: RunRequest):
    return await asyncio.to_thread(pilot_mode.run_pilot_sync, req.task, req.max_steps)
