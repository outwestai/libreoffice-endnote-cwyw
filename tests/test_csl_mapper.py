from enlx.backend.csl_mapper import (parse_doi, parse_issued, parse_name,
                                     parse_names, to_csl)
from enlx.backend.endnote_db import EndNoteLibrary


class TestNames:
    def test_simple(self):
        assert parse_name("Yovel, Y.") == {"family": "Yovel", "given": "Y."}

    def test_particle_stays_in_family(self):
        assert parse_name("van der Berg, J.") == {
            "family": "van der Berg", "given": "J."}

    def test_corporate_trailing_comma(self):
        assert parse_name("World Health Organization,") == {
            "literal": "World Health Organization"}

    def test_suffix(self):
        assert parse_name("Smith, John A., Jr.") == {
            "family": "Smith", "given": "John A.", "suffix": "Jr."}

    def test_bare_multiword_is_literal(self):
        assert parse_name("Plos One") == {"literal": "Plos One"}

    def test_cr_separated_list(self):
        names = parse_names("Jen, P. H.\rWu, C. H.")
        assert [n["family"] for n in names] == ["Jen", "Wu"]

    def test_mixed_line_endings(self):
        assert len(parse_names("A, B.\r\nC, D.\nE, F.")) == 3


class TestDates:
    def test_year_only(self):
        assert parse_issued("2008", None) == {"date-parts": [[2008]]}

    def test_year_and_month(self):
        assert parse_issued("2008", "Mar") == {"date-parts": [[2008, 3]]}

    def test_year_month_day(self):
        assert parse_issued("2021", "March 12") == {"date-parts": [[2021, 3, 12]]}

    def test_in_press(self):
        assert parse_issued("in press", None) == {"literal": "in press"}

    def test_empty(self):
        assert parse_issued("", "") is None


class TestDoi:
    def test_artn_prefix_line_skipped(self):
        assert parse_doi("ARTN e1000032\r10.1371/journal.pcbi.1000032") == \
            "10.1371/journal.pcbi.1000032"

    def test_url_form(self):
        assert parse_doi("https://doi.org/10.1000/xyz") == "10.1000/xyz"

    def test_doi_colon_prefix(self):
        assert parse_doi("doi: 10.1000/xyz") == "10.1000/xyz"

    def test_none(self):
        assert parse_doi(None) is None
        assert parse_doi("not a doi") is None


class TestToCsl:
    def _records(self, fixture_library):
        lib = EndNoteLibrary.open(fixture_library)
        guid = lib.library_guid
        return {r["title"]: to_csl(r, guid)
                for r in lib.search("", limit=100)}, guid

    def test_journal_article(self, fixture_library):
        items, guid = self._records(fixture_library)
        it = items["Plant classification from bat-like echolocation signals"]
        assert it["type"] == "article-journal"
        assert it["container-title"] == "Plos Computational Biology"
        assert it["volume"] == "4" and it["issue"] == "3"
        assert it["DOI"] == "10.1371/journal.pcbi.1000032"
        assert it["issued"] == {"date-parts": [[2008, 3]]}
        assert it["author"][0] == {"family": "Yovel", "given": "Y."}
        assert it["id"].startswith(f"EN:{guid}:")

    def test_book_corporate_author(self, fixture_library):
        items, _ = self._records(fixture_library)
        it = items["Global tuberculosis report"]
        assert it["type"] == "book"
        assert it["author"] == [{"literal": "World Health Organization"}]
        assert it["publisher"] == "WHO Press"
        assert it["publisher-place"] == "Geneva"
        assert it["ISBN"] == "978-92-4-156571-4"

    def test_book_section(self, fixture_library):
        items, _ = self._records(fixture_library)
        it = items["Chapter on things"]
        assert it["type"] == "chapter"
        assert it["container-title"] == "The Big Book of Things"
        assert [e["family"] for e in it["editor"]] == ["Editor", "Helper"]
        assert it["page"] == "12-34"
        assert it["author"][0]["suffix"] == "Jr."

    def test_thesis(self, fixture_library):
        items, _ = self._records(fixture_library)
        it = items["A PhD thesis"]
        assert it["type"] == "thesis"
        assert it["publisher"] == "University of Somewhere"
        assert it["genre"] == "PhD thesis"

    def test_edited_book_authors_become_editors(self, fixture_library):
        items, _ = self._records(fixture_library)
        it = items["The Oxford handbook of comparative evolutionary psychology"]
        assert it["type"] == "book"
        assert "author" not in it
        assert [e["family"] for e in it["editor"]] == ["Vonk", "Shackelford"]

    def test_webpage_url_and_accessed(self, fixture_library):
        items, _ = self._records(fixture_library)
        it = items["The Agreement on the Conservation of Bats"]
        assert it["type"] == "webpage"
        assert it["URL"] == "https://www.eurobats.org"  # first line only
        assert it["accessed"] == {"date-parts": [[2021, 3, 12]]}

    def test_in_press_literal(self, fixture_library):
        items, _ = self._records(fixture_library)
        it = items["Forthcoming wisdom"]
        assert it["issued"] == {"literal": "in press"}

    def test_sample_library_all_records_map(self, sample_library):
        lib = EndNoteLibrary.open(sample_library)
        guid = lib.library_guid
        records = lib.search("", limit=500)
        assert len(records) > 150
        for rec in records:
            item = to_csl(rec, guid)
            assert item["type"], f"record {rec['id']} got no CSL type"
            assert item["id"] == f"EN:{guid}:{rec['id']}"
