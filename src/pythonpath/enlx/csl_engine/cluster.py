"""Document-level citation processing.

Disambiguation and numbering are whole-document properties, so the cluster
layer takes ALL citation clusters in document order plus the item metadata,
and returns rendered text for every cluster and the bibliography.

Implemented (matching what the bundled styles need):
- citation-number assignment by first appearance (numeric styles)
- collapse="citation-number": [1, 2, 3] -> [1-3]
- disambiguate-add-names: widen et-al until cites differ
- disambiguate-add-givenname: expand initials when family names collide
- disambiguate-add-year-suffix: 2019a/2019b by bibliography order
- the cs:choose disambiguate="true" retry pass
- position first/subsequent/ibid/ibid-with-locator
- cite prefix/suffix/locator, suppress-author
"""
from __future__ import annotations

from dataclasses import dataclass, field

from enlx.csl_engine.locale import Locale
from enlx.csl_engine.output import Span, StyledText
from enlx.csl_engine.render import Cite, Renderer, RenderState
from enlx.csl_engine.style import Style


@dataclass
class Cluster:
    cites: list[Cite]
    id: str = ""


@dataclass
class BibEntry:
    item_id: str
    text: StyledText
    citation_number: int = 0


@dataclass
class ProcessResult:
    clusters: list[StyledText]
    bibliography: list[BibEntry]
    # layout hints for the document layer
    hanging_indent: bool = False
    second_field_align: bool = False
    entry_spacing: int = 1
    line_spacing: int = 1


class CitationProcessor:
    def __init__(self, style: Style, locale: Locale):
        self.style = style
        self.locale = locale
        self.renderer = Renderer(style, locale)

    def process(self, clusters: list[Cluster],
                items: dict[str, dict]) -> ProcessResult:
        cited_order: list[str] = []
        for cl in clusters:
            for c in cl.cites:
                if c.item_id in items and c.item_id not in cited_order:
                    cited_order.append(c.item_id)

        states = {iid: RenderState() for iid in cited_order}
        for i, iid in enumerate(cited_order):
            states[iid].citation_number = i + 1

        bib_order = self._bibliography_order(cited_order, items, states)
        if not self.style.is_numeric:
            self._disambiguate(cited_order, items, states, bib_order)

        # citation-level cs:sort orders cites within each cluster (APA etc.)
        cit_keys = self.style.citation.sort_keys
        if cit_keys:
            for cl in clusters:
                decorated = []
                for c in cl.cites:
                    if c.item_id in items:
                        vals = self.renderer.sort_key_values(
                            items[c.item_id], cit_keys, states[c.item_id])
                        # year-suffix breaks same-author same-year ties
                        vals.append(states[c.item_id].year_suffix)
                        decorated.append((_SortVals(vals), 0, c))
                    else:
                        decorated.append((_SortVals([]), 1, c))
                decorated.sort(key=lambda t: (t[1],))
                decorated.sort(key=lambda t: t[0])
                cl.cites = [c for _, _, c in decorated]

        rendered_clusters = [self._render_cluster(cl, items, states, seen=set())
                             for cl in self._with_positions(clusters)]

        bib = self.style.bibliography
        entries = []
        if bib.el is not None:
            for iid in bib_order:
                entries.append(BibEntry(
                    iid,
                    self.renderer.render_bibliography_item(items[iid], states[iid]),
                    states[iid].citation_number))
        return ProcessResult(
            clusters=rendered_clusters,
            bibliography=entries,
            hanging_indent=bib.flag("hanging-indent"),
            second_field_align=bool(bib.opt("second-field-align")),
            entry_spacing=bib.int_opt("entry-spacing", 1),
            line_spacing=bib.int_opt("line-spacing", 1),
        )

    # ---------------------------------------------------------------- bib order

    def _bibliography_order(self, cited: list[str], items: dict,
                            states: dict) -> list[str]:
        keys = self.style.bibliography.sort_keys if self.style.bibliography.el \
            is not None else []
        if not keys:
            return list(cited)
        decorated = []
        for iid in cited:
            vals = self.renderer.sort_key_values(items[iid], keys, states[iid])
            decorated.append((_SortVals(vals), iid))
        decorated.sort(key=lambda t: t[0])
        return [iid for _, iid in decorated]

    # ---------------------------------------------------------------- positions

    def _with_positions(self, clusters: list[Cluster]) -> list[Cluster]:
        seen: set[str] = set()
        prev_single: str | None = None
        out = []
        for cl in clusters:
            for c in cl.cites:
                if c.item_id not in seen:
                    c._position = "first"        # type: ignore[attr-defined]
                    seen.add(c.item_id)
                elif (prev_single == c.item_id and len(cl.cites) == 1):
                    c._position = ("ibid-with-locator" if c.locator
                                   else "ibid")  # type: ignore[attr-defined]
                else:
                    c._position = "subsequent"   # type: ignore[attr-defined]
            prev_single = cl.cites[0].item_id if len(cl.cites) == 1 else None
            out.append(cl)
        return out

    # ---------------------------------------------------------------- clusters

    def _render_cluster(self, cluster: Cluster, items: dict,
                        states: dict, seen: set) -> StyledText:
        layout = self.style.citation.layout
        if layout is None:
            return StyledText.plain("")
        delim = layout.get("delimiter", "; ")

        if self.style.is_numeric and \
                self.style.citation.opt("collapse") == "citation-number":
            return self._render_numeric_collapsed(cluster, items, states, layout)

        rendered: list[tuple[Cite, StyledText, str | None]] = []
        for c in cluster.cites:
            item = items.get(c.item_id)
            if item is None:
                rendered.append((c, StyledText.plain("[missing reference]"), None))
                continue
            state = states[c.item_id]
            state.position = getattr(c, "_position", "first")
            txt = self.renderer.render_citation_item(item, c, state)
            author_key = None
            if (self.style.citation.opt("collapse") == "year"
                    and not c.prefix and not c.suffix
                    and not c.suppress_author):
                from dataclasses import replace as _replace
                sup = self.renderer.render_citation_item(
                    item, _replace(c, suppress_author=True), state)
                full_p, sup_p = txt.to_plain(), sup.to_plain()
                if sup_p and full_p.endswith(sup_p) and full_p != sup_p:
                    author_key = (full_p[:-len(sup_p)], sup)
            txt = txt.wrap(c.prefix + (" " if c.prefix and not
                           c.prefix.endswith(" ") else ""),
                           ((" " if c.suffix and not c.suffix.startswith((" ", ","))
                             else "") + c.suffix) if c.suffix else "")
            rendered.append((c, txt, author_key))

        # collapse="year": consecutive same-author cites lose repeated names
        # "(Smith, 2019, 2021; Jones, 2020)"
        parts: list[StyledText] = []
        group_delim = self.style.citation.opt("cite-group-delimiter", ", ")
        prev_key = None
        for c, txt, akey in rendered:
            key = akey[0] if akey else None
            if key is not None and key == prev_key and parts:
                parts[-1] = StyledText.join([parts[-1], akey[1]], group_delim)
            else:
                parts.append(txt)
            prev_key = key
        out = StyledText.join(parts, delim)
        return self._layout_affixes(out, layout)

    def _render_numeric_collapsed(self, cluster: Cluster, items: dict,
                                  states: dict, layout) -> StyledText:
        nums = []
        for c in cluster.cites:
            if c.item_id in items:
                nums.append(states[c.item_id].citation_number)
        nums.sort()
        groups: list[list[int]] = []
        for n in nums:
            if groups and n == groups[-1][-1] + 1:
                groups[-1].append(n)
            else:
                groups.append([n])
        # render a representative cite per group through the layout so any
        # affixes/superscript formatting in the style apply
        delim = layout.get("delimiter", ", ")
        parts = []
        for g in groups:
            if len(g) >= 3:
                # render first and last cites fully so per-cite affixes
                # (e.g. IEEE-style brackets) survive: "[1]–[3]"
                parts.append(StyledText.join(
                    [self._number_cite(g[0], cluster, items, states),
                     self._number_cite(g[-1], cluster, items, states)], "–"))
            else:
                for n in g:
                    parts.append(self._number_cite(n, cluster, items, states))
        out = StyledText.join(parts, delim)
        return self._layout_affixes(out, layout)

    def _number_cite(self, num: int, cluster: Cluster, items: dict,
                     states: dict) -> StyledText:
        # find the cite whose item has this citation-number
        cite = next(c for c in cluster.cites
                    if c.item_id in items
                    and states[c.item_id].citation_number == num)
        item = items[cite.item_id]
        state = states[cite.item_id]
        state.position = getattr(cite, "_position", "first")
        return self.renderer.render_citation_item(item, cite, state)

    def _layout_affixes(self, out: StyledText, layout) -> StyledText:
        out = out.wrap(layout.get("prefix", ""), layout.get("suffix", ""))
        return out.with_format(
            italic=layout.get("font-style") == "italic",
            bold=layout.get("font-weight") == "bold",
            sup=layout.get("vertical-align") == "sup")

    # ------------------------------------------------------------ disambiguation

    def _test_cite(self, iid: str, items: dict, states: dict) -> str:
        state = states[iid]
        state.position = "first"
        return self.renderer.render_citation_item(
            items[iid], Cite(iid), state).to_plain()

    def _disambiguate(self, cited: list[str], items: dict, states: dict,
                      bib_order: list[str]) -> None:
        cit = self.style.citation
        add_names = cit.flag("disambiguate-add-names")
        add_given = cit.flag("disambiguate-add-givenname")
        add_suffix = cit.flag("disambiguate-add-year-suffix")
        if not (add_names or add_given or add_suffix):
            return

        def groups() -> list[list[str]]:
            by_text: dict[str, list[str]] = {}
            for iid in cited:
                by_text.setdefault(self._test_cite(iid, items, states), []).append(iid)
            return [g for g in by_text.values() if len(g) > 1]

        if add_names:
            for group in groups():
                max_names = max(len(items[i].get("author") or []) for i in group)
                for n in range(2, max_names + 1):
                    for iid in group:
                        states[iid].add_names = n
                    texts = {self._test_cite(i, items, states) for i in group}
                    if len(texts) == len(group):
                        break
                else:
                    for iid in group:    # didn't help: revert
                        states[iid].add_names = 0

        if add_given:
            for group in groups():
                for iid in group:
                    states[iid].expand_given = True
                texts = {self._test_cite(i, items, states) for i in group}
                if len(texts) != len(group):
                    for iid in group:
                        states[iid].expand_given = False

        # cs:choose disambiguate="true" retry
        for group in groups():
            for iid in group:
                states[iid].disambiguate = True
            texts = {self._test_cite(i, items, states) for i in group}
            if len(texts) != len(group):
                for iid in group:
                    states[iid].disambiguate = False

        if add_suffix:
            for group in groups():
                ordered = [i for i in bib_order if i in group]
                for k, iid in enumerate(ordered):
                    states[iid].year_suffix = _suffix_letters(k)


def _suffix_letters(k: int) -> str:
    out = ""
    k += 1
    while k:
        k, rem = divmod(k - 1, 26)
        out = chr(ord("a") + rem) + out
    return out


class _SortVals:
    """Tuple-ish comparison tolerant of mixed types (str vs int)."""

    def __init__(self, vals):
        self.vals = vals

    def __lt__(self, other):
        for a, b in zip(self.vals, other.vals):
            try:
                if a < b:
                    return True
                if b < a:
                    return False
            except TypeError:
                sa, sb = str(a), str(b)
                if sa < sb:
                    return True
                if sb < sa:
                    return False
        return len(self.vals) < len(other.vals)
