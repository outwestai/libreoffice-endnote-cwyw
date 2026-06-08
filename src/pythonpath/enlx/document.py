"""Writer document facade — the only module (besides dialogs/refresh) that
talks to UNO text APIs. Keeps the rest of the code mockable.
"""
from __future__ import annotations

from enlx import marks
from enlx.log import get_logger
from enlx.csl_engine.output import StyledText

log = get_logger()


def current_doc(frame):
    return frame.getController().getModel() if frame else None


def is_writer_doc(doc) -> bool:
    return doc is not None and hasattr(doc, "getReferenceMarks")


def view_cursor(doc):
    return doc.getCurrentController().getViewCursor()


# ---------------------------------------------------------------- marks

def insert_citation_mark(doc, cluster: dict, styled: StyledText) -> None:
    """Insert a new citation ReferenceMark at the view cursor."""
    vc = view_cursor(doc)
    text = vc.getText()
    cursor = text.createTextCursorByRange(vc.getEnd())
    _write_mark(doc, text, cursor, marks.encode(cluster), styled)


def rewrite_mark(doc, mark, cluster: dict, styled: StyledText) -> None:
    """Replace an existing mark's text and payload (remove-and-recreate:
    the only technique that reliably keeps a mark wrapping new text)."""
    anchor = mark.getAnchor()
    text = anchor.getText()
    # Explicitly span the whole marked range. createTextCursorByRange(anchor)
    # can yield a cursor collapsed at the anchor's end for a ReferenceMark,
    # which would make the rewrite append after the old text instead of
    # replacing it.
    cursor = text.createTextCursorByRange(anchor.getStart())
    cursor.gotoRange(anchor.getEnd(), True)
    # removing the mark leaves its (still-selected) text in place
    text.removeTextContent(mark)
    _write_mark(doc, text, cursor, marks.encode(cluster), styled)


def _write_mark(doc, text, cursor, name: str, styled: StyledText) -> None:
    insert_styled(text, cursor, styled, overwrite=True)
    mark = doc.createInstance("com.sun.star.text.ReferenceMark")
    mark.setName(name)
    # absorb=True so the mark wraps the selected (just-inserted) text
    text.insertTextContent(cursor, mark, True)


def insert_styled(text, cursor, styled: StyledText, overwrite: bool) -> None:
    """Write StyledText runs at the cursor; on return the cursor selects the
    inserted content (so a caller can wrap it in a ReferenceMark via
    insertTextContent absorb=True). With overwrite=True the cursor's current
    selection is replaced first.

    Selection is rebuilt by character count (goLeft) rather than by
    remembered range objects: an insertion-point range can drift in ways that
    leave the rebuilt selection collapsed, which previously caused citations
    to duplicate instead of replace.
    """
    if overwrite and not cursor.isCollapsed():
        cursor.setString("")
    cursor.collapseToEnd()
    total = 0
    for span in styled.spans:
        if not span.text:
            continue
        _apply_attrs(cursor, span.attrs)
        text.insertString(cursor, span.text, False)
        total += len(span.text)
    _apply_attrs(cursor, None)
    # cursor is collapsed at the end of the inserted text; extend left over
    # exactly what we inserted
    if total:
        cursor.goLeft(total, True)


def _apply_attrs(cursor, attrs) -> None:
    from com.sun.star.awt.FontSlant import ITALIC, NONE as SLANT_NONE
    if attrs is None:
        cursor.setPropertyValue("CharPosture", SLANT_NONE)
        cursor.setPropertyValue("CharWeight", 100.0)
        cursor.setPropertyValue("CharEscapement", 0)
        cursor.setPropertyValue("CharEscapementHeight", 100)
        return
    cursor.setPropertyValue("CharPosture", ITALIC if attrs.italic else SLANT_NONE)
    cursor.setPropertyValue("CharWeight", 150.0 if attrs.bold else 100.0)
    if attrs.sup:
        cursor.setPropertyValue("CharEscapement", 33)
        cursor.setPropertyValue("CharEscapementHeight", 58)
    elif attrs.sub:
        cursor.setPropertyValue("CharEscapement", -33)
        cursor.setPropertyValue("CharEscapementHeight", 58)
    else:
        cursor.setPropertyValue("CharEscapement", 0)
        cursor.setPropertyValue("CharEscapementHeight", 100)


def all_citation_marks(doc) -> list:
    """Our ReferenceMarks, in document order (footnote marks interleaved at
    their footnote's anchor position in the body)."""
    container = doc.getReferenceMarks()
    ours = [container.getByName(name)
            for name in container.getElementNames() if marks.is_ours(name)]
    ours.sort(key=_MarkKey(doc))
    return ours


def _same_text(a, b) -> bool:
    try:
        return a == b
    except Exception:
        return False


class _MarkKey:
    """functools-style comparator: orders marks by document position using
    XTextRangeCompare, interleaving footnote marks at their anchors."""

    def __init__(self, doc):
        self.doc = doc
        self.body = doc.getText()

    def __call__(self, mark):
        return _CmpWrapper(self, mark)


class _CmpWrapper:
    def __init__(self, key: _MarkKey, mark):
        self.key = key
        self.mark = mark
        self.body_range, self.inner_range = self._anchors()

    def _anchors(self):
        anchor = self.mark.getAnchor()
        text = anchor.getText()
        body = self.key.body
        if _same_text(text, body):
            return anchor, None
        # mark lives in a footnote/endnote/frame: order by the note's anchor
        try:
            outer = text.getAnchor()
            return outer, anchor
        except Exception:
            return anchor, None

    def __lt__(self, other: "_CmpWrapper") -> bool:
        body = self.key.body
        a, b = self.body_range, other.body_range
        try:
            cmp = body.compareRegionStarts(a, b)
        except Exception:
            # ranges in different texts that we can't compare: stable order
            return False
        if cmp > 0:
            return True       # a starts before b
        if cmp < 0:
            return False
        # same body anchor (two marks in one footnote): compare inside
        if self.inner_range is not None and other.inner_range is not None:
            try:
                inner_text = self.inner_range.getText()
                return inner_text.compareRegionStarts(
                    self.inner_range, other.inner_range) > 0
            except Exception:
                return False
        return False


# ---------------------------------------------------------------- bibliography

def find_bibl_section(doc):
    sections = doc.getTextSections()
    for name in sections.getElementNames():
        if marks.is_bibl(name):
            return sections.getByName(name)
    return None


def insert_bibl_section(doc) -> None:
    """Create the bibliography section at the view cursor."""
    vc = view_cursor(doc)
    text = vc.getText()
    cursor = text.createTextCursorByRange(vc.getEnd())
    text.insertControlCharacter(
        cursor, _PARAGRAPH_BREAK(), False)
    section = doc.createInstance("com.sun.star.text.TextSection")
    section.setName(marks.encode_bibl({}))
    text.insertTextContent(cursor, section, False)


def rewrite_bibliography(doc, entries: list[StyledText],
                         hanging_indent: bool) -> None:
    section = find_bibl_section(doc)
    if section is None:
        return
    anchor = section.getAnchor()
    text = anchor.getText()
    cursor = text.createTextCursorByRange(anchor)
    # wipe current section content
    cursor.setString("")
    first = True
    for entry in entries:
        if not first:
            text.insertControlCharacter(cursor, _PARAGRAPH_BREAK(), False)
            cursor.collapseToEnd()
        first = False
        insert_styled(text, cursor, entry, overwrite=False)
        cursor.collapseToEnd()
        _style_bib_paragraph(cursor, hanging_indent)


def _style_bib_paragraph(cursor, hanging_indent: bool) -> None:
    try:
        if hanging_indent:
            cursor.setPropertyValue("ParaFirstLineIndent", -1270)  # -0.5"
            cursor.setPropertyValue("ParaLeftMargin", 1270)
        else:
            cursor.setPropertyValue("ParaFirstLineIndent", 0)
            cursor.setPropertyValue("ParaLeftMargin", 0)
    except Exception:
        pass


def _PARAGRAPH_BREAK():
    from com.sun.star.text.ControlCharacter import PARAGRAPH_BREAK
    return PARAGRAPH_BREAK


# ---------------------------------------------------------------- misc

def unlink_all(doc) -> int:
    """Remove all our marks (text stays) and dissolve the bibliography
    section. Returns number of unlinked citations."""
    count = 0
    for mark in all_citation_marks(doc):
        anchor = mark.getAnchor()
        anchor.getText().removeTextContent(mark)
        count += 1
    section = find_bibl_section(doc)
    if section is not None:
        anchor = section.getAnchor()
        anchor.getText().removeTextContent(section)
    from enlx.prefs import PREF_PREFIX
    container = doc.getDocumentProperties().getUserDefinedProperties()
    for p in list(container.getPropertySetInfo().getProperties()):
        if p.Name.startswith(PREF_PREFIX):
            container.removeProperty(p.Name)
    return count


def message_box(ctx, frame, message: str, title: str = "EndNote CWYW",
                box_type: str = "infobox", buttons: int = 1) -> int:
    import uno
    toolkit = ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.awt.Toolkit", ctx)
    parent = frame.getContainerWindow() if frame else None
    mapping = {"infobox": "INFOBOX", "errorbox": "ERRORBOX",
               "warningbox": "WARNINGBOX", "querybox": "QUERYBOX"}
    box = toolkit.createMessageBox(
        parent, uno.Enum("com.sun.star.awt.MessageBoxType", mapping[box_type]),
        buttons, title, message)
    return box.execute()
