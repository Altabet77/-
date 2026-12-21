from __future__ import annotations

import pytest

from ultron import i18n

ultron_desktop = pytest.importorskip("ultron.ultron_desktop")


# This fork defaults to Arabic (ULTRON_LANG=ar): with no explicit STT language the
# desktop app listens for Arabic, and with ULTRON_LANG=en it behaves like upstream.
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "ar"),
        ("", "ar"),
        ("   ", "ar"),
        ("pt", "pt"),
        (" PT ", "pt"),
        ("es", "es"),
    ],
)
def test_stt_language(monkeypatch, value, expected):
    monkeypatch.setattr(i18n, "LANG", "ar")
    if value is None:
        monkeypatch.delenv("ULTRON_STT_LANGUAGE", raising=False)
    else:
        monkeypatch.setenv("ULTRON_STT_LANGUAGE", value)
    assert ultron_desktop._stt_language() == expected


def test_stt_language_english_mode(monkeypatch):
    monkeypatch.setattr(i18n, "LANG", "en")
    monkeypatch.delenv("ULTRON_STT_LANGUAGE", raising=False)
    assert ultron_desktop._stt_language() == "en"
    assert i18n.stt_model("base.en") == "base.en"


def test_stt_model_arabic_is_multilingual(monkeypatch):
    monkeypatch.setattr(i18n, "LANG", "ar")
    monkeypatch.delenv("ULTRON_DESKTOP_STT", raising=False)
    assert not i18n.stt_model("base.en").endswith(".en")


def test_system_prompt_arabic_by_default(monkeypatch):
    monkeypatch.setattr(i18n, "LANG", "ar")
    monkeypatch.delenv("ULTRON_REPLY_LANGUAGE", raising=False)
    prompt = ultron_desktop.Brain.system_prompt()
    assert prompt.startswith(ultron_desktop.Brain.SYSTEM)
    assert "Always reply in Arabic" in prompt


def test_system_prompt_english_mode_has_no_language_clause(monkeypatch):
    monkeypatch.setattr(i18n, "LANG", "en")
    monkeypatch.delenv("ULTRON_REPLY_LANGUAGE", raising=False)
    assert ultron_desktop.Brain.system_prompt() == ultron_desktop.Brain.SYSTEM


def test_system_prompt_with_reply_language(monkeypatch):
    monkeypatch.setenv("ULTRON_REPLY_LANGUAGE", "Brazilian Portuguese")
    prompt = ultron_desktop.Brain.system_prompt()
    assert prompt.startswith(ultron_desktop.Brain.SYSTEM)
    expected_suffix = (
        "Always reply in Brazilian Portuguese, whatever language the request is in."
    )
    assert prompt.endswith(expected_suffix)


def test_fixed_phrases_are_arabic(monkeypatch):
    monkeypatch.setattr(i18n, "LANG", "ar")
    assert i18n.t("yes_sir") == "نعم يا سيدي؟"
    assert i18n.t("online") == "ألترون جاهز."
    monkeypatch.setattr(i18n, "LANG", "en")
    assert i18n.t("yes_sir") == "Yes, sir?"


def test_is_arabic():
    assert i18n.is_arabic("افتح يوتيوب")
    assert i18n.is_arabic("شغّل Chrome من فضلك")
    assert not i18n.is_arabic("open YouTube")
    assert not i18n.is_arabic("")


def test_arabic_wake_and_stop_words():
    assert (
        ultron_desktop._WAKE_PREFIX.sub("", "يا ألترون كم الساعة").strip()
        == "كم الساعة"
    )
    assert (
        ultron_desktop._WAKE_PREFIX.sub("", "ألترون، افتح يوتيوب").strip()
        == "افتح يوتيوب"
    )
    assert ultron_desktop._WAKE_ANY.search("هل تسمعني يا ألترون؟")
    for word in ("توقف", "اسكت.", "خلاص", "stop"):
        assert ultron_desktop._STOP.match(word), word
    assert not ultron_desktop._STOP.match("توقف عن تشغيل الموسيقى الآن")
