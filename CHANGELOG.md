# Changelog

Notable changes to this project. Format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versioning follows
[PEP 440](https://peps.python.org/pep-0440/).

## [Unreleased]

### Added

- `finops scan --org` scans every active account in AWS Organizations: it lists accounts with
  `organizations:ListAccounts`, assumes `--role-name` in each and runs the checks. It printed "not yet
  implemented" and scanned nothing. A member account whose role cannot be assumed gets an error entry;
  the others still run. Tests use moto's `organizations` extra (already part of the `moto` dev dependency).
- Live error budgets for the safety gate: the `slo` config section maps a service name to a PromQL query
  that returns the remaining budget ratio. The gate reads Prometheus for those services (stdlib `urllib`,
  no new dependency). A failed read gives a `caution` verdict, never `safe`.

### Fixed

- `finops dashboard` started from a non-editable install (`pip install git+...`) exited with `no such table: scans`,
  because the SQL migrations were not in the package. The migrations and the report template moved into `src/finops/`,
  and the LLM prompt files are packaged too.
- Install hints no longer name PyPI, where the package is not published. The `ai` extra installs from
  the Git URL; `finops dashboard` says to clone and `pip install -e ".[web]"`. That hint also printed
  without `[web]`, because the console read it as a style tag.
- `finops scan --help` no longer gives the removed `ec2_rightsizing` as a `--checks` example.
- `examples/`: install from source, run the 4 existing checks, put `--config` before the subcommand, and write the
  AWS profiles the CI example relies on. The IAM policies now list the actions the checks call.
- `POST /api/v1/import` returns 400 when a finding names a `scan_id` or `account_id` that is not in the database, or an error budget names an unknown `service_id`. The message gives the row and the field, and nothing from the file is imported. Before, these returned 500 (a foreign key failure).
- `POST /api/v1/import` returns 400 with a reason for a file that is not JSON, is not a list, has a row without an `id`, or holds rows that are neither findings nor error budgets. Before, these returned 500 (a `KeyError` or `JSONDecodeError`), and the last case returned 200 with all counts 0. Rows are checked before the first insert, so a bad row no longer leaves a partial import.
- `GET /api/v1/budgets/summary` returned 404 "Budget not found" because the route was declared after
  `/budgets/{budget_id}`, which matched `summary` as a budget id. The route is now declared first.
- Removed the Alerts page, the `/api/v1/alerts` routes and `services/alert_service.py`. The page stored a Slack webhook URL, but no code ever sent an alert: `check_budget_alerts` and `check_error_budget_alerts` had no caller and no test. The `alerts` table stays in the schema so existing databases are untouched. Slack alerts would need a trigger (after a budget or error-budget update) and a check of the webhook URL before the server posts to it.
- Removed 8 threshold keys that no check reads from `DEFAULT_THRESHOLDS` and `config/default.yaml`: `ec2_cpu_avg_percent`, `ec2_lookback_days`, `workspace_stale_days`, `storage_gw_idle_days`, `log_inactive_days`, `log_retention_non_prod_days`, `log_retention_prod_days`, `log_ingestion_threshold_gb`. They belonged to checks that were parked earlier, so changing them had no effect. A `finops.yaml` that still sets them loads as before and the values are ignored.
- `nat_gateway` reads `thresholds.nat_idle_days` for its CloudWatch window and the monthly extrapolation. The setting existed in `config/default.yaml` (14) and was ignored; the check always used 7 days. The default window is now 14 days, so default-config scans flag a gateway only after 14 days with no traffic. The finding detail `bytes_processed_7d` is now `bytes_processed_window`, plus `window_days`. A value below 1 raises `ValueError`.
- mypy `python_version` is 3.10, matching `requires-python`. It was 3.9, so mypy printed "Python 3.9 is not supported" on every run.
- `ElastiCacheSchedulingCheck._estimate_monthly_cost` returns `None` for a node type missing from the price
  table. It returned `0.0`, which looks like a real free cluster. The check already skipped these clusters;
  the removed TODO about a Pricing API fallback is not planned.
- `DelegateManager._execute_scan` marks the scan `failed` with "web-triggered scans are not implemented; run `finops scan` from the CLI". It marked every scan `completed` with 0 findings without running a check, which reads as a clean account. Nothing in the app calls the manager yet.
- `POST /scans` stores the scan as `pending` with no `started_at`. It was stored as `running`, but no
  code starts the scan, so it stayed `running` forever. `GET /scans/{id}` now shows the actual state.
- `GET /costs/overview` compares the latest scan with the one before it. `previous_period_cost`, `delta`
  and `delta_pct` were fixed at 0. They are now `null` when there is no earlier scan, and `delta_pct`
  is `null` when the earlier scan's cost is 0.
- Accepting a finding (`PATCH /findings/{id}` with `status: accepted`) now runs the safety analysis,
  and an `unsafe` result returns HTTP 409 without changing the finding. Nothing called it before.
- The error budget step looks only at the budgets of the service that owns the finding's resource.
  It used to count every unhealthy budget in the database, so one service's breach blocked
  unrelated findings.
- `POST /ai/what-if` reads only the error budgets of the service that owns the finding's resource,
  the same lookup the accept gate uses. It used to mark every finding unsafe when any service's
  budget in the database was unhealthy. A resource with no owning service or no budget now returns
  `error_budget_safe: null` and `error_budget_status: "unknown"` instead of "Safe to proceed".
- The safety analysis no longer reports invented data: the fixed `peak_avg_ratio: 2.1` traffic
  values and the "rule-based assessment: appears safe" AI step are gone. Steps with no data report
  `unknown`. An LLM error is logged and shown in the AI verdict instead of being swallowed.
- `AWSClient.assume_role` now calls STS `AssumeRole` and returns a session with the temporary
  credentials. It used to return the source profile's own session, so a cross-account scan would
  have run against the wrong account.
- `AWSClient.get_account_id` reads the account from STS `GetCallerIdentity`. It used to return
  `000000000000` for every session, and `finops scan` labelled every account's findings with that ID.
- `finops scan --profile` / `--profiles`: when STS cannot identify the caller (no or expired
  credentials), that profile is reported with account ID `unknown` and an error, and no checks run
  for it. Other profiles still scan. Both STS failures raise `AWSClientError`.

### Removed

- `finops watch`. It printed the schedule it was given, scanned nothing and exited 0, so a cron job
  or CI step that called it looked healthy. Run `finops scan` from cron or a CI schedule instead;
  `examples/ci-integration.md` has a GitHub Actions workflow.
- The `finops preflight` command, `finops.preflight`, the `preflight:` section of
  `config/default.yaml`, and `PreflightConfig` / `ServiceConfig` in `finops.config`. The command
  made no AWS or APM calls (`session` was `None`; every check returned an empty default), so it
  printed "GO - SAFE TO PROCEED" for any target. Config files that still carry a `preflight:` key
  load without error and the key is ignored. `.finops-last-preflight.json` is no longer written.
  The README test count now reads 126, which is what `pytest --collect-only -q` reports.
- The Intelligent-Tiering, small-object and analytics stub methods of `s3_lifecycle`, which only
  held commented-out boto3 calls and returned no findings, plus the pricing constants and the
  `s3_high_object_count` threshold they used. `compare_it_vs_lifecycle` stays as a standalone
  cost helper. Config files that still set `s3_high_object_count` load without error and the key
  is ignored. The commented-out boto3 code in `aws_client.py` and `scanner.py` is gone too; the
  placeholders around it behave as before.
- The `ec2_rightsizing`, `rds_rightsizing` and `spot_candidates` checks, their config flags, the
  three demo findings and 11 tests. None made AWS calls and all returned no findings. Config files
  that still set these flags load without error and the key is ignored. `APPROX_HOURLY_PRICING`
  went with `ec2_rightsizing`; no live check used it. The demo dashboard now shows 4 findings
  instead of 7. The README counts read 4 of 4 checks querying AWS (`s3_lifecycle` partly; its other parts were removed later).
- The `vpc_waste` and `cloudwatch_waste` checks (`finops.checks.vpc_waste`,
  `finops.checks.cloudwatch_waste`), their config flags, the two demo findings and 13 tests. Both
  had pricing tables and helper stubs but no AWS calls and returned no findings. Config files that
  still set either flag load without error and the key is ignored. The demo dashboard now shows 7
  findings instead of 9. The README counts read 4 of 7 checks live.
- The `reserved_instances` check (`finops.checks.reserved_instances`), its config flag, demo finding
  and tests. It returned no findings and had no AWS calls. A config file that still sets
  `reserved_instances` loads without error and the key is ignored.
- The Azure and GCP provider stubs (`finops.providers.azure`, `finops.providers.gcp`). Every method
  raised `NotImplementedError`. Only AWS is supported; `get_provider("azure")` now raises the same
  "Unknown provider" error as any other unregistered name.

### Changed

- README: removed the unsourced "$67K/year across 4 AWS accounts" figure, the "no existing tool
  combines" comparison and the multi-cloud section (only AWS is supported). The test badge now
  matches `pytest --collect-only -q` (143), and the status block gives one count: 4 of 10 checks
  query AWS (`s3_lifecycle` only for buckets with no lifecycle rule), 6 are scaffolded.
- `unused_resources` skips unattached EBS volumes younger than `unattached_volume_grace_days`
  (default 7), so a volume created or detached for a deploy isn't reported. DescribeVolumes has
  no detach time, so this is volume age, not time spent detached. Set it to 0 to report everything.
- `st1`, `sc1` and `standard` volumes are priced at their own per-GB rates ($0.045, $0.015,
  $0.05) instead of the gp3 fallback, which overstated sc1 savings by more than 5x.

### Added

- `s3_lifecycle` now finds large buckets with no lifecycle rules against AWS (`ListBuckets`,
  `GetBucketLocation`, `GetBucketLifecycleConfiguration`, and CloudWatch `BucketSizeBytes` for
  Standard storage). Buckets in other regions, buckets below `s3_large_bucket_gb` (default 100),
  buckets with no size metric, and buckets whose lifecycle lookup fails for any reason other
  than "no configuration" are skipped. Savings come from a fixed model (40% Standard, 35% IA,
  25% Glacier IR after the policy runs), so treat them as an estimate.
- `unused_resources` now finds long-stopped instances against AWS (`DescribeInstances` filtered
  on `stopped`, then `DescribeVolumes`). The stop time is parsed from `StateTransitionReason`;
  an instance with no timestamp in it is skipped rather than guessed. Instances stopped for
  `stopped_instance_days` (default 7) or more are reported with their volumes priced by size and
  type. Savings are an upper bound (`cost_is_upper_bound`), since an AMI kept before terminating
  costs snapshot storage. This completes the check.
- `unused_resources` now finds idle load balancers against AWS (`DescribeLoadBalancers` plus
  CloudWatch). An ALB with no `RequestCount`, or an NLB with no `NewFlowCount`, over
  `idle_lb_days` (default 7) is reported. A missing metric series counts as idle, since
  CloudWatch only publishes these while traffic flows. Load balancers younger than the window and
  Gateway/Classic load balancers are skipped. Cost is the $16.43/month fixed charge, which leaves
  out LCU charges. Stopped instances in that module are still scaffolded.
- `unused_resources` now finds old EBS snapshots against AWS (`DescribeSnapshots`, own account
  only, older than `snapshot_age_days`, default 90). Snapshots behind one of the account's
  AMIs and snapshots made by AWS Backup are skipped: the first can't be deleted until the AMI is
  deregistered, the second has its own lifecycle. Cost is `VolumeSize` x $0.05, an upper bound
  because snapshots are incremental; findings carry `cost_is_upper_bound`. Idle load balancers
  and stopped instances in that module are still scaffolded.
- `unused_resources` now finds unassociated Elastic IPs against AWS (`DescribeAddresses`,
  no `AssociationId`). Flat $3.60/month each, severity `low`. Snapshots, idle load
  balancers and stopped instances in that module are still scaffolded.

### Fixed

- Every old GitHub profile link pointed at a different person's account. That
  handle exists and returns 200, so nothing looked broken — but the clone command in
  the README and CONTRIBUTING 404'd, the `pyproject.toml` Homepage / Repository /
  Issues URLs that PyPI renders pointed at a stranger, and so did the "GitHub" link
  in the running dashboard's nav bar and in every generated HTML report. All corrected
  to `JIUNG9`.
- Medium handle corrected to `@June-Gu`.
- Tech-stack table claimed Python 3.9+ while `pyproject.toml` requires `>=3.10`.
- Dropped an `alice@example.com` placeholder from `authors`.

### Added

- `elasticache_scheduling` now queries AWS. Replication-group nodes are reported once per
  group, a prod-tagged member protects the whole group, and a cluster whose tags can't
  be read is skipped instead of being treated as non-prod. The advice no longer says to
  "stop" a cluster (ElastiCache has no stop); it says snapshot, delete, restore.
- `unused_resources` now finds unattached EBS volumes in real AWS. It pages through
  `DescribeVolumes` with a server-side `status=available` filter, prices each volume
  from the existing gp3/gp2/io1 table (io2 uses the io1 rate), and flags it for
  deletion — `high` severity from $50/month up, `medium` below. The other four
  sub-checks in that module (EIPs, old snapshots, idle load balancers, stopped
  instances) are still commented out.
- `tests/test_unused_resources_live.py`: 7 tests that assert on findings. Moto for real
  volumes, attachments and tags; botocore `Stubber` for a two-page `NextToken` walk and
  an aged `CreateTime`, both of which moto can't produce. Suite 77 -> 84.
- CI, license, Python and test-count badges. CI has been green for months with nothing
  in the README to show it.
- `SECURITY.md`, scoped to what actually matters here: credential leakage into logs,
  reports, the SQLite database or LLM prompts; bypassing the error-budget safety gate;
  and template injection via AWS-supplied resource names.
- This changelog.

### Changed

- The EBS finding reports `age_days` (from `CreateTime`), not the `days_unattached` the
  commented-out draft used, and the action text says "created N days ago". AWS doesn't
  expose a detach time, so the draft's wording claimed something the data can't back.
- Test count stated as **70**, which is what `pytest` collects. The README and several
  other documents said 44.

## [0.2.0] — 2026-04-04

The release that turned a CLI into a platform.

### Added

- **Web dashboard** — FastAPI + Jinja2 + HTMX, with Chart.js for cost trends and a
  D3.js service dependency graph.
- **Three more cost checks**, bringing the total to 10: `vpc_waste`,
  `cloudwatch_waste`, `s3_lifecycle`.
- **Safety analyzer** — the five-step gate (traffic analysis, dependency check,
  error-budget gate, AI analysis, confirmation) that has to pass before any
  recommendation is presented as safe to execute.
- **Error-budget tracking** — SLO targets, burn rate, incident timeline.
- **Financial budgets** — budget vs actual with forecasting.
- Alerts, import/export, and an onboarding wizard.
- Pluggable LLM backend (Claude or OpenAI) for recommendations.
- API endpoint tests and a CI workflow.

### Fixed

- All flake8 and mypy findings across the source tree and tests.

### Changed

- Dropped Python 3.9; minimum is now 3.10.

## [0.1.0] — 2026-01-25

Initial release: a CLI that scans AWS accounts for waste.

### Added

- 7 cost checks across EC2, NAT gateways, Spot candidates, unused resources, reserved
  instances, ElastiCache scheduling and RDS rightsizing.
- Multi-account scanning via named AWS profiles.
- Three output formats — rich terminal, HTML and CSV/JSON.
- Tests using `moto`, so the suite runs without touching real AWS.

[Unreleased]: https://github.com/JIUNG9/aws-finops-toolkit/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/JIUNG9/aws-finops-toolkit/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/JIUNG9/aws-finops-toolkit/releases/tag/v0.1.0
