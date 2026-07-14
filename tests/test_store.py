import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import store


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.conn = store.connect(":memory:")
        self.addCleanup(self.conn.close)

    def test_prices_replaced(self):
        store.replace_prices(self.conn, {"m": {"input_per_mtok": 1.0, "output_per_mtok": 2.0}})
        store.replace_prices(self.conn, {"m": {"input_per_mtok": 3.0, "output_per_mtok": 4.0}})
        prices = store.fetch_prices(self.conn)
        self.assertEqual(len(prices), 1)
        self.assertEqual(prices["m"]["input_per_mtok"], 3.0)
        self.assertEqual(prices["m"]["output_per_mtok"], 4.0)

    def test_usage_merges_same_day(self):
        rows = [
            {"day": "2024-05-01", "model": "m", "input_tokens": 10, "output_tokens": 5},
            {"day": "2024-05-01", "model": "m", "input_tokens": 1, "output_tokens": 2},
        ]
        self.assertEqual(store.add_usage(self.conn, rows), 2)
        usage = store.fetch_usage(self.conn)
        self.assertEqual(len(usage), 1)
        self.assertEqual(usage[0]["input_tokens"], 11)
        self.assertEqual(usage[0]["output_tokens"], 7)

    def test_since_filters_old_days(self):
        rows = [
            {"day": "2024-05-01", "model": "m", "input_tokens": 1, "output_tokens": 0},
            {"day": "2024-05-03", "model": "m", "input_tokens": 2, "output_tokens": 0},
        ]
        store.add_usage(self.conn, rows)
        usage = store.fetch_usage(self.conn, since="2024-05-02")
        self.assertEqual([row["day"] for row in usage], ["2024-05-03"])


if __name__ == "__main__":
    unittest.main()
