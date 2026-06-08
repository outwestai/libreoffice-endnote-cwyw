"""Build a synthetic EndNote library fixture mimicking the verified sdb.eni
schema (docs/schema.md). Used by tests; no EndNote required."""
from __future__ import annotations

import sqlite3
from pathlib import Path

# Subset DDL — same column names/order as the real refs table.
REFS_DDL = """
CREATE TABLE refs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trash_state INTEGER DEFAULT 0,
    text_styles TEXT,
    reference_type INTEGER,
    author TEXT, year TEXT, title TEXT, pages TEXT, secondary_title TEXT,
    volume TEXT, number TEXT, number_of_volumes TEXT, secondary_author TEXT,
    place_published TEXT, publisher TEXT, subsidiary_author TEXT,
    edition TEXT, keywords TEXT, type_of_work TEXT, date TEXT,
    abstract TEXT, label TEXT, url TEXT, tertiary_title TEXT,
    tertiary_author TEXT, notes TEXT, isbn TEXT,
    custom_1 TEXT, custom_2 TEXT, custom_3 TEXT, custom_4 TEXT,
    alternate_title TEXT, accession_number TEXT, call_number TEXT,
    short_title TEXT, custom_5 TEXT, custom_6 TEXT, section TEXT,
    original_publication TEXT, reprint_edition TEXT, reviewed_item TEXT,
    author_address TEXT, caption TEXT, custom_7 TEXT,
    electronic_resource_number TEXT, translated_author TEXT,
    translated_title TEXT, name_of_database TEXT, database_provider TEXT,
    research_notes TEXT, language TEXT, access_date TEXT,
    last_modified_date TEXT, record_properties TEXT,
    added_to_library INTEGER, record_last_updated INTEGER
)
"""

FIXTURE_RECORDS = [
    dict(reference_type=0,  # Journal Article, multi-author, DOI with ARTN line
         author="Yovel, Y.\rFranz, M. O.\rStilz, P.\rSchnitzler, H. U.",
         year="2008", title="Plant classification from bat-like echolocation signals",
         secondary_title="Plos Computational Biology", volume="4", number="3",
         pages="e1000032", date="Mar",
         electronic_resource_number="ARTN e1000032\r10.1371/journal.pcbi.1000032"),
    dict(reference_type=0,  # same first author + year (disambiguation case)
         author="Yovel, Y.\rGeva-Sagiv, M.",
         year="2008", title="Echolocation in the dark",
         secondary_title="Nature", volume="451", pages="100-105"),
    dict(reference_type=1,  # Book, corporate author, edition
         author="World Health Organization,",
         year="2019", title="Global tuberculosis report",
         publisher="WHO Press", place_published="Geneva", edition="2nd",
         isbn="978-92-4-156571-4"),
    dict(reference_type=7,  # Book Section with editors
         author="Smith, John A., Jr.",
         secondary_author="Editor, Erin\rHelper, Hank",
         year="2015", title="Chapter on things",
         secondary_title="The Big Book of Things", pages="12-34",
         publisher="Academic Press", place_published="London"),
    dict(reference_type=2,  # Thesis
         author="Harrington, William",
         year="2024", title="A PhD thesis", publisher="University of Somewhere",
         type_of_work="PhD thesis", place_published="Somewhere"),
    dict(reference_type=9,  # Edited Book: author column holds editors
         author="Vonk, Jennifer\rShackelford, Todd",
         year="2012", title="The Oxford handbook of comparative evolutionary psychology",
         publisher="Oxford University Press", place_published="New York"),
    dict(reference_type=16,  # Web Page with access date
         author="EUROBATS,",
         year="2020", title="The Agreement on the Conservation of Bats",
         url="https://www.eurobats.org\rhttp://mirror.example.org",
         access_date="12 March 2021"),
    dict(reference_type=0,  # year oddities
         author="Pending, Pat",
         year="in press", title="Forthcoming wisdom",
         secondary_title="Journal of Tomorrow"),
    dict(reference_type=0, trash_state=1,  # in Trash: must never surface
         author="Trashy, Tim", year="2001", title="Deleted thoughts"),
]


def build_library(root: Path, name: str = "Fixture") -> Path:
    """Create <root>/<name>.enl + .Data/sdb/sdb.eni; returns the .enl path."""
    enl = root / f"{name}.enl"
    enl.write_bytes(b"")  # stub, like real macOS libraries
    sdb_dir = root / f"{name}.Data" / "sdb"
    sdb_dir.mkdir(parents=True, exist_ok=True)
    db = sdb_dir / "sdb.eni"
    if db.exists():
        db.unlink()
    con = sqlite3.connect(db)
    con.execute(REFS_DDL)
    con.execute("""CREATE TABLE file_res (
        refs_id INTEGER, file_path TEXT, file_type INTEGER, file_pos INTEGER)""")
    for rec in FIXTURE_RECORDS:
        cols = ", ".join(rec)
        ph = ", ".join("?" * len(rec))
        con.execute(f"INSERT INTO refs ({cols}) VALUES ({ph})",
                    list(rec.values()))
    con.commit()
    con.close()
    return enl
