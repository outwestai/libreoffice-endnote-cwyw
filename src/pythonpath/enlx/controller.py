"""Command router. Every toolbar/menu dispatch lands in run_command, which
wraps the handler in the global error reporter (log + message box) — without
this, Python exceptions in UNO dispatch vanish silently.
"""
import traceback

from enlx import __version__
from enlx.log import get_logger


def run_command(ctx, frame, command: str) -> None:
    log = get_logger()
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
            _message_box(ctx, frame,
                         f"EndNote CWYW error in {command}:\n\n{tb.splitlines()[-1]}\n\n"
                         f"Details logged to the enlx.log file.",
                         title="EndNote CWYW", box_type="errorbox")
        except Exception:
            log.error("could not show error box:\n%s", traceback.format_exc())


def _message_box(ctx, frame, message: str, title: str = "EndNote CWYW",
                 box_type: str = "infobox") -> None:
    toolkit = ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.awt.Toolkit", ctx)
    parent = frame.getContainerWindow() if frame else None
    box = toolkit.createMessageBox(parent, _box_enum(box_type), 1, title, message)
    box.execute()


def _box_enum(name: str):
    import uno
    mapping = {
        "infobox": "INFOBOX",
        "errorbox": "ERRORBOX",
        "warningbox": "WARNINGBOX",
        "querybox": "QUERYBOX",
    }
    return uno.Enum("com.sun.star.awt.MessageBoxType", mapping[name])


# --- command handlers (stubs for M0.2; replaced milestone by milestone) ---

def _insert_citation(ctx, frame):
    _message_box(ctx, frame,
                 f"Insert Citation — extension wiring works! (enlx {__version__})")


def _edit_citation(ctx, frame):
    _message_box(ctx, frame, "Edit Citation — not implemented yet.")


def _insert_bibliography(ctx, frame):
    _message_box(ctx, frame, "Insert Bibliography — not implemented yet.")


def _refresh(ctx, frame):
    _message_box(ctx, frame, "Refresh — not implemented yet.")


def _set_doc_prefs(ctx, frame):
    _message_box(ctx, frame, "Document Preferences — not implemented yet.")


def _unlink_citations(ctx, frame):
    _message_box(ctx, frame, "Unlink Citations — not implemented yet.")


_HANDLERS = {
    "InsertCitation": _insert_citation,
    "EditCitation": _edit_citation,
    "InsertBibliography": _insert_bibliography,
    "Refresh": _refresh,
    "SetDocPrefs": _set_doc_prefs,
    "UnlinkCitations": _unlink_citations,
}
