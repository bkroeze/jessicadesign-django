import datetime
import hashlib
import hmac
import logging
import os
import random
from collections import Counter
from urllib.parse import urlencode

import cloudflare
import pytz
import requests
from bs4 import BeautifulSoup as Soup
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db import models
from django.db.models import CharField, Value
from django.http import Http404, HttpResponse, JsonResponse
from django.http import HttpResponsePermanentRedirect as Redirect
from django.shortcuts import get_object_or_404, render
from django.test import Client
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .models import (
    Entry,
    Page,
    Photo,
    Photoset,
    PhotoTag,
    PreviousTagName,
    Review,
    Series,
    Show,
    Tag,
    Theatre,
)

log = logging.getLogger(__name__)

MONTHS_3_REV = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
MONTHS_3_REV_REV = {value: key for key, value in list(MONTHS_3_REV.items())}
BLACKLISTED_TAGS = ("quora", "flash", "resolved", "recovered")


def set_no_cache(response):
    response["Cache-Control"] = "private, no-cache, no-store, must-revalidate"
    response["Pragma"] = "no-cache"
    response["Expires"] = "0"
    return response


def archive_item(request, year, month, day, slug):
    if day.startswith("0"):
        day = day.lstrip("0")
        return Redirect("/%s/%s/%s/%s/" % (year, month, day, slug))

    # This could be a quote OR link OR entry
    for content_type, model in (
        ("entry", Entry),
        ("show", Show),
        ("review", Review),
    ):
        try:
            obj = get_object_or_404(
                model,
                created__year=int(year),
                created__month=MONTHS_3_REV[month.lower()],
                created__day=int(day),
                slug=slug,
            )
        except Http404:
            continue

        template = getattr(obj, "custom_template", None) or f"{content_type}.html"

        updates = []
        if isinstance(obj, Entry):
            updates = list(obj.updates.order_by("created"))
            for update in updates:
                update.created_str = (
                    str(
                        update.created.astimezone(
                            pytz.timezone("America/Los_Angeles")
                        ).time()
                    )
                    .split(".")[0]
                    .rsplit(":", 1)[0]
                )

        try:
            response = render(
                request,
                template,
                {
                    content_type: obj,
                    "content_type": content_type,
                    "object_id": obj.id,
                    "previously_hosted": None,
                    "item": obj,
                    "recent_articles": Entry.objects.filter(is_draft=False)
                    .prefetch_related("tags")
                    .order_by("-created")[0:3],
                    "is_draft": obj.is_draft,
                    "updates": updates,
                },
            )
            if obj.is_draft:
                set_no_cache(response)
            else:
                six_months = datetime.timedelta(days=180)
                if obj.created < timezone.now() - six_months:
                    response["Cache-Control"] = f"s-maxage={24 * 60 * 60}"
            response["x-enable-card"] = "1"
            return response
        except Exception as e:
            print(f"Error rendering {template}")
            print(e)
            raise e

    # If we get here, non of the views matched
    raise Http404


def index(request):
    # Get back 30 most recent across all item types
    recent = list(
        Entry.objects.filter(is_draft=False)
        .annotate(content_type=Value("entry", output_field=CharField()))
        .values("content_type", "id", "created")
        .order_by()
        # .union(
        #     Show.objects.filter(is_draft=False)
        #     .annotate(content_type=Value("show", output_field=CharField()))
        #     .values("content_type", "id", "created")
        #     .order_by()
        # )
        # .union(
        #     PhotoTag.objects.filter()
        #     .annotate(content_type=Value("photo_tag", output_field=CharField()))
        #     .values("content_type", "id", "name")
        #     .order_by()
        # )
        # .union(
        #     Photoset.objects.filter(is_draft=False)
        #     .annotate(content_type=Value("photoset", output_field=CharField()))
        #     .values("content_type", "id", "created")
        #     .order_by()
        # )
        .order_by("-created")[:30]
    )

    # Now load the entries and shows
    items = []
    to_load = {}
    for item in recent:
        to_load.setdefault(item["content_type"], []).append(item["id"])
    for content_type, model in (
        ("entry", Entry),
        ("show", Show),
        ("photo_tag", PhotoTag),
        ("photoset", Photoset),
    ):
        if content_type not in to_load:
            continue
        objects = model.objects.prefetch_related("tags").in_bulk(to_load[content_type])
        items.extend([{"type": content_type, "obj": obj} for obj in objects.values()])

    items.sort(key=lambda x: x["obj"].created, reverse=True)

    try:
        site_photoset = Photoset.objects.get(slug="random")
    except Photoset.DoesNotExist:
        site_photoset = None

    site_photos = Photo.objects.filter(is_draft=False).order_by("?")[:12]
    site_primary = site_photos.first()
    if not site_photoset:
        site_photoset = Photoset.objects.create(
            title="Site",
            description="Site",
            primary=site_primary,
            slug="random",
        )
    else:
        site_photoset.primary = site_primary

    site_photoset.photos.set(site_photos)
    site_photoset.save()

    photo_tags = PhotoTag.objects.all().order_by("name")
    log.info(f"Photo tags: {photo_tags}")

    response = render(
        request,
        "homepage.html",
        {
            "items": items,
            "entries": Entry.objects.filter(is_draft=False)
            .only("id", "slug", "created", "title", "extra_head_html")
            .prefetch_related("tags")[0:40],
            "current_tags": find_current_tags(5),
            "site_photoset": site_photoset,
            "photo_tags": photo_tags,
        },
    )
    response["Cache-Control"] = "s-maxage=200"
    return response


def entry_updates(request, entry_id):
    entry = get_object_or_404(Entry, pk=entry_id)
    updates = list(entry.updates.order_by("created"))
    for update in updates:
        update.created_str = (
            str(update.created.astimezone(pytz.timezone("America/Los_Angeles")).time())
            .split(".")[0]
            .rsplit(":", 1)[0]
        )
    response = render(request, "entry_updates.html", {"updates": updates})
    response["Cache-Control"] = "s-maxage=10"
    return response


def entry_updates_json(request, entry_id):
    entry = get_object_or_404(Entry, pk=entry_id)
    updates = entry.updates.order_by("created")
    since_id = request.GET.get("since")
    if since_id:
        updates = updates.filter(id__gt=since_id)
    response = JsonResponse(
        {
            "updates": [
                {
                    "id": update.id,
                    "created": update.created.isoformat(),
                    "created_str": (
                        str(
                            update.created.astimezone(
                                pytz.timezone("America/Los_Angeles")
                            ).time()
                        )
                        .split(".")[0]
                        .rsplit(":", 1)[0]
                    ),
                    "content": update.content,
                }
                for update in updates
            ]
        }
    )
    response["Cache-Control"] = "s-maxage=10"
    return response


def page_detail(request, slug):
    page = get_object_or_404(Page, slug=slug)
    response = render(request, "page.html", {"page": page})
    if page.is_draft:
        set_no_cache(response)
    else:
        response["Cache-Control"] = "s-maxage=200"
    return response


def find_current_tags(num=5):
    """Returns num random tags from top 30 in recent 400 taggings"""
    last_400_tags = list(
        Tag.entry_set.through.objects.annotate(created=models.F("entry__created"))
        .values("tag__tag", "created")
        .union(
            Tag.show_set.through.objects.annotate(
                created=models.F("show__created")
            ).values("tag__tag", "created")
        )
        .order_by("-created")[:400]
    )
    counter = Counter(
        t["tag__tag"] for t in last_400_tags if t["tag__tag"] not in BLACKLISTED_TAGS
    )
    candidates = [p[0] for p in counter.most_common(30)]
    random.shuffle(candidates)
    tags = Tag.objects.in_bulk(candidates[:num], field_name="tag")
    tags = [tags[tag] for tag in candidates[:num]]
    tags.sort(key=lambda x: x.tag)
    return tags


def archive_year(request, year):
    year = int(year)
    # Display list of months
    # each with count of shows/photos/entries
    # We can cache this page heavily, so don't worry too much
    months = []
    max_count = 0
    for month in range(1, 12 + 1):
        date = datetime.date(year=year, month=month, day=1)
        entry_count = Entry.objects.filter(
            created__year=year, created__month=month, is_draft=False
        ).count()
        show_count = Show.objects.filter(
            created__year=year, created__month=month, is_draft=False
        ).count()
        photo_count = Photo.objects.filter(
            created__year=year, created__month=month
        ).count()
        month_count = entry_count + show_count + photo_count
        if month_count:
            counts = [
                ("entry", entry_count),
                ("show", show_count),
                ("photo", photo_count),
            ]
            counts_not_0 = [p for p in counts if p[1]]
            months.append(
                {
                    "date": date,
                    "counts": counts,
                    "counts_not_0": counts_not_0,
                    "entries": list(
                        Entry.objects.filter(
                            created__year=year, created__month=month, is_draft=False
                        ).order_by("created")
                    ),
                }
            )
            max_count = max(max_count, entry_count, show_count, photo_count)
    return render(
        request,
        "archive_year.html",
        {
            "months": months,
            "year": year,
            "max_count": max_count,
        },
    )


def archive_month(request, year, month):
    year = int(year)
    month = MONTHS_3_REV[month.lower()]

    items = []
    type_counts = []

    for model, type_name, singular, plural in (
        (Entry, "entry", "entry", "entries"),
        (Show, "show", "show", "shows"),
        (PhotoTag, "photo_tag", "photo tag", "photo tags"),
        (Photoset, "photoset", "photo set", "photo sets"),
    ):
        ids = list(
            model.objects.filter(
                created__year=year, created__month=month, is_draft=False
            ).values_list("id", flat=True)
        )
        if ids:
            items.extend(
                [
                    {"type": type_name, "obj": obj}
                    for obj in list(
                        model.objects.prefetch_related("tags").in_bulk(ids).values()
                    )
                ]
            )
            type_counts.append(
                {
                    "type": type_name,
                    "singular": singular,
                    "plural": plural,
                    "count": len(ids),
                }
            )
    if not items:
        raise Http404
    items.sort(key=lambda x: x["obj"].created)
    # Paginate it
    paginator = Paginator(items, min(1000, int(request.GET.get("size") or "30")))
    page_number = request.GET.get("page") or "1"
    if page_number == "last":
        page_number = paginator.num_pages
    try:
        page = paginator.page(page_number)
    except PageNotAnInteger:
        raise Http404
    except EmptyPage:
        raise Http404

    return render(
        request,
        "archive_month.html",
        {
            "items": page.object_list,
            "total": paginator.count,
            "page": page,
            "date": datetime.date(year, month, 1),
            "type_counts": type_counts,
        },
    )


def archive_day(request, year, month, day):
    if day.startswith("0"):
        day = day.lstrip("0")
        return Redirect("/%s/%s/%s/" % (year, month, day))
    context = {}
    context["date"] = datetime.date(int(year), MONTHS_3_REV[month.lower()], int(day))
    items = []  # Array of {'type': , 'obj': }
    count = 0
    for name, model in (
        ("show", Show),
        ("entry", Entry),
        ("photo_tag", PhotoTag),
        ("photoset", Photoset),
    ):
        filt = model.objects.filter(
            created__year=int(year),
            created__month=MONTHS_3_REV[month.lower()],
            created__day=int(day),
            is_draft=False,
        ).order_by("created")
        context[name] = list(filt)
        count += len(context[name])
        items.extend([{"type": name, "obj": obj} for obj in context[name]])
    # Now do photosets separately because they have no created field
    context["photoset"] = list(
        Photoset.objects.filter(
            primary__created__year=int(year),
            primary__created__month=MONTHS_3_REV[month.lower()],
            primary__created__day=int(day),
        )
    )
    for photoset in context["photoset"]:
        photoset.created = photoset.primary.created
    count += len(context["photoset"])
    items.extend([{"type": "photoset", "obj": ps} for ps in context["photoset"]])
    if count == 0:
        raise Http404("No photosets/photos/entries/quotes/links for that day")
    items.sort(key=lambda x: x["obj"].created)
    context["items"] = items
    photos = Photo.objects.filter(
        created__year=context["date"].year,
        created__month=context["date"].month,
        created__day=context["date"].day,
    )
    context["photos"] = photos[:25]
    # Should we show more_photos ?
    if photos.count() > 25:
        context["more_photos"] = photos.count()
    return render(request, "archive_day.html", context)


def tag_index(request):
    return render(request, "tags.html")


def top_tags(request):
    """Display recent headlines for the 10 most popular tags."""
    tags = (
        Tag.objects.annotate(
            entry_count=models.Count(
                "entry", filter=models.Q(entry__is_draft=False), distinct=True
            ),
            show_count=models.Count(
                "show", filter=models.Q(show__is_draft=False), distinct=True
            ),
        )
        .annotate(total=models.F("entry_count") + models.F("show_count"))
        .order_by("-total")[:10]
    )
    tags_info = [
        {
            "tag": tag,
            "total": tag.total,
            "recent_entries": tag.entry_set.filter(is_draft=False).order_by("-created")[
                :5
            ],
        }
        for tag in tags
    ]
    return render(request, "top_tags.html", {"tags_info": tags_info})


# This query gets the IDs of things that match all of the tags
INTERSECTION_SQL = """
    SELECT %(content_table)s.id
        FROM %(content_table)s, %(tag_table)s
    WHERE is_draft = false AND %(tag_table)s.tag_id IN (
            SELECT id FROM blog_tag WHERE tag IN (%(joined_tags)s)
        )
        AND %(tag_table)s.%(tag_table_content_key)s = %(content_table)s.id
    GROUP BY %(content_table)s.id
        HAVING COUNT(%(content_table)s.id) = %(tag_count)d
"""


def archive_tag(request, tags, atom=False):
    from .feeds import EverythingTagged

    tags_ = Tag.objects.filter(tag__in=tags.split("+")).values_list("tag", flat=True)[
        :3
    ]
    if not tags_:
        # Try for a previous tag name
        if "+" not in tags:
            try:
                previous = PreviousTagName.objects.get(previous_name=tags)
            except PreviousTagName.DoesNotExist:
                raise Http404
            return Redirect("/tag/%s/" % previous.tag.tag)

        raise Http404
    tags = tags_
    items = []
    from django.db import connection

    cursor = connection.cursor()
    for model, content_type in (
        (Entry, "entry"),
        (Show, "show"),
    ):
        cursor.execute(
            INTERSECTION_SQL
            % {
                "content_table": "blog_%s" % content_type,
                "tag_table": "blog_%s_tags" % content_type,
                "tag_table_content_key": "%s_id" % content_type,
                "joined_tags": ", ".join(["'%s'" % tag for tag in tags]),
                "tag_count": len(tags),
            }
        )
        ids = [r[0] for r in cursor.fetchall()]
        items.extend(
            [
                {"type": content_type, "obj": obj}
                for obj in list(
                    model.objects.prefetch_related("tags").in_bulk(ids).values()
                )
            ]
        )
    if not items:
        raise Http404
    items.sort(key=lambda x: x["obj"].created, reverse=True)
    # Paginate it
    paginator = Paginator(items, min(1000, int(request.GET.get("size") or "30")))
    page_number = request.GET.get("page") or "1"
    if page_number == "last":
        page_number = paginator.num_pages
    try:
        page = paginator.page(page_number)
    except PageNotAnInteger:
        raise Http404
    except EmptyPage:
        raise Http404

    if atom:
        response = EverythingTagged(
            ", ".join(tags), (item["obj"] for item in page.object_list)
        )(request)
        # Pagination in link: header
        if page.has_next():
            query_dict = request.GET.copy()
            query_dict["page"] = str(page.next_page_number())
            next_url = request.path + "?" + query_dict.urlencode()
            response["link"] = f'<{next_url}>; rel="next"'
        return response

    return render(
        request,
        "archive_tag.html",
        {
            "tags": tags,
            "items": page.object_list,
            "total": paginator.count,
            "page": page,
            "only_one_tag": len(tags) == 1,
            "tag": Tag.objects.get(tag=tags[0]),
        },
    )


def archive_tag_atom(request, tags):
    return archive_tag(request, tags, atom=True)


def series_index(request):
    return render(
        request,
        "series_index.html",
        {
            "all_series": Series.objects.all().annotate(
                num_entries=models.Count("entry")
            ),
        },
    )


def archive_series(request, slug):
    series = get_object_or_404(Series, slug=slug)
    return render(
        request,
        "archive_series.html",
        {
            "series": series,
            "items": [
                {"type": "entry", "obj": obj}
                for obj in series.entry_set.order_by("created").prefetch_related("tags")
            ],
        },
    )


def archive_series_atom(request, slug):
    from .feeds import SeriesFeed

    series = get_object_or_404(Series, slug=slug)
    return SeriesFeed(series)(request)


def photo_tag_detail(request, slug):
    """Display all photos tagged with the given photo tag."""
    photo_tag = get_object_or_404(PhotoTag, slug=slug)
    photos = Photo.objects.filter(photo_tags=photo_tag).order_by("-created")
    return render(
        request,
        "photo_tag_detail.html",
        {
            "photo_tag": photo_tag,
            "photos": photos,
        },
    )


def photo_detail(request, slug):
    """Display a single photo with its details."""
    photo = get_object_or_404(Photo, slug=slug)
    return render(
        request,
        "photo_detail.html",
        {
            "photo": photo,
        },
    )


@never_cache
@staff_member_required
def write(request):
    return render(request, "write.html")


@never_cache
@staff_member_required
def tools(request):
    if request.POST.get("purge_all"):
        cf = cloudflare.CloudFlare(
            email=settings.CLOUDFLARE_EMAIL, token=settings.CLOUDFLARE_TOKEN
        )
        cf.zones.purge_cache.delete(
            settings.CLOUDFLARE_ZONE_ID, data={"purge_everything": True}
        )
        return Redirect(request.path + "?msg=Cache+purged")
    return render(
        request,
        "tools.html",
        {
            "msg": request.GET.get("msg"),
            "deployed_hash": os.environ.get("HEROKU_SLUG_COMMIT"),
        },
    )


@never_cache
@staff_member_required
def tools_extract_title(request):
    url = request.GET.get("url", "")
    if url:
        soup = Soup(requests.get(url).content, "html5lib")
        title = ""
        title_el = soup.find("title")
        if title_el:
            title = title_el.text
        return JsonResponse(
            {
                "title": title,
            }
        )
    return JsonResponse({})


# Redirects for ancient patterns
# /archive/2002/10/24/
def archive_day_redirect(request, yyyy, mm, dd):
    return Redirect("/%s/%s/%d/" % (yyyy, MONTHS_3_REV_REV[int(mm)].title(), int(dd)))


# /archive/2003/09/05/listamatic
def archive_item_redirect(request, yyyy, mm, dd, slug):
    return Redirect(
        "/%s/%s/%d/%s" % (yyyy, MONTHS_3_REV_REV[int(mm)].title(), int(dd), slug)
    )


# For use with datasette-auth-existing-cookies
@never_cache
def user_from_cookies(request):
    if not request.user.is_authenticated:
        return JsonResponse({})
    return JsonResponse(
        {
            "id": request.user.id,
            "username": request.user.username,
            "name": request.user.get_full_name(),
            "is_staff": request.user.is_staff,
            "is_superuser": request.user.is_superuser,
        }
    )


def redirect_entry(request, pk):
    return Redirect(get_object_or_404(Entry, pk=pk).get_absolute_url())


def redirect_show(request, pk):
    return Redirect(get_object_or_404(Show, pk=pk).get_absolute_url())


def redirect_photo_tag(request, pk):
    return Redirect(get_object_or_404(PhotoTag, pk=pk).get_absolute_url())


def redirect_photoset(request, pk):
    return Redirect(get_object_or_404(Photoset, pk=pk).get_absolute_url())


def about(request):
    return render(request, "about.html")


def custom_404(request, exception):
    return render(
        request,
        "404.html",
        {"q": [b.strip() for b in request.path.split("/") if b.strip()][-1]},
        status=404,
    )


@staff_member_required
@never_cache
def bulk_tag(request):
    """
    Admin-only view for bulk tagging search results.
    Reuses the search functionality but renders a custom template with tagging UI.
    """
    from blog import search as search_views

    context = search_views.search(request, return_context=True)
    return render(request, "bulk_tag.html", context)


@require_POST
@staff_member_required
def api_add_tag(request):
    """
    API endpoint to handle adding a tag to an object.
    Expects content_type, object_id, and tag in the POST data.
    """
    content_type = request.POST.get("content_type")
    object_id = request.POST.get("object_id")
    tag_name = request.POST.get("tag")

    # Validate inputs
    if not content_type or not object_id or not tag_name:
        return JsonResponse({"error": "Missing required parameters"}, status=400)

    # Get the object
    model = {
        "entry": Entry,
        "show": Show,
        "photo_tag": PhotoTag,
        "photoset": Photoset,
    }.get(content_type)
    if not model:
        return JsonResponse({"error": "Invalid content type"}, status=400)

    try:
        obj = model.objects.get(pk=object_id)
    except model.DoesNotExist:
        return JsonResponse({"error": "Object not found"}, status=404)

    # Get or create the tag
    tag = Tag.objects.get_or_create(tag=tag_name)[0]

    # Add the tag to the object
    obj.tags.add(tag)

    return JsonResponse({"success": True, "tag": tag_name})


# Hide vertical scrollbar, add fade at bottom of viewport
SCREENSHOT_EXTRA_CSS = """
::-webkit-scrollbar {
  display: none;
}
body::after {
  content: "";
  position: fixed;
  left: 0;
  bottom: 0;
  width: 100%;
  height: 20px;
  pointer-events: none;
  background: linear-gradient(
    to bottom,
    rgba(255, 255, 255, 0),
    rgba(255, 255, 255, 1)
  );
}
html {
  margin: 0 10px;
}
#smallhead {
  margin-right: -10px;
  margin-left: -10px;
}
html div#smallhead #smallhead-inner {
  padding-left: 25px;
  padding-right: 10px;
}
"""


def screenshot_card(request, path):
    raise Http404("Card not enabled")
    # Fetch HTML for this path, to use as the version
    response = Client().get("/" + path)
    # response must have x-enable-card header
    if not response.headers.get("x-enable-card"):
        raise Http404("Card not enabled")
    if response.status_code != 200:
        raise Http404("Page not found")
    html_bytes = response.content
    if not getattr(settings, "SCREENSHOT_SECRET", None):
        raise Http404("SCREENSHOT_SECRET is not set")
    screenshot_url = generate_screenshot_url(
        "https://screenshot-worker.0xbeedao.workers.dev/",
        "https://jessicadesign.art/" + path,
        hashlib.sha256(html_bytes).hexdigest(),
        secret=settings.SCREENSHOT_SECRET,
        width="700",
        height="350",
        css=SCREENSHOT_EXTRA_CSS,
    )
    # Proxy fetch that URL, so Cloudflare can cache it
    screenshot_bytes = requests.get(screenshot_url).content
    # Return with cache header
    response = HttpResponse(
        screenshot_bytes,
        content_type="image/png",
    )
    response["Cache-Control"] = f"s-maxage={365 * 60 * 60}"
    return response


def generate_screenshot_url(
    worker_url: str,
    target_url: str,
    version: str,
    secret: str,
    *,
    width: str = "1200",
    height: str = "800",
    js: str = "",
    css: str = "",
) -> str:
    """
    Build a **signed** screenshot URL (now supports inline JS/CSS injection).

    Parameters
    ----------
    js, css : str
        JavaScript and CSS strings to inject with `addScriptTag` / `addStyleTag`.
        Empty strings (default) mean “none”.
    """
    width, height = str(width), str(height)
    # ---- (dimension validation unchanged) ---- #

    message = _make_message(target_url, version, width, height, js, css)
    signature = hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()
    params = {
        "url": target_url,
        "version": version,
        "w": width,
        "h": height,
        "js": js,
        "css": css,
        "sig": signature,
    }
    return f"{worker_url.rstrip('/')}/?{urlencode(params, safe='')}"


def _make_message(
    target_url: str, version: str, width: str, height: str, js: str, css: str
) -> str:
    """Message string that must exactly match the Worker implementation."""
    return f"{target_url}|{version}|{width}|{height}|{js}|{css}"


def show_detail(request, slug):
    """Display a single show with its details."""
    show = get_object_or_404(Show, slug=slug, is_draft=False)
    reviews = show.get_reviews().filter(is_draft=False)

    selected_photo = None
    selected_photo_index = None
    photo_slug = request.GET.get("photo")
    if photo_slug:
        try:
            selected_photo = show.images.get(slug=photo_slug)
        except Photo.DoesNotExist:
            selected_photo = None

        if selected_photo:
            image_ids = list(show.images.values_list("id", flat=True))
            try:
                selected_photo_index = image_ids.index(selected_photo.id)
            except ValueError:
                selected_photo_index = None

    response = render(
        request,
        "show.html",
        {
            "show": show,
            "reviews": reviews,
            "selected_photo": selected_photo,
            "selected_photo_index": selected_photo_index,
        },
    )
    response["Cache-Control"] = "s-maxage=200"
    return response


def theatre_detail(request, theatre_slug):
    """Display a single theatre with its shows."""
    theatre = get_object_or_404(Theatre, slug=theatre_slug)
    shows = Show.objects.filter(theatre=theatre, is_draft=False).order_by("-start_date")

    response = render(
        request,
        "theatre.html",
        {
            "theatre": theatre,
            "shows": shows,
        },
    )
    response["Cache-Control"] = "s-maxage=200"
    return response


# ===== Photo Management Views =====


@never_cache
@staff_member_required
def manage_photos(request):
    """Main photo management page - requires staff authentication."""
    return render(
        request,
        "manage_photos.html",
        {
            "sort_by": request.GET.get("sort_by", "name"),
            "photo_sort_by": request.GET.get("photo_sort_by", "created"),
            "orphans_only": request.GET.get("orphans_only", "false") == "true",
        },
    )


@never_cache
@staff_member_required
def load_shows(request):
    """HTMX endpoint to load shows list with sorting."""
    sort_by = request.GET.get("sort_by", "name")
    shows = Show.objects.all()

    if sort_by == "name":
        shows = shows.order_by("title")
    elif sort_by == "start_date":
        shows = shows.order_by("-start_date")
    elif sort_by == "description_length":
        from django.db.models.functions import Length

        shows = shows.annotate(desc_len=Length("description")).order_by("desc_len")

    # Check if we're in "add photo to show" mode
    photo_id = request.GET.get("photo_id", None)

    return render(
        request,
        "_shows_list.html",
        {
            "shows": shows,
            "sort_by": sort_by,
            "photo_id": photo_id,
        },
    )


@never_cache
@staff_member_required
def load_photos(request):
    """HTMX endpoint to load photos list with filtering."""
    photo_sort_by = request.GET.get("photo_sort_by", "created")
    orphans_only = request.GET.get("orphans_only", "false") == "true"
    show_id = request.GET.get("show_id", None)

    # Get photos queryset without prefetch_related for 'shows'
    photos = Photo.objects.all()
    show_photo_ids = []

    if orphans_only:
        # Filter to photos with no associated shows
        # Photos are orphans if they are not in any Show's images field
        photos = photos.exclude(
            id__in=Show.objects.filter(images__isnull=False).values_list(
                "images", flat=True
            )
        )

    if show_id:
        show = get_object_or_404(Show, pk=show_id)
        show_photo_ids = list(show.images.values_list("id", flat=True))

    if photo_sort_by == "name":
        photos = photos.order_by("title")
    else:  # created
        photos = photos.order_by("-created")

    return render(
        request,
        "_photos_list.html",
        {
            "photos": photos,
            "photo_sort_by": photo_sort_by,
            "orphans_only": orphans_only,
            "show_id": show_id,
            "show_photo_ids": show_photo_ids,
        },
    )


@never_cache
@staff_member_required
def show_detail_htmx(request, show_id):
    """HTMX endpoint to show detail pane for selected show."""
    show = get_object_or_404(Show, pk=show_id)
    # Get the current photo_sort_by for preserving across interactions
    photo_sort_by = request.GET.get("photo_sort_by", "created")

    # Include both detail form AND trigger photo panel update
    response = render(
        request,
        "_show_detail.html",
        {"show": show, "photo_sort_by": photo_sort_by},
    )
    # Trigger photo panel update
    response["HX-Trigger"] = "update-photos-panel"
    return response


@never_cache
@staff_member_required
def photo_detail_htmx(request, photo_id):
    """HTMX endpoint to show detail pane for selected photo."""
    photo = get_object_or_404(Photo, pk=photo_id)
    return render(
        request,
        "_photo_detail.html",
        {"photo": photo},
    )


@never_cache
@staff_member_required
def update_photos_for_show(request, show_id):
    """HTMX endpoint to update photos pane when a show is selected."""
    show = get_object_or_404(Show, pk=show_id)
    photo_sort_by = request.GET.get("photo_sort_by", "created")

    # Get all photos in this show
    photos = show.images.all()

    if photo_sort_by == "name":
        photos = photos.order_by("title")
    else:  # created
        photos = photos.order_by("-created")

    return render(
        request,
        "_photos_list.html",
        {
            "photos": photos,
            "show_id": show_id,
            "photo_sort_by": photo_sort_by,
            "orphans_only": False,
            "viewing_show_photos": True,  # Flag to indicate these are photos IN the show
            "show_photo_ids": list(show.images.values_list("id", flat=True)),
        },
    )


@require_POST
@never_cache
@staff_member_required
def save_show_detail(request, show_id):
    """POST handler to save show detail changes."""
    show = get_object_or_404(Show, pk=show_id)
    show.title = request.POST.get("title", "")
    show.description = request.POST.get("description", "")
    if request.POST.get("start_date"):
        show.start_date = request.POST.get("start_date")
    if request.POST.get("end_date"):
        show.end_date = request.POST.get("end_date")
    show.save()
    return render(request, "_show_detail.html", {"show": show, "saved": True})


@require_POST
@never_cache
@staff_member_required
def save_photo_detail(request, photo_id):
    """POST handler to save photo detail changes."""
    photo = get_object_or_404(Photo, pk=photo_id)
    photo.title = request.POST.get("title", "")
    photo.description = request.POST.get("description", "")
    photo.save()
    return render(request, "_photo_detail.html", {"photo": photo, "saved": True})


@never_cache
@staff_member_required
def add_photo_to_show(request, show_id, photo_id):
    """Add a photo to a show immediately."""
    show = get_object_or_404(Show, pk=show_id)
    photo = get_object_or_404(Photo, pk=photo_id)
    show.images.add(photo)

    # Return updated photos list for this show
    photo_sort_by = request.GET.get("photo_sort_by", "created")
    photos = show.images.all()
    if photo_sort_by == "name":
        photos = photos.order_by("title")
    else:
        photos = photos.order_by("-created")

    return render(
        request,
        "_photos_list.html",
        {
            "photos": photos,
            "show_id": show_id,
            "photo_sort_by": photo_sort_by,
            "orphans_only": False,
        },
    )


@never_cache
@staff_member_required
def remove_photo_from_show(request, show_id, photo_id):
    """Remove a photo from a show immediately."""
    show = get_object_or_404(Show, pk=show_id)
    photo = get_object_or_404(Photo, pk=photo_id)
    show.images.remove(photo)

    # Return updated photos list for this show
    photo_sort_by = request.GET.get("photo_sort_by", "created")
    photos = show.images.all()
    if photo_sort_by == "name":
        photos = photos.order_by("title")
    else:
        photos = photos.order_by("-created")

    return render(
        request,
        "_photos_list.html",
        {
            "photos": photos,
            "show_id": show_id,
            "photo_sort_by": photo_sort_by,
            "orphans_only": False,
            "viewing_show_photos": True,
        },
    )
