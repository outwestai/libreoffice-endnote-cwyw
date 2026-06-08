"""Interactive UNO bridge for development.

Start LibreOffice listening:
  /Applications/LibreOffice.app/Contents/MacOS/soffice --writer \
      "--accept=socket,host=localhost,port=2002;urp;StarOffice.ComponentContext"

Then from LibreOffice's bundled python (system python lacks the uno module):
  /Applications/LibreOffice.app/Contents/Resources/python
  >>> from dev_connect import connect
  >>> ctx, desktop, doc = connect()
"""
import sys
from pathlib import Path

# make the extension code importable for live experiments
sys.path.insert(0, str(Path(__file__).resolve().parent.parent
                       / "src" / "pythonpath"))


def connect(port: int = 2002):
    import uno
    local_ctx = uno.getComponentContext()
    resolver = local_ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local_ctx)
    ctx = resolver.resolve(
        f"uno:socket,host=localhost,port={port};urp;StarOffice.ComponentContext")
    desktop = ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.frame.Desktop", ctx)
    doc = desktop.getCurrentComponent()
    return ctx, desktop, doc


def install_extension(oxt_path: str, port: int = 2002) -> None:
    """Install/replace the extension through a running office's
    ExtensionManager (avoids the unopkg helper-process path that macOS
    blocks)."""
    import uno
    import unohelper
    from com.sun.star.ucb import XCommandEnvironment

    class Env(unohelper.Base, XCommandEnvironment):
        def getInteractionHandler(self):
            return None

        def getProgressHandler(self):
            return None

    ctx, _, _ = connect(port)
    em = ctx.getValueByName(
        "/singletons/com.sun.star.deployment.ExtensionManager")
    url = uno.systemPathToFileUrl(str(Path(oxt_path).resolve()))
    try:
        em.removeExtension("io.github.olgadowns.endnote-cwyw", "",
                           "user", None, Env())
    except Exception:
        pass
    em.addExtension(url, (), "user", None, Env())
    print("installed", url)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "install":
        oxt = sorted(Path(__file__).resolve().parent.parent.glob(
            "dist/*.oxt"))[-1]
        install_extension(str(oxt))
    else:
        print(__doc__)
