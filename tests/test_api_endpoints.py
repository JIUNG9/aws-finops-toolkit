"""API endpoint smoke tests."""

import tempfile
from pathlib import Path

import pytest
import pytest_asyncio


@pytest_asyncio.fixture
async def app_with_db():
    """Create a FastAPI app with a temporary database."""
    from finops.app import create_app
    from finops.db.database import Database
    from finops.config import load_config
    from finops.services.scanner_service import seed_demo_data

    app = create_app()
    db_path = Path(tempfile.mktemp(suffix=".db"))
    config = load_config()
    db = Database(db_path)
    await db.connect()
    await db.run_migrations()
    app.state.config = config
    app.state.db = db
    app.state.demo = True
    await seed_demo_data(db)

    yield app

    await db.disconnect()
    db_path.unlink(missing_ok=True)


@pytest_asyncio.fixture
async def client(app_with_db):
    """Create a test client."""
    from httpx import AsyncClient, ASGITransport
    transport = ASGITransport(app=app_with_db)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


class TestHealthEndpoint:
    @pytest.mark.asyncio
    async def test_health(self, client):
        r = await client.get("/api/v1/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"


class TestAccountsAPI:
    @pytest.mark.asyncio
    async def test_list_accounts(self, client):
        r = await client.get("/api/v1/accounts")
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    @pytest.mark.asyncio
    async def test_create_account(self, client):
        body = {"name": "Test", "provider": "aws"}
        r = await client.post("/api/v1/accounts", json=body)
        assert r.status_code == 201
        assert r.json()["name"] == "Test"


class TestScansAPI:
    @pytest.mark.asyncio
    async def test_list_scans(self, client):
        r = await client.get("/api/v1/scans")
        assert r.status_code == 200

    @pytest.mark.asyncio
    async def test_trigger_scan(self, client):
        body = {"account_ids": [], "checks": []}
        r = await client.post("/api/v1/scans", json=body)
        assert r.status_code == 201

    @pytest.mark.asyncio
    async def test_trigger_scan_is_pending_until_something_runs_it(self, client):
        r = await client.post("/api/v1/scans", json={"account_ids": [], "checks": []})
        scan = r.json()
        assert scan["status"] == "pending"
        assert scan["started_at"] is None
        again = await client.get(f"/api/v1/scans/{scan['id']}")
        assert again.json()["status"] == "pending"


class TestFindingsAPI:
    @pytest.mark.asyncio
    async def test_list_findings(self, client):
        r = await client.get("/api/v1/findings")
        assert r.status_code == 200
        data = r.json()
        assert len(data) == 4

    @pytest.mark.asyncio
    async def test_watchlist(self, client):
        r = await client.get("/api/v1/findings/watchlist")
        assert r.status_code == 200


class TestErrorBudgetsAPI:
    @pytest.mark.asyncio
    async def test_list_error_budgets(self, client):
        r = await client.get("/api/v1/error-budgets")
        assert r.status_code == 200
        assert len(r.json()) == 4


class TestBudgetsAPI:
    @pytest.mark.asyncio
    async def test_budget_summary_is_not_read_as_a_budget_id(self, client):
        created = await client.post(
            "/api/v1/budgets", json={"name": "team-a", "budget_amount": 1000}
        )
        assert created.status_code == 201

        r = await client.get("/api/v1/budgets/summary")

        assert r.status_code == 200
        assert "team-a" in [b["name"] for b in r.json()]

    @pytest.mark.asyncio
    async def test_unknown_budget_id_is_404(self, client):
        r = await client.get("/api/v1/budgets/does-not-exist")
        assert r.status_code == 404


class TestCostsAPI:
    @pytest.mark.asyncio
    async def test_cost_overview(self, client):
        r = await client.get("/api/v1/costs/overview")
        assert r.status_code == 200
        assert "total_savings_found" in r.json()

    @pytest.mark.asyncio
    async def test_overview_has_no_delta_with_one_scan(self, client):
        body = (await client.get("/api/v1/costs/overview")).json()
        assert body["previous_period_cost"] is None
        assert body["delta"] is None
        assert body["delta_pct"] is None

    @pytest.mark.asyncio
    async def test_overview_compares_with_previous_scan(self, app_with_db, client):
        db = app_with_db.state.db
        account_id = (await db.fetchone("SELECT account_id FROM scans LIMIT 1"))["account_id"]
        first = await db.fetchone("SELECT id FROM scans LIMIT 1")
        before = (await client.get("/api/v1/costs/overview")).json()["current_period_cost"]
        await db.execute(
            "INSERT INTO scans (id, account_id, status) VALUES ('scan-2', ?, 'completed')",
            (account_id,),
        )
        await db.execute(
            """INSERT INTO findings (id, scan_id, account_id, check_name, resource_type, resource_id,
            current_monthly_cost, estimated_monthly_savings) VALUES ('f-2', 'scan-2', ?, 'nat_gateway',
            'nat', 'nat-1', ?, 10)""",
            (account_id, before * 2),
        )
        await db.commit()
        body = (await client.get("/api/v1/costs/overview")).json()
        assert first["id"] != "scan-2"
        assert body["current_period_cost"] == before * 2
        assert body["previous_period_cost"] == before
        assert body["delta"] == before
        assert body["delta_pct"] == 100.0


class TestServicesAPI:
    @pytest.mark.asyncio
    async def test_list_services(self, client):
        r = await client.get("/api/v1/services")
        assert r.status_code == 200

    @pytest.mark.asyncio
    async def test_dependency_graph(self, client):
        r = await client.get("/api/v1/services/dependency-graph")
        assert r.status_code == 200
        assert "nodes" in r.json()


class TestAIAPI:
    @pytest.mark.asyncio
    async def test_analyze(self, client):
        r = await client.post("/api/v1/ai/analyze")
        assert r.status_code == 201


class TestPages:
    @pytest.mark.asyncio
    async def test_all_pages_render(self, client):
        pages = ["/", "/scans", "/findings", "/error-budgets", "/budgets",
                 "/costs", "/services", "/recommendations", "/incidents",
                 "/settings", "/import-export", "/onboarding"]
        for page in pages:
            r = await client.get(page)
            assert r.status_code == 200, \
                f"Page {page} returned {r.status_code}"


class TestAlertsRemoved:
    """Alerts stored a webhook URL and never sent anything; the feature was removed."""

    @pytest.mark.asyncio
    async def test_alerts_page_and_api_are_gone(self, client):
        assert (await client.get("/alerts")).status_code == 404
        assert (await client.get("/api/v1/alerts")).status_code == 404
        assert (await client.post("/api/v1/alerts")).status_code == 404

    @pytest.mark.asyncio
    async def test_nav_has_no_alerts_link(self, client):
        r = await client.get("/")
        assert 'href="/alerts"' not in r.text
