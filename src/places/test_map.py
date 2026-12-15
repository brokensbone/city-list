import json
import struct
from pathlib import Path

from django.contrib.staticfiles import finders
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.urls import reverse
from whitenoise.middleware import WhiteNoiseMiddleware


class MapPageTests(SimpleTestCase):
    def test_home_page_serves_map_without_database(self):
        response = self.client.get(reverse("map"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="map"')
        self.assertContains(response, 'id="old"')
        self.assertContains(response, "/api/places/")
        self.assertContains(response, 'rel="manifest"')
        self.assertContains(response, 'rel="apple-touch-icon"')

    def test_manifest_icons_exist_and_match_sizes(self):
        manifest_path = finders.find("places/manifest.webmanifest")
        self.assertIsNotNone(manifest_path)
        manifest = json.loads(Path(manifest_path).read_text())
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["start_url"], "/")
        for icon in manifest["icons"]:
            with self.subTest(icon=icon["src"]):
                path = finders.find(icon["src"].removeprefix("/static/"))
                self.assertIsNotNone(path)
                data = Path(path).read_bytes()
                self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
                width, height = struct.unpack(">II", data[16:24])
                self.assertEqual(icon["sizes"], f"{width}x{height}")
        self.assertIsNotNone(finders.find("places/icon-180.png"))

    @override_settings(DEBUG=False, STATIC_ROOT=None, WHITENOISE_USE_FINDERS=True)
    def test_manifest_content_type_in_production(self):
        middleware = WhiteNoiseMiddleware(lambda request: HttpResponse(status=404))
        request = RequestFactory().get("/static/places/manifest.webmanifest")
        response = middleware(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/manifest+json")
