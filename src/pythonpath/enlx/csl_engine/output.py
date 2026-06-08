"""Rich-text output model: a StyledText is a list of formatted spans.

Spans carry exactly the character attributes LibreOffice needs
(italic/bold/underline/superscript/subscript/small-caps), so the UNO layer
can replay them as cursor property runs. to_html()/to_plain() exist for
tests and for embedding a formatted preview in the document payload.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class Attrs:
    italic: bool = False
    bold: bool = False
    underline: bool = False
    sup: bool = False
    sub: bool = False
    smallcaps: bool = False

    def merged(self, **kw) -> "Attrs":
        return replace(self, **{k: v for k, v in kw.items() if v})


PLAIN = Attrs()


@dataclass
class Span:
    text: str
    attrs: Attrs = PLAIN


class StyledText:
    """Immutable-ish sequence of spans with CSL-oriented operations."""

    def __init__(self, spans: list[Span] | None = None):
        self.spans: list[Span] = [s for s in (spans or []) if s.text]

    # -- construction ------------------------------------------------------

    @classmethod
    def plain(cls, text: str, attrs: Attrs = PLAIN) -> "StyledText":
        return cls([Span(text, attrs)] if text else [])

    @classmethod
    def join(cls, parts: list["StyledText"], delimiter: str = "") -> "StyledText":
        out: list[Span] = []
        nonempty = [p for p in parts if p.spans]
        for i, p in enumerate(nonempty):
            if i and delimiter:
                d = delimiter
                # punctuation dedup at junctions: "H.-U." + ". " -> "H.-U. "
                if d[0] in ".,;:!?" and out and \
                        out[-1].text.rstrip().endswith(d[0]):
                    d = d[1:]
                if d:
                    out.append(Span(d))
            out.extend(p.spans)
        return cls(out)

    def concat(self, other: "StyledText") -> "StyledText":
        return StyledText(self.spans + other.spans)

    # -- predicates --------------------------------------------------------

    def __bool__(self) -> bool:
        return any(s.text for s in self.spans)

    def to_plain(self) -> str:
        return "".join(s.text for s in self.spans)

    # -- transforms (return new StyledText) ---------------------------------

    def with_format(self, *, italic=False, bold=False, underline=False,
                    sup=False, sub=False, smallcaps=False) -> "StyledText":
        return StyledText([
            Span(s.text, s.attrs.merged(italic=italic, bold=bold,
                                        underline=underline, sup=sup,
                                        sub=sub, smallcaps=smallcaps))
            for s in self.spans])

    def wrap(self, prefix: str = "", suffix: str = "",
             attrs: Attrs = PLAIN) -> "StyledText":
        if not self.spans:
            return self
        # suppress duplicated punctuation: "B." + ". " -> "B. "
        if suffix and suffix[0] in ".,;:!?" and \
                self.spans[-1].text.rstrip().endswith(suffix[0]):
            suffix = suffix[1:]
        out = []
        if prefix:
            out.append(Span(prefix, attrs))
        out.extend(self.spans)
        if suffix:
            out.append(Span(suffix, attrs))
        return StyledText(out)

    def quoted(self, open_q: str, close_q: str,
               punctuation_in_quote: bool) -> "StyledText":
        if not self.spans:
            return self
        spans = list(self.spans)
        trailing = ""
        if punctuation_in_quote:
            last = spans[-1]
            m = re.search(r"([.,])$", last.text)
            if m:
                trailing = ""  # punctuation moves inside; nothing left outside
                spans[-1] = Span(last.text, last.attrs)
        return StyledText([Span(open_q)] + spans + [Span(close_q + trailing)])

    def moved_punctuation_into_quote(self) -> tuple["StyledText", str]:
        """Split trailing . or , off the last span (for punctuation-in-quote)."""
        if not self.spans:
            return self, ""
        spans = list(self.spans)
        m = re.search(r"([.,])$", spans[-1].text)
        if not m:
            return self, ""
        spans[-1] = Span(spans[-1].text[:-1], spans[-1].attrs)
        return StyledText(spans), m.group(1)

    def text_case(self, case: str) -> "StyledText":
        f = _CASE_FUNCS.get(case)
        if f is None:
            return self
        # capitalize-first only affects the very first character overall
        if case == "capitalize-first":
            spans = list(self.spans)
            for i, s in enumerate(spans):
                if s.text.strip():
                    spans[i] = Span(_cap_first(s.text), s.attrs)
                    break
            return StyledText(spans)
        return StyledText([Span(f(s.text), s.attrs) for s in self.spans])

    def strip_periods(self) -> "StyledText":
        return StyledText([Span(s.text.replace(".", ""), s.attrs)
                           for s in self.spans])

    def rstrip(self, chars: str) -> "StyledText":
        spans = list(self.spans)
        while spans:
            t = spans[-1].text.rstrip(chars)
            if t:
                spans[-1] = Span(t, spans[-1].attrs)
                break
            spans.pop()
        return StyledText(spans)

    # -- serialization -----------------------------------------------------

    def to_html(self) -> str:
        out = []
        for s in self.spans:
            t = (s.text.replace("&", "&amp;").replace("<", "&lt;")
                 .replace(">", "&gt;"))
            if s.attrs.italic:
                t = f"<i>{t}</i>"
            if s.attrs.bold:
                t = f"<b>{t}</b>"
            if s.attrs.underline:
                t = f"<u>{t}</u>"
            if s.attrs.sup:
                t = f"<sup>{t}</sup>"
            if s.attrs.sub:
                t = f"<sub>{t}</sub>"
            if s.attrs.smallcaps:
                t = f'<span style="font-variant:small-caps;">{t}</span>'
            out.append(t)
        return "".join(out)

    def __repr__(self) -> str:
        return f"StyledText({self.to_plain()!r})"


_SMALL_WORDS = {
    "a", "an", "and", "as", "at", "but", "by", "down", "for", "from", "in",
    "into", "nor", "of", "on", "onto", "or", "over", "so", "the", "till",
    "to", "up", "via", "with", "yet",
}


def _cap_first(text: str) -> str:
    for i, ch in enumerate(text):
        if ch.isalpha():
            return text[:i] + ch.upper() + text[i + 1:]
    return text


def _title_case(text: str) -> str:
    words = re.split(r"(\s+)", text)
    out = []
    n = len([w for w in words if w.strip()])
    seen = 0
    for w in words:
        if not w.strip():
            out.append(w)
            continue
        seen += 1
        lower = w.lower()
        if w != w.lower():           # mixed case: leave alone (acronyms etc.)
            out.append(w)
        elif lower in _SMALL_WORDS and 1 < seen < n:
            out.append(lower)
        else:
            out.append(_cap_first(w))
    return "".join(out)


def _sentence_case(text: str) -> str:
    if text != text.lower() and text != text.upper():
        return text                   # mixed case: assume intentional
    return _cap_first(text.lower())


_CASE_FUNCS = {
    "lowercase": str.lower,
    "uppercase": str.upper,
    "capitalize-first": _cap_first,
    "capitalize-all": lambda t: re.sub(r"\b\w", lambda m: m.group().upper(), t),
    "title": _title_case,
    "sentence": _sentence_case,
}
