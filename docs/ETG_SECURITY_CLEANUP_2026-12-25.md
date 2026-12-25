# ETG Repository Security Cleanup — 2026-12-25

Repository: `emagololo-spe/enoch-shopping`
Branch: `solid-invention`

## Completed on the current branch

- Removed the tracked root `db.sqlite3` file.
- Removed the tracked root `django.log` file.
- Removed the tracked `venv/` directory and its platform-specific binaries.
- Expanded `.gitignore` to exclude virtual environments, SQLite databases,
  logs, local environment files, generated static files, and media uploads.
- Added `.github/workflows/django-ci.yml` to run Django system checks,
  migration consistency checks, and the automated test suite on pushes and
  pull requests.
- Aligned `.python-version` and `pyproject.toml` with the Render runtime
  configured in `render.yaml` (Python 3.12.8 / Python 3.12 series).
- Added user API role-escalation protections and regression tests in
  `users/serializers.py`, `users/views.py`, and `users/tests.py`.

## Verification performed remotely

The Git tree for the current branch was inspected after cleanup. It contains
none of the following paths: `db.sqlite3`, `django.log`, or `venv/`.
The branch head was confirmed after the changes.

This was a GitHub source-tree inspection only. Django was not executed in this
remote editing session. The new CI workflow has been committed, but no workflow
run was visible at the time this note was written. Do not treat the tests or
migration checks as passed until a successful Actions run is observed.

## Important remaining security work

Deleting files in a new commit removes them from the current branch tree; it
does **not** erase their earlier Git objects or copies in existing clones,
forks, caches, or downloaded archives. The SQLite database and log existed in
earlier public commits. Their contents and any credentials or personal data
they may contain require a controlled review by the repository owner.

If the review identifies exposed credentials, revoke and rotate them. If the
review confirms sensitive data in Git history, plan a coordinated history
rewrite using a suitable history-cleaning tool, force-push only after a
verified backup, and notify collaborators to re-clone. History rewriting is
not performed by this cleanup commit.

Do not remove the remaining `media/` content blindly: review ownership,
copyright, privacy, and whether any files are required by the application
before deciding how to migrate media to managed object storage.

## Deployment and database safeguards

- No Render deployment was initiated.
- No production database was accessed or migrated.
- `ETG_RUN_MIGRATIONS=false` remains unchanged in `render.yaml`.
- Do not enable production migrations until the existing migration recovery
  plan, verified backups, and a restored-database rehearsal have been completed.
