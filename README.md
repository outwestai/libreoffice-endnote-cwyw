# EndNote Cite While You Write for LibreOffice

Live citation management for **EndNote** users in **LibreOffice Writer** —
the integration Clarivate never shipped. Insert citations from your EndNote
library and have them (and the bibliography) formatted live with CSL styles,
Zotero-style. macOS first; the architecture is cross-platform.

**Not affiliated with Clarivate. EndNote is a trademark of Clarivate.**

## How it works

- Reads your EndNote library **directly from disk** (`.enl`, `.enlp`
  packages, `.Data` folders, `.enlx` archives are all SQLite) — EndNote does
  not need to be running, and your library is **never opened for writing**
  (the plugin reads an APFS-clone snapshot).
- Citations are stored in the document as ReferenceMarks carrying full
  CSL-JSON metadata (a "traveling library"), so documents stay refreshable
  on machines without your library.
- Formatting is done by a built-in pure-Python CSL engine. Bundled styles:
  APA 7, IEEE, Vancouver, Harvard (Cite Them Right), Chicago author-date,
  Nature. Any style from the [CSL repository](https://www.zotero.org/styles)
  can be dropped into
  `~/Library/Application Support/endnote-cwyw/styles/`.

## Install

1. Build (or download) `endnote-cwyw-<version>.oxt`:
   ```sh
   python3 build.py
   ```
2. Double-click the `.oxt` (or Tools ▸ Extensions ▸ Add in LibreOffice).
3. Restart LibreOffice. An **EndNote** toolbar and menu appear in Writer.

## Use

| Command | What it does |
|---|---|
| Insert Citation | Search your library, build a (multi-item) citation |
| Edit Citation | Change items/pages/prefix of the citation at the cursor |
| Insert Bibliography | Insert the auto-maintained bibliography section |
| Refresh | Re-render all citations + bibliography |
| Document Preferences | Choose the library file and citation style |
| Unlink Citations | Convert all fields to plain text (for final copies) |

Work in `.odt` format. Word `.docx` cannot store the citation metadata —
export to `.docx` only as a final copy (or Unlink first).

## Development

```sh
make test        # pytest — backend + CSL engine run outside LibreOffice
make build       # produce dist/*.oxt
make dev         # rebuild, reinstall, relaunch Writer
make tail-log    # follow ~/Library/Application Support/endnote-cwyw/enlx.log
```

`docs/schema.md` documents the verified EndNote on-disk format.

## Acknowledgements

Citation styles and locales are from the
[Citation Style Language](https://citationstyles.org/) project
(CC-BY-SA 3.0). The citation-storage design follows the excellent
[Zotero](https://www.zotero.org/) LibreOffice integration.
