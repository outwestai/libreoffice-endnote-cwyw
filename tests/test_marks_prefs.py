import json

from enlx import marks
from enlx.prefs import decode_chunks, encode_chunks, DEFAULTS


class TestMarkCodec:
    def test_roundtrip(self):
        cluster = marks.make_cluster(
            [{"id": "EN:abc:1", "locator": "12-14", "label": "page",
              "itemData": {"id": "EN:abc:1", "type": "book",
                           "title": "T" * 5000}}],  # large payload
            formatted="(Smith, 2019)")
        name = marks.encode(cluster)
        assert marks.is_ours(name)
        parsed = marks.parse(name)
        assert parsed == cluster

    def test_unique_names_for_identical_clusters(self):
        cluster = {"citationID": "x", "citationItems": [], "properties": {}}
        assert marks.encode(cluster) != marks.encode(cluster)

    def test_parse_rejects_foreign_marks(self):
        assert marks.parse("some bookmark") is None
        assert marks.parse("ZOTERO_ITEM CSL_CITATION {} abc") is None

    def test_parse_corrupt_json(self):
        assert marks.parse(marks.PREFIX + "{not json} xyz") is None

    def test_json_with_braces_in_strings(self):
        cluster = marks.make_cluster(
            [{"id": "x", "itemData": {"title": "has } brace {"}}])
        assert marks.parse(marks.encode(cluster)) == cluster

    def test_bibl_roundtrip(self):
        name = marks.encode_bibl({"a": 1})
        assert marks.is_bibl(name)
        assert marks.parse_bibl(name) == {"a": 1}


class TestPrefsChunking:
    def test_roundtrip_small(self):
        p = {**DEFAULTS, "styleId": "apa", "libraryPath": "/x/y.enl"}
        chunks = dict(encode_chunks(p))
        assert decode_chunks(chunks) == p

    def test_roundtrip_long_path(self):
        p = {**DEFAULTS, "libraryPath": "/very/long/" + "x" * 600}
        pairs = encode_chunks(p)
        assert all(len(v) <= 250 for _, v in pairs)
        assert len(pairs) >= 3
        assert decode_chunks(dict(pairs)) == p

    def test_decode_missing(self):
        assert decode_chunks({}) is None

    def test_decode_fills_defaults(self):
        chunks = dict(encode_chunks({"version": 1, "styleId": "ieee"}))
        out = decode_chunks(chunks)
        assert out["styleId"] == "ieee"
        assert out["locale"] == "en-US"
