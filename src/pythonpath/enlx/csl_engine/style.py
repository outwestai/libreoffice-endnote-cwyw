"""Parse a .csl style file into a Style object.

We keep the layout/macro bodies as ElementTree elements (render.py walks
them); this module extracts the global structure: macros, citation and
bibliography sections with their options, inheritable name options, locale
overrides, and style metadata.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

NS = "{http://purl.org/net/xbiblio/csl}"

# attributes inheritable from cs:style / cs:citation / cs:bibliography down
# to cs:names / cs:name (CSL spec "inheritable name options")
_NAME_OPTS = [
    "and", "delimiter-precedes-et-al", "delimiter-precedes-last",
    "et-al-min", "et-al-use-first", "et-al-subsequent-min",
    "et-al-subsequent-use-first", "et-al-use-last", "initialize",
    "initialize-with", "name-as-sort-order", "sort-separator",
]
_NAME_ATTR_ALIASES = {"name-delimiter": "delimiter", "name-form": "form"}
_NAMES_ATTR_ALIASES = {"names-delimiter": "delimiter"}


class StyleError(Exception):
    pass


class Section:
    """cs:citation or cs:bibliography."""

    def __init__(self, el: ET.Element | None):
        self.el = el
        self.layout: ET.Element | None = None
        self.sort_keys: list[ET.Element] = []
        self.options: dict[str, str] = {}
        self.name_options: dict[str, str] = {}
        if el is None:
            return
        self.options = dict(el.attrib)
        for key, val in el.attrib.items():
            if key in _NAME_OPTS:
                self.name_options[key] = val
            elif key in _NAME_ATTR_ALIASES:
                self.name_options[_NAME_ATTR_ALIASES[key]] = val
            elif key in _NAMES_ATTR_ALIASES:
                self.name_options["names:" + _NAMES_ATTR_ALIASES[key]] = val
        sort = el.find(f"{NS}sort")
        if sort is not None:
            self.sort_keys = sort.findall(f"{NS}key")
        self.layout = el.find(f"{NS}layout")

    def opt(self, name: str, default: str | None = None) -> str | None:
        return self.options.get(name, default)

    def flag(self, name: str) -> bool:
        return self.options.get(name) == "true"

    def int_opt(self, name: str, default: int = 0) -> int:
        try:
            return int(self.options.get(name, default))
        except (TypeError, ValueError):
            return default


class Style:
    def __init__(self, root: ET.Element, path: Path | None = None):
        if not root.tag.endswith("style"):
            raise StyleError(f"Not a CSL style: root element {root.tag}")
        self.path = path
        self.root = root
        self.attrs = dict(root.attrib)
        self.class_ = root.get("class", "in-text")  # in-text | note
        self.page_range_format = root.get("page-range-format")

        # style-level inheritable name options
        self.name_options: dict[str, str] = {}
        for key, val in root.attrib.items():
            if key in _NAME_OPTS:
                self.name_options[key] = val
            elif key in _NAME_ATTR_ALIASES:
                self.name_options[_NAME_ATTR_ALIASES[key]] = val
            elif key in _NAMES_ATTR_ALIASES:
                self.name_options["names:" + _NAMES_ATTR_ALIASES[key]] = val

        self.macros: dict[str, ET.Element] = {
            m.get("name"): m for m in root.findall(f"{NS}macro")}
        # styles that render year-suffix explicitly handle placement
        # themselves; the date renderer must not auto-append it then
        self.renders_year_suffix = any(
            el.get("variable") == "year-suffix"
            for el in root.iter(f"{NS}text"))
        self.citation = Section(root.find(f"{NS}citation"))
        self.bibliography = Section(root.find(f"{NS}bibliography"))
        self.locale_overrides = root.findall(f"{NS}locale")

        info = root.find(f"{NS}info")
        self.title = ""
        self.id = ""
        self.citation_format = ""
        if info is not None:
            t = info.find(f"{NS}title")
            self.title = (t.text or "") if t is not None else ""
            i = info.find(f"{NS}id")
            self.id = (i.text or "") if i is not None else ""
            for cat in info.findall(f"{NS}category"):
                cf = cat.get("citation-format")
                if cf:
                    self.citation_format = cf  # author-date|numeric|note|label|author

    @classmethod
    def load(cls, path: str | Path) -> "Style":
        path = Path(path)
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError as e:
            raise StyleError(f"Cannot parse {path}: {e}") from e
        return cls(root, path)

    @property
    def is_numeric(self) -> bool:
        return self.citation_format == "numeric"

    @property
    def is_note(self) -> bool:
        return self.class_ == "note"


def list_styles(*dirs: Path) -> list[dict]:
    """Enumerate available styles (id, title, path) across directories."""
    out = []
    seen = set()
    for d in dirs:
        d = Path(d)
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.csl")):
            try:
                style = Style.load(f)
            except StyleError:
                continue
            if style.id in seen:
                continue
            seen.add(style.id)
            out.append({"id": style.id, "title": style.title or f.stem,
                        "path": str(f),
                        "citation_format": style.citation_format})
    return out
