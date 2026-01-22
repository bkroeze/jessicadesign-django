---
id: jd-1b6d
status: closed
deps:
  - jd-7c21
links: []
created: 2026-01-11T23:55:10Z
type: task
priority: 1
assignee: droid
---
# Template tag: refresh show carousel photoset when needed

Update `blog/templatetags/carousel_tags.py:show_carousel` to use the new sync helper so the show carousel photoset is refreshed (not only created) when show images change.

## Acceptance
- Adding/removing photos from a show updates the carousel without manual intervention.
- Minimal logging when a refresh occurs.
