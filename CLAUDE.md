# CLAUDE.md

Read [AGENTS.md](AGENTS.md) first — it covers commands, architecture contracts, generated files, the code-change ⇄ feature-test sync rule, and quality gates for this repo.

Claude-specific notes:

- `.claude/settings.local.json` is user-local; leave it untracked and unedited.
- Historical planning docs (design / tasks / acceptance) live in the gitignored `temp/docs/`; they are context only. In-repo contracts are `AGENTS.md` and `tests/README.md` — keep them in sync with behaviour changes.
- Repository layout is backend-centric: env files (`backend/.env*`), scripts (`backend/scripts/`), deployment (`backend/deploy/`, `backend/Dockerfile*`) and the SQLite data dir (`backend/database/`) all live under `backend/`. Do not add deployment or Python-workspace files to the repository root.
- After changing backend behaviour or deployment config, run `python tests/run.py` from the repository root (feature tests: `backend` / `frontend` / `deploy`) in addition to the backend gates. Update the matching feature tests in the same change — see [`tests/README.md`](tests/README.md).
- Run backend commands from `backend/` with `uv run …`; run root feature tests from the repository root with `python tests/run.py`.
