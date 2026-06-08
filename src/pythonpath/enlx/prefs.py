"""Document preferences stored as chunked user-defined document properties.

A single JSON blob is split across ENLX_PREF_1..n properties of <=250 chars
each (long values survive .odt fine, but converters and the .docx
custom-property round trip can truncate, so chunking is the safe pattern).
"""
from __future__ import annotations

import json

PREF_PREFIX = "ENLX_PREF_"
CHUNK = 250

DEFAULTS = {
    "version": 1,
    "styleId": "",        # CSL style id or bundled file stem ("apa")
    "libraryPath": "",    # path to .enl/.enlp/.Data
    "locale": "en-US",
}


def encode_chunks(prefs: dict) -> list[tuple[str, str]]:
    blob = json.dumps(prefs, ensure_ascii=False, separators=(",", ":"))
    chunks = [blob[i:i + CHUNK] for i in range(0, len(blob), CHUNK)] or [""]
    return [(f"{PREF_PREFIX}{i + 1}", c) for i, c in enumerate(chunks)]


def decode_chunks(props: dict[str, str]) -> dict | None:
    """props: all user-defined properties of the document."""
    chunks = []
    i = 1
    while f"{PREF_PREFIX}{i}" in props:
        chunks.append(props[f"{PREF_PREFIX}{i}"])
        i += 1
    if not chunks:
        return None
    try:
        out = json.loads("".join(chunks))
    except ValueError:
        return None
    return {**DEFAULTS, **out} if isinstance(out, dict) else None


# --- UNO-facing helpers (imported lazily by the document layer) -----------

def read_prefs(doc) -> dict | None:
    """Read prefs from a Writer document's user-defined properties."""
    container = doc.getDocumentProperties().getUserDefinedProperties()
    info = container.getPropertySetInfo()
    props = {p.Name: container.getPropertyValue(p.Name)
             for p in info.getProperties()
             if p.Name.startswith(PREF_PREFIX)}
    return decode_chunks({k: str(v) for k, v in props.items()})


def write_prefs(doc, prefs: dict) -> None:
    container = doc.getDocumentProperties().getUserDefinedProperties()
    info = container.getPropertySetInfo()
    for p in list(info.getProperties()):
        if p.Name.startswith(PREF_PREFIX):
            container.removeProperty(p.Name)
    for name, value in encode_chunks(prefs):
        # 0 = no attribute flags; string-typed property
        container.addProperty(name, 0, value)
