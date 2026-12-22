"""API routes for Samir Vision & Control (/api/v1/vision-control/*)."""

from __future__ import annotations

import asyncio
from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.vision_control import (
    confirm_pending,
    get_status,
    reject_pending,
    run_task_sync,
    screen_vision,
    stop_active,
)

router = APIRouter(prefix="/vision-control", tags=["Samir Vision & Control"])


class RunRequest(BaseModel):
    task: str = Field(..., min_length=1, max_length=1000)
    max_steps: int = Field(default=12, ge=1, le=25)


class ConfirmRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=1, max_length=64)


@router.get("/status")
async def vc_status():
    return get_status()


@router.get("/inspect")
async def vc_inspect():
    """Return active window title and detected UI Automation elements."""
    return await asyncio.to_thread(screen_vision.inspect_active_ui, 35)


@router.post("/run")
async def vc_run(req: RunRequest):
    return await asyncio.to_thread(run_task_sync, req.task, req.max_steps, False)


@router.post("/confirm")
async def vc_confirm(req: ConfirmRequest):
    return await asyncio.to_thread(confirm_pending, req.confirmation_id)


@router.post("/reject")
async def vc_reject(req: ConfirmRequest):
    return reject_pending(req.confirmation_id)


@router.post("/stop")
async def vc_stop():
    return stop_active()
