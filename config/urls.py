import importlib.metadata
import json
import logging
import os

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.http import (
    HttpResponse,
    HttpResponsePermanentRedirect,
    HttpResponseRedirect,
)
from django.urls import include, path, re_path
from django.views.decorators.cache import never_cache
from django.views.static import serve as static_serve
from pictures.conf import get_settings
from proxy.views import proxy_view

from blog import feeds, tag_views
from blog import search as search_views
from blog import views as blog_views
from feedstats.utils import count_subscribers

handler404 = "blog.views.custom_404"
logger = logging.getLogger("blog")


def wellknown_webfinger(request):
    remote_url = (
        "https://fedi.jessicadesign.art/.well-known/webfinger?"
        + request.META["QUERY_STRING"]
    )
    return proxy_view(request, remote_url)


def wellknown_hostmeta(request):
    remote_url = (
        "https://fedi.jessicadesign.art/.well-known/host-meta?"
        + request.META["QUERY_STRING"]
    )
    return proxy_view(request, remote_url)


def wellknown_nodeinfo(request):
    remote_url = "https://fedi.jessicadesign.art/.well-known/nodeinfo"
    return proxy_view(request, remote_url)


def username_redirect(request):
    return HttpResponseRedirect("https://fedi.jessicadesign.art/@jessica")


def projects_redirect(request):
    return HttpResponseRedirect("https://github.com/0xbeedao/")


FAVICON = open(os.path.join(settings.BASE_DIR, "static/favicon.ico"), "rb").read()


def tag_redirect(request, tag):
    return HttpResponsePermanentRedirect(f"/tags/{tag}/")


STAGING_ROBOTS_TXT = """
User-agent: Twitterbot
Disallow:

User-agent: *
Disallow: /
"""

PRODUCTION_ROBOTS_TXT = """
User-agent: ChatGPT-User
Disallow:

User-agent: *
Disallow: /admin/
Disallow: /search/

Sitemap: https://jessicadesign.art/sitemap.xml
"""


def robots_txt(request):
    if settings.STAGING:
        txt = STAGING_ROBOTS_TXT
    else:
        txt = PRODUCTION_ROBOTS_TXT
    return HttpResponse(txt, content_type="text/plain")


def favicon_ico(request):
    return HttpResponse(FAVICON, content_type="image/x-icon")


@never_cache
def versions(request):
    installed_packages = [
        (dist.metadata["Name"], dist.version)
        for dist in sorted(
            importlib.metadata.distributions(), key=lambda d: d.metadata["Name"].lower()
        )
    ]
    return HttpResponse(
        json.dumps(installed_packages, indent=4), content_type="text/plain"
    )


urlpatterns = [
    path("monthly/", include("monthly.urls")),
    re_path(r"^card/(.*$)$", blog_views.screenshot_card),
    re_path(r"^$", blog_views.index),
    re_path(r"^(\d{4})/$", blog_views.archive_year),
    re_path(r"^(\d{4})/(\w{3})/$", blog_views.archive_month),
    re_path(r"^(\d{4})/(\w{3})/(\d{1,2})/$", blog_views.archive_day),
    re_path(r"^(\d{4})/(\w{3})/(\d{1,2})/([\-\w]+)/$", blog_views.archive_item),
    re_path(r"^updates/(\d+)/$", blog_views.entry_updates),
    re_path(r"^updates/(\d+)\.json$", blog_views.entry_updates_json),
    # Redirects for entries
    re_path(r"^e/(\d+)/?$", blog_views.redirect_entry),
    re_path(r"^s/(\d+)/?$", blog_views.redirect_show),
    re_path(r"^p/(\d+)/?$", blog_views.redirect_photo_tag),
    re_path(r"^ps/(\d+)/?$", blog_views.redirect_photoset),
    re_path(
        r"^/?archive/(\d{4})/(\d{2})/(\d{2})/([\-\w]+)/?$",
        blog_views.archive_item_redirect,
    ),
    # Fediverse
    path(".well-known/webfinger", wellknown_webfinger),
    path(".well-known/host-meta", wellknown_hostmeta),
    path(".well-known/nodeinfo", wellknown_nodeinfo),
    path("@bruce", username_redirect),
    re_path(r"^projects/?$", projects_redirect),
    re_path(r"^versions/$", versions),
    re_path(r"^robots\.txt$", robots_txt),
    re_path(r"^favicon\.ico$", favicon_ico),
    re_path(r"^search/$", search_views.search),
    re_path(r"^about/$", blog_views.about),
    path("top-tags/", blog_views.top_tags),
    re_path(r"^tags/$", blog_views.tag_index),
    re_path(r"^tags/(.*?)/$", blog_views.archive_tag),
    re_path(r"^tags/(.*?).atom$", blog_views.archive_tag_atom),
    re_path(r"^tag/([a-zA-Z0-9_-]+)/$", tag_redirect),
    re_path(r"^series/$", blog_views.series_index),
    re_path(r"^series/(.*?)/$", blog_views.archive_series),
    re_path(r"^series/(.*?).atom$", blog_views.archive_series_atom),
    re_path(r"^pages/(.*?)/$", blog_views.page_detail),
    re_path(r"^photo-tags/(.*?)/$", blog_views.photo_tag_detail),
    re_path(r"^photo-detail/(.*?)/$", blog_views.photo_detail),
    re_path(r"^shows/(.*?)/$", blog_views.show_detail),
    re_path(r"^theatres/([\-\w]+)/$", blog_views.theatre_detail),
    re_path(r"^atom/entries/$", count_subscribers(feeds.Entries().__call__)),
    re_path(r"^atom/shows/$", count_subscribers(feeds.Shows().__call__)),
    re_path(r"^atom/everything/$", count_subscribers(feeds.Everything().__call__)),
    re_path(r"^sitemap\.xml$", feeds.sitemap),
    path("tools/", blog_views.tools),
    path("tools/extract-title/", blog_views.tools_extract_title),
    re_path(r"^tools/search-tags/$", search_views.tools_search_tags),
    re_path(r"^write/$", blog_views.write),
    #  (r'^about/$', blog_views.about),
    path("admin/bulk-tag/", blog_views.bulk_tag, name="bulk_tag"),
    path("api/add-tag/", blog_views.api_add_tag, name="api_add_tag"),
    re_path(r"^admin/", admin.site.urls),
    # Photo management
    path("manage/photos/", blog_views.manage_photos, name="manage_photos"),
    path("manage/photos/shows/", blog_views.load_shows, name="load_shows"),
    path("manage/photos/photos/", blog_views.load_photos, name="load_photos"),
    path(
        "manage/photos/show/<int:show_id>/",
        blog_views.show_detail_htmx,
        name="show_detail",
    ),
    path(
        "manage/photos/photo/<int:photo_id>/",
        blog_views.photo_detail_htmx,
        name="photo_detail",
    ),
    path(
        "manage/photos/show/<int:show_id>/photos/",
        blog_views.update_photos_for_show,
        name="update_photos_for_show",
    ),
    path(
        "manage/photos/show/<int:show_id>/update/",
        blog_views.save_show_detail,
        name="save_show_detail",
    ),
    path(
        "manage/photos/photo/<int:photo_id>/update/",
        blog_views.save_photo_detail,
        name="save_photo_detail",
    ),
    path(
        "manage/photos/show/<int:show_id>/add/<int:photo_id>/",
        blog_views.add_photo_to_show,
        name="add_photo_to_show",
    ),
    path(
        "manage/photos/show/<int:show_id>/remove/<int:photo_id>/",
        blog_views.remove_photo_from_show,
        name="remove_photo_from_show",
    ),
    # re_path(r"^static/", static_redirect),
    path("user-from-cookies/", blog_views.user_from_cookies),
    path("tags-autocomplete/", tag_views.tags_autocomplete),
]

urlpatterns += [
    re_path(
        r"^photos/(?P<path>.*)$",
        static_serve,
        {"document_root": os.path.join(settings.MEDIA_ROOT, "photos")},
    ),
]

logger.info(f"STATIC_URL: {settings.STATIC_URL}")
logger.info(f"STATIC_ROOT: {settings.STATIC_ROOT}")
logger.info(f"MEDIA_URL: {settings.MEDIA_URL}")
logger.info(f"MEDIA_ROOT: {settings.MEDIA_ROOT}")

urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
urlpatterns += staticfiles_urlpatterns()

if settings.DEBUG:
    # Add debug toolbar if available
    try:
        import debug_toolbar

        urlpatterns = [
            re_path(r"^__debug__/", include(debug_toolbar.urls))
        ] + urlpatterns
    except ImportError:
        pass

if get_settings().USE_PLACEHOLDERS:
    logger.info("Using placeholders")
    urlpatterns += [
        path("_pictures/", include("pictures.urls")),
    ]
