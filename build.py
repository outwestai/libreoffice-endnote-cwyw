#!/usr/bin/env python3
"""Build dist/endnote-cwyw-<version>.oxt from src/ (stdlib only).

The version comes from the VERSION file and is stamped into description.xml
at build time.
"""
import re
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
DIST = ROOT / "dist"


REPO = "outwestai/libreoffice-endnote-cwyw"


def _stamp_update_feed(version: str) -> None:
    """Keep update/update.xml in sync with VERSION (version + download URL)."""
    feed = ROOT / "update" / "update.xml"
    if not feed.exists():
        return
    text = feed.read_text(encoding="utf-8")
    text = re.sub(r'(<version value=")[^"]*(")', rf"\g<1>{version}\g<2>", text)
    text = re.sub(
        r'(releases/download/)v[^/]+/endnote-cwyw-[^"]+\.oxt',
        rf"\g<1>v{version}/endnote-cwyw-{version}.oxt", text)
    feed.write_text(text, encoding="utf-8")


def main() -> None:
    version = (ROOT / "VERSION").read_text().strip()
    _stamp_update_feed(version)
    DIST.mkdir(exist_ok=True)
    out = DIST / f"endnote-cwyw-{version}.oxt"
    if out.exists():
        out.unlink()

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(SRC.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            rel = path.relative_to(SRC)
            if rel.as_posix() == "description.xml":
                content = path.read_text(encoding="utf-8")
                content = re.sub(r'(<version value=")[^"]*(")',
                                 rf"\g<1>{version}\g<2>", content)
                z.writestr(str(rel), content)
            else:
                z.write(path, str(rel))
    print(f"Built {out}")


if __name__ == "__main__":
    main()
