"""Map EndNote records (dicts from endnote_db) to CSL-JSON items.

Conventions verified against Sample_Library_21 (docs/schema.md):
- multi-value name fields are CR-separated, "Last, First M." per line;
  corporate names end with a comma ("WHO,")
- DOI field may hold several CR-separated lines; the DOI is the line
  starting with "10."
- year is text and may be "in press" / "n.d."
"""
from __future__ import annotations

import re

# EndNote reference_type -> CSL item type. Types not listed map to
# "document" (CSL's generic type).
CSL_TYPES = {
    0: "article-journal",      # Journal Article
    1: "book",                 # Book
    2: "thesis",               # Thesis
    3: "paper-conference",     # Conference Proceedings
    4: "personal_communication",
    5: "article-newspaper",    # Newspaper Article
    6: "software",             # Computer Program
    7: "chapter",              # Book Section
    8: "article-magazine",     # Magazine Article
    9: "book",                 # Edited Book
    10: "report",              # Report
    11: "map",                 # Map
    12: "motion_picture",      # Audiovisual Material
    13: "graphic",             # Artwork
    15: "patent",              # Patent
    16: "webpage",             # Web Page
    17: "bill",                # Bill
    18: "legal_case",          # Case
    19: "hearing",             # Hearing
    20: "manuscript",          # Manuscript
    21: "motion_picture",      # Film or Broadcast
    22: "legislation",         # Statute
    25: "figure",              # Figure
    26: "figure",              # Chart or Table
    27: "figure",              # Equation
    28: "article-journal",     # Electronic Article
    29: "book",                # Electronic Book
    30: "dataset",             # Online Database
    31: "document",            # Generic
    32: "report",              # Government Document
    33: "paper-conference",    # Conference Paper
    34: "webpage",             # Online Multimedia
    35: "classic",             # Classical Work
    36: "regulation",          # Legal Rule or Regulation
    37: "manuscript",          # Unpublished Work
    38: "classic",             # Ancient Text
    39: "entry-dictionary",    # Dictionary
    40: "entry-encyclopedia",  # Encyclopedia
    41: "document",            # Grant
    42: "dataset",             # Aggregated Database
    43: "post-weblog",         # Blog
    44: "document",            # Catalog
    45: "pamphlet",            # Pamphlet
    46: "periodical",          # Serial
    47: "standard",            # Standard
    48: "dataset",             # Dataset
    49: "chapter",             # Electronic Book Section
    50: "song",                # Music
    51: "broadcast",           # Podcast
    52: "report",              # Press Release
    53: "interview",           # Interview
    54: "post",                # Discussion Forum
    55: "post",                # Social Media
    56: "broadcast",           # Television Episode
    57: "software",            # Multimedia Application
}

# Reference types whose primary `author` column actually holds editors
_AUTHOR_IS_EDITOR = {9}  # Edited Book

# Types where secondary_title is a series/collection title, not a container
_SECONDARY_IS_COLLECTION = {1, 29}  # Book, Electronic Book

# Types where the publisher column holds a thesis-granting university —
# CSL styles render thesis publisher as the university, so mapping is direct.

_MONTHS = {m.lower(): i + 1 for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"])}
_MONTHS.update({m.lower()[:3]: i + 1 for m, i in
                zip(["January", "February", "March", "April", "May", "June",
                     "July", "August", "September", "October", "November",
                     "December"], range(12))})

_SPLIT = re.compile(r"\r\n|\r|\n")


def split_lines(value: str | None) -> list[str]:
    if not value:
        return []
    return [s.strip() for s in _SPLIT.split(value) if s.strip()]


def parse_name(raw: str) -> dict:
    """One EndNote name line -> CSL name object."""
    raw = raw.strip()
    if raw.endswith(","):                      # corporate: "WHO,"
        return {"literal": raw[:-1].strip()}
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) == 1:
        # No comma. A bare multi-word string is most likely a corporate name
        # entered without the trailing comma.
        return {"literal": raw} if " " in raw else {"family": raw}
    name = {"family": parts[0], "given": parts[1]}
    if len(parts) >= 3 and parts[2]:
        name["suffix"] = parts[2]
    return name


def parse_names(value: str | None) -> list[dict]:
    return [parse_name(line) for line in split_lines(value)]


def parse_issued(year: str | None, date: str | None) -> dict | None:
    """Build CSL issued date from the year column + free-text date column."""
    year = (year or "").strip()
    m = re.match(r"^(\d{4})", year)
    if not m:
        return {"literal": year} if year else None
    parts: list[int] = [int(m.group(1))]
    month, day = _parse_month_day(date or "")
    if month:
        parts.append(month)
        if day:
            parts.append(day)
    return {"date-parts": [parts]}


def _parse_month_day(text: str) -> tuple[int | None, int | None]:
    text = text.strip().lower()
    if not text:
        return None, None
    month = None
    for token in re.split(r"[\s,./-]+", text):
        if token in _MONTHS:
            month = _MONTHS[token]
            break
    day = None
    m = re.search(r"\b([0-3]?\d)\b", text)
    if m and month:
        d = int(m.group(1))
        if 1 <= d <= 31:
            day = d
    return month, day


def parse_doi(value: str | None) -> str | None:
    """DOI column may hold 'ARTN e1000032\r10.1371/...' — find the 10.x line."""
    for line in split_lines(value):
        line = re.sub(r"^https?://(dx\.)?doi\.org/", "", line, flags=re.I)
        if line.lower().startswith("doi:"):
            line = line[4:].strip()
        if line.startswith("10."):
            return line
    return None


def make_item_id(library_guid: str, record_id: int) -> str:
    return f"EN:{library_guid}:{record_id}"


def to_csl(rec: dict, library_guid: str = "") -> dict:
    """EndNote record dict -> CSL-JSON item."""
    rt = rec.get("reference_type") or 0
    item: dict = {
        "id": make_item_id(library_guid, rec["id"]),
        "type": CSL_TYPES.get(rt, "document"),
    }

    def put(key: str, value):
        if value:
            item[key] = value

    put("title", _clean(rec.get("title")))
    put("title-short", _clean(rec.get("short_title")))
    put("abstract", _clean(rec.get("abstract")))
    put("URL", _first_line(rec.get("url")))
    put("DOI", parse_doi(rec.get("electronic_resource_number")))
    put("language", _clean(rec.get("language")))
    put("volume", _clean(rec.get("volume")))
    put("issue", _clean(rec.get("number")))
    put("page", _clean(rec.get("pages")))
    put("number-of-volumes", _clean(rec.get("number_of_volumes")))
    put("edition", _clean(rec.get("edition")))
    put("publisher", _clean(rec.get("publisher")))
    put("publisher-place", _clean(rec.get("place_published")))
    put("call-number", _clean(rec.get("call_number")))
    put("genre", _clean(rec.get("type_of_work")))

    isbn = _clean(rec.get("isbn"))
    if isbn:
        key = "ISSN" if item["type"] in ("article-journal", "article-magazine",
                                         "article-newspaper", "periodical") else "ISBN"
        put(key, _first_line(isbn))

    issued = parse_issued(rec.get("year"), rec.get("date"))
    if issued:
        item["issued"] = issued
    acc = (rec.get("access_date") or "").strip()
    if acc:
        m = re.search(r"(\d{4})", acc)
        if m:
            year_first = parse_issued(m.group(1), acc)
            if year_first:
                item["accessed"] = year_first
        else:
            item["accessed"] = {"literal": acc}

    # names
    primary = parse_names(rec.get("author"))
    secondary = parse_names(rec.get("secondary_author"))
    tertiary = parse_names(rec.get("tertiary_author"))
    if rt in _AUTHOR_IS_EDITOR:
        put("editor", primary or secondary)
    else:
        put("author", primary)
        if rt in (7, 49):                       # Book Section: eds of the book
            put("editor", secondary)
        elif rt in _SECONDARY_IS_COLLECTION:    # Book: series editor
            put("collection-editor", secondary)
        elif rt in (3, 33):                     # Conference: eds of proceedings
            put("editor", secondary)
        else:
            put("editor", secondary)
    put("translator", parse_names(rec.get("translated_author")))
    if not item.get("editor") and tertiary and rt in (7, 49):
        put("editor", tertiary)

    # container / collection titles per type
    sec_title = _clean(rec.get("secondary_title"))
    ter_title = _clean(rec.get("tertiary_title"))
    if rt in _SECONDARY_IS_COLLECTION:
        put("collection-title", sec_title)
    elif rt == 2:                               # Thesis: secondary = department
        put("genre", _clean(rec.get("type_of_work")) or "Thesis")
    elif rt in (3, 33):                         # Conference
        put("event-title", sec_title)
        put("container-title", sec_title)
        put("collection-title", ter_title)
    elif rt in (7, 49):                         # Book Section
        put("container-title", sec_title)
        put("collection-title", ter_title)
    else:
        put("container-title", sec_title)
    alt = _clean(rec.get("alternate_title"))
    if alt and item["type"] == "article-journal":
        put("container-title-short", alt)
    put("section", _clean(rec.get("section")))

    if item["type"] in ("report", "patent", "standard", "legislation", "bill"):
        num = _clean(rec.get("number"))
        if num:
            item.pop("issue", None)
            put("number", num)

    return item


def _clean(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", " ".join(split_lines(value))).strip()


def _first_line(value: str | None) -> str:
    lines = split_lines(value)
    return lines[0] if lines else ""
