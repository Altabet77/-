"""API routes for Samir Photoshop Pilot Mode (/api/v1/photoshop/*)."""

from __future__ import annotations

import asyncio
from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.photoshop_pilot import (
    apply_live_command,
    cancel_job,
    get_status,
    inspect_photoshop,
    pause_job,
    redo_last,
    resume_job,
    start_drawing_job,
    undo_last,
)

router = APIRouter(prefix="/photoshop", tags=["Samir Photoshop Pilot Mode"])


class StartDrawRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=1000)
    width: int = Field(default=1000, ge=256, le=4096)
    height: int = Field(default=1000, ge=256, le=4096)
    reference_image_b64: Optional[str] = None


class CommandRequest(BaseModel):
    command: str = Field(..., min_length=1, max_length=600)


@router.get("/status")
async def ps_status():
    return get_status()


@router.get("/inspect")
async def ps_inspect():
    return await asyncio.to_thread(inspect_photoshop)


@router.post("/start")
async def ps_start(req: StartDrawRequest):
    return start_drawing_job(
        req.prompt,
        width=req.width,
        height=req.height,
        reference_image_b64=req.reference_image_b64,
    )


@router.post("/command")
async def ps_command(req: CommandRequest):
    return await asyncio.to_thread(apply_live_command, req.command)


@router.post("/pause")
async def ps_pause():
    return pause_job()


@router.post("/resume")
async def ps_resume():
    return resume_job()


@router.post("/cancel")
async def ps_cancel():
    return cancel_job()


@router.post("/undo")
async def ps_undo():
    return await asyncio.to_thread(undo_last)


@router.post("/redo")
async def ps_redo():
    return await asyncio.to_thread(redo_last)
