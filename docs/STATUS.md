# Project status / handoff

Last updated: 2026-06-08. Repo: git@github.com:outwestai/libreoffice-endnote-cwyw.git

## Where we are

**Working end-to-end** against a real 478-reference EndNote library: insert
citation, live CSL formatting, auto bibliography, edit, unlink, and
Open-in-EndNote — all with EndNote not required to be running.

- Version **0.2.0**, tagged `v0.2.0`, pushed to `main`.
- 75 passing pytest tests (backend + CSL engine, run outside LibreOffice).
- Milestones M0–M5 complete (M5 = polish/distribution).

## Release: published ✅

The GitHub **Release** for v0.2.0 is live with the downloadable `.oxt`:
<https://github.com/outwestai/libreoffice-endnote-cwyw/releases/tag/v0.2.0>
(asset `endnote-cwyw-0.2.0.oxt`). Since `update/update.xml` points at this
release asset URL, the in-app auto-update feed is functional.

To cut a future release, bump `VERSION`, then:

```sh
python3 build.py                                  # produces dist/endnote-cwyw-<VERSION>.oxt
gh release create v<VERSION> dist/endnote-cwyw-<VERSION>.oxt \
    --title "EndNote CWYW <VERSION>" \
    --notes-file docs/RELEASE_NOTES_<VERSION>.md
```

## Dev setup on a new machine (macOS)

```sh
git clone git@github.com:outwestai/libreoffice-endnote-cwyw.git
cd libreoffice-endnote-cwyw
python3 -m venv .venv && .venv/bin/pip install pytest Pillow
make test            # or: .venv/bin/python -m pytest tests/ -q
make build           # dist/endnote-cwyw-<VERSION>.oxt
open dist/endnote-cwyw-*.oxt   # install in LibreOffice (see gotchas below)
```

Requires EndNote installed only for: regenerating `reftype_data.py`
(`tools/gen_reftypes.py`) and the live Open-in-EndNote feature. The test
suite skips EndNote-dependent tests automatically if it's absent.

### macOS dev gotchas (learned the hard way)
- **Install by `open dist/foo.oxt`** (hands it to LibreOffice's Extension
  Manager). `unopkg add` from CLI fails on macOS with a pipe error when
  enabling a Python component.
- **No hot reload**: after any code change, Accept the update, fully **Quit
  LibreOffice (Cmd-Q)**, and reopen. The Python is cached per process.
- The bundled `LibreOffice.app/.../Resources/python` may be SIGKILLed when
  launched from a non-interactive shell (macOS exec approval) — run dev
  scripts from a normal Terminal if you use the socket bridge in
  `tools/dev_connect.py`.

## What's next (ideas, none blocking)

1. Live-test Open-in-EndNote and Edit Citation on real docs.
2. Robustness: multi-citation clusters, footnote citations, `.docx` warnings.
3. Cross-platform: Windows/Linux library paths and the (Mac-only)
   AppleScript backend needs a no-op/alternative elsewhere.
4. Possibly rename the extension identifier from `io.github.olgadowns.*`
   (kept stable so far to preserve the upgrade path).

## Architecture quick reference

- `src/` is zipped verbatim into the `.oxt` by `build.py`.
- UNO entry: `src/endnote_cwyw.py` (ProtocolHandler) → `enlx/controller.py`.
- UNO-touching modules: `controller.py`, `document.py`, `dialogs/*`,
  `refresh.py`. Everything else (`backend/*`, `csl_engine/*`, `marks.py`,
  `prefs.py`, `formatter.py`) is pure Python and unit-tested.
- EndNote format details: `docs/schema.md`.
