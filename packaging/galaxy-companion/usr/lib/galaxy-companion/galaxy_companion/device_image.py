# SPDX-License-Identifier: MIT
"""The device's official product image, as Samsung's Settings app shows it.

One UI's Settings gets it through SCPMAgent (com.samsung.android.scpm) from
Samsung's servers; this follows the same requests:

1. GET https://ers.samsungcloud.com/ers/v1/endpoints: the "play" (identity)
   and "odm" (product data) hosts.
2. POST {play}/identity/v2/device/register: a device token, no account. The
   ids sent are PBKDF2 hashes of made-up values, so no real identifier of
   this device leaves it.
3. POST {odm}/pki/v2/products/fetch-by-model-names-and-colors: the images
   for model and colour.
4. GET {odm}/pki/v1/files/<id> with the token: the PNG.

The colour comes from the device's product code: Samsung writes it to the EFS
partition (imei/prodcode.dat; One UI reads it as ril.product_code), and
galaxy-companion-product-code copies it once to PRODUCT_CODE_FILE (a profile
may name another file). The code also gives the model number of a device
without a profile. Without a code, Samsung's default colour for the model.
The image is cached and asked for again only when it is missing.
Details: https://github.com/JeyKul/Samsung_Device_Image
"""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import time
import urllib.error
import urllib.request

from gi.repository import GLib

APP_ID = "o5xg4fkos4"          # SCPMAgent's Samsung Cloud app id
APP_VERSION = "3.3.11.2"
CORE_SDK = "1.2.000012"
DOS_SDK = "1.0.0807"
TIMEOUT = 20
# 1 = 330x330, 2 = 180x180, 3 = 120x120
IMAGE_TYPE = "1"
# Registration wants a valid country and sales code; they do not change the images.
COUNTRY, CSC = "DEU", "DBT"


PRODUCT_CODE_FILE = "/var/lib/galaxy-companion/product-code"


def cache_dir():
    return Path(GLib.get_user_cache_dir()) / "galaxy-companion" / "device-image"


def _ua(model, lib, version):
    return (f"{model}; Linux; com.samsung.android.scpm={APP_VERSION}; "
            f"android sdk=30, sw=11; {lib}={version};")


def _strong_id(value):
    # SCPM's DeviceId.generateStrongDeviceIDHash: PBKDF2WithHmacSHA1, salt "LINDOR", 30 rounds, 128 bits
    return hashlib.pbkdf2_hmac("sha1", value.encode(), b"LINDOR", 30, 16).hex()


def _call(method, url, headers, body=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = dict(headers)
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def colour_candidates(model, product_code):
    """Colour codes a product code may hold, most likely first.

    The two letters follow the model (SM-S918BZKWXSP: ZK) or, on some
    tablets, one more letter (SM-T970NDBEEUX: DB)."""
    code = (product_code or "").strip().upper()
    model = model.strip().upper()
    if not code.startswith(model):
        return []
    rest = code[len(model):]
    found = []
    for start in (0, 1):
        part = rest[start:start + 2]
        if len(part) == 2 and part.isalpha() and part not in found:
            found.append(part)
    return found


def model_candidates(product_code):
    """(model, colour) pairs a product code may hold when the model is unknown:
    the model is a prefix of the code (SM-T970 in SM-T970NDBEEUX), with the
    colour after it or one letter later. Samsung's answer tells which is real."""
    code = (product_code or "").strip().upper()
    pairs = []
    # Samsung refuses the whole request if one model name is malformed: they
    # are SM-, a letter and at least three digits (SM-T970, SM-S918B)
    for end in range(7, len(code) - 1):
        if not re.fullmatch(r"SM-[A-Z]\d{3}[A-Z0-9]*", code[:end]):
            continue
        for colour in colour_candidates(code[:end], code):
            if (code[:end], colour) not in pairs:
                pairs.append((code[:end], colour))
    return pairs


def product_code(device):
    """The device's product code: the profile's file, else the copied one."""
    return read_product_code(device.device_image.get("product_code_file") or PRODUCT_CODE_FILE)


def read_product_code(path):
    try:
        return Path(path).read_text(encoding="ascii", errors="replace").strip("\0 \n")
    except OSError:
        return ""


class Client:
    def __init__(self, model):
        self.model = model
        self.odm = None
        self.token = None

    def _register(self):
        status, body = _call("GET", "https://ers.samsungcloud.com/ers/v1/endpoints", {
            "x-sc-app-id": APP_ID, "x-sc-device-model": self.model, "x-sc-os-type": "android",
            "x-sc-os-version": "30", "x-sc-network-mnc": "", "x-sc-network-mcc": "",
            "x-sc-device-csc": CSC, "x-sc-device-cc": COUNTRY, "User-Agent": _ua(self.model, "core", CORE_SDK)})
        if status != 200:
            raise OSError(f"Samsung endpoint discovery failed ({status})")
        endpoints = json.loads(body)
        headers = {"User-Agent": _ua(self.model, "core", CORE_SDK), "x-sc-app-id": APP_ID,
                   "x-sc-cdid": _strong_id(secrets.token_hex(8)),
                   "x-sc-pdid": _strong_id("R" + secrets.token_hex(5).upper())}
        payload = {"app": {"version": APP_VERSION, "sdkVersion": CORE_SDK},
                   "device": {"osType": "android", "osVersion": "30", "platformVersion": "30000",
                              "type": "tablet", "countryCode": COUNTRY, "modelName": self.model,
                              "alias": "Galaxy", "osUserId": "0", "osUserInfoFlag": "0",
                              "modelCode": self.model, "csc": CSC}}
        url = f"{endpoints['play']}/identity/v2/device/register?deviceCurrentTime={int(time.time() * 1000)}"
        status, body = _call("POST", url, headers, payload)
        if status != 200:
            raise OSError(f"Samsung device registration failed ({status})")
        token = next(t for t in json.loads(body)["tokens"] if t["type"] == "device")
        self.odm = endpoints["odm"]
        self.token = "Bearer " + token["accessToken"]

    def _auth(self):
        if not self.token:
            self._register()
        return {"User-Agent": _ua(self.model, "dos", DOS_SDK), "Authorization": self.token,
                "x-sc-network": "wifi"}

    def lookup(self, pairs):
        """{(model, colour): product} for the pairs Samsung knows."""
        if not pairs:
            return {}
        payload = {"modelNamesAndColors": [{"modelName": m, "color": c} for m, c in pairs]}
        status, body = _call("POST", self.odm_url() + "/pki/v2/products/fetch-by-model-names-and-colors",
                             self._auth(), payload)
        if status != 200:
            raise OSError(f"Samsung product lookup failed ({status})")
        found = json.loads(body).get("products") or {}
        return {(m, c): found[m][c] for m, c in pairs if c in (found.get(m) or {})}

    def default(self, model):
        """The model's default colour: (colour, product), or None."""
        status, body = _call("POST", self.odm_url() + "/pki/v2/products/fetch", self._auth(),
                             {"modelNames": [model]})
        if status != 200:
            raise OSError(f"Samsung product lookup failed ({status})")
        product = (json.loads(body).get("products") or {}).get(model)
        return (product.get("color") or "", product) if product else None

    def odm_url(self):
        if not self.odm:
            self._register()
        return self.odm

    def download(self, api):
        status, body = _call("GET", self.odm_url() + api, self._auth())
        if status != 200:
            raise OSError(f"Samsung image download failed ({status})")
        return body


def _cache_name(model, colour, product_code):
    if model:
        return f"{model}{'_' + colour if colour else ''}.png"
    return f"{product_code}.png"


def cached(model, product_code=""):
    """The cached image for this device, or None."""
    directory = cache_dir()
    names = ([_cache_name(model, c, "") for c in colour_candidates(model, product_code) + [""]]
             if model else [_cache_name("", "", product_code)] if product_code else [])
    for name in names:
        path = directory / name
        if path.is_file() and path.stat().st_size > 0:
            return path
    return None


def fetch(model, product_code=""):
    """Download the image into the cache; returns its path. Raises OSError.

    With a model, the product code only picks the colour; without one, the
    model comes from the product code too."""
    model = (model or "").strip().upper()
    product_code = (product_code or "").strip().upper()
    if not model and not product_code:
        raise OSError("neither a model number nor a product code")
    client = Client(model or product_code[:7])
    pairs = ([(model, c) for c in colour_candidates(model, product_code)] if model
             else model_candidates(product_code))
    known = client.lookup(pairs)
    pair = next((p for p in pairs if p in known), None)
    if pair:
        product, colour_named = known[pair], pair[1]
    elif model:
        default = client.default(model)
        if not default:
            raise OSError(f"Samsung has no product data for {model}")
        product, colour_named = default[1], ""
    else:
        raise OSError(f"Samsung knows no device for product code {product_code}")
    images = product.get("images") or []
    image = next((i for i in images if i.get("type") == IMAGE_TYPE), images[0] if images else None)
    if not image:
        raise OSError(f"Samsung has no image for {model or product_code}")
    data = client.download(image["file"]["downloadApi"])
    directory = cache_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / _cache_name(model, colour_named, product_code)
    temporary = path.with_suffix(".part")
    temporary.write_bytes(data)
    os.replace(temporary, path)
    return path
