import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from webapp.app import app


class WebAppTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.output_dir = Path(self.temp_dir.name)
        self.output_patch = patch("webapp.app.OUTPUT_DIR", self.output_dir)
        self.output_patch.start()
        self.addCleanup(self.output_patch.stop)
        self.addCleanup(self.temp_dir.cleanup)

        app.config["TESTING"] = True
        self.client = app.test_client()

    def write_disney_csv(self):
        file_path = self.output_dir / "disney_results.csv"
        with file_path.open("w", encoding="utf-8", newline="") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=["Cruise Name", "Destination"])
            writer.writeheader()
            writer.writerow({
                "Cruise Name": "3-Night Bahamian Cruise",
                "Destination": "Nassau, Bahamas",
            })
            writer.writerow({
                "Cruise Name": "Alaska Cruise",
                "Destination": "Juneau, Alaska",
            })

    def test_home_shows_available_datasets(self):
        self.write_disney_csv()

        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Disney cruises", response.data)
        self.assertIn(b"2 records", response.data)

    def test_dataset_search_filters_rows(self):
        self.write_disney_csv()

        response = self.client.get("/data/disney?q=Alaska")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Alaska Cruise", response.data)
        self.assertNotIn(b"Bahamian Cruise", response.data)

    def test_missing_csv_shows_actionable_error(self):
        response = self.client.get("/data/ingredients")

        self.assertEqual(response.status_code, 503)
        self.assertIn(b"ingredients_results.csv has not been created yet", response.data)

    def test_unknown_dataset_returns_not_found(self):
        response = self.client.get("/data/unknown")

        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
