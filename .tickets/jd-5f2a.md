---
id: jd-5f2a
status: closed
deps:
  - jd-7c21
  - jd-9a04
links: []
created: 2026-01-11T23:55:30Z
type: task
priority: 1
assignee: droid
---
# Tests: show photoset stays in sync

Add pytest coverage for show photoset syncing behavior.

## Acceptance
- Photoset is created when missing and show has images.
- Photoset photos are updated when show.images changes.
- Photoset primary is updated when prior primary is removed.
- Management command updates stale photosets.
- `uv run pytest` passes.
