"""Command router. Every toolbar/menu dispatch lands in run_command, which
wraps the handler in the global error reporter (log + message box) — without
this, Python exceptions in UNO dispatch vanish silently.
"""
from __future__ import annotations

import traceback

from enlx import __version__, document, marks, prefs as prefs_mod, refresh
from enlx.log import get_logger

log = get_logger()

# library handles are cached per path so repeated searches reuse the snapshot
_LIBRARIES: dict[str, object] = {}


def run_command(ctx, frame, command: str) -> None:
    log.info("command: %s", command)
    try:
        handler = _HANDLERS.get(command)
        if handler is None:
            raise ValueError(f"Unknown command: {command!r}")
        handler(ctx, frame)
    except Exception:
        tb = traceback.format_exc()
        log.error("command %s failed:\n%s", command, tb)
        try:
            document.message_box(
                ctx, frame,
                f"EndNote CWYW error in {command}:\n\n{tb.splitlines()[-1]}\n\n"
                f"Details: ~/Library/Application Support/endnote-cwyw/enlx.log",
                box_type="errorbox")
        except Exception:
            log.error("could not show error box:\n%s", traceback.format_exc())


# ------------------------------------------------------------------ helpers

def _get_doc(ctx, frame):
    doc = document.current_doc(frame)
    if not document.is_writer_doc(doc):
        document.message_box(ctx, frame,
                             "EndNote CWYW only works in Writer documents.")
        return None
    return doc


def _get_prefs(ctx, frame, doc, create: bool = True) -> dict | None:
    """Read document prefs; on first use, prompt for them."""
    p = prefs_mod.read_prefs(doc)
    if p is not None and p.get("libraryPath") and p.get("styleId"):
        return p
    if not create:
        return p
    from enlx.dialogs import doc_prefs
    p = doc_prefs.show(ctx, frame, p or dict(prefs_mod.DEFAULTS))
    if p is None:
        return None
    prefs_mod.write_prefs(doc, p)
    return p


def _get_library(ctx, frame, prefs: dict):
    from enlx.backend.endnote_db import EndNoteLibrary, LibraryError
    path = prefs.get("libraryPath", "")
    try:
        lib = _LIBRARIES.get(path)
        if lib is None:
            lib = EndNoteLibrary.open(path)
            _LIBRARIES[path] = lib
        else:
            lib.refresh_snapshot()
        return lib
    except LibraryError as e:
        document.message_box(ctx, frame, f"Cannot open EndNote library:\n{e}",
                             box_type="errorbox")
        return None


def _warn_docx(ctx, frame, doc) -> None:
    try:
        url = doc.getURL() or ""
    except Exception:
        return
    if url.lower().endswith((".docx", ".doc")):
        document.message_box(
            ctx, frame,
            "This document is in Word format. EndNote citations are stored "
            "in a way Word format cannot fully preserve — please save the "
            "document as .odt while you work, and export to .docx only as "
            "a final copy.", box_type="warningbox")


# ------------------------------------------------------------------ commands

def _insert_citation(ctx, frame):
    doc = _get_doc(ctx, frame)
    if doc is None:
        return
    _warn_docx(ctx, frame, doc)
    p = _get_prefs(ctx, frame, doc)
    if p is None:
        return
    lib = _get_library(ctx, frame, p)
    if lib is None:
        return
    from enlx.dialogs import citation_picker
    cites = citation_picker.show(ctx, frame, lib)
    if not cites:
        return
    cluster = marks.make_cluster(cites, formatted="")
    # render this cluster on its own so the inserted text is correct
    # immediately; the follow-up refresh fixes cross-document concerns
    # (disambiguation, numbering, bibliography)
    styled = refresh.render_one(cites, p)
    document.insert_citation_mark(doc, cluster, styled)
    refresh.refresh(doc, p)


def _edit_citation(ctx, frame):
    doc = _get_doc(ctx, frame)
    if doc is None:
        return
    p = _get_prefs(ctx, frame, doc)
    if p is None:
        return
    mark = _mark_at_cursor(doc)
    if mark is None:
        document.message_box(ctx, frame,
                             "Place the cursor inside a citation first.")
        return
    payload = marks.parse(mark.getName())
    lib = _get_library(ctx, frame, p)
    if lib is None or payload is None:
        return
    from enlx.dialogs import citation_picker
    cites = citation_picker.show(ctx, frame, lib,
                                 initial=payload.get("citationItems"))
    if cites is None:
        return
    if not cites:
        # all items removed: drop the mark and its text
        anchor = mark.getAnchor()
        anchor.getText().removeTextContent(mark)
        anchor.setString("")
    else:
        payload["citationItems"] = cites
        payload["properties"] = {"formattedCitation": "", "plainCitation": ""}
        # re-create the mark with the new payload; refresh renders the text
        from enlx.csl_engine.output import StyledText
        document.rewrite_mark(doc, mark, payload,
                              StyledText.plain(anchor_text(mark) or "(…)"))
    refresh.refresh(doc, p)


def anchor_text(mark) -> str:
    try:
        return mark.getAnchor().getString()
    except Exception:
        return ""


def _mark_at_cursor(doc):
    """Find our ReferenceMark whose anchor contains the view cursor."""
    vc = document.view_cursor(doc)
    text = vc.getText()
    for mark in document.all_citation_marks(doc):
        anchor = mark.getAnchor()
        try:
            if anchor.getText() != text:
                continue
            if (text.compareRegionStarts(vc.getStart(), anchor) <= 0
                    and text.compareRegionEnds(vc.getEnd(), anchor) >= 0):
                return mark
        except Exception:
            continue
    return None


def _insert_bibliography(ctx, frame):
    doc = _get_doc(ctx, frame)
    if doc is None:
        return
    p = _get_prefs(ctx, frame, doc)
    if p is None:
        return
    if document.find_bibl_section(doc) is None:
        document.insert_bibl_section(doc)
    refresh.refresh(doc, p)


def _refresh(ctx, frame):
    doc = _get_doc(ctx, frame)
    if doc is None:
        return
    p = _get_prefs(ctx, frame, doc)
    if p is None:
        return
    stats = refresh.refresh(doc, p)
    log.info("refresh stats: %s", stats)


def _set_doc_prefs(ctx, frame):
    doc = _get_doc(ctx, frame)
    if doc is None:
        return
    from enlx.dialogs import doc_prefs
    current = prefs_mod.read_prefs(doc) or dict(prefs_mod.DEFAULTS)
    p = doc_prefs.show(ctx, frame, current)
    if p is None:
        return
    prefs_mod.write_prefs(doc, p)
    if document.all_citation_marks(doc):
        refresh.refresh(doc, p)


def _unlink_citations(ctx, frame):
    doc = _get_doc(ctx, frame)
    if doc is None:
        return
    # querybox with OK/Cancel (buttons=3 -> BUTTONS_OK_CANCEL + default OK)
    answer = document.message_box(
        ctx, frame,
        "Convert all EndNote citations and the bibliography to plain text?\n"
        "This removes the citation field codes (undo is available).",
        box_type="querybox", buttons=3)
    if answer != 1:
        return
    undo = doc.getUndoManager()
    undo.enterUndoContext("Unlink EndNote citations")
    try:
        n = document.unlink_all(doc)
    finally:
        undo.leaveUndoContext()
    document.message_box(ctx, frame, f"Unlinked {n} citation(s).")


def _record_id_from_item(item_id: str):
    """'EN:guid:123' -> 123 (or None)."""
    try:
        return int(item_id.split(":")[-1])
    except (ValueError, AttributeError):
        return None


def _open_in_endnote(ctx, frame):
    doc = _get_doc(ctx, frame)
    if doc is None:
        return
    p = prefs_mod.read_prefs(doc) or {}
    lib_path = p.get("libraryPath", "")
    from enlx.backend import applescript
    # if the cursor is inside a citation, gather its record numbers
    record_ids = []
    mark = _mark_at_cursor(doc)
    if mark is not None:
        payload = marks.parse(mark.getName())
        if payload:
            for ci in payload.get("citationItems", []):
                rid = _record_id_from_item(ci.get("id", ""))
                if rid is not None and rid >= 0:
                    record_ids.append(rid)
    try:
        if not lib_path:
            applescript.activate()
        elif record_ids:
            applescript.open_and_show(lib_path, record_ids)
        else:
            applescript.open_library(lib_path)
            applescript.activate()
    except applescript.EndNoteAppError as e:
        document.message_box(ctx, frame, f"Could not open EndNote:\n{e}",
                             box_type="warningbox")


_HANDLERS = {
    "InsertCitation": _insert_citation,
    "EditCitation": _edit_citation,
    "InsertBibliography": _insert_bibliography,
    "Refresh": _refresh,
    "SetDocPrefs": _set_doc_prefs,
    "UnlinkCitations": _unlink_citations,
    "OpenInEndNote": _open_in_endnote,
}
