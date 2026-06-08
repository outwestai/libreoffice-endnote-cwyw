"""CSL element evaluator: renders style layout trees against CSL-JSON items.

Implements the CSL 1.0.2 subset exercised by the bundled styles (APA 7,
IEEE, Vancouver, Harvard, Chicago author-date, Nature): text/names/name/
et-al/label/substitute/date/date-part/number/group/choose/macro, inheritable
name options, group variable-emptiness semantics, page-range formats and
quotes. Unknown elements are ignored (graceful degradation for user styles).
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from enlx.csl_engine.locale import Locale, is_numeric_value, roman
from enlx.csl_engine.output import PLAIN, Attrs, Span, StyledText
from enlx.csl_engine.style import NS, Style

_SHORT_FALLBACK = {"title": "title-short",
                   "container-title": "container-title-short"}

_NUMBER_VARIABLES = {
    "chapter-number", "citation-number", "collection-number", "edition",
    "first-reference-note-number", "issue", "locator", "number",
    "number-of-pages", "number-of-volumes", "page", "page-first",
    "part-number", "printing-number", "section", "supplement-number",
    "version", "volume",
}

_NAME_VARIABLES = {
    "author", "editor", "translator", "collection-editor", "composer",
    "container-author", "director", "editorial-director", "original-author",
    "recipient", "reviewed-author", "interviewer", "illustrator",
    "series-creator", "chair", "compiler", "contributor", "curator",
    "executive-producer", "guest", "host", "narrator", "organizer",
    "performer", "producer", "script-writer",
}


@dataclass
class Cite:
    """One item reference inside a citation cluster."""
    item_id: str
    locator: str = ""
    label: str = "page"          # locator type
    prefix: str = ""
    suffix: str = ""
    suppress_author: bool = False
    author_only: bool = False


@dataclass
class RenderState:
    """Per-item state injected by the cluster layer (disambiguation etc.)."""
    position: str = "first"             # first|subsequent|ibid|ibid-with-locator
    citation_number: int = 0
    year_suffix: str = ""
    add_names: int = 0                  # raise et-al-use-first to this
    expand_given: bool = False          # render full given names (disambig)
    disambiguate: bool = False          # cs:choose disambiguate="true" branch


class Renderer:
    def __init__(self, style: Style, locale: Locale):
        self.style = style
        self.locale = locale
        for ov in style.locale_overrides:
            lang = ov.get("{http://www.w3.org/XML/1998/namespace}lang")
            if lang is None or lang.startswith("en"):
                locale.merge_element(ov)

    # ------------------------------------------------------------------ API

    def render_citation_item(self, item: dict, cite: Cite,
                             state: RenderState) -> StyledText:
        ctx = _Ctx(self, item, cite, state, section=self.style.citation,
                   in_bibliography=False)
        layout = self.style.citation.layout
        if layout is None:
            return StyledText.plain("")
        # layout affixes/formatting belong to the whole cluster and are
        # applied by the cluster layer, not per cite
        return self._elements(list(layout), ctx)

    def render_bibliography_item(self, item: dict,
                                 state: RenderState) -> StyledText:
        ctx = _Ctx(self, item, Cite(item.get("id", "")), state,
                   section=self.style.bibliography, in_bibliography=True)
        layout = self.style.bibliography.layout
        if layout is None:
            return StyledText.plain("")
        out = self._elements(list(layout), ctx)
        out = self._formatted(out, layout, ctx, layout_affixes=True)
        return out

    def sort_key_values(self, item: dict, keys: list[ET.Element],
                        state: RenderState | None = None) -> list:
        """Evaluate cs:sort keys for an item (cluster layer sorts with these)."""
        state = state or RenderState()
        vals = []
        for key in keys:
            desc = key.get("sort") == "descending"
            val: object
            if key.get("macro"):
                ctx = _Ctx(self, item, Cite(item.get("id", "")), state,
                           section=self.style.bibliography, in_bibliography=True,
                           sorting=True)
                macro = self.style.macros.get(key.get("macro"))
                txt = self._elements(list(macro), ctx).to_plain() if macro is not None else ""
                val = _sortable_text(txt)
            else:
                var = key.get("variable", "")
                if var == "citation-number":
                    val = state.citation_number
                elif var in _NAME_VARIABLES:
                    names = item.get(var) or []
                    val = "  ".join(_name_sort_key(n) for n in names).lower()
                elif var in ("issued", "accessed", "original-date"):
                    val = _date_sort_key(item.get(var))
                else:
                    raw = item.get(var)
                    val = (_sortable_text(str(raw)) if raw is not None else "")
            vals.append(_Desc(val) if desc else val)
        return vals

    # ------------------------------------------------------------ internals

    def _elements(self, els: list[ET.Element], ctx: "_Ctx") -> StyledText:
        return StyledText.join(self._parts(els, ctx))

    def _parts(self, els: list[ET.Element], ctx: "_Ctx") -> list[StyledText]:
        """Render elements to parts, splicing cs:choose branch children so a
        surrounding group's delimiter applies between them (CSL semantics)."""
        parts: list[StyledText] = []
        for el in els:
            tag = el.tag.split("}", 1)[1] if el.tag.startswith("{") else el.tag
            if tag == "choose":
                branch = self._select_branch(el, ctx)
                if branch is not None:
                    parts.extend(self._parts(list(branch), ctx))
            else:
                r = self._element(el, ctx)
                if r is not None:
                    parts.append(r)
        return parts

    def _select_branch(self, el: ET.Element, ctx: "_Ctx") -> ET.Element | None:
        for branch in el:
            tag = branch.tag.split("}", 1)[1]
            if tag in ("if", "else-if"):
                if self._test(branch, ctx):
                    return branch
            elif tag == "else":
                return branch
        return None

    def _element(self, el: ET.Element, ctx: "_Ctx") -> StyledText | None:
        tag = el.tag.split("}", 1)[1] if el.tag.startswith("{") else el.tag
        fn = getattr(self, f"_el_{tag.replace('-', '_')}", None)
        if fn is None:
            return None                       # unknown element: ignore
        return fn(el, ctx)

    # --- cs:text -----------------------------------------------------------

    def _el_text(self, el: ET.Element, ctx: "_Ctx") -> StyledText:
        out = StyledText.plain("")
        if el.get("variable"):
            var = el.get("variable")
            form = el.get("form")
            value = self._variable(var, form, ctx)
            ctx.track(var, bool(value))
            out = StyledText.plain(value)
        elif el.get("macro"):
            macro = self.style.macros.get(el.get("macro"))
            if macro is not None:
                out = self._elements(list(macro), ctx)
        elif el.get("term"):
            plural = el.get("plural") == "true"
            out = StyledText.plain(
                self.locale.term(el.get("term"), el.get("form", "long"), plural))
        elif el.get("value") is not None:
            out = StyledText.plain(el.get("value"))
        return self._formatted(out, el, ctx)

    def _variable(self, var: str, form: str | None, ctx: "_Ctx") -> str:
        if var == "locator":
            if ctx.cite.label in ("page", "") and ctx.cite.locator:
                return self._page_range(ctx.cite.locator)
            return ctx.cite.locator
        if var == "citation-number":
            return str(ctx.state.citation_number)
        if var == "year-suffix":
            return ctx.state.year_suffix
        if var == "page-first":
            page = str(ctx.item.get("page") or "")
            m = re.match(r"\s*([A-Za-z]*\d+)", page)
            return m.group(1) if m else page
        if form == "short":
            short = _SHORT_FALLBACK.get(var)
            if short and ctx.item.get(short):
                return str(ctx.item[short])
        value = ctx.item.get(var)
        if value is None:
            return ""
        if var == "page":
            return self._page_range(str(value))
        return str(value)

    def _page_range(self, value: str) -> str:
        fmt = self.style.page_range_format
        delim = self.locale.term("page-range-delimiter") or "–"
        m = re.match(r"^\s*([A-Za-z]*)(\d+)\s*[-–—]\s*([A-Za-z]*)(\d+)\s*$", value)
        if not m:
            return re.sub(r"\s*[-–—]\s*", delim, value) if re.search(r"\d[-–—]", value) else value
        p1, n1, p2, n2 = m.groups()
        first, second = n1, n2
        if p2 and p2 != p1:
            return f"{p1}{n1}{delim}{p2}{n2}"
        # normalize abbreviated second number: 321-8 -> full 328
        if len(n2) < len(n1):
            n2_full = n1[:len(n1) - len(n2)] + n2
        else:
            n2_full = n2
        if fmt == "expanded" or fmt is None:
            second = n2_full
        elif fmt in ("minimal", "minimal-two", "chicago",
                     "chicago-15", "chicago-16"):
            second = _minimal(n1, n2_full,
                              keep=2 if fmt != "minimal" else 1)
        return f"{p1}{n1}{delim}{p2}{second}"

    # --- cs:label ----------------------------------------------------------

    def _el_label(self, el: ET.Element, ctx: "_Ctx") -> StyledText:
        var = el.get("variable", "")
        if var == "locator":
            if not ctx.cite.locator:
                return StyledText.plain("")
            term_name = ctx.cite.label or "page"
            value = ctx.cite.locator
        else:
            value = str(ctx.item.get(var) or "")
            if not value:
                return StyledText.plain("")
            term_name = var
        plural_attr = el.get("plural", "contextual")
        plural = (_looks_plural(value) if plural_attr == "contextual"
                  else plural_attr == "always")
        text = self.locale.term(term_name, el.get("form", "long"), plural)
        return self._formatted(StyledText.plain(text), el, ctx)

    # --- cs:number ---------------------------------------------------------

    def _el_number(self, el: ET.Element, ctx: "_Ctx") -> StyledText:
        var = el.get("variable", "")
        raw = self._variable(var, None, ctx)
        ctx.track(var, bool(raw))
        if not raw:
            return StyledText.plain("")
        form = el.get("form", "numeric")
        out = raw
        if is_numeric_value(raw) and re.fullmatch(r"\d+", raw.strip()):
            n = int(raw.strip())
            if form == "ordinal":
                out = self.locale.ordinal(n)
            elif form == "long-ordinal":
                out = self.locale.term(f"long-ordinal-{n:02d}") or self.locale.ordinal(n)
            elif form == "roman":
                out = roman(n)
        return self._formatted(StyledText.plain(out), el, ctx)

    # --- cs:date -----------------------------------------------------------

    def _el_date(self, el: ET.Element, ctx: "_Ctx") -> StyledText:
        var = el.get("variable", "issued")
        date = ctx.item.get(var)
        ctx.track(var, bool(date))
        if not date:
            return self._formatted(StyledText.plain(""), el, ctx)
        auto_suffix = (var == "issued" and ctx.state.year_suffix
                       and not self.style.renders_year_suffix)
        if "literal" in date:
            out = StyledText.plain(date["literal"])
            if auto_suffix:
                out = out.concat(StyledText.plain(ctx.state.year_suffix))
            return self._formatted(out, el, ctx)
        parts = (date.get("date-parts") or [[]])[0]
        if not parts:
            return self._formatted(StyledText.plain(""), el, ctx)

        form = el.get("form")
        if form and form in self.locale.date_formats:
            fmt_el = self.locale.date_formats[form]
            part_els = fmt_el.findall(f"{NS}date-part")
            # date-parts attr filters which parts show
            wanted = (el.get("date-parts") or "year-month-day").split("-")
            part_els = [p for p in part_els if p.get("name") in wanted]
            # local date-part overrides (affixes etc.) by name
            overrides = {p.get("name"): p for p in el.findall(f"{NS}date-part")}
            part_els = [overrides.get(p.get("name"), p) for p in part_els]
        else:
            part_els = el.findall(f"{NS}date-part")

        rendered: list[StyledText] = []
        for p in part_els:
            name = p.get("name")
            idx = {"year": 0, "month": 1, "day": 2}.get(name, 99)
            if idx >= len(parts) or parts[idx] in (None, 0):
                continue
            txt = self._date_part(name, int(parts[idx]), p)
            if name == "year" and auto_suffix:
                txt += ctx.state.year_suffix
            rendered.append(
                self._formatted(StyledText.plain(txt), p, ctx))
        delim = el.get("delimiter", "")
        out = StyledText.join(rendered, delim)
        return self._formatted(out, el, ctx)

    def _date_part(self, name: str, value: int, el: ET.Element) -> str:
        form = el.get("form", "long" if name == "month" else "numeric")
        if name == "year":
            return str(value) if form != "short" else str(value)[-2:]
        if name == "month":
            if form in ("numeric", "numeric-leading-zeros"):
                return f"{value:02d}" if form == "numeric-leading-zeros" else str(value)
            term = self.locale.term(f"month-{value:02d}", form)
            return term or str(value)
        if name == "day":
            if form == "numeric-leading-zeros":
                return f"{value:02d}"
            if form == "ordinal":
                return self.locale.ordinal(value)
            return str(value)
        return str(value)

    # --- cs:names ----------------------------------------------------------

    def _el_names(self, el: ET.Element, ctx: "_Ctx") -> StyledText:
        variables = (el.get("variable") or "").split()
        # suppress-author hides the whole author block including whatever a
        # substitute would put in its place (APA nests author inside a
        # composer->author->...->title substitute chain)
        if (ctx.cite.suppress_author and not ctx.in_bibliography
                and "author" in _names_candidates(el)):
            return StyledText.plain("")

        name_el = el.find(f"{NS}name")
        label_el = el.find(f"{NS}label")
        etal_el = el.find(f"{NS}et-al")
        subst_el = el.find(f"{NS}substitute")

        opts = dict(self.style.name_options)
        opts.update(ctx.section.name_options)
        if name_el is not None:
            opts.update(name_el.attrib)
        names_delim = opts.get("names:delimiter", "; ")

        per_var: list[StyledText] = []
        any_value = False
        for var in variables:
            if var in ctx.suppressed_vars:
                continue
            names = ctx.item.get(var) or []
            ctx.track(var, bool(names))
            if not names:
                continue
            any_value = True
            txt = self._name_list(names, opts, name_el, etal_el, ctx)
            if el.get("form") == "count" or opts.get("form") == "count":
                per_var.append(StyledText.plain(txt.to_plain()))
                continue
            if label_el is not None:
                label_txt = self.locale.term(
                    var, label_el.get("form", "long"), len(names) > 1)
                label_styled = self._formatted(
                    StyledText.plain(label_txt), label_el, ctx)
                # label position: before or after the cs:name element
                children = list(el)
                if children.index(label_el) < (
                        children.index(name_el) if name_el in children else 99):
                    txt = label_styled.concat(txt)
                else:
                    txt = txt.concat(label_styled)
            per_var.append(txt)

        if not any_value:
            if subst_el is not None:
                for child in subst_el:
                    # substitute children inherit the names formatting
                    if child.tag == f"{NS}names" and child.get("variable"):
                        merged = _merge_names_el(el, child)
                        out = self._el_names(merged, ctx)
                    else:
                        out = self._element(child, ctx) or StyledText.plain("")
                    if out:
                        for v in (child.get("variable") or "").split():
                            ctx.suppressed_vars.add(v)
                        return self._formatted(out, el, ctx)
            return StyledText.plain("")

        out = StyledText.join(per_var, names_delim)
        return self._formatted(out, el, ctx)

    def _name_list(self, names: list[dict], opts: dict,
                   name_el: ET.Element | None, etal_el: ET.Element | None,
                   ctx: "_Ctx") -> StyledText:
        form = opts.get("form", "long")
        if form == "count":
            n = self._etal_cut(names, opts, ctx)[1]
            return StyledText.plain(str(n if n else len(names)))

        use_names, n_shown, etal = self._etal_cut(names, opts, ctx)
        rendered = []
        for i, nm in enumerate(use_names):
            rendered.append(self._one_name(nm, i, opts, name_el, ctx))

        delim = opts.get("delimiter", ", ")
        and_opt = opts.get("and")
        and_term = ""
        if and_opt == "text":
            and_term = self.locale.term("and") or "and"
        elif and_opt == "symbol":
            and_term = self.locale.term("and", "symbol") or "&"

        et_al_use_last = opts.get("et-al-use-last") == "true" and etal
        if et_al_use_last and len(names) > n_shown:
            last = self._one_name(names[-1], len(names) - 1, opts, name_el, ctx)
            joined = StyledText.join(rendered, delim)
            return StyledText.join(
                [joined, StyledText.plain("…"), last], " ")

        if etal:
            etal_txt = self.locale.term("et-al") or "et al."
            etal_styled = StyledText.plain(etal_txt)
            if etal_el is not None:
                etal_styled = self._formatted(etal_styled, etal_el, ctx)
            joined = StyledText.join(rendered, delim)
            dpe = opts.get("delimiter-precedes-et-al", "contextual")
            sep = delim if (dpe == "always" or
                            (dpe == "contextual" and n_shown >= 2)) else " "
            return StyledText([*joined.spans, Span(sep), *etal_styled.spans])

        if len(rendered) == 1:
            return rendered[0]

        head = StyledText.join(rendered[:-1], delim)
        last = rendered[-1]
        if and_term:
            dpl = opts.get("delimiter-precedes-last", "contextual")
            if dpl == "always" or (dpl == "contextual" and len(rendered) >= 3):
                sep = f"{delim.rstrip()} {and_term} " if not delim.endswith(" ") \
                    else f"{delim}{and_term} "
                # standard: "A, B, & C" — delimiter then and-term
                return StyledText([*head.spans, Span(delim), Span(and_term + " "),
                                   *last.spans])
            return StyledText([*head.spans, Span(f" {and_term} "), *last.spans])
        return StyledText.join([head, last], delim)

    def _etal_cut(self, names: list[dict], opts: dict,
                  ctx: "_Ctx") -> tuple[list[dict], int, bool]:
        subsequent = (not ctx.in_bibliography
                      and ctx.state.position != "first")
        etal_min = _int(opts.get("et-al-subsequent-min") if subsequent and
                        opts.get("et-al-subsequent-min") else opts.get("et-al-min"))
        use_first = _int(opts.get("et-al-subsequent-use-first") if subsequent and
                         opts.get("et-al-subsequent-use-first")
                         else opts.get("et-al-use-first"))
        if ctx.state.add_names and not ctx.in_bibliography:
            use_first = max(use_first or 1, ctx.state.add_names)
        if etal_min and use_first and len(names) >= etal_min \
                and use_first < len(names):
            return names[:use_first], use_first, True
        return names, len(names), False

    def _one_name(self, nm: dict, index: int, opts: dict,
                  name_el: ET.Element | None, ctx: "_Ctx") -> StyledText:
        if "literal" in nm:
            return StyledText.plain(nm["literal"])
        family = nm.get("family", "")
        given = nm.get("given", "")
        suffix = nm.get("suffix", "")
        form = opts.get("form", "long")

        if form == "short":
            return StyledText.plain(family)

        init_with = opts.get("initialize-with")
        if init_with is not None and opts.get("initialize", "true") != "false" \
                and not ctx.state.expand_given:
            given = _initials(given, init_with)

        sort_order = opts.get("name-as-sort-order")
        inverted = sort_order == "all" or (sort_order == "first" and index == 0)
        sort_sep = opts.get("sort-separator", ", ")
        if inverted:
            parts = [p for p in (family, given, suffix) if p]
            return StyledText.plain(sort_sep.join(parts))
        text = f"{given} {family}".strip()
        if suffix:
            text = f"{text}, {suffix}"
        return StyledText.plain(text)

    # --- cs:group ----------------------------------------------------------

    def _el_group(self, el: ET.Element, ctx: "_Ctx") -> StyledText:
        ctx.push_group()
        parts = self._parts(list(el), ctx)
        attempted, nonempty = ctx.pop_group()
        if attempted > 0 and nonempty == 0:
            return StyledText.plain("")       # all called variables empty
        out = StyledText.join([p for p in parts if p],
                              el.get("delimiter", ""))
        return self._formatted(out, el, ctx)

    # --- cs:choose ---------------------------------------------------------

    def _el_choose(self, el: ET.Element, ctx: "_Ctx") -> StyledText:
        # only reached when choose is not inside _parts (e.g. substitute)
        branch = self._select_branch(el, ctx)
        if branch is None:
            return StyledText.plain("")
        return self._elements(list(branch), ctx)

    def _test(self, el: ET.Element, ctx: "_Ctx") -> bool:
        conds: list[bool] = []
        if el.get("type"):
            conds.append(ctx.item.get("type") in el.get("type").split())
        if el.get("variable"):
            conds.extend(bool(self._variable(v, None, ctx))
                         if v not in _NAME_VARIABLES
                         else bool(ctx.item.get(v))
                         for v in el.get("variable").split())
        if el.get("is-numeric"):
            conds.extend(is_numeric_value(str(ctx.item.get(v) or ""))
                         for v in el.get("is-numeric").split())
        if el.get("locator"):
            conds.append(ctx.cite.label in el.get("locator").split()
                         and bool(ctx.cite.locator))
        if el.get("position"):
            conds.extend(_position_matches(p, ctx.state.position)
                         for p in el.get("position").split())
        if el.get("disambiguate"):
            conds.append(ctx.state.disambiguate)
        if el.get("is-uncertain-date"):
            conds.append(False)
        if not conds:
            return True
        match = el.get("match", "all")
        if match == "any":
            return any(conds)
        if match == "none":
            return not any(conds)
        return all(conds)

    # --- shared formatting -------------------------------------------------

    def _formatted(self, out: StyledText, el: ET.Element, ctx: "_Ctx",
                   layout_affixes: bool = False) -> StyledText:
        if not out:
            return out
        out = out.text_case(el.get("text-case", ""))
        if el.get("strip-periods") == "true":
            out = out.strip_periods()
        out = out.with_format(
            italic=el.get("font-style") == "italic",
            bold=el.get("font-weight") == "bold",
            underline=el.get("text-decoration") == "underline",
            sup=el.get("vertical-align") == "sup",
            sub=el.get("vertical-align") == "sub",
            smallcaps=el.get("font-variant") == "small-caps")
        if el.get("quotes") == "true":
            inner, punct = out.moved_punctuation_into_quote() \
                if self.locale.punctuation_in_quote else (out, "")
            out = StyledText([Span(self.locale.open_quote()), *inner.spans,
                              Span(punct + self.locale.close_quote())])
        prefix, suffix = el.get("prefix", ""), el.get("suffix", "")
        if prefix or suffix:
            out = out.wrap(prefix, suffix)
        if el.get("display") == "left-margin" and ctx.in_bibliography:
            out = out.concat(StyledText.plain("\t"))
        return out


# ---------------------------------------------------------------- context

class _Ctx:
    def __init__(self, renderer: Renderer, item: dict, cite: Cite,
                 state: RenderState, section, in_bibliography: bool,
                 sorting: bool = False):
        self.renderer = renderer
        self.item = item
        self.cite = cite
        self.state = state
        self.section = section
        self.in_bibliography = in_bibliography
        self.sorting = sorting
        self.suppressed_vars: set[str] = set()
        self._groups: list[list[int]] = []

    def push_group(self):
        self._groups.append([0, 0])

    def pop_group(self) -> tuple[int, int]:
        attempted, nonempty = self._groups.pop()
        # bubble up so nested groups inform their parents
        if self._groups:
            self._groups[-1][0] += attempted
            self._groups[-1][1] += nonempty
        return attempted, nonempty

    def track(self, var: str, nonempty: bool):
        if self._groups:
            self._groups[-1][0] += 1
            if nonempty:
                self._groups[-1][1] += 1


# ---------------------------------------------------------------- helpers

def _int(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _initials(given: str, init_with: str) -> str:
    """'John A.' -> 'J. A.' (init_with='. '); 'Jean-Luc' -> 'J.-L.'"""
    if not given:
        return ""
    hyphen_join = init_with.rstrip() + "-"
    parts = []
    for token in re.split(r"\s+", given.strip()):
        initials = [sp[0].upper() for sp in token.split("-") if sp.strip(".")]
        if initials:
            parts.append(hyphen_join.join(initials))
    if not parts:
        return ""
    return (init_with.join(parts) + init_with).rstrip()


def _names_candidates(el: ET.Element) -> set[str]:
    """All name variables a cs:names element could render, including its
    substitute chain."""
    out = set((el.get("variable") or "").split())
    for sub in el.iter(f"{NS}substitute"):
        for nel in sub.iter(f"{NS}names"):
            out |= set((nel.get("variable") or "").split())
    return out


def _looks_plural(value: str) -> bool:
    return bool(re.search(r"[-–—,&]| and ", value))


def _minimal(n1: str, n2: str, keep: int = 1) -> str:
    """Minimal page-range second number: 321/328 -> 8 (keep=1) or 28 (keep=2)."""
    if len(n1) != len(n2):
        return n2
    i = 0
    while i < len(n1) - keep and n1[i] == n2[i]:
        i += 1
    return n2[i:]


def _position_matches(cond: str, position: str) -> bool:
    if cond == "first":
        return position == "first"
    if cond == "subsequent":
        return position in ("subsequent", "ibid", "ibid-with-locator")
    if cond == "ibid":
        return position in ("ibid", "ibid-with-locator")
    if cond == "ibid-with-locator":
        return position == "ibid-with-locator"
    return False


def _name_sort_key(nm: dict) -> str:
    if "literal" in nm:
        return nm["literal"]
    return f"{nm.get('family', '')} {nm.get('given', '')}".strip()


def _date_sort_key(date) -> str:
    if not date:
        return ""
    if "literal" in date:
        return date["literal"]
    parts = (date.get("date-parts") or [[]])[0]
    padded = [f"{int(p):04d}" for p in parts if p] + ["0000"] * 3
    return ".".join(padded[:3])


def _sortable_text(txt: str) -> str:
    return re.sub(r"^(the|a|an)\s+", "", txt.strip().lower())


class _Desc:
    """Wrapper inverting comparison for descending sort keys."""

    def __init__(self, val):
        self.val = val

    def __lt__(self, other):
        return other.val < self.val

    def __eq__(self, other):
        return self.val == other.val


def _merge_names_el(parent: ET.Element, child: ET.Element) -> ET.Element:
    """For cs:substitute: child names element inherits parent's children/attrs."""
    merged = ET.Element(parent.tag, {**parent.attrib, **child.attrib})
    source = child if len(child) else parent
    for c in source:
        if c.tag != f"{NS}substitute":
            merged.append(c)
    return merged
