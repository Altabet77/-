"""API routes for Samir Image Engine V2 (free-only router status, cancel & Lanczos upscaling)."""

from __future__ import annotations

from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.tools import image_router

router = APIRouter(prefix="/images", tags=["Samir Image Engine V2"])

GENERATED_DIR = Path(__file__).resolve().parent.parent.parent / "web_console" / "generated"


class RouteRequest(BaseModel):
    has_reference_image: bool = False
    style: str = "auto"


class UpscaleRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=200)
    scale: int = Field(default=2, ge=2, le=3)


@router.get("/status")
async def image_status():
    return image_router.get_status()


@router.post("/cancel")
async def image_cancel():
    return image_router.cancel_job()


@router.post("/route")
async def image_route(req: RouteRequest):
    return {
        "free_only": True,
        "providers": image_router.route_providers(
            has_reference_image=req.has_reference_image,
            style=req.style,
        ),
    }


@router.post("/upscale")
async def image_upscale(req: UpscaleRequest):
    safe_name = Path(req.filename).name
    target = GENERATED_DIR / safe_name
    if not target.exists():
        raise HTTPException(status_code=404, detail="الصورة غير موجودة.")
    out = image_router.upscale_image(target, scale=req.scale)
    return {
        "status": "ok",
        "filename": out.name,
        "image_url": f"/static/generated/{out.name}",
    }
