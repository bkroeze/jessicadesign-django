from xml.etree import ElementTree

from django.core.management.base import BaseCommand

from blog.models import Entry


class Command(BaseCommand):
    help = "Spits out list of entries with invalid XML"

    def handle(self, *args, **kwargs):
        for entry in Entry.objects.all():
            try:
                ElementTree.fromstring("<entry>%s</entry>" % entry.body.encode("utf8"))
            except Exception as e:
                print(e)
                print(entry.title)
                print("https://jessicadesign.art/admin/blog/entry/%d/" % entry.pk)
                print()
