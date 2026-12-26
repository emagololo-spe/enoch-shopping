# Engineering Audit — 2026-12-25

Repository: `emagololo-spe/enoch-shopping`
Branch audited: `solid-invention`
Audit type: remote source inspection; no application runtime or database was executed.

## Changes committed during this work

- `shipping/views.py`: shipment location updates now validate coordinate ranges, shipment status values and optional accuracy; status updates map to valid `ShipmentEvent.EventType` values instead of attempting to write unsupported event names.
- `payments/views.py`: unauthenticated provider webhook payloads can no longer change payment status. The endpoint fails closed with HTTP 503 until provider-specific signature/authentication verification is implemented and tested.

## Confirmed findings requiring attention

### Critical — public repository contains runtime artifacts

The repository is public and the `solid-invention` root listing includes `db.sqlite3`, `django.log`, and a `venv/` directory. `.gitignore` contains ignore rules for these paths, but ignore rules do not untrack files that were already committed. The SQLite database and log may contain personal, customer, session, or operational data; their contents were not inspected in this audit.

Recommended response: inspect the database and log locally in a controlled environment, remove runtime artifacts from the repository's current tree, rotate any credentials or tokens that may have been exposed, and consider a carefully planned Git-history cleanup. Removing a file in a new commit does not erase earlier copies from Git history or existing clones.

### High — REST framework defaults to public access

`config/settings.py` sets `DEFAULT_PERMISSION_CLASSES` to `AllowAny`. Each API view must therefore explicitly enforce authentication and object-level permissions. Audit every ViewSet and API endpoint; do not assume authentication is applied globally.

### High — production migrations are disabled in Render configuration

`build.sh` runs `makemigrations --check --dry-run` and only runs `migrate` when `ETG_RUN_MIGRATIONS=true`. `render.yaml` currently sets this variable to `false`. This avoids automatic schema changes but also means Render will not apply pending migrations through this build command. Enable migrations only after the migration graph is validated and a database backup/rollback plan exists.

### Medium — Python version declarations differ

`render.yaml` specifies Python 3.12.8, while `pyproject.toml` declares `requires-python = ">=3.13,<3.14"`. Align these declarations and verify the dependency set against the selected runtime.

### Medium — test coverage and CI are not yet established

No root `tests/` directory was present in the inspected repository listing, and the latest audited commit had no reported commit status checks. Add focused automated tests and a CI workflow before enabling production migrations or payment processing.

### Medium — webhook integrations are intentionally unavailable pending verification

The payment webhook endpoint now rejects all supported-provider webhook callbacks until official provider-specific authentication/signature verification is implemented. This is a deliberate safety block: do not enable live provider webhooks until verification, idempotency, amount/currency/order matching and replay protection are tested.

## Next engineering sequence

1. Secure the public repository artifacts and review exposure risk.
2. Complete a permissions audit of every API endpoint, especially admin, seller, order, return, shipment and payment operations.
3. Reconcile migration dependencies and run Django checks plus migration checks in a disposable environment.
4. Align Python/runtime declarations and create automated tests plus CI.
5. Implement provider-specific webhook verification and payment reconciliation.
6. Only then enable production migrations and perform a controlled Render deployment.

## Verification limits

The two code changes above were committed to `solid-invention`. GitHub confirmed the branch head and commit contents. This remote editing session did not execute Django, run the test suite, connect to the production database, or deploy to Render. Therefore no runtime or test success is claimed.