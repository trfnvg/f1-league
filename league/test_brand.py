from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from django.test import TestCase, override_settings
from PIL import Image


ASSETS = Path(__file__).parent / 'static/league'


@override_settings(STORAGES={
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
})
class BrowserIconTests(TestCase):
    def test_root_favicon_is_public_binary_and_supports_head(self):
        response = self.client.get('/favicon.ico')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/x-icon')
        binary = b''.join(response.streaming_content)
        self.assertTrue(binary.startswith(b'\x00\x00\x01\x00'))
        self.assertEqual(binary, (ASSETS / 'fastlap-tab-v5.ico').read_bytes())
        self.assertIn('public', response['Cache-Control'])
        self.assertEqual(self.client.head('/favicon.ico').status_code, 200)
        self.assertEqual(self.client.post('/favicon.ico').status_code, 405)

    def test_home_admin_and_login_use_one_shared_versioned_tab_icon(self):
        for path in ('/', '/accounts/login/', '/admin/login/'):
            response = self.client.get(path)
            self.assertContains(response, 'rel="icon"', count=1)
            self.assertContains(response, 'href="/static/league/fastlap-tab-v5.ico"')
            self.assertNotContains(response, 'type="image/svg+xml"')

    @patch('league.context_processors.timezone.now', return_value=datetime(2026, 11, 23, tzinfo=timezone.utc))
    def test_public_pages_share_outlined_wordmark_without_the_old_square(self, _now):
        for path in ('/', '/calendar/', '/accounts/login/'):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertContains(response, 'class="fl-wordmark"', count=3)
                self.assertContains(response, '/static/league/fastlap-wordmark.svg', count=3)
                self.assertContains(response, '/static/league/fastlap-wordmark.svg?v=6-trajectory', count=3)
                self.assertContains(response, 'alt="Fastlap"', count=3)
                self.assertContains(response, 'class="fl-compactmark"', count=1)
                self.assertNotContains(response, 'class="fl-brandmark"')
                self.assertNotContains(response, 'fl-logo-orbit')

    def test_winter_brand_and_snow_follow_moscow_dates(self):
        boundaries = (
            (datetime(2026, 12, 19, 20, 59, tzinfo=timezone.utc), False),
            (datetime(2026, 12, 19, 21, 0, tzinfo=timezone.utc), True),
            (datetime(2027, 1, 14, 20, 59, tzinfo=timezone.utc), True),
            (datetime(2027, 1, 14, 21, 0, tzinfo=timezone.utc), False),
        )
        for now, expected in boundaries:
            with self.subTest(now=now), patch('league.context_processors.timezone.now', return_value=now):
                response = self.client.get('/')
                if expected:
                    self.assertContains(response, '/static/league/fastlap-wordmark-winter.svg', count=3)
                    self.assertContains(response, '/static/league/fastlap-monogram-winter.svg', count=1)
                    self.assertContains(response, 'class="winter-snow" aria-hidden="true"', count=1)
                else:
                    self.assertNotContains(response, 'winter-snow')
                    self.assertNotContains(response, 'fastlap-wordmark-winter.svg')

    def test_wordmark_is_original_local_paths_not_font_text_or_remote_images(self):
        svg = ElementTree.parse(ASSETS / 'fastlap-wordmark.svg').getroot()
        ns = {'svg': 'http://www.w3.org/2000/svg'}
        self.assertEqual([node.attrib['data-letter'] for node in svg.findall('.//svg:path[@data-letter]', ns)], list('fastlap'))
        self.assertEqual(svg.findall('.//svg:text', ns), [])
        self.assertEqual(svg.findall('.//svg:image', ns), [])
        self.assertEqual(svg.findall('.//svg:script', ns), [])
        self.assertLess((ASSETS / 'fastlap-wordmark.svg').stat().st_size, 5000)

    def test_header_marks_and_favicon_share_the_trajectory(self):
        ns = {'svg': 'http://www.w3.org/2000/svg'}
        icons = ('fastlap-wordmark.svg', 'fastlap-wordmark-winter.svg',
                 'fastlap-monogram.svg', 'fastlap-monogram-winter.svg', 'favicon.svg')
        trajectories = []
        for icon in icons:
            svg = ElementTree.parse(ASSETS / icon).getroot()
            mark = svg.find(".//svg:g[@data-brand-mark='trajectory']", ns)
            self.assertIsNotNone(mark, icon)
            paths = mark.findall('svg:path', ns)
            self.assertEqual([path.attrib['data-line'] for path in paths], ['track', 'apex'])
            self.assertEqual(paths[1].attrib['stroke'], '#f15b50')
            trajectories.append([path.attrib['d'] for path in paths])
        self.assertTrue(all(paths == trajectories[0] for paths in trajectories))

    def test_tab_icon_includes_both_lines_at_16_pixels(self):
        with Image.open(ASSETS / 'fastlap-tab-v5.ico') as icon:
            self.assertSetEqual(icon.ico.sizes(), {(16, 16), (32, 32), (48, 48)})
            pixels = list(icon.ico.getimage((16, 16)).convert('RGBA').getdata())
        self.assertTrue(any(r > 160 and g < 125 and b < 125 and a > 200 for r, g, b, a in pixels))
        self.assertTrue(any(min(r, g, b) > 185 and a > 200 for r, g, b, a in pixels))
