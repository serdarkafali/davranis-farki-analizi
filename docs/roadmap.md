# Roadmap

Each milestone is a GitHub milestone; work items are issues and changes are pull requests.

| Milestone | Content | Needs emulator? |
|---|---|---|
| **M0: Foundation** | pyproject + uv, ruff/mypy, CI, ADRs, tests, v1 tag | No |
| **M1: Fixes with existing data** | Imbalance-robust metrics (MCC, PR-AUC), confidence intervals, A vs A+D test, leave-family-out evaluation, source and machine checks, data funnel, family × stage table, early stopping and learning curves | No |
| **M2: Infrastructure** | Alembic migrations, MinIO (raw records), MLflow (experiment tracking), environment fingerprint, sklearn Pipeline, English renaming (ADR-0006) | No |
| **M3: New experiments** | Deduplicated, balanced v2 dataset, realistic sensors, sinkhole network, repeated runs (ADR-0007), `dfa doctor`, one-command setup | Yes (x86) |
| **M4: Observability and report** | Prometheus + Grafana, structlog, report and data funnel generated automatically from MLflow | Partly |

## Instructor feedback tracker

Every critique from the instructor is one row; the closing status goes into the report.

| Critique | Plan | Milestone | Status |
|---|---|---|---|
| Sensors are constant; make them realistic | Location route, accelerometer jitter, draining battery | M3 | Open |
| Show train/test times, epochs and curves | Per-fold timing and repeated CV (done, `dfa degerlendir`); early stopping and learning curves next | M1 | In progress |
| Same package must not appear in several versions | Evaluate on one-APK-per-package subset (`dfa degerlendir --alt-kume unique`, done); enforce at load time in v2 | M1 / M3 | In progress |
| Benign and malicious counts must be equal | Balancing, per-family cap | M3 | Open |
| 1100 → 895 → 395 is inconsistent | Auto-generated data funnel (`dfa veri-hunisi`); group count shown separately and explained | M1 | Implemented, awaiting real run |
| Family distribution, stage by stage | Family × stage table (`dfa veri-hunisi`: downloaded / compatible / queued / ran / in model) | M1 | Implemented, awaiting real run |
| "I want to run it the way you do" | `make setup`, `dfa doctor`, demo with sample data | M3 | Open |
| "Why do you subtract from average 10?" | log1p explanation with a worked example (ADR-0004) | M0 | Written |
