"""A non-editable install ships only .py files plus what package-data lists."""

from __future__ import annotations

from pathlib import Path

import pytest

tomllib = pytest.importorskip("tomllib")  # 3.11+

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "src" / "finops"


def test_every_data_file_in_the_package_is_listed_in_package_data():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    patterns = config["tool"]["setuptools"]["package-data"]["finops"]
    listed = {path for pattern in patterns for path in PACKAGE.glob(pattern)}
    data_files = {
        path for path in PACKAGE.rglob("*")
        if path.is_file() and path.suffix not in {".py", ".pyc"}
    }

    assert sorted(data_files - listed) == []


@pytest.mark.parametrize("relative", ["db/migrations/001_initial.sql", "templates/report.html.j2"])
def test_files_read_at_runtime_live_inside_the_package(relative):
    assert (PACKAGE / relative).is_file()
