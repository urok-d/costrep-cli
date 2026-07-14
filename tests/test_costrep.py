import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import costrep

PRICES = {"m": {"input_per_mtok": 2.0, "output_per_mtok": 8.0}}


class ParseTest(unittest.TestCase):
    def test_day_is_utc(self):
        self.assertEqual(costrep.parse_day("2024-05-01T23:30:00-05:00"), "2024-05-02")

    def test_zulu_suffix(self):
        self.assertEqual(costrep.parse_day("2024-05-01T10:00:00Z"), "2024-05-01")

    def test_blank_line_skipped(self):
        self.assertIsNone(costrep.parse_usage_line("   "))

    def test_missing_model_rejected(self):
        with self.assertRaises(ValueError):
            costrep.parse_usage_line('{"timestamp": "2024-05-01T00:00:00Z"}')


class ReportTest(unittest.TestCase):
    def test_cost_math(self):
        row = {"day": "2024-05-01", "model": "m", "input_tokens": 1_000_000, "output_tokens": 500_000}
        self.assertAlmostEqual(costrep.row_cost(row, PRICES), 6.0)

    def test_unpriced_model_reported(self):
        rows = [{"day": "2024-05-01", "model": "ghost", "input_tokens": 10, "output_tokens": 10}]
        report, unpriced = costrep.build_report(rows, PRICES)
        self.assertIsNone(report[0]["cost_usd"])
        self.assertEqual(unpriced, ["ghost"])

    def test_table_has_total_line(self):
        rows = [
            {"day": "2024-05-01", "model": "m", "input_tokens": 1_000_000, "output_tokens": 0},
            {"day": "2024-05-02", "model": "m", "input_tokens": 1_000_000, "output_tokens": 0},
        ]
        report, unpriced = costrep.build_report(rows, PRICES)
        table = costrep.format_table(report, unpriced)
        self.assertIn("total", table)
        self.assertIn("4.0000", table)

    def test_end_to_end_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            usage = tmpdir / "usage.jsonl"
            usage.write_text(
                json.dumps({"timestamp": "2024-05-01T00:00:00Z", "model": "m", "input_tokens": 1000000}) + "\n",
                encoding="utf-8",
            )
            prices = tmpdir / "prices.json"
            prices.write_text(json.dumps(PRICES), encoding="utf-8")
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = costrep.main([str(usage), "--prices", str(prices), "--db", str(tmpdir / "r.db")])
            self.assertEqual(code, 0)
            self.assertIn("2024-05-01", buffer.getvalue())

    def test_bad_prices_file_returns_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            usage = tmpdir / "usage.jsonl"
            usage.write_text("", encoding="utf-8")
            prices = tmpdir / "prices.json"
            prices.write_text(json.dumps({"m": {"input_per_mtok": 1.0}}), encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                code = costrep.main([str(usage), "--prices", str(prices), "--db", str(tmpdir / "r.db")])
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
