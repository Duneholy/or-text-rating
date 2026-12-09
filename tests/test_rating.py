import gzip
import io
import re
import unittest
from urllib.error import HTTPError, URLError
from unittest.mock import patch

import rating


class Response(io.BytesIO):
    headers = {"Content-Encoding": "gzip"}


class CardDownloadTests(unittest.TestCase):
    def test_retries_reset_and_rate_limit_then_reads_gzip(self):
        rate_limit = HTTPError(rating.BASE, 429, "Too Many Requests", {"Retry-After": "2"}, None)
        with patch.object(rating, "sleep") as pause, patch.object(
            rating, "urlopen", side_effect=[URLError("connection reset"), rate_limit, Response(gzip.compress(b"card"))]
        ) as request:
            self.assertEqual(rating.fetch(rating.BASE), "card")
        self.assertEqual(request.call_count, 3)
        pause.assert_any_call(2)

    def test_unavailable_card_preserves_prices_and_timestamped_scores(self):
        model = {
            "slug": "example/model", "name": "Example",
            "endpoint": {"pricing": {"prompt": "0.0000001", "completion": "0.0000005"}},
        }
        cache = {
            "example/model": {
                "variant": "Example (Max)", "time": 1796428800,
                "scores": {"Intelligence Index": 32, "HLE-Diamond": 25.3},
            }
        }
        with patch.object(rating, "fetch", side_effect=URLError("connection reset")):
            row = rating.card(model, cache)
        self.assertEqual(row["input_usd_per_million"], "0.1")
        self.assertEqual(row["output_usd_per_million"], "0.5")
        self.assertEqual(row["intelligence_index"], 32)
        self.assertEqual(row["hle_diamond_pct"], 25.3)
        self.assertEqual(row["benchmarks_cached_from"], "2026-12-05")
        self.assertIn("cached benchmark from 2026-12-05 UTC", rating.html_page([{"rank": 1, **row}]))


class HtmlPageTests(unittest.TestCase):
    def test_visible_headers_and_sum_cell(self):
        row = {
            "rank": 1, "name": "Example", "url": "https://openrouter.ai/example/model",
            "input_usd_per_million": "0.1", "output_usd_per_million": "0.5",
            "benchmark_variant": None,
        }
        row.update({field: None for field in rating.BENCHMARKS.values()})
        page = rating.html_page([row])
        labels = re.findall(r"<button[^>]*>(.*?)</button>", page)
        self.assertEqual(labels, [
            "#rank", "Model", "Input, $", "Output, $", "AAI", "HLE💎", "AutoBench",
            "Fact accuracy", "Non-hallucination", "input", "output", "sum",
        ])
        self.assertNotIn(">Intelligence<", page)
        self.assertNotIn("Input cost", page)
        self.assertNotIn("Output cost", page)
        self.assertIn('data-kind="sum"><output>—</output>', page)
        self.assertIn("Artificial Analysis Intelligence Index", page)


if __name__ == "__main__":
    unittest.main()
