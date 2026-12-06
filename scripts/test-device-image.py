#!/usr/bin/env python3
"""The official device image: colour from the product code, Samsung's public
product store and the cache, with the store mocked."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "packaging/galaxy-companion/usr/lib/galaxy-companion"
sys.path.insert(0, str(PACKAGE))
from galaxy_companion import device_image  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64
STORE = "https://resources.samsungosp.com/v1/products/"


class FakeStore:
    """resources.samsungosp.com: one JSON per full code it keeps (one market's
    code per colour) and per bare model (its default colour); S3 answers a
    missing key with 404."""

    def __init__(self, codes, defaults):
        self.codes = codes          # full codes the store keeps
        self.defaults = defaults    # {model: its default full code}
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        if url.startswith(STORE + "images/"):
            return 200, PNG
        key = url[len(STORE):].removesuffix(".json")
        if key in self.defaults:
            return 200, self.product(key, self.defaults[key])
        if key in self.codes:
            return 200, self.product(key, key)
        return 404, b""

    @staticmethod
    def product(stem, code):
        return json.dumps({"modelName": code[:7], "modelCode": code, "images": [
            {"url": f"{STORE}images/{stem}_120x120.png", "resolution": "120x120"},
            {"url": f"{STORE}images/{stem}_330x330.png", "resolution": "330x330"}]}).encode()


TAB_S7 = FakeStore(["SM-T970NZKECHN", "SM-T970NDBECHN", "SM-T970NZSECHN"],
                   {"SM-T970": "SM-T970NZKECHN"})


class DeviceImageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        TAB_S7.calls.clear()
        cache = patch.object(device_image, "cache_dir", lambda: Path(self.tmp.name, "img"))
        cache.start()
        self.addCleanup(cache.stop)

    def fetch(self, store, *args):
        with patch.object(device_image, "_get", store):
            return device_image.fetch(*args)

    def test_colour_follows_the_model_or_one_letter_later(self):
        self.assertEqual(device_image.colour_candidates("SM-S918B", "SM-S918BZKWXSP"), ["ZK", "KW"])
        self.assertEqual(device_image.colour_candidates("SM-T970", "SM-T970NDBEEUX"), ["ND", "DB"])
        self.assertEqual(device_image.colour_candidates("SM-T970", "SM-X910NZKAXAR"), [])
        self.assertEqual(device_image.colour_candidates("SM-T970", ""), [])

    def test_own_code_when_the_store_keeps_it(self):
        store = FakeStore(["SM-A566ELIAGTO"], {"SM-A566E": "SM-A566EZKAGTO"})
        path = self.fetch(store, "SM-A566E", "SM-A566ELIAGTO")
        self.assertEqual(path.name, "SM-A566ELIAGTO.png")
        self.assertEqual(path.read_bytes(), PNG)
        self.assertEqual(store.calls[-1], STORE + "images/SM-A566ELIAGTO_330x330.png")
        self.assertEqual(len(store.calls), 2)

    def test_colour_from_another_markets_code(self):
        # SM-T970NDBEEUX is not kept; the default SM-T970NZKECHN with DB is
        path = self.fetch(TAB_S7, "SM-T970", "SM-T970NDBEEUX")
        self.assertEqual(path.name, "SM-T970NDBEEUX.png")
        self.assertEqual(TAB_S7.calls[-1], STORE + "images/SM-T970NDBECHN_330x330.png")
        self.assertLessEqual(len(TAB_S7.calls), 7)
        self.assertEqual(device_image.cached("SM-T970", "SM-T970NDBEEUX"), path)

    def test_without_a_product_code_the_default_colour(self):
        path = self.fetch(TAB_S7, "SM-T970")
        self.assertEqual(path.name, "SM-T970.png")
        self.assertEqual(TAB_S7.calls[-1], STORE + "images/SM-T970_330x330.png")
        self.assertEqual(device_image.cached("SM-T970"), path)

    def test_default_colour_when_the_device_colour_is_not_kept(self):
        store = FakeStore(["SM-T970NZKECHN"], {"SM-T970": "SM-T970NZKECHN"})
        path = self.fetch(store, "SM-T970", "SM-T970NZNEEUX")
        self.assertEqual(path.name, "SM-T970.png")
        # the default is cached for the model, so the device finds it next time
        self.assertEqual(device_image.cached("SM-T970", "SM-T970NZNEEUX"), path)

    def test_model_comes_from_the_product_code_without_a_profile(self):
        pairs = device_image.model_candidates("SM-T970NDBEEUX")
        self.assertIn(("SM-T970", "DB"), pairs)
        self.assertFalse([m for m, _ in pairs if len(m) < 7])
        path = self.fetch(TAB_S7, "", "SM-T970NDBEEUX")
        self.assertEqual(path.name, "SM-T970NDBEEUX.png")
        self.assertEqual(TAB_S7.calls[-1], STORE + "images/SM-T970NDBECHN_330x330.png")

    def test_unknown_device_is_an_error(self):
        with self.assertRaises(OSError):
            self.fetch(TAB_S7, "", "SM-Q999XZZXXX")
        with self.assertRaises(OSError):
            self.fetch(TAB_S7, "SM-NONE")

    def test_store_failure_is_reported(self):
        with self.assertRaises(OSError):
            self.fetch(lambda url: (500, b""), "SM-T970")

    def test_image_only_from_the_store(self):
        evil = FakeStore([], {"SM-T970": "SM-T970NZKECHN"})
        evil.product = lambda stem, code: json.dumps({"modelCode": code, "images": [
            {"url": "https://example.com/x.png", "resolution": "330x330"}]}).encode()
        with self.assertRaises(OSError):
            self.fetch(evil, "SM-T970")

    def test_no_account_and_no_token(self):
        self.fetch(TAB_S7, "SM-T970", "SM-T970NDBEEUX")
        self.assertTrue(all(url.startswith(STORE) for url in TAB_S7.calls))


if __name__ == "__main__":
    unittest.main()
