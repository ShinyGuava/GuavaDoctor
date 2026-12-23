import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def media(tmp_path_factory) -> Path:
    """Dataset media folder; generated in a temporary place when it is not present."""
    local = ROOT / "dataset" / "media"
    if local.is_dir() and any(local.iterdir()):
        return local
    out = tmp_path_factory.mktemp("dataset")
    subprocess.run([sys.executable, str(ROOT / "dataset" / "generate_dataset.py"), "--out", str(out)],
                   check=True)
    return out / "media"
