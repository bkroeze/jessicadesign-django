from django.contrib.syndication.views import Feed
from django.utils.dateformat import format as date_format
from django.utils.feedgenerator import Atom1Feed
from django.http import HttpResponse
from blog.models import Entry, Show


class Base(Feed):
    feed_type = Atom1Feed
    link = "/"
    author_name = "Jessica Kroeze"

    def __call__(self, request, *args, **kwargs):
        response = super(Base, self).__call__(request, *args, **kwargs)
        # Open CORS headers
        response["Access-Control-Allow-Origin"] = "*"
        response["Access-Control-Allow-Methods"] = "GET, OPTIONS"
        response["Access-Control-Max-Age"] = "1000"
        # Tell CloudFlare to cache my feeds
        cache_minutes = 10
        response["Cache-Control"] = "s-maxage=%d" % (cache_minutes * 60)
        return response

    def item_link(self, item):
        return (
            "https://jessicadesign.art"
            + item.get_absolute_url()
            + "#atom-%s" % self.ga_source
        )

    def item_categories(self, item):
        return [t.tag for t in item.tags.all()]

    def item_pubdate(self, item):
        return item.created

    def item_updateddate(self, item):
        return item.created

    def get_feed(self, obj, request):
        feedgen = super().get_feed(obj, request)
        feedgen.content_type = "application/xml; charset=utf-8"
        return feedgen


class Entries(Base):
    title = "JessicaDesign.art: Entries"
    ga_source = "entries"

    def items(self):
        return (
            Entry.objects.filter(is_draft=False)
            .prefetch_related("tags")
            .order_by("-created")[:15]
        )

    def item_title(self, item):
        return item.title

    def item_description(self, item):
        note = (
            "<p><em>You are only seeing the long-form articles from my blog. "
            'Subscribe to <a href="https://jessicadesign.art/atom/everything/">/atom/everything/</a>'
            "to get all of my posts.</p>"
        )
        return item.body + note


class Shows(Base):
    title = "JessicaDesign.art: Shows"
    ga_source = "shows"

    def items(self):
        return (
            Show.objects.filter(is_draft=False)
            .prefetch_related("tags")
            .order_by("-created")[:15]
        )

    def item_title(self, item):
        return item.title

    def item_description(self, item):
        return item.description

    def item_pubdate(self, item):
        return item.created


class Everything(Base):
    title = "JessicaDesign.art"
    description_template = "feeds/everything.html"
    ga_source = "everything"

    def items(self):
        last_30_entries = list(
            Entry.objects.filter(is_draft=False)
            .prefetch_related("tags")
            .order_by("-created")[:30]
        )
        last_30_shows = list(
            Show.objects.filter(is_draft=False)
            .prefetch_related("tags")
            .order_by("-created")[:30]
        )
        combined = last_30_shows + last_30_entries
        combined.sort(key=lambda e: e.created, reverse=True)
        return combined[:30]

    def item_title(self, item):
        if isinstance(item, Entry):
            return item.title
        elif isinstance(item, Show):
            return item.title
        else:
            return "Unknown item type"


class SeriesFeed(Everything):
    ga_source = "series"

    def __init__(self, series):
        self.title = "JessicaDesign.art: {}".format(series.title)
        self.series = series

    def items(self):
        return list(self.series.entry_set.all().order_by("-created"))


class EverythingTagged(Everything):
    ga_source = "tag"

    def __init__(self, title, items):
        self.title = "JessicaDesign.art: {}".format(title)
        self._items = items

    def items(self):
        return self._items


def sitemap(request):
    xml = [
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
    ]
    for klass in (Entry, Show):
        for obj in klass.objects.exclude(is_draft=True).only("slug", "created"):
            xml.append(
                "<url><loc>https://jessicadesign.art%s</loc></url>"
                % obj.get_absolute_url()
            )
    xml.append("</urlset>")
    return HttpResponse("\n".join(xml), content_type="application/xml")
