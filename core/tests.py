import html
import json
import re
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from .models import POSSoftwareRelease


class DutchHomepageTests(TestCase):
    def test_homepages_have_reciprocal_hreflang_and_self_canonicals(self):
        expected_hreflang = [
            ("en", "https://www.difusionseo.com/"),
            ("nl-NL", "https://www.difusionseo.com/nl/"),
        ]

        for path, canonical in [
            ("/", "https://www.difusionseo.com/"),
            ("/nl/", "https://www.difusionseo.com/nl/"),
        ]:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            page = response.content.decode()
            alternates = re.findall(
                r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)"',
                page,
            )
            self.assertEqual(alternates, expected_hreflang)
            self.assertEqual(
                re.findall(r'<link rel="canonical" href="([^"]+)"', page),
                [canonical],
            )

        english_page = self.client.get("/").content.decode()
        english_graph = json.loads(
            re.search(
                r'<script type="application/ld\+json">(.*?)</script>',
                english_page,
                re.S,
            ).group(1)
        )["@graph"]
        organization = next(
            item for item in english_graph if item["@type"] == "Organization"
        )
        self.assertEqual(organization["contactPoint"]["email"], "info@difusionseo.com")
        self.assertEqual(organization["contactPoint"]["telephone"], "+31 6 38879199")

        unrelated_page = self.client.get("/contact/").content.decode()
        self.assertNotIn('rel="alternate" hreflang=', unrelated_page)

    def test_dutch_homepage_faq_schema_matches_visible_answers(self):
        response = self.client.get("/nl/")
        self.assertEqual(response.status_code, 200)
        page = response.content.decode()
        self.assertIn('<html class="dark" lang="nl-NL">', page)

        schema_match = re.search(
            r'<script type="application/ld\+json">(.*?)</script>',
            page,
            re.S,
        )
        self.assertIsNotNone(schema_match)
        graph = json.loads(schema_match.group(1))["@graph"]
        faq_schema = next(item for item in graph if item["@type"] == "FAQPage")

        faq_section = page.split('id="nl-faq"', 1)[1].split("</section>", 1)[0]
        visible_faqs = [
            tuple(
                html.unescape(re.sub(r"<[^>]+>", "", value)).strip()
                for value in question_and_answer
            )
            for question_and_answer in re.findall(
                r"<summary[^>]*>(.*?)</summary>\s*<p[^>]*>(.*?)</p>",
                faq_section,
                re.S,
            )
        ]
        structured_faqs = [
            (item["name"], item["acceptedAnswer"]["text"])
            for item in faq_schema["mainEntity"]
        ]

        self.assertEqual(len(visible_faqs), 7)
        self.assertEqual(visible_faqs, structured_faqs)
        self.assertEqual(
            len(re.findall(r'<a[^>]*>Meer over .*? \(Engels\)</a>', page)),
            6,
        )
        self.assertIn('href="mailto:info@difusionseo.com"', page)
        self.assertIn('href="tel:+31638879199"', page)
        self.assertIn('href="https://wa.me/31638879199"', page)
        self.assertNotIn("Bellen / WhatsApp:", page)

    def test_dutch_homepage_is_in_sitemap(self):
        response = self.client.get("/sitemap.xml")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<loc>https://www.difusionseo.com/nl/</loc>")


class POSSoftwareDevelopmentPageTests(TestCase):
    def test_pos_page_is_indexable_linked_and_in_sitemap(self):
        response = self.client.get("/pos-software-development/")
        self.assertEqual(response.status_code, 200)
        page = response.content.decode()

        self.assertIn("<title>Custom POS Software Development | DifusionSEO</title>", page)
        self.assertIn(
            '<meta name="description" content="Build a POS system around your sales, stock, and reporting workflows. Explore custom POS development, integrations, and deployment options with DifusionSEO.">',
            page,
        )
        self.assertIn(
            '<link rel="canonical" href="https://www.difusionseo.com/pos-software-development/">',
            page,
        )
        self.assertIn("<h1", page)
        self.assertNotIn("Internal fact-check appendix", page)
        self.assertNotIn("{% url", page)
        self.assertIn('href="/contact/"', page)
        self.assertGreaterEqual(page.count('href="/pos-software-development/"'), 3)

        contact_page = self.client.get("/contact/")
        self.assertEqual(contact_page.status_code, 200)
        self.assertContains(
            contact_page,
            'href="/pos-software-development/"',
        )

        sitemap = self.client.get("/sitemap.xml")
        self.assertEqual(sitemap.status_code, 200)
        self.assertContains(
            sitemap,
            "<loc>https://www.difusionseo.com/pos-software-development/</loc>",
        )

    def test_pos_page_faq_schema_matches_visible_faqs(self):
        page = self.client.get("/pos-software-development/").content.decode()
        schema_match = re.search(
            r'<script type="application/ld\+json">(.*?)</script>',
            page,
            re.S,
        )
        self.assertIsNotNone(schema_match)
        graph = json.loads(schema_match.group(1))["@graph"]
        faq_schema = next(item for item in graph if item["@type"] == "FAQPage")
        faq_section = page.split("Frequently asked questions", 1)[1].split(
            "</section>", 1
        )[0]
        visible_faqs = [
            tuple(
                html.unescape(re.sub(r"<[^>]+>", "", value)).strip()
                for value in question_and_answer
            )
            for question_and_answer in re.findall(
                r"<summary[^>]*>(.*?)<span class=\"material-symbols-outlined.*?</span>\s*</summary>\s*<p[^>]*>(.*?)</p>",
                faq_section,
                re.S,
            )
        ]
        structured_faqs = [
            (item["name"], item["acceptedAnswer"]["text"])
            for item in faq_schema["mainEntity"]
        ]

        self.assertEqual(len(visible_faqs), 8)
        self.assertEqual(visible_faqs, structured_faqs)

    def test_active_release_is_shown_and_new_active_release_retires_old_one(self):
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                admin_user = get_user_model().objects.create_superuser(
                    username='release-admin',
                    email='release-admin@example.com',
                    password='test-password',
                )
                self.client.force_login(admin_user)
                admin_add_url = '/admin/core/possoftwarerelease/add/'
                first_upload = self.client.post(
                    admin_add_url,
                    {
                        'version': '1.0.0',
                        'installer': SimpleUploadedFile(
                            'setup-1.0.0.exe',
                            b'installer',
                        ),
                        'is_active': 'on',
                        '_save': 'Save',
                    },
                    follow=True,
                )
                self.assertEqual(first_upload.status_code, 200)
                first_release = POSSoftwareRelease.objects.get(version='1.0.0')
                page = self.client.get('/pos-software-development/')
                self.assertContains(page, 'Version 1.0.0')
                self.assertContains(page, first_release.installer.url)

                second_upload = self.client.post(
                    admin_add_url,
                    {
                        'version': '1.1.0',
                        'installer': SimpleUploadedFile(
                            'setup-1.1.0.exe',
                            b'new installer',
                        ),
                        'is_active': 'on',
                        '_save': 'Save',
                    },
                    follow=True,
                )
                self.assertEqual(second_upload.status_code, 200)
                first_release.refresh_from_db()
                self.assertFalse(first_release.is_active)
                self.assertTrue(
                    POSSoftwareRelease.objects.get(version='1.1.0').is_active
                )
