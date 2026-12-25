"""Offline checks with synthetic ratings. Pass a GraphGuard demo checkout as argument."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

from review import DIMENSIONS, compare, prepare, read


class ReviewTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name) / "review"
        prepare(root, self.out)
        self.key = read(self.out / "coordinator.json")["key"]

    def test_separate_blank_packets(self):
        with self.assertRaises(FileExistsError):
            prepare(root, self.out)
        with self.assertRaises(ValueError):
            compare(self.out)
        a, b = [read(self.out / f"{name}-tasks.json") for name in ("A", "B")]
        self.assertEqual(len(a), 14)
        self.assertFalse(set(a) & set(b))
        for entry in self.key.values():
            self.assertEqual(a[entry["A"]], b[entry["B"]])
        for marker in (
            "Fixture-generated",
            "workspace_snapshot_id",
            "evidence_bundle_id",
            "scope_matches",
            '"split"',
            "provider_model_calls",
        ):
            self.assertNotIn(marker, json.dumps(a))
        for name in ("A", "B"):
            for sheet in read(self.out / f"{name}-ratings.json").values():
                self.assertEqual(set(sheet), set(DIMENSIONS))
                self.assertTrue(all(c == {"score": None, "reason": ""} for c in sheet.values()))

    def test_mixed_ratings(self):
        name = next(n for n in self.key if self.key[n]["split"] == "development")
        for reviewer in ("A", "B"):
            path = self.out / f"{reviewer}-ratings.json"
            sheet = read(path)
            for ratings in sheet.values():
                for cell in ratings.values():
                    cell.update(reason="Synthetic control", score=1)
            token = self.key[name][reviewer]
            sheet[token]["satisfaction"]["score"] = 0 if reviewer == "A" else 2
            if reviewer == "B":
                sheet[token]["ordering"]["score"] = None
            path.write_text(json.dumps(sheet), encoding="utf-8")
        results = compare(self.out)
        self.assertEqual(
            results["unresolved"],
            [{"id": name, "dimension": "satisfaction", "A": 0, "B": 2, "resolution": None}],
        )
        dev = results["counts"]["development"]
        self.assertEqual(
            dev["ordering"],
            {"cases": 8, "A_rated": 8, "B_rated": 7, "jointly_rated": 7, "disagreements": 0},
        )
        self.assertEqual(dev["satisfaction"]["disagreements"], 1)
        self.assertEqual(
            sum(v["jointly_rated"] for row in results["counts"].values() for v in row.values()), 69
        )
        for score in (True, 3, -1, "1", 1.0):
            sheet[token]["satisfaction"]["score"] = score
            path.write_text(json.dumps(sheet), encoding="utf-8")
            with self.assertRaises(ValueError):
                compare(self.out)
        del sheet[token]
        path.write_text(json.dumps(sheet), encoding="utf-8")
        with self.assertRaises(ValueError):
            compare(self.out)
        path.write_text('{"repeated":1,"repeated":2}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            compare(self.out)


if __name__ == "__main__":
    root = Path(sys.argv.pop(1))
    unittest.main()
