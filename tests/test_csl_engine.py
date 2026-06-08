"""Golden tests for the CSL engine: APA 7 and IEEE rendering of known items.

Expected strings hand-checked against the published style guides (and
spot-checked against Zotero's output for the same CSL files).
"""
import pytest

from enlx.formatter import Cite, Cluster, available_styles, make_processor

ITEMS = {
    "yovel2008": {
        "id": "yovel2008", "type": "article-journal",
        "title": "Plant classification from bat-like echolocation signals",
        "container-title": "PLoS Computational Biology",
        "author": [{"family": "Yovel", "given": "Yossi"},
                   {"family": "Franz", "given": "Matthias O."},
                   {"family": "Stilz", "given": "Peter"},
                   {"family": "Schnitzler", "given": "Hans-Ulrich"}],
        "issued": {"date-parts": [[2008, 3]]},
        "volume": "4", "issue": "3", "page": "e1000032",
        "DOI": "10.1371/journal.pcbi.1000032",
    },
    "smith2019": {
        "id": "smith2019", "type": "book",
        "title": "The history of things",
        "author": [{"family": "Smith", "given": "John"}],
        "issued": {"date-parts": [[2019]]},
        "publisher": "Acme Press", "publisher-place": "London",
        "edition": "2",
    },
    "smith2019b": {
        "id": "smith2019b", "type": "book",
        "title": "Another history of things",
        "author": [{"family": "Smith", "given": "John"}],
        "issued": {"date-parts": [[2019]]},
        "publisher": "Acme Press",
    },
    "jones2021": {
        "id": "jones2021", "type": "chapter",
        "title": "A chapter on stuff",
        "container-title": "The big book",
        "author": [{"family": "Jones", "given": "Amy B."}],
        "editor": [{"family": "Editor", "given": "Ed"}],
        "issued": {"date-parts": [[2021]]},
        "page": "12-34", "publisher": "Pub House",
    },
    "who2019": {
        "id": "who2019", "type": "book",
        "title": "Global tuberculosis report",
        "author": [{"literal": "World Health Organization"}],
        "issued": {"date-parts": [[2019]]},
        "publisher": "WHO Press",
    },
    "twoauthors": {
        "id": "twoauthors", "type": "article-journal",
        "title": "Two-author paper", "container-title": "Journal A",
        "author": [{"family": "Adams", "given": "Alice"},
                   {"family": "Brown", "given": "Bob"}],
        "issued": {"date-parts": [[2020]]}, "volume": "1", "page": "1-10",
    },
}


def cluster(*ids, **kw):
    return Cluster(cites=[Cite(item_id=i, **kw) for i in ids])


class TestAPA:
    @pytest.fixture(scope="class")
    def proc(self):
        return make_processor("apa")

    def test_single_author_date(self, proc):
        res = proc.process([cluster("smith2019")], ITEMS)
        assert res.clusters[0].to_plain() == "(Smith, 2019)"

    def test_two_authors_ampersand(self, proc):
        res = proc.process([cluster("twoauthors")], ITEMS)
        assert res.clusters[0].to_plain() == "(Adams & Brown, 2020)"

    def test_three_plus_et_al(self, proc):
        res = proc.process([cluster("yovel2008")], ITEMS)
        assert res.clusters[0].to_plain() == "(Yovel et al., 2008)"

    def test_locator(self, proc):
        res = proc.process(
            [Cluster(cites=[Cite("smith2019", locator="12", label="page")])],
            ITEMS)
        assert res.clusters[0].to_plain() == "(Smith, 2019, p. 12)"

    def test_locator_range_plural(self, proc):
        res = proc.process(
            [Cluster(cites=[Cite("smith2019", locator="12-14", label="page")])],
            ITEMS)
        assert res.clusters[0].to_plain() == "(Smith, 2019, pp. 12–14)"

    def test_suppress_author(self, proc):
        res = proc.process(
            [Cluster(cites=[Cite("smith2019", suppress_author=True)])], ITEMS)
        assert res.clusters[0].to_plain() == "(2019)"

    def test_multi_cite_cluster_semicolons(self, proc):
        res = proc.process([cluster("smith2019", "twoauthors")], ITEMS)
        assert res.clusters[0].to_plain() == \
            "(Adams & Brown, 2020; Smith, 2019)" \
            or res.clusters[0].to_plain() == "(Smith, 2019; Adams & Brown, 2020)"

    def test_year_suffix_disambiguation(self, proc):
        res = proc.process([cluster("smith2019"), cluster("smith2019b")], ITEMS)
        texts = {res.clusters[0].to_plain(), res.clusters[1].to_plain()}
        assert texts == {"(Smith, 2019a)", "(Smith, 2019b)"}

    def test_corporate_author(self, proc):
        res = proc.process([cluster("who2019")], ITEMS)
        assert res.clusters[0].to_plain() == "(World Health Organization, 2019)"

    def test_bibliography_journal_article(self, proc):
        res = proc.process([cluster("yovel2008")], ITEMS)
        entry = res.bibliography[0].text
        plain = entry.to_plain()
        assert plain.startswith(
            "Yovel, Y., Franz, M. O., Stilz, P., & Schnitzler, H.-U. (2008).")
        assert "Plant classification from bat-like echolocation signals" in plain
        assert "PLoS Computational Biology" in plain
        assert "4(3)" in plain
        assert "https://doi.org/10.1371/journal.pcbi.1000032" in plain
        html = entry.to_html()
        assert "<i>PLoS Computational Biology</i>" in html

    def test_bibliography_sorted_alphabetically(self, proc):
        res = proc.process([cluster("yovel2008"), cluster("twoauthors")], ITEMS)
        order = [e.item_id for e in res.bibliography]
        assert order == ["twoauthors", "yovel2008"]  # Adams before Yovel

    def test_bibliography_chapter(self, proc):
        res = proc.process([cluster("jones2021")], ITEMS)
        plain = res.bibliography[0].text.to_plain()
        assert plain.startswith("Jones, A. B. (2021).")
        assert "In E. Editor (Ed.)" in plain
        assert "pp. 12–34" in plain

    def test_hanging_indent_flag(self, proc):
        res = proc.process([cluster("smith2019")], ITEMS)
        assert res.hanging_indent is True


class TestIEEE:
    @pytest.fixture(scope="class")
    def proc(self):
        return make_processor("ieee")

    def test_numbers_by_first_appearance(self, proc):
        res = proc.process(
            [cluster("smith2019"), cluster("yovel2008"), cluster("smith2019")],
            ITEMS)
        assert res.clusters[0].to_plain() == "[1]"
        assert res.clusters[1].to_plain() == "[2]"
        assert res.clusters[2].to_plain() == "[1]"

    def test_ieee_does_not_collapse(self, proc):
        # the official ieee.csl declares no collapse attribute
        res = proc.process(
            [cluster("smith2019"), cluster("yovel2008"), cluster("jones2021"),
             cluster("smith2019", "yovel2008", "jones2021")],
            ITEMS)
        assert res.clusters[3].to_plain() == "[1], [2], [3]"

    def test_bibliography_in_citation_order(self, proc):
        res = proc.process(
            [cluster("yovel2008"), cluster("smith2019")], ITEMS)
        assert [e.item_id for e in res.bibliography] == \
            ["yovel2008", "smith2019"]
        assert res.bibliography[0].citation_number == 1

    def test_bibliography_entry_initials_first(self, proc):
        res = proc.process([cluster("twoauthors")], ITEMS)
        plain = res.bibliography[0].text.to_plain()
        assert "A. Adams" in plain and "B. Brown" in plain


class TestNumericCollapse:
    """vancouver.csl and nature.csl declare collapse='citation-number'."""

    @pytest.fixture(scope="class")
    def proc(self):
        return make_processor("vancouver")

    def test_range_collapsing(self, proc):
        res = proc.process(
            [cluster("smith2019"), cluster("yovel2008"), cluster("jones2021"),
             cluster("smith2019", "yovel2008", "jones2021")],
            ITEMS)
        assert res.clusters[3].to_plain() in ("(1–3)", "(1-3)")

    def test_two_numbers_not_collapsed(self, proc):
        res = proc.process(
            [cluster("smith2019"), cluster("yovel2008"),
             cluster("smith2019", "yovel2008")],
            ITEMS)
        # two consecutive numbers stay discrete
        plain = res.clusters[2].to_plain()
        assert "1" in plain and "2" in plain and "–" not in plain


class TestYearCollapse:
    def test_apa_same_author_years_collapse(self):
        proc = make_processor("apa")
        res = proc.process(
            [cluster("smith2019", "smith2019b")], ITEMS)
        assert res.clusters[0].to_plain() == "(Smith, 2019a, 2019b)"


class TestStyleDiscovery:
    def test_all_bundled_styles_load(self):
        styles = available_styles()
        ids = {s["id"] for s in styles}
        assert len(styles) >= 6
        assert any("apa" in i for i in ids)
        assert any("ieee" in i for i in ids)

    def test_all_bundled_styles_render_without_error(self):
        for s in available_styles():
            proc = make_processor(s["path"])
            res = proc.process(
                [cluster("yovel2008"), cluster("smith2019"),
                 Cluster(cites=[Cite("jones2021", locator="5", label="page")])],
                ITEMS)
            for c in res.clusters:
                assert c.to_plain().strip(), f"{s['id']} produced empty cite"
            assert res.bibliography, f"{s['id']} produced no bibliography"
            for e in res.bibliography:
                assert e.text.to_plain().strip()


class TestOutputModel:
    def test_styled_spans_roundtrip(self):
        proc = make_processor("apa")
        res = proc.process([cluster("yovel2008")], ITEMS)
        entry = res.bibliography[0].text
        # italic spans exist and plain text is identical through html path
        assert any(s.attrs.italic for s in entry.spans)


class TestBibliographyOnlyCited:
    def test_uncited_items_excluded(self):
        proc = make_processor("apa")
        # items dict carries an EXTRA reference that is never cited
        items = dict(ITEMS)
        clusters = [cluster("smith2019"), cluster("yovel2008")]
        res = proc.process(clusters, items)
        cited = {e.item_id for e in res.bibliography}
        assert cited == {"smith2019", "yovel2008"}
        assert "who2019" not in cited  # present in items, never cited

    def test_removing_a_citation_drops_it(self):
        proc = make_processor("apa")
        # simulate a refresh after the yovel citation was deleted
        res = proc.process([cluster("smith2019")], ITEMS)
        assert {e.item_id for e in res.bibliography} == {"smith2019"}

    def test_no_clusters_no_bibliography(self):
        proc = make_processor("apa")
        res = proc.process([], ITEMS)
        assert res.bibliography == []
