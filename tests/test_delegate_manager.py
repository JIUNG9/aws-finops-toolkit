"""DelegateManager must not report a scan it never ran as completed."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
import pytest_asyncio

from finops.db.database import Database
from finops.delegates.manager import DelegateManager


@pytest_asyncio.fixture
async def db():
    path = Path(tempfile.mktemp(suffix=".db"))
    database = Database(path)
    await database.connect()
    await database.run_migrations()
    await database.execute(
        "INSERT INTO cloud_accounts (id, provider, name, config) VALUES (?, ?, ?, ?)",
        ("acct-1", "aws", "Acme", "{}"),
    )
    await database.execute(
        "INSERT INTO scans (id, account_id, status) VALUES (?, ?, 'pending')",
        ("scan-1", "acct-1"),
    )
    await database.commit()
    yield database
    await database.disconnect()
    path.unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_scan_fails_with_not_implemented_instead_of_completing(db):
    manager = DelegateManager(db)
    await manager._execute_scan("acct-1", "scan-1")

    row = await db.fetchone("SELECT status, error_message, total_findings FROM scans WHERE id = ?", ("scan-1",))
    assert row["status"] == "failed"
    assert "not implemented" in row["error_message"]
    assert manager.get_status("scan-1") == "unknown"


@pytest.mark.asyncio
async def test_unknown_account_still_fails_with_its_own_error(db):
    manager = DelegateManager(db)
    await manager._execute_scan("missing", "scan-1")

    row = await db.fetchone("SELECT status, error_message FROM scans WHERE id = ?", ("scan-1",))
    assert row["status"] == "failed"
    assert "missing" in row["error_message"]
