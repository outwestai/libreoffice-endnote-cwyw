from pathlib import Path

import pytest

from enlx.backend.endnote_db import (EndNoteLibrary, LibraryError,
                                     resolve_library)


class TestResolve:
    def test_enl_with_data_dir(self, fixture_library):
        paths = resolve_library(fixture_library)
        assert paths.database.name == "sdb.eni"
        assert paths.data_dir.name == "Fixture.Data"
        assert paths.display_name == "Fixture"

    def test_data_dir_direct(self, fixture_library):
        data = fixture_library.with_name("Fixture.Data")
        paths = resolve_library(data)
        assert paths.database.name == "sdb.eni"

    def test_missing(self, tmp_path):
        with pytest.raises(LibraryError):
            resolve_library(tmp_path / "nope.enl")

    def test_unrecognized(self, tmp_path):
        f = tmp_path / "x.txt"
        f.write_text("hi")
        with pytest.raises(LibraryError):
            resolve_library(f)


class TestQueries:
    def test_count_excludes_trash(self, fixture_library):
        lib = EndNoteLibrary.open(fixture_library)
        assert lib.count() == 8  # 9 fixture records, 1 in trash

    def test_search_single_term(self, fixture_library):
        lib = EndNoteLibrary.open(fixture_library)
        hits = lib.search("echolocation")
        titles = {h["title"] for h in hits}
        assert "Plant classification from bat-like echolocation signals" in titles
        assert "Echolocation in the dark" in titles

    def test_search_terms_are_anded(self, fixture_library):
        lib = EndNoteLibrary.open(fixture_library)
        hits = lib.search("yovel nature")
        assert len(hits) == 1
        assert hits[0]["secondary_title"] == "Nature"

    def test_search_never_returns_trash(self, fixture_library):
        lib = EndNoteLibrary.open(fixture_library)
        assert lib.search("Trashy") == []

    def test_search_escapes_like_wildcards(self, fixture_library):
        lib = EndNoteLibrary.open(fixture_library)
        assert lib.search("100%") == []

    def test_get(self, fixture_library):
        lib = EndNoteLibrary.open(fixture_library)
        rec = lib.search("Global tuberculosis")[0]
        again = lib.get(rec["id"])
        assert again["title"] == "Global tuberculosis report"
        assert lib.get(99999) is None

    def test_snapshot_isolated_from_source(self, fixture_library):
        """Snapshot reads must not see writes made after open()."""
        import sqlite3
        lib = EndNoteLibrary.open(fixture_library)
        before = lib.count()
        src = lib.paths.database
        con = sqlite3.connect(src)
        con.execute("INSERT INTO refs (reference_type, title, year) "
                    "VALUES (0, 'Added later', '2026')")
        con.commit()
        con.close()
        assert lib.count() == before
        assert lib.refresh_snapshot() is True
        assert lib.count() == before + 1

    def test_library_guid_stable(self, fixture_library):
        a = EndNoteLibrary.open(fixture_library).library_guid
        b = EndNoteLibrary.open(fixture_library).library_guid
        assert a == b and len(a) == 16


class TestSampleLibrary:
    """Against EndNote 21's own sample library (skipped if not installed)."""

    def test_open_and_count(self, sample_library):
        lib = EndNoteLibrary.open(sample_library)
        assert lib.count() > 150

    def test_search_bats(self, sample_library):
        lib = EndNoteLibrary.open(sample_library)
        hits = lib.search("echolocation bats", limit=10)
        assert hits
        for h in hits:
            assert h["reference_type"] in range(0, 58)

    def test_attachments_resolve(self, sample_library):
        lib = EndNoteLibrary.open(sample_library)
        any_files = []
        for rid in [r["id"] for r in lib.search("", limit=200)]:
            any_files.extend(lib.attachment_paths(rid))
        assert any_files, "sample library ships PDFs; none resolved"
        assert all(p.exists() for p in any_files)
