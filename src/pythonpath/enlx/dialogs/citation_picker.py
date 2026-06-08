"""Citation picker: search-as-you-type over the EndNote library, build a
multi-item citation cluster with per-item locator/prefix/suffix options."""
from __future__ import annotations

from enlx.backend.csl_mapper import split_lines, to_csl
from enlx.dialogs.common import (ActionListener, ItemListener, TextListener,
                                 add_control, create_dialog, run_dialog)
from enlx.log import get_logger

log = get_logger()

MAX_RESULTS = 50          # cap when actively searching
BROWSE_LIMIT = 2000       # cap when browsing the whole library (empty box)


def _display(rec: dict) -> str:
    authors = split_lines(rec.get("author"))
    first = authors[0].split(",")[0].strip() if authors else "(no author)"
    if len(authors) > 1:
        first += " et al."
    year = (rec.get("year") or "n.d.").strip()
    title = (rec.get("title") or "(no title)").strip()
    if len(title) > 70:
        title = title[:67] + "…"
    return f"{first} ({year}) {title}"


class _State:
    """Mutable dialog state: search results and the cluster being built."""

    def __init__(self, library):
        self.library = library
        self.results: list[dict] = []          # records shown on the left
        self.selected: list[dict] = []         # cluster entries:
        # {"record": rec, "locator": "", "label": "page",
        #  "prefix": "", "suffix": "", "suppress": False}
        self.current_pos: int = -1             # selection in right list


def show(ctx, frame, library, initial: list[dict] | None = None
         ) -> list[dict] | None:
    """Returns the cluster as a list of citationItem dicts (with itemData),
    or None on cancel.

    initial: existing citationItems when editing a citation.
    """
    state = _State(library)
    dlg = create_dialog(ctx, "EndNote CWYW — Insert Citation", 340, 220)

    add_control(dlg, "label", "lblSearch", 10, 6, 80, 10, Label="Search:")
    edit_search = add_control(dlg, "edit", "edtSearch", 10, 17, 320, 13)

    add_control(dlg, "label", "lblRes", 10, 36, 130, 9, Label="Matches:")
    lst_results = add_control(dlg, "list", "lstResults", 10, 46, 140, 100,
                              MultiSelection=True)
    btn_add = add_control(dlg, "button", "btnAdd", 155, 80, 30, 13,
                          Label="Add →")
    btn_remove = add_control(dlg, "button", "btnRemove", 155, 98, 30, 13,
                             Label="← Del")
    add_control(dlg, "label", "lblSel", 190, 36, 140, 9, Label="Citation:")
    lst_selected = add_control(dlg, "list", "lstSelected", 190, 46, 140, 100,
                               MultiSelection=False)

    add_control(dlg, "label", "lblPages", 10, 154, 40, 10, Label="Pages:")
    edit_pages = add_control(dlg, "edit", "edtPages", 50, 152, 60, 12)
    add_control(dlg, "label", "lblPrefix", 120, 154, 40, 10, Label="Prefix:")
    edit_prefix = add_control(dlg, "edit", "edtPrefix", 155, 152, 60, 12)
    add_control(dlg, "label", "lblSuffix", 222, 154, 40, 10, Label="Suffix:")
    edit_suffix = add_control(dlg, "edit", "edtSuffix", 255, 152, 60, 12)
    chk_suppress = add_control(dlg, "check", "chkSuppress", 10, 170, 150, 10,
                               Label="Suppress author (year only)")

    add_control(dlg, "button", "btnOK", 220, 196, 50, 14, Label="Insert",
                DefaultButton=True, PushButtonType=1)
    add_control(dlg, "button", "btnCancel", 278, 196, 52, 14, Label="Cancel",
                PushButtonType=2)

    # ---------------------------------------------------------------- logic

    def refresh_results(query: str):
        # empty box -> browse the whole library; otherwise search
        limit = MAX_RESULTS if query.strip() else BROWSE_LIMIT
        state.results = state.library.search(query, limit=limit)
        lst_results.getModel().StringItemList = tuple(
            _display(r) for r in state.results)

    def refresh_selected(keep_pos: int | None = None):
        lst_selected.getModel().StringItemList = tuple(
            _display(e["record"]) for e in state.selected)
        if keep_pos is not None and 0 <= keep_pos < len(state.selected):
            lst_selected.selectItemPos(keep_pos, True)

    def save_current_fields():
        if 0 <= state.current_pos < len(state.selected):
            e = state.selected[state.current_pos]
            e["locator"] = edit_pages.getText().strip()
            e["prefix"] = edit_prefix.getText()
            e["suffix"] = edit_suffix.getText()
            e["suppress"] = bool(chk_suppress.getState())

    def load_fields(pos: int):
        if 0 <= pos < len(state.selected):
            e = state.selected[pos]
            edit_pages.setText(e["locator"])
            edit_prefix.setText(e["prefix"])
            edit_suffix.setText(e["suffix"])
            chk_suppress.setState(1 if e["suppress"] else 0)
        state.current_pos = pos

    def on_search(_e):
        # synchronous, main-thread: SQLite search is single-digit ms
        refresh_results(edit_search.getText())

    def on_add(_e):
        save_current_fields()
        existing = {e["record"]["id"] for e in state.selected}
        for pos in lst_results.getSelectedItemsPos():
            rec = state.results[pos]
            if rec["id"] not in existing:
                state.selected.append({"record": rec, "locator": "",
                                       "label": "page", "prefix": "",
                                       "suffix": "", "suppress": False})
        refresh_selected(len(state.selected) - 1)
        load_fields(len(state.selected) - 1)

    def on_remove(_e):
        pos = lst_selected.getSelectedItemPos()
        if 0 <= pos < len(state.selected):
            state.selected.pop(pos)
            state.current_pos = -1
            refresh_selected(min(pos, len(state.selected) - 1))
            load_fields(min(pos, len(state.selected) - 1))

    def on_select(_e):
        save_current_fields()
        load_fields(lst_selected.getSelectedItemPos())

    edit_search.addTextListener(TextListener(on_search))
    btn_add.addActionListener(ActionListener(on_add))
    btn_remove.addActionListener(ActionListener(on_remove))
    lst_selected.addItemListener(ItemListener(on_select))

    # double-click on a result adds it
    lst_results.addActionListener(ActionListener(on_add))

    # populate the results list immediately so the library is browsable
    refresh_results("")

    if initial:
        guid = library.library_guid
        for ci in initial:
            rid = _record_id(ci.get("id", ""))
            rec = library.get(rid) if rid is not None else None
            if rec is None and ci.get("itemData"):
                # library lacks this record (traveling item): synthesize
                rec = {"id": rid if rid is not None else -1,
                       "author": "", "year": "", "title":
                       ci["itemData"].get("title", "(unknown)")}
            if rec is not None:
                state.selected.append({
                    "record": rec,
                    "locator": ci.get("locator", ""),
                    "label": ci.get("label", "page"),
                    "prefix": ci.get("prefix", ""),
                    "suffix": ci.get("suffix", ""),
                    "suppress": bool(ci.get("suppress-author")),
                    "itemData": ci.get("itemData"),
                })
        refresh_selected(0)
        load_fields(0)

    if run_dialog(ctx, dlg) != 1:
        return None
    save_current_fields()
    if not state.selected:
        return None

    guid = library.library_guid
    out = []
    for e in state.selected:
        item_data = e.get("itemData")
        if e["record"].get("reference_type") is not None:
            item_data = to_csl(e["record"], guid)
        ci = {"id": item_data["id"] if item_data else "",
              "itemData": item_data}
        if e["locator"]:
            ci["locator"] = e["locator"]
            ci["label"] = e.get("label", "page")
        if e["prefix"]:
            ci["prefix"] = e["prefix"]
        if e["suffix"]:
            ci["suffix"] = e["suffix"]
        if e["suppress"]:
            ci["suppress-author"] = True
        out.append(ci)
    return out


def _record_id(item_id: str) -> int | None:
    """'EN:guid:123' -> 123"""
    parts = item_id.split(":")
    try:
        return int(parts[-1])
    except (ValueError, IndexError):
        return None
