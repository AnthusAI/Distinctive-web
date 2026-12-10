"""The Distinctive projector renders the sample content into the pages the design calls for.

Run: python3 -m unittest discover -s tests   (needs requirements-publication.txt)
"""

import dataclasses
import datetime as dt
import sys
import unittest
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPOSITORY / "bin"))
sys.path.insert(0, str(REPOSITORY / "web"))

import build_local_site  # noqa: E402
from papyrus_content.projection.model import SiteIndex  # noqa: E402
from papyrus_content.projection.standard.projector import StandardMarkusProjector  # noqa: E402

SAMPLE_CONTENT = REPOSITORY / "tests" / "fixtures" / "sample-content"


def create_projector():
    return StandardMarkusProjector.from_static_directory(
        REPOSITORY / "web", environ={"PAPYRUS_SITE_PUBLIC_URL": build_local_site.PREVIEW_ORIGIN}
    )


def sample_site():
    return build_local_site.site_index_from_directory(SAMPLE_CONTENT)


def site_with_changed_front_matter(site, item_id, **changed_fields):
    changed = []
    for summary in site.items:
        if summary.item_id == item_id:
            summary = dataclasses.replace(summary, front_matter={**summary.front_matter, **changed_fields})
        changed.append(summary)
    return SiteIndex(items=tuple(changed), load_item=site.load_item)


class RenderedSampleSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = build_local_site.render_site(SAMPLE_CONTENT)

    def page(self, key):
        return self.files[key].decode("utf-8")

    def test_every_page_of_the_design_is_rendered(self):
        for key in (
            "index.html",
            "rulings/index.html",
            "rulings/in-re-applicant-e/index.html",
            "commentary/index.html",
            "commentary/letters-of-protest/index.html",
            "wire/index.html",
            "subscribe/index.html",
            "about/index.html",
            "404.html",
            "feed.xml",
            "sitemap.xml",
            "robots.txt",
            "css/site-theme.css",
            "assets/distinctive.js",
        ):
            self.assertIn(key, self.files)

    def test_wire_items_link_out_and_have_no_page(self):
        self.assertFalse(any(key.startswith("wire/") and key not in ("wire/index.html", "wire/index.md") for key in self.files))
        self.assertIn("https://www.wipo.int/madrid/en/", self.page("wire/index.html"))

    def test_an_unrated_front_page_has_no_lead_story(self):
        home = self.page("index.html")
        self.assertNotIn('class="ds-lead-story"', home)
        self.assertIn("From the Board", home)
        self.assertIn("The Docket, <span>weekly.</span>", home)

    def test_an_unrated_tracker_has_no_notable_block_and_prints_no_rating(self):
        tracker = self.page("rulings/index.html")
        self.assertNotIn('class="ds-notable-hero"', tracker)
        self.assertNotIn("ds-meter", tracker)
        self.assertNotIn("Notability", tracker)
        self.assertIn("12 decisions", tracker)
        self.assertEqual(tracker.count('data-ds-row="sponsor"'), 1)

    def test_story_page_has_glance_marks_inline_signup_and_sponsor_units(self):
        story = self.page("rulings/in-re-applicant-e/index.html")
        self.assertIn("Decision at a glance", story)
        self.assertIn("[APPLIED‑FOR MARK]", story)
        signup_position = story.index("ds-inline-signup")
        self.assertLess(story.index('id="what-the-board-decided"'), signup_position)
        self.assertLess(signup_position, story.index('id="why-the-registrations-didnt-carry-the-day"'))
        self.assertIn("ds-sponsor-sidebar", story)
        self.assertIn("More on §2(d)", story)

    def test_markus_title_heading_is_not_repeated_in_the_body(self):
        story = self.page("commentary/letters-of-protest/index.html")
        self.assertEqual(story.count("<h1"), 1)
        self.assertNotIn("markus-header", story)

    def test_footer_lists_only_standing_pages_that_exist(self):
        home = self.page("index.html")
        self.assertIn('href="/about/"', home)
        self.assertNotIn('href="/contributors/"', home)


class NewsletterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = build_local_site.render_site(SAMPLE_CONTENT)

    def page(self, key):
        return self.files[key].decode("utf-8")

    def test_docket_archive_lists_issues_and_issue_pages_use_the_site_chrome(self):
        archive = self.page("docket/index.html")
        self.assertIn('href="/docket/2026-10-26/"', archive)
        self.assertIn("ds-docket-archive", archive)
        issue = self.page("docket/2026-10-26/index.html")
        self.assertIn("ds-page-title__headline", issue)
        self.assertIn("The Docket: 19–25 October 2026", issue)

    def test_signup_forms_post_to_the_newsletter_plugin_with_consent_and_a_honeypot(self):
        subscribe = self.page("subscribe/index.html")
        self.assertIn('action="/api/newsletter/subscribe" method="post"', subscribe)
        self.assertIn('data-ds-consent="Email me the lists I ticked. I can unsubscribe in one click."', subscribe)
        self.assertIn('value="weekly" checked', subscribe)
        self.assertIn('value="ruling-alerts"', subscribe)
        self.assertIn('name="website"', subscribe)
        self.assertNotIn("has not started", subscribe)
        story = self.page("rulings/in-re-applicant-e/index.html")
        self.assertIn('data-ds-default-lists="weekly"', story)
        self.assertIn("ds-signup-consent", story)

    def test_newsletter_copy_says_monday(self):
        for key in ("subscribe/index.html", "index.html"):
            self.assertNotIn("Friday", self.page(key))


class DependencyRuleTests(unittest.TestCase):
    def setUp(self):
        self.projector = create_projector()
        self.site, _items = sample_site()

    def test_editing_a_wire_item_rerenders_wire_and_front_page_only(self):
        before = self.projector.listing_inputs(self.site)
        changed_site = site_with_changed_front_matter(self.site, "wire/madrid-system-update", take="A different take.")
        after = self.projector.listing_inputs(changed_site)
        changed_keys = {key for key in before if before[key] != after[key]}
        self.assertEqual(changed_keys, {"index.html", "wire/index.html", "index.md", "wire/index.md"})

    def test_editing_a_ruling_card_field_moves_item_page_shared_inputs(self):
        changed_site = site_with_changed_front_matter(self.site, "rulings/in-re-applicant-a", outcome="Refusal reversed")
        self.assertNotEqual(self.projector.shared_inputs(self.site), self.projector.shared_inputs(changed_site))

    def test_listing_pages_render_only_the_requested_keys(self):
        pages = self.projector.listing_pages(self.site, keys={"wire/index.html"})
        self.assertEqual(set(pages), {"wire/index.html"})

    def test_projector_owns_html_and_feeds_but_not_static_assets(self):
        self.assertTrue(self.projector.owns_page_key("rulings/in-re-applicant-a/index.html"))
        self.assertTrue(self.projector.owns_page_key("feed.xml"))
        self.assertFalse(self.projector.owns_page_key("css/site-theme.css"))


class GuideTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = build_local_site.render_site(SAMPLE_CONTENT)

    def page(self, key):
        return self.files[key].decode("utf-8")

    def test_guides_index_groups_guides_by_series_in_rank_order(self):
        index = self.page("guides/index.html")
        self.assertLess(index.index("Choosing a mark"), index.index("After you file"))
        self.assertLess(index.index("Choosing a strong mark"), index.index("Searching before you file"))

    def test_guide_page_shows_review_date_and_more_guides_in_its_series(self):
        guide = self.page("guides/searching-before-you-file/index.html")
        self.assertIn("Last reviewed October 1, 2026", guide)
        self.assertIn('href="/guides/choosing-a-strong-mark/"', guide)
        self.assertIn('href="/rulings/in-re-applicant-e/"', guide)

    def test_story_with_owner_takeaway_links_its_guide(self):
        ruling = self.page("rulings/in-re-applicant-e/index.html")
        self.assertIn("ds-owner-takeaway", ruling)
        self.assertIn("Read the guide: Searching before you file", ruling)

    def test_navigation_home_and_sitemap_reach_the_guides(self):
        self.assertIn('href="/guides/"', self.page("rulings/index.html"))
        self.assertIn("ds-guides-band", self.page("index.html"))
        self.assertIn("/guides/searching-before-you-file/", self.page("sitemap.xml"))

    def test_articles_carry_page_actions_and_standing_pages_do_not(self):
        for key in ("rulings/in-re-applicant-e/index.html", "commentary/letters-of-protest/index.html", "guides/searching-before-you-file/index.html"):
            page = self.page(key)
            self.assertIn('class="markus-copy-md"', page, key)
            self.assertIn("Open in Claude", page, key)
            self.assertIn("papyrus-page-actions-v1.js", page, key)
        self.assertNotIn("markus-page-actions", self.page("about/index.html"))

    def test_practitioner_referral_note_appears_on_commentary(self):
        self.assertIn("ds-sponsor-referral", self.page("commentary/letters-of-protest/index.html"))

    def test_each_page_carries_exactly_one_sponsor_unit_of_its_kind(self):
        expected_units = {
            "index.html": "ds-sponsor-sidebar",
            "rulings/index.html": "ds-sponsor-feed",
            "rulings/in-re-applicant-e/index.html": "ds-sponsor-sidebar",
            "commentary/index.html": "ds-sponsor-feed",
            "commentary/letters-of-protest/index.html": "ds-sponsor-referral",
            "guides/index.html": "ds-sponsor-banner",
            "guides/searching-before-you-file/index.html": "ds-sponsor-banner",
            "wire/index.html": "ds-sponsor-sidebar",
            "about/index.html": "ds-sponsor-bar",
            "rulings/archive/2026-09/index.html": "ds-sponsor-feed",
        }
        for key, unit_class in expected_units.items():
            page = self.page(key)
            self.assertEqual(page.count('aria-label="Sponsor"'), 1, key)
            self.assertIn(f'class="{unit_class}"', page, key)
        for key in ("contact/index.html", "subscribe/index.html"):
            self.assertEqual(self.page(key).count('aria-label="Sponsor"'), 0, key)


class RulingTierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = build_local_site.render_site(SAMPLE_CONTENT)
        cls.tracker = cls.files["rulings/index.html"].decode("utf-8")

    def tracker_row(self, slug):
        rows = [row for row in self.tracker.split('<li class="ds-ruling-row')[1:] if f'href="/rulings/{slug}/"' in row.split("</li>", 1)[0]]
        return rows[0].split(f'href="/rulings/{slug}/">', 1)[1].split("</li>", 1)[0]

    def test_every_ruling_gets_a_tier_from_precedential_status(self):
        for tier in ("precedential", "brief"):
            self.assertIn(f'data-ds-tier="{tier}"', self.tracker)

    def test_rulings_are_grouped_by_week_with_precedential_first(self):
        self.assertIn("Week of October 12, 2026", self.tracker)
        week = self.tracker.split('data-ds-week="2026-10-12"', 1)[1].split("</section>", 1)[0]
        self.assertLess(week.index('data-ds-tier="precedential"'), week.index('data-ds-tier="brief"'))

    def test_monthly_archive_pages_exist_and_are_in_the_sitemap(self):
        self.assertIn("rulings/archive/2026-09/index.html", self.files)
        self.assertIn('href="/rulings/archive/2026-09/"', self.tracker)
        self.assertIn("/rulings/archive/2026-09/", self.files["sitemap.xml"].decode("utf-8"))

    def test_stats_strip_counts_tracked_decisions(self):
        self.assertIn("decisions tracked in 2026", self.tracker)

    def test_a_precedential_ruling_leads_with_its_precedent(self):
        precedent = "[The rule this decision sets, stated generally"
        story = self.files["rulings/in-re-applicant-e/index.html"].decode("utf-8")
        header = story.split('<h1 class="ds-story-header__headline">', 1)[1]
        self.assertLess(header.index('class="ds-precedent ds-precedent--article"'), header.index('class="ds-story-header__dek"'))
        self.assertIn(precedent, header)
        row = self.tracker_row("in-re-applicant-e")
        self.assertTrue(row.startswith("Third‑party registrations alone do not prove a crowded field</a>"))
        self.assertIn("In re [Applicant E]", row)
        self.assertIn(precedent, row)

    def test_rulings_without_a_precedent_keep_the_caption_and_summary(self):
        row = self.tracker_row("in-re-applicant-a")
        self.assertTrue(row.startswith("In re [Applicant A]</a>"))
        self.assertNotIn("ds-precedent", self.files["rulings/in-re-applicant-a/index.html"].decode("utf-8"))

    def test_a_ruling_without_a_title_is_headed_by_its_caption(self):
        from distinctive_content import ruling_from_summary
        summary = dataclasses.replace(
            build_local_site.site_index_from_directory(SAMPLE_CONTENT)[0].items[0],
            section="rulings", slug="in-re-untitled", title="", page_title="",
            front_matter={"caption": "In re Untitled", "summary": "x"},
        )
        self.assertEqual(ruling_from_summary(summary).title, "In re Untitled")

    def test_line_rows_show_the_short_outcome(self):
        from distinctive_content import Ruling
        sample = Ruling(item_id="x", slug="x", title="x", dek="", date=None, author="", read_minutes=None, tags=(),
                        owner_takeaway="", guide_slug="", outcome="Refusal affirmed (classes 35 and 41); other grounds not reached")
        self.assertEqual(sample.short_outcome, "Refusal affirmed")


class ContactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = build_local_site.render_site(SAMPLE_CONTENT)

    def test_contact_page_says_it_is_not_open_while_no_endpoint_is_configured(self):
        import json
        import distinctive_markup
        configuration = json.loads((REPOSITORY / "web" / "site-config.json").read_text(encoding="utf-8"))
        configuration["contact"]["endpoint"] = None
        closed = distinctive_markup.contact_page_body(distinctive_markup.SiteSettings(configuration=configuration, site_url=None))
        self.assertIn("data-ds-contact-closed", closed)
        self.assertIn("Messages cannot be sent yet", closed)
        self.assertIn('name="website"', closed)

    def test_contact_form_posts_to_the_configured_endpoint(self):
        contact = self.files["contact/index.html"].decode("utf-8")
        self.assertNotIn("data-ds-contact-closed", contact)
        self.assertIn('method="post"', contact)
        self.assertIn('name="website"', contact)

    def test_footer_and_stories_link_to_the_contact_page(self):
        story = self.files["rulings/in-re-applicant-e/index.html"].decode("utf-8")
        self.assertIn('href="/contact/"', story)
        self.assertIn("/contact/?topic=correction&amp;page=/rulings/in-re-applicant-e/", story)


class DeployedSiteTests(unittest.TestCase):
    def test_placeholder_sponsor_and_consultation_calls_to_action_show_on_the_deployed_site(self):
        files = build_local_site.render_site(SAMPLE_CONTENT)
        for key in ("index.html", "rulings/index.html", "rulings/in-re-applicant-e/index.html", "wire/index.html", "guides/index.html", "guides/searching-before-you-file/index.html"):
            page = files[key].decode("utf-8")
            self.assertIn("ds-sponsor", page, key)
            self.assertIn("Request a consultation", page, key)
            self.assertIn('href="/contact/?topic=consultation"', page, key)
            self.assertNotIn('href="/sponsorship/">Request a consultation', page, key)

    def test_masthead_names_the_publication_in_two_words_with_the_trademark_sign(self):
        home = build_local_site.render_site(SAMPLE_CONTENT)["index.html"].decode("utf-8")
        self.assertIn('<span class="ds-wordmark__distinctive">Distinctive</span>', home)
        self.assertIn('<span class="ds-wordmark__mark">Mark<span class="ds-trademark-sign">™</span></span>', home)
        self.assertIn("<title>Distinctive Mark™", home)


class StandardFrontEndTests(unittest.TestCase):
    """What Papyrus core now provides around the page bodies."""

    @classmethod
    def setUpClass(cls):
        cls.files = build_local_site.render_site(SAMPLE_CONTENT)

    def page(self, key):
        return self.files[key].decode("utf-8")

    def test_story_head_has_canonical_social_cards_and_json_ld_with_modified_date(self):
        story = self.page("rulings/in-re-applicant-e/index.html")
        self.assertIn('<link rel="canonical" href="https://distinctive-mark.com/rulings/in-re-applicant-e/">', story)
        self.assertIn('<meta property="og:type" content="article">', story)
        self.assertIn('<meta name="twitter:card"', story)
        self.assertIn('"@type":"NewsArticle"', story)
        self.assertIn('"dateModified"', story)

    def test_both_feeds_are_advertised_and_published(self):
        home = self.page("index.html")
        self.assertIn('type="application/rss+xml"', home)
        self.assertIn('type="application/atom+xml"', home)
        self.assertIn("<feed ", self.page("atom.xml"))
        self.assertIn('<rss version="2.0"', self.page("feed.xml"))

    def test_the_feeds_carry_commentary_and_rulings_but_not_the_wire_or_guides(self):
        feed = self.page("feed.xml")
        self.assertIn("/rulings/in-re-applicant-e/", feed)
        self.assertIn("/commentary/letters-of-protest/", feed)
        self.assertNotIn("/guides/", feed)
        self.assertNotIn("/wire/", feed)

    def test_the_sitemap_has_lastmod_and_covers_guides_and_standing_pages(self):
        sitemap = self.page("sitemap.xml")
        self.assertIn("<lastmod>", sitemap)
        self.assertIn("/guides/searching-before-you-file/", sitemap)
        self.assertIn("/about/", sitemap)
        self.assertNotIn("/wire/madrid-system-update", sitemap)

    def test_pages_have_a_skip_link_that_reaches_main(self):
        home = self.page("index.html")
        self.assertIn('<a class="markus-skip-link" href="#main">', home)
        self.assertIn('<main id="main"', home)

    def test_a_staging_origin_is_not_indexable(self):
        projector = StandardMarkusProjector.from_static_directory(
            REPOSITORY / "web", environ={"PAPYRUS_SITE_PUBLIC_URL": "https://staging.example.test"}
        )
        self.assertEqual(projector.static_files()["robots.txt"], b"User-agent: *\nDisallow: /\n")
        site, _items = sample_site()
        home = projector.listing_pages(site, keys={"index.html"})["index.html"].decode("utf-8")
        self.assertIn('<meta name="robots" content="noindex, nofollow">', home)


class EscapingTests(unittest.TestCase):
    def test_front_matter_text_is_escaped_in_listings(self):
        projector = create_projector()
        site, _items = sample_site()
        hostile_site = site_with_changed_front_matter(site, "wire/madrid-system-update", title='<script>alert("x")</script>')
        wire_page = projector.listing_pages(hostile_site, keys={"wire/index.html"})["wire/index.html"].decode("utf-8")
        self.assertNotIn('<script>alert("x")</script>', wire_page)
        self.assertIn("&lt;script&gt;", wire_page)


if __name__ == "__main__":
    unittest.main()


class StarRatedRulingsTests(unittest.TestCase):
    """The editors' stars, not a notability field, choose the rulings featured above the tracker and the home page lead.

    Scenario: A site with no ratings has no notable block
      Given no ruling is rated
      Then the TTAB Rulings page has no notable block and prints no rating

    Scenario: With no five-star Story inside its window the home lead slot stays empty
      Given no Story is rated, or only four-star Stories are
      Then the home page has no lead story, and a front-matter "lead" flag changes nothing

    Scenario: The display window counts from the publish date
      Given a ruling decided 22 days ago and published 5 days ago, rated five stars
      Then it is inside its 21-day window, and its card still shows the decision date

    Scenario: A five-star ruling in its display window leads
      Given a ruling rated five stars and one rated four stars, both inside their windows
      Then the Rulings page shows the five-star ruling as the hero and the four-star ruling as a card
      And the home page leads with the five-star ruling
      And no page prints a rating or a meter
    """

    @classmethod
    def setUpClass(cls):
        cls.rated = build_local_site.render_site(
            SAMPLE_CONTENT, {"rulings/in-re-applicant-e": 5, "rulings/opposer-b-v-applicant-b": 4}, today=dt.date(2026, 10, 24)
        )
        cls.tracker = cls.rated["rulings/index.html"].decode("utf-8")
        cls.home = cls.rated["index.html"].decode("utf-8")

    def test_a_five_star_ruling_is_the_hero_and_a_four_star_ruling_a_notable_card(self):
        hero = self.tracker.split('class="ds-notable-hero"', 1)[1].split("</article>", 1)[0]
        self.assertIn('href="/rulings/in-re-applicant-e/"', hero)
        self.assertIn('href="/rulings/opposer-b-v-applicant-b/"', self.tracker.split('class="ds-notable-card"', 1)[1].split("</article>", 1)[0])

    def test_the_display_window_counts_from_the_publish_date_not_the_decision_date(self):
        # The five-star ruling was decided 22 days before the projection day (outside a 21-day window) but published 5 days before it.
        hero = self.tracker.split('class="ds-notable-hero"', 1)[1].split("</article>", 1)[0]
        self.assertIn('href="/rulings/in-re-applicant-e/"', hero)
        self.assertIn("Oct 2, 2026", hero)

    def test_no_rating_is_printed(self):
        for page in (self.tracker, self.home):
            self.assertNotIn("ds-meter", page)
            self.assertNotIn("Notability", page)
            self.assertNotIn("stars", page.lower().replace("<style", ""))

    def test_a_five_star_ruling_leads_the_home_page(self):
        lead = self.home.split('class="ds-lead-story"', 1)[1].split("</article>", 1)[0]
        self.assertIn('href="/rulings/in-re-applicant-e/"', lead)
        self.assertIn('class="ds-precedent ds-precedent--card"', lead)
