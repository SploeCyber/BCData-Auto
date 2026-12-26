import unittest
from sync_collabs import ReleaseTable, merge


class CollabTests(unittest.TestCase):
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
