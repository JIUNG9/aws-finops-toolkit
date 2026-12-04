"""Organization scan tests: accounts come from AWS Organizations, one assumed role per member account."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import boto3
import pytest
from botocore.exceptions import ClientError
from click.testing import CliRunner
from moto import mock_aws

from finops.aws_client import AWSClient, AWSClientError
from finops.cli import main
from finops.config import FinOpsConfig
from finops.scanner import Scanner

REGION = "us-east-1"


@pytest.fixture(autouse=True)
def _aws_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)


def _create_org() -> dict[str, str]:
    """Create an organization with two member accounts and return name -> account id."""
    org = boto3.client("organizations", region_name=REGION)
    org.create_organization(FeatureSet="ALL")
    ids = {}
    for name in ("acme-dev", "acme-prod"):
        status = org.create_account(AccountName=name, Email=f"{name}@example.com")["CreateAccountStatus"]
        ids[name] = status["AccountId"]
    return ids


@mock_aws
def test_list_organization_accounts_returns_active_accounts() -> None:
    ids = _create_org()
    accounts = AWSClient().list_organization_accounts(None)
    by_name = {a["name"]: a for a in accounts}
    assert by_name["acme-dev"]["id"] == ids["acme-dev"]
    assert by_name["acme-prod"]["email"] == "acme-prod@example.com"
    # The management account is listed as well: 2 members + 1 management.
    assert len(accounts) == 3


@mock_aws
def test_list_organization_accounts_skips_suspended_accounts() -> None:
    ids = _create_org()
    boto3.client("organizations", region_name=REGION).close_account(AccountId=ids["acme-dev"])
    names = {a["name"] for a in AWSClient().list_organization_accounts(None)}
    assert "acme-dev" not in names
    assert "acme-prod" in names


def test_list_organization_accounts_wraps_access_denied() -> None:
    client = AWSClient()
    source = MagicMock()
    source.client.return_value.get_paginator.return_value.paginate.side_effect = ClientError(
        {"Error": {"Code": "AccessDeniedException", "Message": "nope"}}, "ListAccounts"
    )
    with patch.object(client, "get_session", return_value=source):
        with pytest.raises(AWSClientError, match="Organizations"):
            client.list_organization_accounts("mgmt")


@mock_aws
def test_scan_organization_scans_each_account_under_its_own_id() -> None:
    ids = _create_org()
    scanner = Scanner(config=FinOpsConfig())
    results = scanner.scan_organization(
        management_profile=None, role_name="FinOpsReadOnly", region=REGION, check_names=["unused_resources"]
    )
    scanned = {a.account_name: a.account_id for a in results.accounts}
    assert scanned["acme-dev"] == ids["acme-dev"]
    assert scanned["acme-prod"] == ids["acme-prod"]
    assert all(not a.errors for a in results.accounts)


@mock_aws
def test_scan_organization_keeps_going_when_one_role_cannot_be_assumed() -> None:
    ids = _create_org()
    scanner = Scanner(config=FinOpsConfig())
    real_assume = scanner.aws_client.assume_role

    def flaky(source_profile, account_id, role_name, region=None, session_name="finops-toolkit"):
        if account_id == ids["acme-dev"]:
            raise AWSClientError(f"Could not assume role in {account_id}")
        return real_assume(source_profile, account_id, role_name, region, session_name)

    with patch.object(scanner.aws_client, "assume_role", side_effect=flaky):
        results = scanner.scan_organization(
            management_profile=None, role_name="FinOpsReadOnly", region=REGION, check_names=["unused_resources"]
        )

    by_name = {a.account_name: a for a in results.accounts}
    assert by_name["acme-dev"].errors and by_name["acme-dev"].findings == []
    assert by_name["acme-prod"].errors == []
    assert by_name["acme-prod"].account_id == ids["acme-prod"]


def test_scan_org_flag_exits_with_error_when_accounts_cannot_be_listed() -> None:
    error = ClientError({"Error": {"Code": "AccessDenied", "Message": "nope"}}, "ListAccounts")
    with patch("finops.aws_client.AWSClient.list_organization_accounts", side_effect=AWSClientError(str(error))):
        result = CliRunner().invoke(main, ["scan", "--org", "--management-profile", "mgmt"])
    assert result.exit_code == 1
    assert "Error" in result.output
