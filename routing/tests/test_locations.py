from django.test import SimpleTestCase

from routing.locations import LocationError, clean_place_name, parse_location


class LocationTests(SimpleTestCase):
    def test_clean_place_name(self):
        self.assertEqual(clean_place_name("St. Louis city"), "saint louis")
        self.assertEqual(clean_place_name("Big Cabin town"), "big cabin")

    def test_city_and_state(self):
        lat, lon, name = parse_location("Chicago, IL")
        self.assertAlmostEqual(lat, 41.8, delta=0.3)
        self.assertAlmostEqual(lon, -87.7, delta=0.3)
        self.assertEqual(name, "Chicago, IL")
        self.assertAlmostEqual(parse_location("Dallas, Texas")[0], 32.8, delta=0.3)

    def test_lat_lon(self):
        self.assertEqual(parse_location("40.7, -74.0")[:2], (40.7, -74.0))

    def test_bad_input(self):
        for text in ["", "Chicago", "Nowhere, ZZ", "51.5,-0.1"]:
            with self.subTest(text=text), self.assertRaises(LocationError):
                parse_location(text)
