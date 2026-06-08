"""Public facade over the CSL engine for the rest of the extension."""
from __future__ import annotations

from pathlib import Path

from enlx.csl_engine.cluster import (BibEntry, CitationProcessor, Cluster,
                                     ProcessResult)
from enlx.csl_engine.locale import Locale
from enlx.csl_engine.output import StyledText
from enlx.csl_engine.render import Cite
from enlx.csl_engine.style import Style, list_styles

RESOURCES = Path(__file__).resolve().parent / "resources"


def user_styles_dir() -> Path:
    d = Path("~/Library/Application Support/endnote-cwyw/styles").expanduser()
    d.mkdir(parents=True, exist_ok=True)
    return d


def available_styles() -> list[dict]:
    return list_styles(RESOURCES / "styles", user_styles_dir())


def load_style(style_id_or_path: str) -> Style:
    """Accept a style id (resolved against available styles) or a file path."""
    p = Path(style_id_or_path).expanduser()
    if p.suffix == ".csl" and p.exists():
        return Style.load(p)
    for s in available_styles():
        if s["id"] == style_id_or_path or Path(s["path"]).stem == style_id_or_path:
            return Style.load(s["path"])
    raise FileNotFoundError(f"Style not found: {style_id_or_path}")


def make_processor(style_id_or_path: str, lang: str = "en-US") -> CitationProcessor:
    style = load_style(style_id_or_path)
    locale = Locale.load(RESOURCES / "locales", lang)
    return CitationProcessor(style, locale)


__all__ = ["Cite", "Cluster", "BibEntry", "ProcessResult", "StyledText",
           "available_styles", "load_style", "make_processor",
           "user_styles_dir"]
