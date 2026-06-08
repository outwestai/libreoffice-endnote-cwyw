# Project status / handoff

Last updated: 2026-06-08. Repo: git@github.com:outwestai/libreoffice-endnote-cwyw.git

## Where we are

**Working end-to-end** against a real 478-reference EndNote library: insert
citation, live CSL formatting, auto bibliography, edit, unlink, and
Open-in-EndNote — all with EndNote not required to be running.

- Version **0.2.0**, tagged `v0.2.0`, pushed to `main`.
- 75 passing pytest tests (backend + CSL engine, run outside LibreOffice).
- Milestones M0–M4 complete; M5 (polish/distribution) nearly complete.

## The one open step (needs GitHub auth)

The GitHub **Release** for v0.2.0 was not created (the machine had no `gh`
auth). To publish the downloadable `.oxt`:

```sh
gh auth login --hostname github.com --web        # one-time
python3 build.py                                  # produces dist/endnote-cwyw-0.2.0.oxt
gh release create v0.2.0 dist/endnote-cwyw-0.2.0.oxt \
    --title "EndNote CWYW 0.2.0" \
    --notes-file docs/RELEASE_NOTES_0.2.0.md
```

The tag `v0.2.0` already exists, and `update/update.xml` already points at
the release asset URL, so once the release exists the in-app auto-update
feed works.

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

1. Create the v0.2.0 GitHub release (above).
2. Live-test Open-in-EndNote and Edit Citation on real docs.
3. Robustness: multi-citation clusters, footnote citations, `.docx` warnings.
4. Cross-platform: Windows/Linux library paths and the (Mac-only)
   AppleScript backend needs a no-op/alternative elsewhere.
5. Possibly rename the extension identifier from `io.github.olgadowns.*`
   (kept stable so far to preserve the upgrade path).

## Architecture quick reference

- `src/` is zipped verbatim into the `.oxt` by `build.py`.
- UNO entry: `src/endnote_cwyw.py` (ProtocolHandler) → `enlx/controller.py`.
- UNO-touching modules: `controller.py`, `document.py`, `dialogs/*`,
  `refresh.py`. Everything else (`backend/*`, `csl_engine/*`, `marks.py`,
  `prefs.py`, `formatter.py`) is pure Python and unit-tested.
- EndNote format details: `docs/schema.md`.
