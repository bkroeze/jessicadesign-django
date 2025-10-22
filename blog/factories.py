import factory
import factory.django
import factory.fuzzy
from datetime import timezone


class BaseFactory(factory.django.DjangoModelFactory):
    slug = factory.Sequence(lambda n: "slug%d" % n)
    created = factory.Faker("past_datetime", tzinfo=timezone.utc)


class EntryFactory(BaseFactory):
    class Meta:
        model = "blog.Entry"

    title = factory.Faker("sentence")
