# Refugee-SPAR

Standalone OpenG2P Social Payments Account Registry (SPAR) for the Refugee project.

> **Demo Notice**: All financial addresses, bank codes (`EXAMPLE-BANK`), and account numbers seeded into this stack are **100% fictional**. No real bank, mobile wallet, or payment network is connected.

## Quick Start

```bash
./scripts/init-env.sh
./scripts/up.sh
SEED_FROM_FIXTURE=true ./scripts/seed-demo.sh
./scripts/smoke-test.sh
```

To seed from a live read-only `refugee_registry_db` instead of `fixtures/demo-ids.csv`, set `REGISTRY_RO_DSN` in `.env` (for example `postgresql://pbms_reader:<password>@host.docker.internal:5535/refugee_registry_db`) and run `./scripts/seed-demo.sh`.

## Endpoints & Ports

| Service | Host Port | URL |
|---|---|---|
| SPAR Mapper Partner API | `8390` | `http://localhost:8390/docs` |
| SPAR Beneficiary Portal API | `8391` | `http://localhost:8391/docs` |
| SPAR Postgres (`spardb`) | `5735` | `localhost:5735` |

## Operations

- `./scripts/status.sh` — container status and endpoints
- `./scripts/logs.sh [service]` — tail service logs
- `./scripts/down.sh` — stop containers (preserves `refugee_spar_postgres_data`)
- `./scripts/reset.sh [--yes]` — stop containers and delete `refugee_spar_*` volumes only

## Testing

The GitHub Actions pipeline validates Python compilation, shell syntax, and Docker Compose configuration, then builds and starts the isolated SPAR stack.

The integration job runs:
- Mapper-core unit tests in vendor/spar/mapper-core/tests
- Beneficiary API unit tests in vendor/spar/bene-portal-api/tests
- Live Mapper API lifecycle checks: link, duplicate-link rejection, details resolution, update, missing-ID resolution, unlink, and malformed-request handling
- Stack smoke checks for containers, database strategies, seeded mappings, API health, OpenAPI docs, and SPAR resolution

After starting and seeding the stack locally, run: python3 tests/e2e/test_mapper_lifecycle.py

To run the existing unit tests inside the corresponding containers:
- docker compose exec spar-mapper-api sh -lc 'pip install pytest pytest-asyncio && pytest -q /src/mapper-core/tests'
- docker compose exec spar-bene-api sh -lc 'pip install pytest pytest-asyncio && pytest -q /src/bene-portal-api/tests'

All live lifecycle tests use a unique synthetic beneficiary ID and attempt cleanup after execution. CI uses generated credentials and removes its isolated containers and volumes.

## Resource Use & Timing (Cleancheck Verified)
- **Warm-image `up.sh` time-to-ready**: ~`18s` (cleancheck Run 1); ~`2s` on re-run
- **Memory (`docker stats --no-stream`)**: `~163.6 MiB` total (`spar-mapper-api` `69.54 MiB`, `spar-bene-api` `68.62 MiB`, `postgres` `25.46 MiB`)
