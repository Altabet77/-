import asyncio
import unittest
from pathlib import Path
import sys

CORE_DIR = Path(__file__).resolve().parent.parent
if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))

from app.main import app
from app.api.routes_chat import router as chat_router
from app.api.routes_providers import router as providers_router
from app.tools.base_tool import tool_registry
from app.voice.tts_service import tts_service
from app.tools.self_evolution_tool import tool_customize_samir_ui


class TestSamirSuite(unittest.TestCase):
    def test_required_tools_registered(self):
        tools = set(tool_registry._tools.keys()) if hasattr(tool_registry, "_tools") else {
            t["function"]["name"] for t in tool_registry.get_core_tool_schemas()
        }
        expected = {
            "web_search",
            "customize_samir_ui",
            "register_self_skill",
            "generate_image",
            "generate_video",
            "edit_and_montage_video",
            "deep_learn_topic",
            "create_web_project",
        }
        missing = expected - tools
        self.assertFalse(missing, f"Missing tools: {missing}")

    def test_elevenlabs_human_voice_default(self):
        self.assertEqual(tts_service.voice, "pNInz6obpgDQGcFmaJgB")

    def test_fastapi_routes_present(self):
        app_paths = {getattr(r, "path", "") for r in app.routes}
        chat_paths = {getattr(r, "path", "") for r in chat_router.routes}
        prov_paths = {getattr(r, "path", "") for r in providers_router.routes}
        self.assertIn("/health", app_paths)
        self.assertIn("/api/v1/knowledge", app_paths)
        self.assertIn("/chat/stream", chat_paths)
        self.assertIn("/chat/voices", chat_paths)
        self.assertIn("/providers", prov_paths)

    def test_self_ui_theme_customization_and_reset(self):
        res = asyncio.run(tool_customize_samir_ui(theme_preset="jarvis_gold"))
        self.assertTrue(res.get("updated"))
        self.assertTrue(res.get("reload_theme"))

        theme_file = CORE_DIR / "web_console" / "custom_theme.css"
        self.assertTrue(theme_file.exists())
        self.assertIn("#ffb703", theme_file.read_text(encoding="utf-8"))

        # Reset back to default JARVIS theme
        reset_res = asyncio.run(tool_customize_samir_ui(reset=True))
        self.assertTrue(reset_res.get("updated"))


if __name__ == "__main__":
    unittest.main()
