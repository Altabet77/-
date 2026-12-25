"""FastAPI routes for Samir Photoshop Pilot Mode (وضع الرسام داخل Adobe Photoshop)."""
from __future__ import annotations

from typing import Optional
from fastapi import APIRouter
from pydantic import BaseModel

from app.photoshop_pilot import (
    ANIME_CINEMATIC_STYLES,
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

router = APIRouter(prefix="/photoshop", tags=["Photoshop Pilot"])


class StartDrawRequest(BaseModel):
    prompt: str
    width: int = 0
    height: int = 0
    reference_image_b64: Optional[str] = None
    style: str = "auto"
    aspect: str = "auto"


class LiveCommandRequest(BaseModel):
    command: str


@router.get("/status")
async def photoshop_status():
    st = get_status()
    st["styles"] = [
        {"key": k, "label_ar": v.get("label_ar", k)}
        for k, v in ANIME_CINEMATIC_STYLES.items()
    ]
    return st


@router.get("/inspect")
async def photoshop_inspect():
    return inspect_photoshop()


@router.post("/start")
async def photoshop_start(req: StartDrawRequest):
    return start_drawing_job(
        prompt=req.prompt,
        width=req.width,
        height=req.height,
        reference_image_b64=req.reference_image_b64,
        style=req.style,
        aspect=req.aspect,
    )


@router.post("/command")
async def photoshop_command(req: LiveCommandRequest):
    return apply_live_command(req.command)


@router.post("/pause")
async def photoshop_pause():
    return pause_job()


@router.post("/resume")
async def photoshop_resume():
    return resume_job()


@router.post("/cancel")
async def photoshop_cancel():
    return cancel_job()


@router.post("/undo")
async def photoshop_undo():
    return undo_last()


@router.post("/redo")
async def photoshop_redo():
    return redo_last()
