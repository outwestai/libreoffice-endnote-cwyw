"""Citation storage codec: ReferenceMark names carry the citation payload.

Mark name format (Zotero-compatible shape, our prefix):
    ENLX_ITEM CSL_CITATION {json} rrrrrrrr

The JSON embeds full CSL-JSON itemData for every cite (traveling library), so
a document remains refreshable on a machine without the EndNote library.

Pure string/JSON logic only — no UNO imports — so it is unit-testable.
"""
from __future__ import annotations

import json
import random
import string

PREFIX = "ENLX_ITEM CSL_CITATION "
BIBL_PREFIX = "ENLX_BIBL "


def _rnd(n: int = 8) -> str:
    return "".join(random.choice(string.ascii_lowercase + string.digits)
                   for _ in range(n))


def new_citation_id() -> str:
    return _rnd(8)


def encode(cluster: dict) -> str:
    """Citation cluster dict -> ReferenceMark name."""
    return PREFIX + json.dumps(cluster, ensure_ascii=False,
                               separators=(",", ":")) + " " + _rnd()


def is_ours(name: str) -> bool:
    return name.startswith(PREFIX)


def parse(name: str) -> dict | None:
    """ReferenceMark name -> citation cluster dict (None if not ours/corrupt)."""
    if not is_ours(name):
        return None
    body = name[len(PREFIX):]
    # strip the trailing " rnd" suffix: find the end of the JSON object
    end = body.rfind("}")
    if end == -1:
        return None
    try:
        return json.loads(body[:end + 1])
    except ValueError:
        return None


def make_cluster(cites: list[dict], formatted: str = "") -> dict:
    """Build the payload stored in a mark.

    cites: [{"id", "locator", "label", "prefix", "suffix",
             "suppress-author", "itemData"}]
    """
    return {
        "citationID": new_citation_id(),
        "citationItems": cites,
        "properties": {"formattedCitation": formatted,
                       "plainCitation": formatted},
    }


def encode_bibl(params: dict | None = None) -> str:
    """Bibliography TextSection name."""
    return (BIBL_PREFIX
            + json.dumps(params or {}, separators=(",", ":"))
            + " CSL_BIBLIOGRAPHY " + _rnd())


def is_bibl(name: str) -> bool:
    return name.startswith(BIBL_PREFIX)


def parse_bibl(name: str) -> dict | None:
    if not is_bibl(name):
        return None
    body = name[len(BIBL_PREFIX):]
    end = body.rfind("}")
    if end == -1:
        return None
    try:
        return json.loads(body[:end + 1])
    except ValueError:
        return None
