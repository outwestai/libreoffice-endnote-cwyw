"""Read-only access to EndNote libraries.

Strategy (see docs/schema.md):
- Resolve any of .enl / .enlp / .Data / .enlx to the real SQLite database
  (usually <Library>.Data/sdb/sdb.eni).
- Never open the user's live database: snapshot it first (APFS clonefile via
  `cp -c`, falling back to shutil.copy2) and open the snapshot with
  mode=ro&immutable=1. Corruption of the library is impossible by
  construction; worst case is a torn snapshot, caught by PRAGMA quick_check
  and retried once.
- Detect iCloud-dataless placeholder files before touching them — reading
  one blocks indefinitely while iCloud downloads.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

from enlx.backend.reftype_data import REFTYPE_NAMES


class LibraryError(Exception):
    """Problem locating or reading an EndNote library."""


class ICloudNotMaterializedError(LibraryError):
    """The library file is an iCloud placeholder; it must download first."""


# Columns fetched for search results and full records (all verified against
# Sample_Library_21; docs/schema.md).
RECORD_COLUMNS = [
    "id", "reference_type", "author", "year", "title", "pages",
    "secondary_title", "volume", "number", "number_of_volumes",
    "secondary_author", "place_published", "publisher", "subsidiary_author",
    "edition", "keywords", "type_of_work", "date", "abstract", "label",
    "url", "tertiary_title", "tertiary_author", "notes", "isbn",
    "alternate_title", "accession_number", "call_number", "short_title",
    "section", "original_publication", "reprint_edition", "reviewed_item",
    "caption", "electronic_resource_number", "translated_author",
    "translated_title", "name_of_database", "database_provider", "language",
    "access_date",
]

_SEARCH_COLUMNS = ["author", "title", "year", "secondary_title", "keywords",
                   "abstract", "label", "notes"]

# EndNote declares private collations (ENCI_Base, ENCIN_Base, ...); queries
# touching anything that uses them fail without a stand-in. The actual names
# vary by EndNote version, so they are discovered from the schema DDL at
# connect time; case-insensitive compare is close enough for read-only use.
_COLLATE_RE = re.compile(r"COLLATE\s+([A-Za-z_][A-Za-z0-9_]*)", re.I)


@dataclass
class LibraryPaths:
    """Resolved locations for one EndNote library."""
    given: Path          # what the user pointed at
    database: Path       # the SQLite file to snapshot (sdb.eni or .enl)
    data_dir: Path | None  # .Data dir (attachments), if any
    display_name: str


def is_dataless(path: Path) -> bool:
    """True if `path` is an iCloud placeholder with no local data blocks."""
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return False
    return st.st_size > 0 and getattr(st, "st_blocks", 1) == 0


def materialize(path: Path, timeout: float = 60.0) -> None:
    """Ask iCloud to download a dataless file; raise if it doesn't appear."""
    if not is_dataless(path):
        return
    try:
        subprocess.run(["brctl", "download", str(path)], check=False,
                       timeout=10, capture_output=True)
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass
    import time
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not is_dataless(path):
            return
        time.sleep(0.5)
    raise ICloudNotMaterializedError(
        f"{path} is an iCloud placeholder and did not download within "
        f"{timeout:.0f}s. Download it in Finder and try again.")


def resolve_library(path: str | os.PathLike) -> LibraryPaths:
    """Resolve a user-supplied path (.enl/.enlp/.Data/.enlx/sdb.eni) to the
    actual database file."""
    p = Path(path).expanduser()
    if not p.exists():
        raise LibraryError(f"No such file or folder: {p}")

    name = p.stem
    suffix = p.suffix.lower()

    if suffix == ".enlp" or (p.is_dir() and suffix == ".data"):
        # package dir (contains X.enl + X.Data) or the .Data dir itself
        base = p if suffix == ".enlp" else p.parent
        if suffix == ".enlp":
            enls = sorted(base.glob("*.enl"))
            data_dirs = sorted(base.glob("*.Data"))
            data = data_dirs[0] if data_dirs else None
            name = enls[0].stem if enls else p.stem
        else:
            data = p
        sdb = (data / "sdb" / "sdb.eni") if data else None
        if sdb and sdb.exists():
            return LibraryPaths(p, sdb, data, name)
        raise LibraryError(f"No sdb/sdb.eni found under {p}")

    if suffix == ".eni":
        data = p.parent.parent if p.parent.name == "sdb" else None
        return LibraryPaths(p, p, data, data.stem if data else name)

    if suffix == ".enlx":
        # compressed library: a zip of the .Data contents (sdb/ + PDF/)
        return LibraryPaths(p, p, None, name)

    if suffix == ".enl":
        data = p.with_name(p.stem + ".Data")
        sdb = data / "sdb" / "sdb.eni"
        if sdb.exists():
            return LibraryPaths(p, sdb, data, name)
        # fall back to the .enl itself (older/Windows layouts)
        return LibraryPaths(p, p, data if data.is_dir() else None, name)

    raise LibraryError(f"Unrecognized library path (expected .enl/.enlp/.Data/.enlx): {p}")


def _cache_dir() -> Path:
    d = Path(tempfile.gettempdir()) / "endnote-cwyw-snapshots"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _snapshot(src: Path) -> Path:
    """Copy `src` into the cache via APFS clone when possible."""
    dst = _cache_dir() / (
        hashlib.sha1(str(src).encode()).hexdigest()[:12] + "-" + src.name)
    if dst.exists():
        dst.unlink()
    # -c = clonefile(2): instant copy-on-write on APFS
    r = subprocess.run(["cp", "-c", str(src), str(dst)], capture_output=True)
    if r.returncode != 0:
        shutil.copy2(src, dst)
    return dst


class EndNoteLibrary:
    """Read-only view of one EndNote library, via a snapshot of its db."""

    def __init__(self, paths: LibraryPaths):
        self.paths = paths
        self._con: sqlite3.Connection | None = None
        self._snapshot_path: Path | None = None
        self._src_stat: tuple[float, int] | None = None
        self._refs_table = "refs"

    @classmethod
    def open(cls, path: str | os.PathLike) -> "EndNoteLibrary":
        lib = cls(resolve_library(path))
        lib._connect()
        return lib

    # -- snapshot / connection management ---------------------------------

    def _connect(self) -> None:
        src = self.paths.database
        materialize(src)
        if src.suffix.lower() == ".enlx":
            self._connect_enlx(src)
            return
        st = os.stat(src)
        self._src_stat = (st.st_mtime, st.st_size)
        snap = _snapshot(src)
        # snapshot any sibling WAL/journal so the clone is self-consistent
        for sib in (src.parent / (src.name + "-wal"),
                    src.parent / (src.name + "-journal")):
            if sib.exists():
                shutil.copy2(sib, snap.parent / (snap.name + sib.name[len(src.name):]))
        self._open_sqlite(snap)
        self._snapshot_path = snap

    def _connect_enlx(self, src: Path) -> None:
        with zipfile.ZipFile(src) as z:
            member = next((m for m in z.namelist()
                           if m.endswith("sdb/sdb.eni")), None)
            if member is None:
                raise LibraryError(f"No sdb/sdb.eni inside {src}")
            out = _cache_dir() / (hashlib.sha1(str(src).encode()).hexdigest()[:12]
                                  + "-sdb.eni")
            with z.open(member) as fin, open(out, "wb") as fout:
                shutil.copyfileobj(fin, fout)
        st = os.stat(src)
        self._src_stat = (st.st_mtime, st.st_size)
        self._open_sqlite(out)
        self._snapshot_path = out

    def _open_sqlite(self, snap: Path) -> None:
        con = sqlite3.connect(f"file:{snap}?mode=ro&immutable=1", uri=True)
        con.row_factory = sqlite3.Row
        ci = lambda a, b: (a.lower() > b.lower()) - (a.lower() < b.lower())
        ddl = " ".join(r[0] or "" for r in con.execute(
            "SELECT sql FROM sqlite_master"))
        builtin = {"binary", "nocase", "rtrim"}
        for name in {m.group(1) for m in _COLLATE_RE.finditer(ddl)}:
            if name.lower() not in builtin:
                con.create_collation(name, ci)
        ok = con.execute("PRAGMA quick_check").fetchone()[0]
        if ok != "ok":
            con.close()
            raise LibraryError(f"Snapshot failed integrity check: {ok}")
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        # macOS .enl stubs name the table enl_refs; sdb.eni uses refs
        if "refs" in tables:
            self._refs_table = "refs"
        elif "enl_refs" in tables:
            self._refs_table = "enl_refs"
        else:
            con.close()
            raise LibraryError(
                f"No refs table in {self.paths.database} (tables: {sorted(tables)})")
        self._con = con

    def refresh_snapshot(self) -> bool:
        """Re-snapshot if the source library changed. Returns True if so."""
        src = self.paths.database
        try:
            st = os.stat(src)
        except FileNotFoundError:
            return False
        if (st.st_mtime, st.st_size) == self._src_stat:
            return False
        self.close()
        self._connect()
        return True

    def close(self) -> None:
        if self._con is not None:
            self._con.close()
            self._con = None

    # -- queries -----------------------------------------------------------

    @property
    def con(self) -> sqlite3.Connection:
        if self._con is None:
            raise LibraryError("Library is closed")
        return self._con

    def _columns(self) -> list[str]:
        have = {r[1] for r in self.con.execute(
            f"PRAGMA table_info('{self._refs_table}')")}
        return [c for c in RECORD_COLUMNS if c in have]

    def search(self, query: str, limit: int = 50) -> list[dict]:
        """AND-of-terms substring search over the common columns."""
        terms = [t for t in re.split(r"\s+", query.strip()) if t]
        cols = self._columns()
        search_cols = [c for c in _SEARCH_COLUMNS if c in cols]
        sql = (f"SELECT {', '.join(cols)} FROM {self._refs_table} "
               f"WHERE COALESCE(trash_state, 0) = 0")
        params: list[str] = []
        for t in terms:
            ors = " OR ".join(f"{c} LIKE ? ESCAPE '\\'" for c in search_cols)
            sql += f" AND ({ors})"
            esc = t.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
            params.extend([f"%{esc}%"] * len(search_cols))
        sql += " ORDER BY id LIMIT ?"
        params.append(limit)  # type: ignore[arg-type]
        return [dict(r) for r in self.con.execute(sql, params)]

    def get(self, record_id: int) -> dict | None:
        cols = self._columns()
        row = self.con.execute(
            f"SELECT {', '.join(cols)} FROM {self._refs_table} WHERE id = ?",
            (record_id,)).fetchone()
        return dict(row) if row else None

    def count(self) -> int:
        return self.con.execute(
            f"SELECT COUNT(*) FROM {self._refs_table} "
            f"WHERE COALESCE(trash_state, 0) = 0").fetchone()[0]

    def attachment_paths(self, record_id: int) -> list[Path]:
        """Resolve internal-pdf:// URIs to files under .Data/PDF/."""
        if self.paths.data_dir is None:
            return []
        try:
            rows = self.con.execute(
                "SELECT file_path FROM file_res WHERE refs_id = ?",
                (record_id,)).fetchall()
        except sqlite3.OperationalError:
            return []
        out = []
        for (uri,) in rows:
            # newer libraries store 'internal-pdf://123/x.pdf', older ones a
            # bare '123/x.pdf' — both relative to .Data/PDF/
            rel = re.sub(r"^internal-pdf://", "", uri or "")
            if rel:
                cand = self.paths.data_dir / "PDF" / rel
                if cand.exists():
                    out.append(cand)
        return out

    @property
    def library_guid(self) -> str:
        """Stable identity for this library, derived from its content (so it
        survives the file moving between machines)."""
        rows = self.con.execute(
            f"SELECT id, COALESCE(title,'') FROM {self._refs_table} "
            f"ORDER BY id LIMIT 5").fetchall()
        h = hashlib.sha1()
        h.update(self.paths.display_name.encode("utf-8", "replace"))
        for rid, title in rows:
            h.update(f"|{rid}:{title}".encode("utf-8", "replace"))
        return h.hexdigest()[:16]

    def reference_type_name(self, rt: int) -> str:
        return REFTYPE_NAMES.get(rt, f"Unknown ({rt})")
