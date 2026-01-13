from logging import getLogger

from django import template

from blog.photoset_sync import sync_show_photoset

register = template.Library()

logger = getLogger(__name__)


@register.inclusion_tag("includes/carousel.html")
def carousel(photoset):
    return {"photoset": photoset}


@register.inclusion_tag("includes/carousel.html")
def show_carousel(show):
    photoset, result = sync_show_photoset(show)
    if not photoset:
        return {"photoset": None}
    if result.created:
        logger.info(f"Created photoset for show {show.title}")
    elif result.updated or result.primary_updated:
        logger.info(f"Refreshed photoset for show {show.title}")
    return {"photoset": photoset}
