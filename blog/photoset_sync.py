from __future__ import annotations

from dataclasses import dataclass

from blog.models import Photoset, Show


@dataclass(frozen=True)
class SyncResult:
    created: bool
    updated: bool
    primary_updated: bool


def sync_show_photoset(show: Show, *, force: bool = False, write: bool = True) -> tuple[Photoset | None, SyncResult]:
    images = list(show.images.all())
    if not images:
        return None, SyncResult(created=False, updated=False, primary_updated=False)

    photoset = Photoset.objects.filter(slug=show.slug).first()
    created = False
    updated = False
    primary_updated = False

    if not photoset:
        if not write:
            return None, SyncResult(created=True, updated=True, primary_updated=True)

        photoset = Photoset.objects.create(
            title=show.title,
            description=show.description or "",
            primary=images[0],
            slug=show.slug,
        )
        photoset.photos.set(images)
        photoset.save()
        return photoset, SyncResult(created=True, updated=True, primary_updated=True)

    desired_ids = {p.id for p in images}
    existing_ids = set(photoset.photos.values_list("id", flat=True))
    if force or desired_ids != existing_ids:
        if write:
            photoset.photos.set(images)
        updated = True

    if not photoset.primary_id or photoset.primary_id not in desired_ids:
        if write:
            photoset.primary = images[0]
        primary_updated = True

    if write and (updated or primary_updated):
        photoset.save()

    return photoset, SyncResult(created=created, updated=updated, primary_updated=primary_updated)
