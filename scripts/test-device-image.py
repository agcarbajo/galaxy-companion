#!/usr/bin/env python3
"""The official device image: colour from the product code, the Samsung
request sequence and the cache, with Samsung's servers mocked."""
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


class FakeSamsung:
    """Answers the four requests SCPMAgent's flow makes; knows `pairs` of
    (model, colour), the first colour of a model being its default."""

    def __init__(self, pairs):
        self.pairs = pairs
        self.calls = []

    def __call__(self, method, url, headers, body=None):
        self.calls.append((method, url, headers, body))
        if url.endswith("/ers/v1/endpoints"):
            return 200, json.dumps({"play": "https://play", "odm": "https://odm"}).encode()
        if "/identity/v2/device/register" in url:
            return 200, json.dumps({"tokens": [{"type": "device", "accessToken": "t"}]}).encode()
        if url.endswith("/fetch-by-model-names-and-colors"):
            products = {}
            for p in body["modelNamesAndColors"]:
                if (p["modelName"], p["color"]) in self.pairs:
                    products.setdefault(p["modelName"], {})[p["color"]] = self.product(p["modelName"], p["color"])
            return 200, json.dumps({"products": products}).encode()
        if url.endswith("/pki/v2/products/fetch"):
            model = body["modelNames"][0]
            colour = next((c for m, c in self.pairs if m == model), None)
            return 200, json.dumps({"products": {model: self.product(model, colour)} if colour else {}}).encode()
        if "/pki/v1/files/" in url:
            assert headers["Authorization"] == "Bearer t"
            return 200, PNG
        return 404, b""

    @staticmethod
    def product(model, colour):
        return {"modelCode": model + "N" + colour, "color": colour, "images": [
            {"type": "3", "file": {"downloadApi": f"/pki/v1/files/{colour}3"}},
            {"type": "1", "file": {"downloadApi": f"/pki/v1/files/{colour}1"}}]}


class DeviceImageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CACHE_HOME"] = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def test_colour_follows_the_model_or_one_letter_later(self):
        self.assertEqual(device_image.colour_candidates("SM-S918B", "SM-S918BZKWXSP"), ["ZK", "KW"])
        self.assertEqual(device_image.colour_candidates("SM-T970", "SM-T970NDBEEUX"), ["ND", "DB"])
        self.assertEqual(device_image.colour_candidates("SM-T970", "SM-X910NZKAXAR"), [])
        self.assertEqual(device_image.colour_candidates("SM-T970", ""), [])

    def test_product_code_colour_is_fetched_and_cached(self):
        fake = FakeSamsung([("SM-T970", "ZK"), ("SM-T970", "DB")])
        with patch.object(device_image, "_call", fake), \
             patch.object(device_image, "cache_dir", lambda: Path(self.tmp.name, "img")):
            self.assertIsNone(device_image.cached("SM-T970", "SM-T970NDBEEUX"))
            path = device_image.fetch("SM-T970", "SM-T970NDBEEUX")
            self.assertEqual(path.name, "SM-T970_DB.png")
            self.assertEqual(path.read_bytes(), PNG)
            self.assertEqual(device_image.cached("SM-T970", "SM-T970NDBEEUX"), path)
        # the 330 px image, and the ids sent are hashes, not the made-up values
        self.assertTrue(fake.calls[-1][1].endswith("/pki/v1/files/DB1"))
        register = next(c for c in fake.calls if "/register" in c[1])
        self.assertEqual(len(register[2]["x-sc-pdid"]), 32)

    def test_without_a_product_code_samsungs_default_colour(self):
        fake = FakeSamsung([("SM-T970", "ZS")])
        with patch.object(device_image, "_call", fake), \
             patch.object(device_image, "cache_dir", lambda: Path(self.tmp.name, "img")):
            path = device_image.fetch("SM-T970")
            self.assertEqual(path.name, "SM-T970.png")
            self.assertEqual(device_image.cached("SM-T970"), path)

    def test_model_comes_from_the_product_code_without_a_profile(self):
        pairs = device_image.model_candidates("SM-T970NDBEEUX")
        self.assertIn(("SM-T970", "DB"), pairs)
        # Samsung refuses a whole request with a malformed model name in it
        self.assertFalse([m for m, _ in pairs if len(m) < 7])
        fake = FakeSamsung([("SM-T970", "ZK"), ("SM-T970", "DB")])
        with patch.object(device_image, "_call", fake), \
             patch.object(device_image, "cache_dir", lambda: Path(self.tmp.name, "img")):
            path = device_image.fetch("", "SM-T970NDBEEUX")
            self.assertEqual(path.name, "SM-T970NDBEEUX.png")
            self.assertEqual(device_image.cached("", "SM-T970NDBEEUX"), path)
        self.assertTrue(fake.calls[-1][1].endswith("/pki/v1/files/DB1"))

    def test_unknown_product_code_is_an_error(self):
        with patch.object(device_image, "_call", FakeSamsung([])):
            with self.assertRaises(OSError):
                device_image.fetch("", "SM-Q999XZZXXX")

    def test_unknown_model_is_an_error_not_a_crash(self):
        fake = FakeSamsung([])
        with patch.object(device_image, "_call", fake):
            with self.assertRaises(OSError):
                device_image.fetch("SM-NONE")

    def test_registration_failure_is_reported(self):
        with patch.object(device_image, "_call", lambda *a, **k: (500, b"")):
            with self.assertRaises(OSError):
                device_image.fetch("SM-T970")


if __name__ == "__main__":
    unittest.main()
