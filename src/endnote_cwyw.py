"""UNO entry point: ProtocolHandler for vnd.enlx.cwyw:* command URLs.

Kept deliberately thin — all real logic lives in pythonpath/enlx/ so it can
be unit-tested outside LibreOffice. Errors here cannot be surfaced to the
user yet, so anything that can fail belongs in enlx.controller.run_command,
which has the log-and-messagebox wrapper.
"""
import unohelper
from com.sun.star.frame import XDispatch, XDispatchProvider
from com.sun.star.lang import XInitialization, XServiceInfo

IMPL_NAME = "io.github.olgadowns.endnote.ProtocolHandler"
PROTOCOL = "vnd.enlx.cwyw:"


class EndnoteDispatcher(unohelper.Base, XDispatchProvider, XDispatch,
                        XInitialization, XServiceInfo):
    def __init__(self, ctx):
        self.ctx = ctx
        self.frame = None

    # XInitialization — the frame this handler instance serves
    def initialize(self, args):
        if args:
            self.frame = args[0]

    # XDispatchProvider
    def queryDispatch(self, url, target_frame_name, search_flags):
        if url.Complete.startswith(PROTOCOL):
            return self
        return None

    def queryDispatches(self, requests):
        return [self.queryDispatch(r.FeatureURL, r.FrameName, r.SearchFlags)
                for r in requests]

    # XDispatch
    def dispatch(self, url, args):
        # Lazy import: keeps soffice startup fast and lets controller-level
        # import errors surface per-command instead of killing registration.
        command = url.Complete[len(PROTOCOL):] if url.Complete.startswith(PROTOCOL) else url.Path
        try:
            from enlx.controller import run_command
            run_command(self.ctx, self.frame, command)
        except Exception:
            # Last-ditch: controller itself failed to import/run its wrapper.
            import traceback
            try:
                from enlx.log import get_logger
                get_logger().error("dispatch failed:\n%s", traceback.format_exc())
            except Exception:
                pass

    def addStatusListener(self, listener, url):
        pass

    def removeStatusListener(self, listener, url):
        pass

    # XServiceInfo
    def getImplementationName(self):
        return IMPL_NAME

    def supportsService(self, name):
        return name == "com.sun.star.frame.ProtocolHandler"

    def getSupportedServiceNames(self):
        return ("com.sun.star.frame.ProtocolHandler",)


g_ImplementationHelper = unohelper.ImplementationHelper()
g_ImplementationHelper.addImplementation(
    EndnoteDispatcher, IMPL_NAME, ("com.sun.star.frame.ProtocolHandler",))
