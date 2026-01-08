---
id: jessicadesign-django-4qz
status: closed
deps: []
links: []
created: 2025-12-26T15:30:15.166198166-08:00
type: task
priority: 2
---
# titles

When clicking on an image in the slideshow/carousel, the modal should display:
- The title of the first show to have that image (ordered by start_date, or created date if no start_date)
- A link to that show's page

Currently, the carousel template references `photo.show` which doesn't exist. Photos have a many-to-many relationship with Shows. We need to:1 Add a method to the Photo model to get the first show (oldest by start_date or created)
2pdate the carousel template to use this first show's title and URL

## Acceptance Criteria

- When clicking an image in the carousel, the modal shows the title of the first show that uses that image
- The title is clickable and links to the show's page
- If a photo has no associated shows, the pill should not be displayed


