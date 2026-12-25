"""
حزمة وضع الرسام في Adobe Photoshop (Samir Photoshop Pilot Mode).
تدعم الرسم السينمائي بستايلات الأنمي المتعددة على 7 طبقات احترافية قابلة للتعديل.
"""
from app.photoshop_pilot.anime_cinematic import ANIME_CINEMATIC_STYLES
from app.photoshop_pilot.ps_bridge import (
    find_photoshop_exe,
    inspect_photoshop,
    is_photoshop_running,
)
from app.photoshop_pilot.drawing_planner import (
    apply_live_command,
    cancel_job,
    get_status,
    pause_job,
    redo_last,
    resume_job,
    run_drawing_job_sync,
    start_drawing_job,
    undo_last,
)

__all__ = [
    "ANIME_CINEMATIC_STYLES",
    "find_photoshop_exe",
    "is_photoshop_running",
    "inspect_photoshop",
    "start_drawing_job",
    "run_drawing_job_sync",
    "pause_job",
    "resume_job",
    "cancel_job",
    "apply_live_command",
    "undo_last",
    "redo_last",
    "get_status",
]
