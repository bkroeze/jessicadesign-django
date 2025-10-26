from django import template
from blog.models import Photoset, Photo
from logging import getLogger

register = template.Library()

logger = getLogger(__name__)


@register.inclusion_tag("includes/carousel.html")
def carousel(photoset):
    return {"photoset": photoset}


@register.inclusion_tag("includes/carousel.html")
def show_carousel(show):
    images = show.images.all()
    photoset = Photoset.objects.filter(slug=show.slug).first()
    if not images:
        return {"photoset": None}

    if not photoset:
        photoset = Photoset.objects.create(
            title=show.title,
            description=show.description,
            primary=images.first(),
            slug=show.slug,
        )
        photoset.photos.set(images)
        photoset.save()
        logger.info(f"Created photoset for show {show.title}")
    else:
        logger.debug(f"Photoset for show {show.title} already exists")
    return {"photoset": photoset}
