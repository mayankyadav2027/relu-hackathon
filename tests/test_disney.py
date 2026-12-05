import unittest

from scrapers.disney import _extract_departure_port, _extract_duration, _has_more_than_two_dates


class DisneyHelperTests(unittest.TestCase):
    def test_extracts_duration_and_departure_port_from_cruise_name(self):
        title = "3-Night Bahamian Cruise from Miami"
        self.assertEqual(_extract_duration(title), "3-Night")
        self.assertEqual(_extract_departure_port(title), "Miami")

    def test_identifies_cruises_with_more_than_two_dates(self):
        self.assertTrue(_has_more_than_two_dates("Show 3 Dates"))
        self.assertFalse(_has_more_than_two_dates("Show 2 Dates"))


if __name__ == "__main__":
    unittest.main()
