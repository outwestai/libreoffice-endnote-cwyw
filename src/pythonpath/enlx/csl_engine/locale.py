"""CSL locale handling: terms, date formats, style options.

Parses the official locales-*.xml files plus per-style <locale> overrides.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

NS = "{http://purl.org/net/xbiblio/csl}"


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[1] if tag.startswith("{") else tag


class Locale:
    def __init__(self):
        # (name, form) -> (single, multiple); form "long" is the default form
        self.terms: dict[tuple[str, str], tuple[str, str]] = {}
        self.punctuation_in_quote = False
        self.date_formats: dict[str, ET.Element] = {}  # "text"/"numeric"

    @classmethod
    def load(cls, locale_dir: Path, lang: str = "en-US") -> "Locale":
        loc = cls()
        path = Path(locale_dir) / f"locales-{lang}.xml"
        if not path.exists():
            path = Path(locale_dir) / "locales-en-US.xml"
        loc.merge_element(ET.parse(path).getroot())
        return loc

    def merge_element(self, root: ET.Element) -> None:
        """Merge a cs:locale element (from locale file or style override)."""
        for opt in root.iter(f"{NS}style-options"):
            piq = opt.get("punctuation-in-quote")
            if piq is not None:
                self.punctuation_in_quote = piq == "true"
        for terms in root.iter(f"{NS}terms"):
            for term in terms.findall(f"{NS}term"):
                name = term.get("name")
                form = term.get("form", "long")
                single = term.find(f"{NS}single")
                multiple = term.find(f"{NS}multiple")
                if single is not None or multiple is not None:
                    s = (single.text or "") if single is not None else ""
                    m = (multiple.text or "") if multiple is not None else s
                else:
                    s = m = term.text or ""
                self.terms[(name, form)] = (s, m)
        for date in root.iter(f"{NS}date"):
            form = date.get("form")
            if form and _strip_ns(date.tag) == "date":
                self.date_formats[form] = date

    def term(self, name: str, form: str = "long", plural: bool = False) -> str:
        """Look up a term with CSL form fallback chain."""
        chain = {
            "long": ["long"],
            "short": ["short", "long"],
            "verb": ["verb", "long"],
            "verb-short": ["verb-short", "verb", "long"],
            "symbol": ["symbol", "short", "long"],
        }.get(form, [form, "long"])
        for f in chain:
            if (name, f) in self.terms:
                s, m = self.terms[(name, f)]
                return m if plural else s
        return ""

    # quotation marks
    def open_quote(self, inner: bool = False) -> str:
        return self.term("open-inner-quote" if inner else "open-quote") or "“"

    def close_quote(self, inner: bool = False) -> str:
        return self.term("close-inner-quote" if inner else "close-quote") or "”"

    def ordinal(self, n: int) -> str:
        """English ordinal suffixing via locale ordinal terms."""
        for key in (f"ordinal-{n % 100:02d}", f"ordinal-{n % 10:02d}", "ordinal"):
            for form in ("long",):
                if (key, form) in self.terms:
                    return f"{n}{self.terms[(key, form)][0]}"
        # built-in English fallback
        if 10 <= n % 100 <= 13:
            suf = "th"
        else:
            suf = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        return f"{n}{suf}"


def roman(n: int) -> str:
    vals = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"),
            (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"),
            (5, "v"), (4, "iv"), (1, "i")]
    out = []
    for v, sym in vals:
        while n >= v:
            out.append(sym)
            n -= v
    return "".join(out)


def is_numeric_value(value: str) -> bool:
    """CSL is-numeric: content that is mostly numbers (e.g. '12', '12-14',
    '12 & 13', 'A12')."""
    if value is None:
        return False
    value = str(value).strip()
    if not value:
        return False
    parts = re.split(r"\s*[,&–-]\s*|\s+", value)
    return all(re.fullmatch(r"[A-Za-z]*\d+[A-Za-z]*", p) for p in parts if p)
