---
id: jd-37eb
status: closed
deps: []
links: []
created: 2026-01-11T14:50:34Z
type: task
priority: 1
assignee: droid
---
# Integrate `ruff` checker/formatter

Install `ruff` using `uv`, and integrate with the Justfile so that `just check` also a new command in the justfile to format the files.


## Notes

**2026-01-11T14:56:23Z**

Integrated ruff linter/formatter: added to pyproject.toml as dev dependency, configured lint rules, added 'just lint' and 'just format' commands, 'just check' now also runs ruff. Fixed import issue in blog/admin.py for SearchQuery/SearchRank.
