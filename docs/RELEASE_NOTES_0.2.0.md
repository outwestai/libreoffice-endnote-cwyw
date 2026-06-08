# EndNote CWYW for LibreOffice — v0.2.0

First public release. Cite-while-you-write for EndNote users in LibreOffice
Writer on macOS, reading your EndNote library directly (EndNote need not be
running) and formatting live with CSL styles.

## Features
- **Insert / Edit Citation** — search your library, build multi-item
  citations with page locators, prefixes/suffixes, and author suppression
- **Live formatting** — APA 7, IEEE, Vancouver, Harvard (Cite Them Right),
  Chicago author-date, Nature; drop any CSL style into
  `~/Library/Application Support/endnote-cwyw/styles/`
- **Auto bibliography** — contains exactly the references you cite
- **Open in EndNote** — jumps to the cited record(s) in EndNote
- **Unlink** — convert to plain text for final copies
- Reads `.enl` / `.enlp` / `.Data` / `.enlx`; never writes your library
  (reads an APFS snapshot)
- Toolbar + EndNote menu with icons

## Install
1. Download `endnote-cwyw-0.2.0.oxt` below.
2. Double-click it (or Tools ▸ Extensions ▸ Add in LibreOffice).
3. Restart LibreOffice. Work in `.odt`.

## Notes / limitations
- macOS, LibreOffice 24.2+ (developed on 26.2, Python 3.12).
- `.docx` cannot store citation metadata — keep documents as `.odt` and
  export to `.docx` only as a final copy (or Unlink first).
- Not affiliated with Clarivate. EndNote is a trademark of Clarivate.
