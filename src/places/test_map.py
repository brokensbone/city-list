from django.test import SimpleTestCase
from django.urls import reverse


class MapPageTests(SimpleTestCase):
    def test_home_page_serves_map_without_database(self):
        response = self.client.get(reverse("map"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="map"')
        self.assertContains(response, "/api/places/")
