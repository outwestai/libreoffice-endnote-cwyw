"""Refresh pipeline: re-render every citation cluster and the bibliography.

Whole-document operation because disambiguation and numbering are global.
Marks whose rendered text is unchanged are left untouched (the common case
after one edit), so refresh cost scales with changes, not document size.
"""
from __future__ import annotations

from enlx import document, marks
from enlx.formatter import Cite, Cluster, make_processor
from enlx.log import get_logger

log = get_logger()


def render_one(cites: list[dict], prefs: dict):
    """Render a single citation cluster in isolation (for immediate display
    on insert; the subsequent full refresh handles disambiguation etc.)."""
    from enlx.csl_engine.output import StyledText
    items = {ci["id"]: ci["itemData"] for ci in cites
             if ci.get("id") and ci.get("itemData")}
    cluster = Cluster(cites=[Cite(
        item_id=ci.get("id", ""),
        locator=ci.get("locator", ""),
        label=ci.get("label", "page"),
        prefix=ci.get("prefix", ""),
        suffix=ci.get("suffix", ""),
        suppress_author=bool(ci.get("suppress-author")),
    ) for ci in cites])
    proc = make_processor(prefs.get("styleId") or "apa",
                          prefs.get("locale", "en-US"))
    result = proc.process([cluster], items)
    return result.clusters[0] if result.clusters else StyledText.plain("(?)")


def refresh(doc, prefs: dict) -> dict:
    """Returns {"clusters": n, "changed": n, "bibliography": bool}."""
    mark_objs = document.all_citation_marks(doc)
    clusters: list[Cluster] = []
    payloads: list[dict] = []
    items: dict[str, dict] = {}

    for m in mark_objs:
        payload = marks.parse(m.getName())
        if payload is None:
            continue
        cites = []
        for ci in payload.get("citationItems", []):
            iid = ci.get("id", "")
            if ci.get("itemData"):
                items[iid] = ci["itemData"]
            cites.append(Cite(
                item_id=iid,
                locator=ci.get("locator", ""),
                label=ci.get("label", "page"),
                prefix=ci.get("prefix", ""),
                suffix=ci.get("suffix", ""),
                suppress_author=bool(ci.get("suppress-author")),
            ))
        clusters.append(Cluster(cites=cites, id=payload.get("citationID", "")))
        payloads.append(payload)

    if not clusters:
        # still clear the bibliography if one exists
        document.rewrite_bibliography(doc, [], hanging_indent=False)
        return {"clusters": 0, "changed": 0, "bibliography": False}

    proc = make_processor(prefs.get("styleId") or "apa",
                          prefs.get("locale", "en-US"))
    result = proc.process(clusters, items)

    changed = 0
    undo = doc.getUndoManager()
    undo.enterUndoContext("Refresh EndNote citations")
    try:
        doc.lockControllers()
        try:
            # collect-then-mutate: mark_objs/styled pairs are fixed before
            # any text changes; rewrite invalidates nothing we still need
            # because each mark is handled exactly once
            for m, payload, styled in zip(mark_objs, payloads, result.clusters):
                new_text = styled.to_plain()
                if payload.get("properties", {}).get("formattedCitation") == \
                        new_text and m.getAnchor().getString() == new_text:
                    continue
                payload.setdefault("properties", {})
                payload["properties"]["formattedCitation"] = new_text
                payload["properties"]["plainCitation"] = new_text
                document.rewrite_mark(doc, m, payload, styled)
                changed += 1

            has_bibl = document.find_bibl_section(doc) is not None
            if has_bibl:
                document.rewrite_bibliography(
                    doc, [e.text for e in result.bibliography],
                    hanging_indent=result.hanging_indent)
        finally:
            doc.unlockControllers()
    finally:
        undo.leaveUndoContext()

    log.info("refresh: %d clusters, %d rewritten, bibliography=%s",
             len(clusters), changed, has_bibl)
    return {"clusters": len(clusters), "changed": changed,
            "bibliography": has_bibl}
