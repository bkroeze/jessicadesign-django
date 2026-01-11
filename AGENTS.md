# Agent Instructions

This project uses a CLI ticket system for task management. Run `tk help` when you need to use it.

## Core Commands

Most commands are either already in the Justfile, and managed by "just", or else are standard python/django,
accessed via `uv ...`

- check and lint: `just check`
- start server: `uv run manage.py runserver 0.0.0.0:8002` - may change port to avoid contention
- create Django migration: `just makemigrations <django app, such as "blog">
- test: `uv run pytest`

## Integrating with Ticketing system (dependency-aware task planning)

Typical flow (agents)
1) **Pick ready work**
   - `tk ready` → choose one item (highest priority, no blockers)
2) **Work and update**
   - `tk add-note jd-123 "progress notes, including sub-tickets opened"`
3) **Complete and release**
   - Add notes to AGENTS.md in the "Progress" section.
   - `tk close jd-123`

### Best Practices

- Never directly run Python, always use `uv`
- Check `tk ready` at session start to find available work
- Update status as you work (in_progress → closed)
- Create new issues with `tk create` when you discover tasks
- Use descriptive titles and set appropriate priority/type

# Progress

Agent notes go here, regarding architectural patterns learned and explicit "remember this" requests during user interaction. Be extremely terse, optimized for AI token usage and ease of agent interpretation for future sessions.

## jd-37eb: Ruff integration
- Added ruff as dev dep via `uv add ruff --dev`
- Config in pyproject.toml: line-length=120, py313 target, E/F/W/I/UP/B/C4/SIM rules
- Justfile: `just check` includes ruff, new `just lint` and `just format` commands
- blog/admin.py: SearchQuery/SearchRank had missing imports; added conditional import to handle missing psycopg2