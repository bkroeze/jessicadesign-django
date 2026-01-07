from datetime import timezone

import factory
import factory.django
import factory.fuzzy


class BaseFactory(factory.django.DjangoModelFactory):
    slug = factory.Sequence(lambda n: "slug%d" % n)
    created = factory.Faker("past_datetime", tzinfo=timezone.utc)


class EntryFactory(BaseFactory):
    class Meta:
        model = "blog.Entry"

    title = factory.Faker("sentence")
    body = factory.Faker("paragraph")


class TheatreFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "blog.Theatre"

    name = factory.Faker("company")
    location = factory.Faker("city")
    slug = factory.Sequence(lambda n: "theatre-%d" % n)


class ShowFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = "blog.Show"

    title = factory.Faker("sentence", nb_words=3)
    slug = factory.Sequence(lambda n: "show-%d" % n)
    theatre = factory.SubFactory(TheatreFactory)
    start_date = factory.Faker("date_object")
    is_draft = False
