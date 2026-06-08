import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "pythonpath"))
sys.path.insert(0, str(ROOT / "tests"))

SAMPLE_ENLX = Path("/Applications/EndNote 21/Examples/Sample_Library_21.enlx")


@pytest.fixture()
def fixture_library(tmp_path):
    from fixtures.build_enl import build_library
    return build_library(tmp_path)


@pytest.fixture(scope="session")
def sample_library(tmp_path_factory):
    """EndNote's own sample library (if EndNote 21 is installed), unpacked to
    a .Data-style folder."""
    if not SAMPLE_ENLX.exists():
        pytest.skip("EndNote 21 sample library not installed")
    root = tmp_path_factory.mktemp("sample") / "Sample.Data"
    with zipfile.ZipFile(SAMPLE_ENLX) as z:
        z.extractall(root)
    return root
