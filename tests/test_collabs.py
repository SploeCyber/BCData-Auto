import unittest
from unittest.mock import patch
from io import BytesIO
from urllib.error import HTTPError
from sync_collabs import ReleaseTable, merge, fetch_page, WikiDenied


class CollabTests(unittest.TestCase):
    @patch("urllib.request.urlopen", side_effect=HTTPError("wiki", 403, "Forbidden", {}, None))
    def test_explicit_denial(self, open_url):
        with self.assertRaises(WikiDenied):
            fetch_page()

    @patch("urllib.request.urlopen")
    def test_api_and_fallback(self, open_url):
        open_url.side_effect = [BytesIO(b'{"parse":{"text":"<tr>API</tr>"}}'),
                                PermissionError("403"), BytesIO(b"<tr>HTML</tr>")]
        self.assertEqual(fetch_page(), "<tr>API</tr>")
        self.assertEqual(fetch_page(), "<tr>HTML</tr>")

    @patch("urllib.request.urlopen", side_effect=PermissionError("403"))
    def test_both_sources_blocked(self, open_url):
        with self.assertRaises(SystemExit):
            fetch_page()

    def test_links(self):
        parser = ReleaseTable()
        for i, title in enumerate(["Pikotaro Collaboration Event/Gacha Drop",
                                   "River City Clash Capsules Dark Team",
                                   "Demo Collaboration Event", "Cat Capsule"]):
            parser.feed(f'<tr><td>{i}</td><td>EX</td><td>Name</td><td>B</td>'
                        f'<td><a title="{title}">A</a></td></tr>')
        self.assertEqual(parser.rows, {0: "PIKOTARO", 1: "River City", 2: "Demo"})
        self.assertEqual(merge({"Original": [0]}, parser.rows),
                         {"Original": [0], "River City": [1], "Demo": [2]})

    def test_reject_empty_page(self):
        with self.assertRaises(ValueError):
            merge({"Existing": [1]}, {})
