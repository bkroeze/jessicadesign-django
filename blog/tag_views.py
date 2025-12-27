import json

from django.db.models import (
    Case,
    Count,
    F,
    IntegerField,
    OuterRef,
    Q,
    Subquery,
    Value,
    When,
)
from django.db.models.functions import Length
from django.http import HttpResponse, JsonResponse

from .models import Tag


def tags_autocomplete(request):
    query = request.GET.get("q", "")
    # Remove whitespace
    query = "".join(query.split())
    if query:
        entry_count = (
            Tag.objects.filter(id=OuterRef("pk"))
            .annotate(
                count=Count("entry", filter=Q(entry__is_draft=False), distinct=True)
            )
            .values("count")
        )

        show_count = (
            Tag.objects.filter(id=OuterRef("pk"))
            .annotate(
                count=Count("show", filter=Q(show__is_draft=False), distinct=True)
            )
            .values("count")
        )

        tags = (
            Tag.objects.filter(tag__icontains=query)
            .annotate(
                total_entry=Subquery(entry_count),
                total_show=Subquery(show_count),
                is_exact_match=Case(
                    When(tag__iexact=query, then=Value(1)),
                    default=Value(0),
                    output_field=IntegerField(),
                ),
            )
            .annotate(count=F("total_entry") + F("total_show"))
            .order_by("-is_exact_match", "-count", Length("tag"))[:5]
        )
    else:
        tags = Tag.objects.none()

    if request.GET.get("debug"):
        return HttpResponse(
            "<html><body><pre>"
            + json.dumps(list(tags.values()), indent=4)
            + "</pre><hr><code>"
            + str(tags.query)
            + "</body></html>"
        )

    return JsonResponse({"tags": list(tags.values())})
