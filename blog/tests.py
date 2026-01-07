import datetime
import json
import re
import uuid

import pytest
from django.utils import timezone
from django.utils.text import slugify

from blog.models import PreviousTagName, Show, Tag, Theatre
from blog.templatetags.entry_tags import do_typography_string

from .factories import EntryFactory, ShowFactory, TheatreFactory


@pytest.mark.django_db(transaction=True)
class TestBlog:
    def test_other_pages(self, client):
        entry = EntryFactory()
        for path in (
            "/{}/".format(entry.created.year),
            "/atom/everything/",
        ):
            response = client.get(path)
            assert response.status_code == 200

    def test_do_typography_string(self):
        test_cases = [
            ("Hello, world", "Hello, world"),
            ('Hello, "world"!', "Hello, \u201cworld\u201d!"),
            ("Hello, world's!", "Hello, world\u2019s!"),
            ('Hello, <"world"!', "Hello, <\u201cworld\u201d!"),
            ('Hello, <"world">!', 'Hello, <"world">!'),
            ("Hello, <'world'>!", "Hello, <'world'>!"),
            (
                'Should you pin your library\'s dependencies using "click>=7,<8" or "click~=7.0"? Henry Schreiner\'s short answer is no, and his long answer is an exhaustive essay covering every conceivable aspect of this thorny Python packaging problem.',
                'Should you pin your library\u2019s dependencies using "click>=7,<8" or "click~=7.0"? Henry Schreiner\u2019s short answer is no, and his long answer is an exhaustive essay covering every conceivable aspect of this thorny Python packaging problem.',
            ),
        ]
        for input_str, expected in test_cases:
            assert do_typography_string(input_str) == expected

    def test_rename_tag_creates_previous_tag_name(self, client):
        tag = Tag.objects.create(tag="old-name")
        tag.entry_set.create(
            title="Test entry",
            body="Test entry body",
            created="2020-01-01T00:00:00+00:00",
        )
        assert client.get("/tags/old-name/").status_code == 200
        assert client.get("/tags/new-name/").status_code == 404
        tag.rename_tag("new-name")
        assert tag.tag == "new-name"
        previous_tag_name = PreviousTagName.objects.get(tag=tag)
        assert previous_tag_name.previous_name == "old-name"
        assert client.get("/tags/old-name/").status_code == 301
        assert client.get("/tags/new-name/").status_code == 200

    def test_tag_with_hyphen(self):
        tag = Tag.objects.create(tag="tag-with-hyphen")
        assert tag.tag == "tag-with-hyphen"

    def test_draft_entry_not_in_feeds(self, client):
        draft_entry = EntryFactory(is_draft=True, title="draftentry")

        response1 = client.get("/atom/entries/")
        assert draft_entry.title not in response1.content.decode()

        response3 = client.get("/atom/everything/")
        assert draft_entry.title not in response3.content.decode()

        draft_entry.is_draft = False
        draft_entry.save()

        response4 = client.get("/atom/entries/")
        assert draft_entry.title in response4.content.decode()

        response6 = client.get("/atom/everything/")
        assert draft_entry.title in response6.content.decode()

    def test_entries_feed_includes_subscribe_note(self, client):
        EntryFactory()
        response = client.get("/atom/entries/")
        assert "You are only seeing the" in response.content.decode()

    def test_top_tags_page(self, client):
        for i in range(1, 12):
            tag = Tag.objects.create(tag=f"tag{i}")
            for j in range(i):
                entry = EntryFactory(title=f"Entry{i}-{j}")
                entry.tags.add(tag)
        response = client.get("/top-tags/")
        assert response.status_code == 200
        tags_info = response.context["tags_info"]
        assert len(tags_info) == 10
        assert tags_info[0]["tag"].tag == "tag11"
        assert not any(info["tag"].tag == "tag1" for info in tags_info)
        latest = Tag.objects.get(tag="tag11").entry_set.order_by("-created")[0].title
        assert latest in response.content.decode()

    def test_search_title_displays_full_month_name(self, client):
        tag = Tag.objects.create(tag="llm-release")
        entry = EntryFactory(
            created=datetime.datetime(2025, 7, 1, tzinfo=datetime.timezone.utc)
        )
        entry.tags.add(tag)
        response = client.get("/search/?tag=llm-release&year=2025&month=7")
        assert "Posts tagged llm-release in July, 2025" in response.content.decode()


@pytest.mark.django_db(transaction=True)
class TestShowSorting:
    @pytest.fixture(autouse=True)
    def setup_shows(self):
        self.theatre = TheatreFactory(name="Test Theatre", slug="test-theatre")

        self.show_alpha = ShowFactory(
            title="Alpha Show",
            slug="alpha-show",
            start_date=datetime.date(2024, 1, 15),
            theatre=self.theatre,
        )
        self.show_beta = ShowFactory(
            title="Beta Show",
            slug="beta-show",
            start_date=datetime.date(2024, 6, 20),
            theatre=self.theatre,
        )
        self.show_gamma = ShowFactory(
            title="Gamma Show",
            slug="gamma-show",
            start_date=datetime.date(2024, 3, 10),
            theatre=self.theatre,
        )
        self.show_no_date = ShowFactory(
            title="Undated Show",
            slug="undated-show",
            start_date=None,
            theatre=self.theatre,
        )

    def test_show_detail_page_renders(self, client):
        response = client.get(self.show_alpha.get_absolute_url())
        assert response.status_code == 200
        content = response.content.decode()
        assert "Alpha Show" in content

    def test_theatre_shows_sorted_by_date(self, client):
        response = client.get(self.theatre.get_absolute_url())
        assert response.status_code == 200
        content = response.content.decode()

        assert "Alpha Show" in content
        assert "Beta Show" in content
        assert "Gamma Show" in content
        assert "Undated Show" in content

    def test_shows_context_processor_returns_sorted_by_date_descending(self):
        from blog.context_processors import all as context_all

        class MockRequest:
            pass

        context = context_all(MockRequest())
        shows = list(context["shows"])

        assert len(shows) == 4

        show_dates = [(s.title, s.start_date) for s in shows]
        dated_shows = [s for s in shows if s.start_date is not None]
        undated_shows = [s for s in shows if s.start_date is None]

        for i in range(len(dated_shows) - 1):
            assert dated_shows[i].start_date >= dated_shows[i + 1].start_date, (
                f"Shows not sorted by date descending: {dated_shows[i].title} "
                f"({dated_shows[i].start_date}) should come after "
                f"{dated_shows[i + 1].title} ({dated_shows[i + 1].start_date})"
            )

        assert shows[0].title == "Beta Show"
        assert shows[1].title == "Gamma Show"
        assert shows[2].title == "Alpha Show"
        assert shows[3].title == "Undated Show"

    def test_shows_context_excludes_drafts(self):
        draft_show = ShowFactory(
            title="Draft Show",
            slug="draft-show",
            start_date=datetime.date(2024, 12, 25),
            theatre=self.theatre,
            is_draft=True,
        )

        from blog.context_processors import all as context_all

        class MockRequest:
            pass

        context = context_all(MockRequest())
        shows = list(context["shows"])

        show_titles = [s.title for s in shows]
        assert "Draft Show" not in show_titles
        assert len(shows) == 4

    def test_theatre_detail_shows_sorted_by_date_descending(self, client):
        response = client.get(self.theatre.get_absolute_url())
        assert response.status_code == 200
        content = response.content.decode()

        beta_pos = content.find("Beta Show")
        gamma_pos = content.find("Gamma Show")
        alpha_pos = content.find("Alpha Show")

        assert beta_pos != -1
        assert gamma_pos != -1
        assert alpha_pos != -1

        assert beta_pos < gamma_pos, "Beta (June) should appear before Gamma (March)"
        assert gamma_pos < alpha_pos, (
            "Gamma (March) should appear before Alpha (January)"
        )

    def test_show_model_has_required_sorting_fields(self):
        show = Show.objects.get(slug="alpha-show")
        assert hasattr(show, "title")
        assert hasattr(show, "start_date")
        assert show.title == "Alpha Show"
        assert show.start_date == datetime.date(2024, 1, 15)

    def test_shows_without_dates_sorted_last(self):
        from blog.context_processors import all as context_all

        class MockRequest:
            pass

        context = context_all(MockRequest())
        shows = list(context["shows"])

        undated_show = next(s for s in shows if s.title == "Undated Show")
        last_show = shows[-1]
        assert last_show.title == "Undated Show", "Undated show should be sorted last"
