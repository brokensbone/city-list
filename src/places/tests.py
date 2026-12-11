import json

from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import Place, Spot


class ApiTestCase(TestCase):
    def call(self, method, path, body=None, status=200):
        kwargs = {}
        if body is not None:
            kwargs = {"data": json.dumps(body), "content_type": "application/json"}
        response = getattr(self.client, method)(path, **kwargs)
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def add(self, **body):
        return self.call("post", "/api/places/", body, status=201)

    def names(self, query=""):
        found = self.call("get", f"/api/places/{query}")["places"]
        return [place["name"] for place in found]


class AddTests(ApiTestCase):
    def test_name_is_enough(self):
        place = self.add(name="North Bar")
        self.assertEqual(place["name"], "North Bar")
        self.assertTrue(place["open"])
        self.assertTrue(place["visited"])
        self.assertEqual(len(place["spots"]), 1)
        self.assertIsNone(place["spots"][0]["lat"])

    def test_full_place(self):
        place = self.add(
            name="Bundobust",
            food=True,
            drink=True,
            visited=False,
            heads_up="Closed on Mondays!",
            note="Okra fries.",
            where="Mill Hill",
            lat=53.7953,
            lng=-1.5445,
            from_year=2014,
        )
        self.assertTrue(place["food"] and place["drink"])
        self.assertFalse(place["visited"])
        spot = place["spots"][0]
        self.assertEqual(
            (spot["where"], spot["lat"], spot["lng"], spot["from_year"]),
            ("Mill Hill", 53.7953, -1.5445, 2014),
        )

    def test_add_a_place_that_has_already_gone(self):
        known = self.add(name="The Cockpit", where="Swinegate", closed_year=2014)
        self.assertFalse(known["open"])
        self.assertEqual(known["spots"][0]["to_year"], 2014)
        self.assertEqual(known["spots"][0]["where"], "Swinegate")

        unknown = self.add(name="Some Old Cafe", closed=True)
        self.assertFalse(unknown["open"])
        self.assertIsNone(unknown["spots"][0]["to_year"])

    def test_duplicate_name_needs_force(self):
        first = self.add(name="North Bar")
        clash = self.call("post", "/api/places/", {"name": " north bar "}, status=409)
        self.assertEqual(clash["existing"][0]["id"], first["id"])
        self.add(name="North Bar", force=True)
        self.assertEqual(Place.objects.count(), 2)

    def test_bad_input_is_explained_and_saves_nothing(self):
        cases = [
            {},
            {"name": "  "},
            {"name": "X", "nmae": "typo"},
            {"name": "X", "lat": 53.8},
            {"name": "X", "lat": 153.8, "lng": -1.5},
            {"name": "X", "food": "sometimes"},
            {"name": "X", "from_year": 2020, "closed_year": 2010},
            {"name": "X", "closed": False, "closed_year": 2010},
            {"name": "X", "from_year": 2000, "closed_year": "a while ago"},
            {"name": "X", "from_year": 1e400},
            {"name": ["X"]},
            {"name": "X", "note": {"a": 1}},
            {"name": "X", "lat": [53.8], "lng": -1.5},
            ["not", "an", "object"],
        ]
        for body in cases:
            with self.subTest(body=body):
                error = self.call("post", "/api/places/", body, status=400)
                self.assertIn("error", error)
        self.assertEqual(Place.objects.count(), 0)
        self.assertEqual(Spot.objects.count(), 0)

    def test_malformed_json(self):
        response = self.client.post(
            "/api/places/", data="{nope", content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)


class SearchTests(ApiTestCase):
    def setUp(self):
        self.add(name="North Bar", drink=True, where="New Briggate")
        self.add(name="Bundobust", food=True, drink=True, where="Mill Hill")
        self.add(name="Hansa's", food=True, visited=False, note="Gujarati, veggie")
        self.add(name="The Cockpit", drink=True, where="Swinegate", closed_year=2014)

    def test_lists_everything_by_name(self):
        self.assertEqual(
            self.names(), ["Bundobust", "Hansa's", "North Bar", "The Cockpit"]
        )

    def test_search_covers_name_note_and_street_including_gone_places(self):
        self.assertEqual(self.names("?q=bundo"), ["Bundobust"])
        self.assertEqual(self.names("?q=veggie"), ["Hansa's"])
        self.assertEqual(self.names("?q=swinegate"), ["The Cockpit"])
        self.assertEqual(self.names("?q=bar+briggate"), ["North Bar"])
        self.assertEqual(self.names("?q=bar+swinegate"), [])

    def test_search_finds_a_place_by_a_street_it_has_left(self):
        place = Place.objects.get(name="Bundobust")
        self.call(
            "post", f"/api/places/{place.id}/move/", {"where": "Kirkgate", "year": 2027}
        )
        self.assertEqual(self.names("?q=mill+hill"), ["Bundobust"])
        self.assertEqual(self.names("?q=kirkgate"), ["Bundobust"])
        # Matching on the name joins both spots; it must still be listed once.
        self.assertEqual(self.names("?q=bundo"), ["Bundobust"])
        self.assertEqual(self.names("?open=false"), ["The Cockpit"])
        self.assertEqual(self.names("?open=true").count("Bundobust"), 1)

    def test_a_place_with_no_spots_counts_as_closed(self):
        Place.objects.get(name="North Bar").spots.all().delete()
        self.assertIn("North Bar", self.names("?open=false"))
        self.assertNotIn("North Bar", self.names("?open=true"))

    def test_filters(self):
        self.assertEqual(self.names("?open=false"), ["The Cockpit"])
        self.assertEqual(self.names("?open=true&visited=false"), ["Hansa's"])
        self.assertEqual(self.names("?food=true&drink=true"), ["Bundobust"])
        self.assertEqual(self.names("?open=true&food=false"), ["North Bar"])

    def test_bad_filters_are_rejected(self):
        self.call("get", "/api/places/?open=maybe", status=400)
        self.call("get", "/api/places/?opne=true", status=400)


class ChangeTests(ApiTestCase):
    def setUp(self):
        self.place = self.add(name="Bundobust", where="Mill Hill", from_year=2014)
        self.url = f"/api/places/{self.place['id']}/"

    def test_edit_and_mark_visited(self):
        body = {"visited": False, "heads_up": " Cash only ", "name": "Bundo"}
        self.call("patch", self.url, body)
        place = self.call("get", self.url)
        self.assertFalse(place["visited"])
        self.assertEqual(place["heads_up"], "Cash only")
        self.assertEqual(place["name"], "Bundo")
        body = {"visited": True, "heads_up": None, "name": "Bundobust"}
        place = self.call("patch", self.url, body)
        self.assertTrue(place["visited"])
        self.assertEqual(place["heads_up"], "")
        self.assertEqual(place["name"], "Bundobust")
        self.call("patch", self.url, {"where": "Elsewhere"}, status=400)

    def test_move_keeps_one_place_with_its_history(self):
        place = self.call(
            "post",
            self.url + "move/",
            {"where": "Kirkgate", "lat": 53.796, "lng": -1.539, "year": 2027},
        )
        self.assertTrue(place["open"])
        now, before = place["spots"]
        self.assertEqual((now["where"], now["from_year"]), ("Kirkgate", 2027))
        self.assertTrue(now["current"])
        self.assertEqual((before["where"], before["to_year"]), ("Mill Hill", 2027))
        self.assertFalse(before["current"])
        self.assertEqual(Place.objects.count(), 1)

    def test_move_needs_a_destination(self):
        self.call("post", self.url + "move/", {"year": 2027}, status=400)
        self.call("post", self.url + "move/", {"where": "  "}, status=400)
        self.assertEqual(Spot.objects.filter(current=True).count(), 1)

    def test_a_rejected_move_leaves_the_place_where_it_was(self):
        self.call("post", self.url + "move/", {"where": "Y", "lat": 53.8}, status=400)
        place = self.call("get", self.url)
        self.assertTrue(place["open"])
        self.assertEqual(len(place["spots"]), 1)
        self.assertIsNone(place["spots"][0]["to_year"])

    def test_move_reopens_a_closed_place(self):
        self.call("post", self.url + "close/", {})
        place = self.call("post", self.url + "move/", {"where": "Kirkgate"})
        self.assertTrue(place["open"])
        self.assertEqual([spot["current"] for spot in place["spots"]], [True, False])

    def test_the_closing_year_can_arrive_later(self):
        self.call("post", self.url + "close/", {})
        place = self.call("post", self.url + "close/", {"year": 2030})
        self.assertFalse(place["open"])
        self.assertEqual(place["spots"][0]["to_year"], 2030)
        error = self.call("post", self.url + "close/", {"year": 2031}, status=409)
        self.assertIn("PATCH", error["error"])

    def test_bad_values_on_a_spot_are_explained(self):
        spot_url = f"/api/spots/{self.place['spots'][0]['id']}/"
        for path, body in [
            (self.url + "close/", {"year": "soon"}),
            (self.url + "move/", {"where": "x", "year": "last year"}),
            (spot_url, {"to_year": "abc"}),
            (spot_url, {"from_year": []}),
        ]:
            with self.subTest(path=path, body=body):
                method = "patch" if path == spot_url else "post"
                self.assertIn("fields", self.call(method, path, body, status=400))
        # An empty string means unknown, the same as leaving it out.
        place = self.call("patch", spot_url, {"lat": "", "lng": "", "from_year": ""})
        self.assertIsNone(place["spots"][0]["from_year"])
        self.assertTrue(place["open"])

    def test_close_keeps_where_it_was(self):
        place = self.call("post", self.url + "close/", {"year": 2030})
        self.assertFalse(place["open"])
        self.assertEqual(place["spots"][0]["where"], "Mill Hill")
        self.assertEqual(place["spots"][0]["to_year"], 2030)
        self.call("post", self.url + "close/", {}, status=409)

    def test_close_without_a_year_then_undo(self):
        place = self.call("post", self.url + "close/", {})
        spot = place["spots"][0]
        self.assertFalse(spot["current"])
        self.assertIsNone(spot["to_year"])
        place = self.call("patch", f"/api/spots/{spot['id']}/", {"current": True})
        self.assertTrue(place["open"])

    def test_undoing_a_dated_close_clears_the_year(self):
        spot = self.call("post", self.url + "close/", {"year": 2030})["spots"][0]
        place = self.call("patch", f"/api/spots/{spot['id']}/", {"current": True})
        self.assertTrue(place["open"])
        self.assertIsNone(place["spots"][0]["to_year"])

    def test_close_before_it_opened_is_rejected(self):
        self.call("post", self.url + "close/", {"year": 2001}, status=400)
        self.assertTrue(self.call("get", self.url)["open"])

    def test_add_fix_and_remove_an_earlier_spot(self):
        place = self.call(
            "post",
            self.url + "spots/",
            {"where": "Street food stall"},
            status=201,
        )
        self.assertEqual(len(place["spots"]), 2)
        old = place["spots"][1]
        self.assertFalse(old["current"])
        self.assertTrue(place["spots"][0]["current"])
        place = self.call("patch", f"/api/spots/{old['id']}/", {"from_year": 2012})
        self.assertEqual(place["spots"][1]["from_year"], 2012)
        place = self.call("delete", f"/api/spots/{old['id']}/")
        self.assertEqual(len(place["spots"]), 1)

    def test_relate_shows_on_both_places(self):
        other = self.add(name="Bundobust Brewery")
        place = self.call(
            "post", self.url + "relate/", {"to": other["id"], "reason": "same owners"}
        )
        self.assertEqual(place["related"][0]["name"], "Bundobust Brewery")
        there = self.call("get", f"/api/places/{other['id']}/")["related"][0]
        self.assertEqual((there["name"], there["reason"]), ("Bundobust", "same owners"))

        # Relating again from the other side updates the one link.
        again = self.call(
            "post",
            f"/api/places/{other['id']}/relate/",
            {"to": self.place["id"], "reason": "sister venue"},
        )
        self.assertEqual(len(again["related"]), 1)
        self.assertEqual(again["related"][0]["reason"], "sister venue")

        place = self.call("delete", f"/api/related/{there['id']}/")
        self.assertEqual(place["related"], [])

    def test_relate_rejects_itself_and_strangers(self):
        self.call("post", self.url + "relate/", {"to": self.place["id"]}, status=400)
        self.call("post", self.url + "relate/", {"to": 99999}, status=404)
        self.call("post", self.url + "relate/", {"to": "Bundobust"}, status=400)

    def test_delete(self):
        self.call("delete", self.url)
        self.call("get", self.url, status=404)
        self.assertEqual(Spot.objects.count(), 0)


class MiscTests(ApiTestCase):
    def test_index_describes_the_api(self):
        index = self.call("get", "/api/")
        self.assertIn("POST /api/places/", index["endpoints"])

    def test_wrong_method_and_missing_things(self):
        self.call("delete", "/api/places/", status=405)
        self.call("get", "/api/places/12345/", status=404)
        self.call("patch", "/api/spots/12345/", {}, status=404)

    def test_admin_pages_load(self):
        user = get_user_model().objects.create_superuser("ed", password="pw")
        self.client.force_login(user)
        place = self.add(name="North Bar", where="New Briggate", lat=53.8, lng=-1.54)
        spot_id = place["spots"][0]["id"]
        for path in [
            "/admin/places/place/",
            "/admin/places/place/?q=briggate",
            f"/admin/places/place/{place['id']}/change/",
            f"/admin/places/spot/{spot_id}/change/",
            "/admin/places/spot/add/",
        ]:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
        self.assertContains(response, "spot-map")
