"""Programmatic UNO dialog helpers (no .xdl resources needed)."""
from __future__ import annotations

import unohelper
from com.sun.star.awt import XActionListener, XItemListener, XTextListener


def create_dialog(ctx, title: str, width: int, height: int):
    smgr = ctx.ServiceManager
    model = smgr.createInstanceWithContext(
        "com.sun.star.awt.UnoControlDialogModel", ctx)
    model.Title = title
    model.PositionX = 80
    model.PositionY = 60
    model.Width = width
    model.Height = height
    dialog = smgr.createInstanceWithContext(
        "com.sun.star.awt.UnoControlDialog", ctx)
    dialog.setModel(model)
    return dialog


_KINDS = {
    "edit": "com.sun.star.awt.UnoControlEditModel",
    "list": "com.sun.star.awt.UnoControlListBoxModel",
    "button": "com.sun.star.awt.UnoControlButtonModel",
    "label": "com.sun.star.awt.UnoControlFixedTextModel",
    "check": "com.sun.star.awt.UnoControlCheckBoxModel",
}


def add_control(dialog, kind: str, name: str, x: int, y: int,
                w: int, h: int, **props):
    model = dialog.getModel()
    cmodel = model.createInstance(_KINDS[kind])
    cmodel.Name = name
    cmodel.PositionX = x
    cmodel.PositionY = y
    cmodel.Width = w
    cmodel.Height = h
    for key, value in props.items():
        setattr(cmodel, key, value)
    model.insertByName(name, cmodel)
    return dialog.getControl(name)


def run_dialog(ctx, dialog) -> int:
    """Create the peer, run once, dispose. Use prepare_dialog + execute_dialog
    when the same dialog must be shown repeatedly (e.g. validation loops)."""
    prepare_dialog(ctx, dialog)
    try:
        return dialog.execute()
    finally:
        dialog.dispose()


def prepare_dialog(ctx, dialog) -> None:
    toolkit = ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.awt.Toolkit", ctx)
    dialog.createPeer(toolkit, None)


def execute_dialog(dialog) -> int:
    """Run a prepared dialog without disposing (caller disposes)."""
    return dialog.execute()


class ActionListener(unohelper.Base, XActionListener):
    def __init__(self, fn):
        self.fn = fn

    def actionPerformed(self, event):
        self.fn(event)

    def disposing(self, event):
        pass


class TextListener(unohelper.Base, XTextListener):
    def __init__(self, fn):
        self.fn = fn

    def textChanged(self, event):
        self.fn(event)

    def disposing(self, event):
        pass


class ItemListener(unohelper.Base, XItemListener):
    def __init__(self, fn):
        self.fn = fn

    def itemStateChanged(self, event):
        self.fn(event)

    def disposing(self, event):
        pass
