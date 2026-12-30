"""Text that tells a user what to type has to work when typed."""

from __future__ import annotations

import asyncio
import re
import sys

import pytest
from click.testing import CliRunner

from finops.checks import CHECKS
from finops.cli import main
from finops.llm.claude import ClaudeProvider
from finops.llm.openai_provider import OpenAIProvider

GIT_URL = "git+https://github.com/JIUNG9/aws-finops-toolkit.git"


def test_dashboard_hint_keeps_the_extra_and_installs_from_a_clone(monkeypatch):
    monkeypatch.setitem(sys.modules, "uvicorn", None)  # makes the import fail

    result = CliRunner().invoke(main, ["dashboard"])

    assert result.exit_code == 1
    assert "git clone https://github.com/JIUNG9/aws-finops-toolkit.git" in result.output
    assert 'pip install -e ".[web]"' in result.output


@pytest.mark.parametrize(
    ("provider", "module"),
    [(ClaudeProvider, "anthropic"), (OpenAIProvider, "openai")],
)
def test_llm_import_hint_installs_from_git(monkeypatch, provider, module):
    monkeypatch.setitem(sys.modules, module, None)

    with pytest.raises(ImportError) as excinfo:
        asyncio.run(provider(api_key="unused").generate("hello"))

    assert f'pip install "aws-finops-toolkit[ai] @ {GIT_URL}"' in str(excinfo.value)


def test_scan_help_names_only_checks_that_exist():
    result = CliRunner().invoke(main, ["scan", "--help"])

    examples = re.findall(r"(?:--checks|e\.g\.,)\s+([a-z0-9_]+(?:,[a-z0-9_]+)+)", result.output)
    assert examples, result.output
    for example in examples:
        assert set(example.split(",")) <= set(CHECKS), example
