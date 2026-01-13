---
id: jd-fdb7
status: closed
deps: []
links: []
created: 2026-01-11T15:16:00Z
type: task
priority: 1
assignee: 0xBigBee
parent: jd-3167
---
# Backend - Add photo querystring handling to show_detail view

Modify blog/views.py show_detail() to parse ?photo=<slug> querystring. Validate photo slug belongs to the show's images. Pass selected_photo and selected_photo_index to template context.


## Notes

**2026-01-11T15:21:19Z**

Implemented show_detail ?photo=<slug> handling: validates slug belongs to show.images, computes selected_photo_index, passes selected_photo/selected_photo_index to template context. Validators: just check + pytest.
