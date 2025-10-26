from blog.models import Entry, Show, Theatre
from django.core.cache import cache


def all(request):
    return {
        "years_with_content": years_with_content(),
        "shows": Show.objects.filter(is_draft=False).order_by("-created")[:10],
        "theatres": Theatre.objects.all().order_by("name"),
    }


def years_with_content():
    cache_key = "years-with-content-3"
    years = cache.get(cache_key)
    if not years:
        years = list(
            set(
                list(Entry.objects.datetimes("created", "year"))
                + list(Show.objects.datetimes("created", "year"))
            )
        )
        years.sort()
        cache.set(cache_key, years, 60 * 60)
    return years
