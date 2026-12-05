import unittest

from scrapers.utils import clean_text, clean_rows


class UtilsTests(unittest.TestCase):
    def test_clean_text_normalizes_whitespace(self):
        self.assertEqual(clean_text("  Hello\n\t world  "), "Hello world")

    def test_clean_rows_removes_empty_and_duplicate_records(self):
        rows = [
            {"name": "ACME", "email": "sales@acme.com"},
            {"name": "ACME", "email": "sales@acme.com"},
            {"name": "", "email": "missing-name@example.com"},
        ]
        cleaned = clean_rows(rows, ["name", "email"])
        self.assertEqual(len(cleaned), 1)
        self.assertEqual(cleaned[0]["name"], "ACME")


if __name__ == "__main__":
    unittest.main()
