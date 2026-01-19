import re
from collections import Counter
from xml.etree import ElementTree

import arrow
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models import Count, IntegerField, JSONField, OuterRef, Subquery, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.dates import MONTHS_3
from django.utils.html import escape, strip_tags
from django.utils.safestring import mark_safe
from django.utils.text import slugify
from markdown import markdown
from pictures.models import PictureField

tag_re = re.compile("^[a-z0-9]+$")


class Tag(models.Model):
    tag = models.SlugField(unique=True)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.tag

    def description_rendered(self):
        if self.description:
            return mark_safe(markdown(self.description))
        else:
            return ""

    def get_absolute_url(self):
        return "/tags/%s/" % self.tag

    def get_link(self, reltag=False):
        return mark_safe(
            '<a href="%s"%s>%s</a>'
            % (self.get_absolute_url(), (reltag and ' rel="tag"' or ""), self)
        )

    def get_reltag(self):
        return self.get_link(reltag=True)

    def entry_count(self):
        return self.entry_set.filter(is_draft=False).count()

    def show_count(self):
        return self.show_set.filter(is_draft=False).count()

    def total_count(self):
        entry_count = Subquery(
            Entry.objects.filter(is_draft=False, tags=OuterRef("pk"))
            .values("tags")
            .annotate(count=Count("id"))
            .values("count"),
            output_field=IntegerField(),
        )

        show_count = Subquery(
            Show.objects.filter(is_draft=False, tags=OuterRef("pk"))
            .values("tags")
            .annotate(count=Count("id"))
            .values("count"),
            output_field=IntegerField(),
        )

        result = (
            Tag.objects.filter(pk=self.pk)
            .annotate(
                total_count=Sum(Coalesce(entry_count, 0) + Coalesce(show_count, 0))
            )
            .values("total_count")
            .first()
        )

        return result["total_count"] if result else 0

    def all_types_queryset(self):
        entries = (
            self.entry_set.all()
            .annotate(type=models.Value("entry", output_field=models.CharField()))
            .values("pk", "created", "type")
        )
        shows = (
            self.show_set.all()
            .annotate(type=models.Value("show", output_field=models.CharField()))
            .values("pk", "created", "type")
        )
        return entries.union(shows).order_by("-created")

    def get_related_tags(self, limit=10):
        """Get all items tagged with this, look at /their/ tags, order by count"""
        if not hasattr(self, "_related_tags"):
            counts = Counter()
            for klass, collection in (
                (Entry, "entry_set"),
                (Show, "show_set"),
            ):
                qs = klass.objects.filter(
                    pk__in=getattr(self, collection).all()
                ).values_list("tags__tag", flat=True)
                counts.update(t for t in qs if t != self.tag)
            tag_names = [p[0] for p in counts.most_common(limit)]
            tags_by_name = {t.tag: t for t in Tag.objects.filter(tag__in=tag_names)}
            self._related_tags = [tags_by_name[name] for name in tag_names]
        return self._related_tags


class PreviousTagName(models.Model):
    tag = models.ForeignKey(Tag, on_delete=models.CASCADE)
    previous_name = models.SlugField()

    def __str__(self):
        return self.previous_name


class Series(models.Model):
    created = models.DateTimeField(default=timezone.now)
    slug = models.SlugField(max_length=64, unique=True)
    title = models.CharField(max_length=255)
    summary = models.TextField()

    def summary_rendered(self):
        if self.summary:
            return mark_safe(markdown(self.summary))
        else:
            return ""

    def entries_ordest_first(self):
        return self.entry_set.filter(is_draft=False).order_by("created")

    def get_absolute_url(self):
        return f"/series/{self.slug}/"

    def __str__(self):
        return self.title

    class Meta:
        verbose_name_plural = "Series"


class BaseModel(models.Model):
    created = models.DateTimeField(default=timezone.now)
    tags = models.ManyToManyField(Tag, blank=True)
    slug = models.SlugField(max_length=64)
    metadata = JSONField(blank=True, default=dict)
    import_ref = models.TextField(max_length=64, null=True, unique=True)
    card_image = models.CharField(max_length=128, null=True, blank=True)
    series = models.ForeignKey(Series, blank=True, null=True, on_delete=models.PROTECT)
    is_draft = models.BooleanField(default=False)  # P9163

    def created_unixtimestamp(self):
        return int(arrow.get(self.created).timestamp())

    def tag_summary(self):
        return " ".join(t.tag for t in self.tags.all())

    def get_absolute_url(self):
        return "/%d/%s/%d/%s/" % (
            self.created.year,
            MONTHS_3[self.created.month].title(),
            self.created.day,
            self.slug,
        )

    def edit_url(self):
        return "/admin/blog/%s/%d/" % (self.__class__.__name__.lower(), self.id)

    class Meta:
        abstract = True
        ordering = ("-created",)


class Entry(BaseModel):
    title = models.CharField(max_length=255)
    body = models.TextField()
    tweet_html = models.TextField(
        blank=True,
        null=True,
        help_text="""
        Paste in the embed tweet HTML, minus the script tag,
        to display a tweet in the sidebar next to this entry.
    """.strip(),
    )
    extra_head_html = models.TextField(
        blank=True,
        null=True,
        help_text="""
        Extra HTML to be included in the &lt;head&gt; for this entry
    """.strip(),
    )
    custom_template = models.CharField(max_length=100, null=True, blank=True)
    is_entry = True
    live_timezone = models.CharField(max_length=100, null=True, blank=True)

    def next_by_created(self):
        return super().get_next_by_created(is_draft=False)

    def previous_by_created(self):
        return super().get_previous_by_created(is_draft=False)

    def images(self):
        """Extracts images from entry.body"""
        et = ElementTree.fromstring("<entry>%s</entry>" % self.body)
        return [i.attrib for i in et.findall(".//img")]

    def index_components(self):
        return {
            "A": self.title,
            "C": strip_tags(self.body),
            "B": " ".join(self.tags.values_list("tag", flat=True)),
        }

    def series_info(self):
        entries = list(self.series.entries_ordest_first().defer("body"))
        has_next = False
        start = 1
        # If there are more than 7, only show 3 before and 3 after this one
        if len(entries) > 7:
            entry_ids = [e.pk for e in entries]
            try:
                this_index = entry_ids.index(self.pk)
            except ValueError:
                this_index = len(entries)
            if this_index < 4:
                entries = entries[:7]
                start = 1
            else:
                entries = entries[this_index - 3 : this_index + 4]
                start = (this_index - 3) + 1
            has_next = len(entry_ids) > start + len(entries) - 1
        return {
            "start": start,
            "entries": entries,
            "has_next": has_next,
        }

    def multi_paragraph(self):
        return self.body.count("<p") > 1

    def __str__(self):
        return self.title

    class Meta(BaseModel.Meta):
        verbose_name_plural = "Entries"


class Theatre(models.Model):
    name = models.CharField(max_length=255)
    location = models.CharField(max_length=255)
    website = models.URLField(max_length=255, blank=True, null=True)
    slug = models.SlugField(max_length=255, unique=True)

    def shows(self):
        return Show.objects.filter(theatre=self, is_draft=False).order_by("-start_date")

    def save(self, *args, **kwargs):
        if not self.slug and self.name:
            # Generate slug from name
            base_slug = slugify(self.name)
            slug = base_slug
            counter = 1

            # Ensure uniqueness
            while Theatre.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1

            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return f"/theatres/{self.slug}/"


class PhotoTag(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return "/photo-tags/%s/" % self.slug


class Photo(models.Model):
    created = models.DateTimeField(default=timezone.now)
    title = models.CharField(max_length=255, blank=True, null=True)
    slug = models.SlugField(unique=True, null=True, blank=True)
    image = PictureField(
        upload_to="photos",
        width_field="width",
        height_field="height",
        aspect_ratios=[None, "1/1", "3/2", "16/9"],
        blank=True,
        null=True,
    )
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    photo_tags = models.ManyToManyField(PhotoTag, blank=True)
    description = models.TextField(blank=True, null=True)
    external_title = models.CharField(max_length=255, blank=True, null=True)
    is_draft = models.BooleanField(default=False)

    def shows(self):
        return Show.objects.filter(images__in=[self], is_draft=False).order_by(
            "-start_date"
        )

    def first_show(self):
        """Get the first show (oldest by start_date or created) that uses this photo."""
        # Order by start_date first (NULLs come last), then by created for shows without start_date
        shows = Show.objects.filter(images__in=[self], is_draft=False).order_by(
            "start_date", "created"
        )
        return shows.first()

    def save(self, *args, **kwargs):
        if not self.slug and self.title:
            # Generate slug from title
            base_slug = slugify(self.title)
            slug = base_slug
            counter = 1

            # Ensure uniqueness
            while Photo.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1

            self.slug = slug
        super().save(*args, **kwargs)

    @property
    def html_id(self):
        return f"picture_{self.slug}"

    def get_absolute_url(self):
        return f"/photo-detail/{self.slug}/"

    def __str__(self):
        return self.title or f"Photo {self.pk}"


class Photoset(models.Model):
    created = models.DateTimeField(default=timezone.now)
    slug = models.SlugField(unique=True, null=True, blank=True)
    is_draft = models.BooleanField(default=False)
    title = models.CharField(max_length=255, blank=True, null=True)
    description = models.TextField()
    photos = models.ManyToManyField(
        Photo,
        related_name="in_photoset",
    )
    primary = models.ForeignKey(Photo, on_delete=models.CASCADE)
    is_draft = models.BooleanField(default=False)

    def get_absolute_url(self):
        return f"/photosets/{self.slug}/"

    def get_randomized_photos(self):
        """Get a random selection of photos, including the primary photo"""
        # Filter out photos without images
        randomized = (
            self.photos.exclude(image="").exclude(image__isnull=True).order_by("?")
        )
        out = []
        if self.primary and self.primary.image:
            out.append(self.primary)
        out.extend(randomized.exclude(id=self.primary.id))
        return out

    def __str__(self):
        return self.title or f"Photoset {self.pk}"


class Show(models.Model):
    created = models.DateTimeField(default=timezone.now)
    title = models.CharField(max_length=255)
    slug = models.SlugField(unique=True, null=True, blank=True)
    theatre = models.ForeignKey(
        Theatre, null=True, blank=True, on_delete=models.CASCADE
    )
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    description = models.TextField(blank=True, null=True)
    tags = models.ManyToManyField(Tag, blank=True)
    images = models.ManyToManyField(Photo, blank=True)
    is_draft = models.BooleanField(default=False)

    def photos(self):
        return Photo.objects.filter(shows__in=[self], is_draft=False).order_by(
            "-created"
        )

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return f"/shows/{self.slug}/"

    def get_reviews(self):
        return Review.objects.filter(show=self)


class Review(models.Model):
    created = models.DateTimeField(default=timezone.now)
    show = models.ForeignKey(Show, on_delete=models.CASCADE)
    author = models.CharField(max_length=255)
    author_url = models.URLField(max_length=255, blank=True, null=True)
    date = models.DateField(blank=True, null=True)
    slug = models.SlugField(unique=True, null=True, blank=True)
    title = models.CharField(max_length=255, blank=True, null=True)
    excerpt = models.TextField(blank=True, null=True)
    images = models.ManyToManyField(Photo, blank=True)
    is_draft = models.BooleanField(default=False)


class Page(models.Model):
    created = models.DateTimeField(default=timezone.now)
    slug = models.SlugField(unique=True, null=True, blank=True)
    title = models.CharField(max_length=255)
    content = models.TextField()
    is_draft = models.BooleanField(default=False)
    is_markdown = models.BooleanField(default=False)

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return f"/pages/{self.slug}/"


BAD_WORDS = (
    "viagra",
    "cialis",
    "poker",
    "levitra",
    "casino",
    "ifrance.com",
    "phentermine",
    "plasmatics.com",
    "xenical",
    "sohbet",
    "oyuna",
    "oyunlar",
)

SPAM_STATUS_OPTIONS = (
    ("normal", "Not suspected"),
    ("approved", "Approved"),
    ("suspected", "Suspected"),
    ("spam", "SPAM"),
)

COMMENTS_ALLOWED_ON = ("entry", "blogmark", "quotation", "note")


class Comment(models.Model):
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField(db_index=True)
    item = GenericForeignKey()
    # The comment
    body = models.TextField()
    created = models.DateTimeField(default=timezone.now)
    # Author information
    name = models.CharField(max_length=50)
    url = models.URLField(max_length=255, blank=True, null=True)
    email = models.CharField(max_length=50, blank=True, null=True)
    openid = models.CharField(max_length=255, blank=True, null=True)
    ip = models.GenericIPAddressField()
    # Spam filtering
    spam_status = models.CharField(max_length=16, choices=SPAM_STATUS_OPTIONS)
    visible_on_site = models.BooleanField(default=True, db_index=True)
    spam_reason = models.TextField()

    def get_absolute_url(self):
        return "/%d/%s/%d/%s/#c%d" % (
            self.item.created.year,
            MONTHS_3[self.item.created.month].title(),
            self.item.created.day,
            self.item.slug,
            self.id,
        )

    def edit_url(self):
        return "/admin/blog/comment/%d/" % self.id

    def __str__(self):
        return '%s on "%s"' % (self.name, self.item)

    def admin_summary(self):
        return '<b>%s</b><br><span style="color: black;">%s</span>' % (
            escape(str(self)),
            escape(self.body[:200]),
        )

    admin_summary.allow_tags = True
    admin_summary.short_description = "Comment"

    def on_link(self):
        return '<a href="%s">%s</a>(<a href="%s">#</a>)' % (
            self.item.get_absolute_url(),
            self.content_type.name.title(),
            self.get_absolute_url(),
        )

    on_link.allow_tags = True
    on_link.short_description = "On"

    def ip_link(self):
        return '<a href="/admin/blog/comment/?ip__exact=%s">%s</a>' % (self.ip, self.ip)

    ip_link.allow_tags = True
    ip_link.short_description = "IP"

    def spam_status_options(self):
        bits = []
        bits.append(self.get_spam_status_display())
        bits.append("<br>")
        bits.append(
            '<form class="flagspam" action="/admin/flagspam/" ' + ' method="post">'
        )
        bits.append('<input type="hidden" name="id" value="%s">' % self.id)
        bits.append(
            '<input type="submit" class="submit" '
            + 'name="flag_as_spam" value="SPAM"> '
        )
        bits.append(
            '<input type="submit" class="submit" '
            + 'name="flag_as_approved" value="OK">'
        )
        bits.append("</form>")
        return "".join(bits)

    spam_status_options.allow_tags = True
    spam_status_options.short_description = "Spam status"

    class Meta:
        ordering = ("-created",)
        get_latest_by = "created"


def load_mixed_objects(dicts):
    """
    Takes a list of dictionaries, each of which must at least have a 'type'
    and a 'pk' key. Returns a list of ORM objects of those various types.

    Each returned ORM object has a .original_dict attribute populated.
    """
    to_fetch = {}
    for d in dicts:
        to_fetch.setdefault(d["type"], set()).add(d["pk"])
    fetched = {}
    for key, model in (
        ("show", Show),
        ("entry", Entry),
    ):
        ids = to_fetch.get(key) or []
        objects = model.objects.prefetch_related("tags").filter(pk__in=ids)
        for obj in objects:
            fetched[(key, obj.pk)] = obj
    # Build list in same order as dicts argument
    to_return = []
    for d in dicts:
        item = fetched.get((d["type"], d["pk"])) or None
        if item:
            item.original_dict = d
        to_return.append(item)
    return to_return
