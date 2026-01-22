---
id: jessicadesign-django-5sd
status: closed
deps: []
links: []
created: 2026-01-04T15:47:26.465401023-08:00
type: epic
priority: 3
---
# Implement comprehensive link checker for jessica.design

Create a comprehensive link checker system that spiders the deployed jessica.design site and validates all links (internal, external, images, etc.) with detailed reporting capabilities.

## Requirements:
- Act on deployed site (staging/production) not just local
- Spider through all accessible pages and content
- Check internal links resolve correctly
- Check external links are reachable
- Validate image assets and static files
- Generate detailed reports with status codes, errors, and locations
- Support scheduled runs and manual execution
- Integrate with Django management commands
- Handle rate limiting and respect robots.txt

## Scope:
- Blog posts, photos, shows, tags, series pages
- Static assets and images
- External references and links
- API endpoints if applicable
- Redirect chains and final destinations


