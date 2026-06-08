"""Document Preferences dialog: EndNote library path + citation style."""
from __future__ import annotations

from pathlib import Path

from enlx.dialogs.common import (ActionListener, add_control, create_dialog,
                                 execute_dialog, prepare_dialog)
from enlx.formatter import available_styles
from enlx.log import get_logger

log = get_logger()


def show(ctx, frame, prefs: dict) -> dict | None:
    """Returns updated prefs, or None on cancel."""
    styles = available_styles()
    dlg = create_dialog(ctx, "EndNote CWYW — Document Preferences", 280, 150)

    add_control(dlg, "label", "lblLib", 10, 8, 260, 10,
                Label="EndNote library (.enl / .enlp / .Data folder):")
    edit_lib = add_control(dlg, "edit", "edtLib", 10, 20, 215, 14,
                           Text=prefs.get("libraryPath", ""))
    btn_browse = add_control(dlg, "button", "btnBrowse", 230, 20, 40, 14,
                             Label="Browse…")

    add_control(dlg, "label", "lblStyle", 10, 42, 260, 10,
                Label="Citation style:")
    lst_style = add_control(dlg, "list", "lstStyle", 10, 54, 260, 64,
                            Dropdown=False)
    titles = tuple(s["title"] for s in styles)
    lst_style.getModel().StringItemList = titles
    current = prefs.get("styleId", "")
    sel = 0
    for i, s in enumerate(styles):
        if current and (s["id"] == current or Path(s["path"]).stem == current):
            sel = i
            break
    lst_style.selectItemPos(sel, True)

    add_control(dlg, "button", "btnOK", 160, 128, 50, 14,
                Label="OK", DefaultButton=True, PushButtonType=1)
    add_control(dlg, "button", "btnCancel", 218, 128, 52, 14,
                Label="Cancel", PushButtonType=2)

    def browse(_event):
        # listener exceptions vanish silently — surface them
        try:
            path = _pick_library(ctx)
            if path:
                edit_lib.setText(path)
        except Exception:
            from enlx.document import message_box
            import traceback
            log.error("browse failed:\n%s", traceback.format_exc())
            message_box(ctx, frame,
                        "Could not open the file chooser. Type or paste the "
                        "library path into the field instead.",
                        box_type="warningbox")

    btn_browse.addActionListener(ActionListener(browse))

    prepare_dialog(ctx, dlg)
    try:
        while True:
            if execute_dialog(dlg) != 1:
                return None
            lib_path = edit_lib.getText().strip()
            if lib_path:
                break
            from enlx.document import message_box
            message_box(ctx, frame,
                        "Please choose your EndNote library (the .enl file, "
                        ".enlp package, or .Data folder) — or paste its path "
                        "into the field.", box_type="warningbox")
    finally:
        dlg.dispose()

    pos = lst_style.getSelectedItemPos()
    chosen = styles[pos] if 0 <= pos < len(styles) else styles[0]
    out = dict(prefs)
    out["libraryPath"] = lib_path
    out["styleId"] = Path(chosen["path"]).stem
    return out


def _pick_library(ctx) -> str | None:
    import uno
    from com.sun.star.ui.dialogs.TemplateDescription import FILEOPEN_SIMPLE
    # OfficeFilePicker = LibreOffice's in-process dialog. The native macOS
    # NSOpenPanel (plain FilePicker service) can hang the soffice process
    # ("Open and Save Panel Service not responding"), and it also hides
    # .enlp/.enlx packages. The office dialog has neither problem, but it
    # MUST be initialized with a template or it returns no selection.
    picker = ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.ui.dialogs.OfficeFilePicker", ctx)
    picker.initialize((FILEOPEN_SIMPLE,))
    picker.setTitle("Select EndNote Library")
    picker.appendFilter("EndNote libraries (*.enl;*.enlp;*.enlx)",
                        "*.enl;*.enlp;*.enlx")
    picker.appendFilter("All files (*.*)", "*.*")
    picker.setDisplayDirectory(
        uno.systemPathToFileUrl(str(Path("~/Documents").expanduser())))
    if picker.execute() != 1:
        return None
    files = picker.getSelectedFiles()
    if not files:
        return None
    return str(uno.fileUrlToSystemPath(files[0]))
