"""Threshold defaults must match what the live checks read.

Regression: eight keys stayed in DEFAULT_THRESHOLDS and config/default.yaml after the checks that
read them were parked, so editing them changed nothing.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from finops.config import DEFAULT_THRESHOLDS

ROOT = Path(__file__).resolve().parents[1]


def test_default_yaml_thresholds_match_defaults() -> None:
    raw = yaml.safe_load((ROOT / "config" / "default.yaml").read_text())
    assert set(raw["thresholds"]) == set(DEFAULT_THRESHOLDS)


def test_every_default_threshold_is_read_by_a_check() -> None:
    sources = "\n".join(p.read_text() for p in (ROOT / "src" / "finops" / "checks").glob("*.py"))
    unread = [k for k in DEFAULT_THRESHOLDS if not re.search(rf"['\"]{k}['\"]", sources)]
    assert unread == []
