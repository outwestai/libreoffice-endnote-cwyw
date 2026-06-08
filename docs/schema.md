# EndNote library on-disk format (verified findings)

Verified 2026-06-08 against EndNote 21.5 (macOS) and its bundled
`Examples/Sample_Library_21.enlx` (192 records). See `tools/gen_reftypes.py`
for the reference-type data extraction.

## File layout

```
MyLibrary.enl            # SQLite3 — on macOS often a small stub (~12 KB)
MyLibrary.Data/
  sdb/sdb.eni            # SQLite3 — the real reference database
  sdb/pdb.eni            # SQLite3 — PDF full-text index (table: pdf_index)
  PDF/<10-digit>/x.pdf   # one numbered dir per attachment
MyLibrary.enlp           # EndNote 21+ macOS package dir: contains .enl + .Data
MyLibrary.enlx           # compressed library: a ZIP of the .Data contents
                         #   (sdb/ + PDF/ at the zip root — no .enl stub inside)
```

Resolution strategy: given any of `.enl`, `.enlp`, `.Data`, or `.enlx`,
locate `sdb/sdb.eni` and open that. Fall back to the `.enl` itself only if
no `sdb.eni` exists (some Windows/newer libraries put `refs` in the .enl).
Note: a macOS `.enl` stub verified here (12 KB, EndNote X9-era PHD library)
contains only `enl_refs` + `sqlite_sequence` — when falling back to a .enl,
probe for both `refs` and `enl_refs` table names.

## sdb.eni schema

Tables: `refs`, `sqlite_sequence`, `misc`, `groups`, `file_res`, `terms`,
`jterms`, `refs_ord`, `csort`, `ret_watch`, `tag_groups`, `tag_members*`.

### `refs` (the reference table)

```
id INTEGER                    -- EndNote record number (the #123 in {Smith, 2019 #123})
trash_state INTEGER           -- 0 = live, 1 = in Trash  → always filter trash_state = 0
text_styles TEXT              -- XML describing italic/underline runs inside field values
reference_type INTEGER        -- 0-based type id, see reftype_data.REFTYPE_NAMES (0=Journal Article …)
author, year, title, pages, secondary_title, volume, number,
number_of_volumes, secondary_author, place_published, publisher,
subsidiary_author, edition, keywords, type_of_work, date, abstract,
label, url, tertiary_title, tertiary_author, notes, isbn,
custom_1..custom_4, alternate_title, accession_number, call_number,
short_title, custom_5, custom_6, section, original_publication,
reprint_edition, reviewed_item, author_address, caption, custom_7,
electronic_resource_number,   -- the DOI field
translated_author, translated_title, name_of_database, database_provider,
research_notes, language, access_date  : TEXT
last_modified_date TEXT, record_properties TEXT,
added_to_library INTEGER, record_last_updated INTEGER (unix epoch),
reserved3 INTEGER, fulltext_downloads, read_status, rating,
reserved7..reserved10 TEXT
```

### `file_res` (attachments)

`refs_id INTEGER → refs.id`, `file_path TEXT` (URIs like
`internal-pdf://3286800528/pone.0205150.pdf` resolved under `.Data/PDF/`),
`file_type INTEGER`, `file_pos INTEGER`.

## Data conventions

- **Authors**: one per line in a single column, separated by `\r` (CR), as
  `"Last, First M."`. Corporate names end with a comma (`"WHO,"`). Split on
  `\r\n|\r|\n` defensively.
- **DOI** (`electronic_resource_number`) can hold multiple CR-separated lines,
  e.g. `'ARTN e1000032\r10.1371/journal.pcbi.1000032'` — take the line
  matching `^10\.` and strip any `https://doi.org/` prefix.
- **`text_styles`**: per-field character styling, e.g.
  `<record><field id="20"><run face="underline" start="0" /></field></record>`
  (field ids = generic field ids, see below).
- **Year** is TEXT: may be `"2008"`, `"in press"`, `"n.d."`.
- **Custom collations**: the database declares EndNote-private collations
  (e.g. `ENCI_Base` on `jterms`). Any query touching those tables/indexes
  fails with "no such collation sequence" unless a stand-in is registered:
  `con.create_collation('ENCI_Base', <case-insensitive cmp>)`. Plain queries
  against `refs` work without it; register stand-ins anyway for safety.

## Field ids

EndNote addresses fields by a generic field id (used in `text_styles`, the
RefTypeTable, and XML exports). Field id → `refs` column mapping is in
`reftype_data.FIELD_COLUMNS` (2=author, 3=year, 4=title, 5=pages,
6=secondary_title, … 43=electronic_resource_number). Per-reference-type
field labels (e.g. field 6 is "Journal" for Journal Article, field 12 is
"University" for Thesis) are in `reftype_data.FIELD_LABELS` — these drive
the per-type CSL mapping.

## Reference types

58 types (ids 0–57), names extracted from EndNote 21's
`ENCore.bundle/Contents/Resources/RefTypeTable.xml` into
`reftype_data.REFTYPE_NAMES`. Sample library exercises types
0, 1, 3, 7, 9, 16, 29, 32, 34, 40, 43, 45, 51, 52, 53.
NOTE: EndNote XML *exports* use a different numbering — never mix the two.

## Safe concurrent reads

Never open the user's live database directly. Per session:
1. Detect iCloud-dataless placeholders (`st_blocks == 0`) and materialize
   with `brctl download` + timeout before reading.
2. APFS-clone `sdb.eni` (`cp -c`, fall back to `shutil.copy2`) into our cache.
3. Open the clone with `file:...?mode=ro&immutable=1`.
4. `PRAGMA quick_check` on the clone; re-clone once on failure.
5. Re-clone when the original's mtime/size changes.
