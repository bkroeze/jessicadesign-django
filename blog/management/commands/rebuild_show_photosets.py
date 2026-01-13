from __future__ import annotations

from django.core.management.base import BaseCommand

from blog.models import Show
from blog.photoset_sync import sync_show_photoset


class Command(BaseCommand):
    help = "Rebuild show carousel photosets from show.images"

    def add_arguments(self, parser):
        parser.add_argument("--show", dest="show_slug", help="Only rebuild a single show by slug")
        parser.add_argument("--dry-run", action="store_true", help="Report changes without writing")
        parser.add_argument("--force", action="store_true", help="Rewrite even if already in sync")

    def handle(self, *args, **options):
        show_slug = options.get("show_slug")
        dry_run = bool(options.get("dry_run"))
        force = bool(options.get("force"))

        shows = Show.objects.filter(is_draft=False)
        if show_slug:
            shows = shows.filter(slug=show_slug)

        created = updated = primary_updated = skipped = 0

        for show in shows.iterator():
            if dry_run:
                photoset, result = sync_show_photoset(show, force=False, write=False)
                if not photoset:
                    # No show images -> no photoset to rebuild.
                    skipped += 1
                    continue
                if result.created or result.updated or result.primary_updated:
                    self.stdout.write(f"{show.slug}: would update")
                else:
                    skipped += 1
                continue

            photoset, result = sync_show_photoset(show, force=force, write=True)
            if not photoset:
                skipped += 1
                continue
            created += int(result.created)
            updated += int(result.updated)
            primary_updated += int(result.primary_updated)

        self.stdout.write(
            f"Done. created={created} updated={updated} primary_updated={primary_updated} skipped={skipped}"
        )
