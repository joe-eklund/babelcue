import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def tags(ref):
    return subprocess.run(
        [ROOT / "scripts/image_tags.sh", ref], capture_output=True, text=True
    )


def test_master_publishes_edge_only():
    assert tags("refs/heads/master").stdout == "version=edge\ntags=edge\n"


def test_release_publishes_version_month_and_latest():
    month = VERSION.rpartition(".")[0]
    result = tags(f"refs/tags/v{VERSION}")
    assert result.stdout == f"version={VERSION}\ntags={VERSION} {month} latest\n"


@pytest.mark.parametrize("ref", [
    "refs/tags/v2020.1.0",  # not the version in pyproject.toml
    "refs/tags/v2027.01.0",
    "refs/tags/v2026.13.0",
    "refs/tags/v1.0",
    "refs/heads/other",
])
def test_other_refs_publish_nothing(ref):
    result = tags(ref)
    assert result.returncode == 1
    assert result.stdout == ""
