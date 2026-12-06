# SPDX-License-Identifier: MIT
"""The device's official product image, as Samsung shows it for a device.

Samsung Account (com.osp.app.signin) shows a registered device's picture
from a public file store, without an account or a token:

    GET https://resources.samsungosp.com/v1/products/<model code>.json
        {"modelName", "modelCode", "marketingName",
         "images": [{"url": ".../images/<code>_330x330.png", "resolution"}]}

<model code> is a full product code (SM-T970NDBECHN: model, colour, market)
or a bare model (SM-T970: its default colour). The store keeps each colour
under one market's code, which need not be this device's, so after the
device's own code the default product's code is tried with this device's
colour letters in it (SM-T970NZKECHN -> SM-T970NDBECHN). Last comes the
model's default picture.

The product code comes from the EFS partition (imei/prodcode.dat; One UI
reads it as ril.product_code); galaxy-companion-product-code copies it once
to PRODUCT_CODE_FILE (a profile may name another file). It also gives the
model of a device without a profile. The image is cached and asked for again
only when it is missing.
"""
import json
import os
from pathlib import Path
import re
import urllib.error
import urllib.parse
import urllib.request

from gi.repository import GLib

STORE = "https://resources.samsungosp.com/v1/products/"
TIMEOUT = 20
RESOLUTION = "330x330"
PRODUCT_CODE_FILE = "/var/lib/galaxy-companion/product-code"
CODE_RE = re.compile(r"[A-Z0-9-]{4,24}")


def cache_dir():
    return Path(GLib.get_user_cache_dir()) / "galaxy-companion" / "device-image"


def _get(url):
    """(status, body); HTTP errors are a status, network errors raise OSError."""
    request = urllib.request.Request(url, headers={"User-Agent": "galaxy-companion"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, b""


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


def product(code):
    """The store's product for a full product code or a bare model, or None."""
    if not CODE_RE.fullmatch(code or ""):
        return None
    status, body = _get(STORE + code + ".json")
    if status in (403, 404):            # S3 answers a missing key with either
        return None
    if status != 200:
        raise OSError(f"Samsung's product store answered {status}")
    try:
        found = json.loads(body)
    except ValueError as error:
        raise OSError(f"Samsung's product store sent no JSON: {error}") from error
    return found if found.get("images") else None


def _swapped(default_code, model, colours):
    """The default product's code with each colour put where its own colour
    sits: right after the model or one letter later (SM-T970N ZK ECHN)."""
    codes = []
    for colour in colours:
        for at in (len(model), len(model) + 1):
            if at + 2 <= len(default_code):
                code = default_code[:at] + colour + default_code[at + 2:]
                if code != default_code and code not in codes:
                    codes.append(code)
    return codes


def _cache_names(model, product_code):
    return ([f"{product_code}.png"] if product_code else []) + ([f"{model}.png"] if model else [])


def cached(model, product_code=""):
    """The cached image for this device, or None."""
    model = (model or "").strip().upper()
    product_code = (product_code or "").strip().upper()
    for name in _cache_names(model, product_code):
        path = cache_dir() / name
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
    found, name = None, None
    if product_code:
        found, name = product(product_code), product_code
    pairs = ([(model, c) for c in colour_candidates(model, product_code)] if model
             else model_candidates(product_code))
    models = list(dict.fromkeys([model] if model else [m for m, _ in pairs]))
    for m in models:
        if found:
            break
        default = product(m)
        if not default:
            continue
        colours = [c for mm, c in pairs if mm == m]
        for code in _swapped(default.get("modelCode") or "", m, colours):
            found = product(code)
            if found:
                name = product_code or code
                break
        if not found:
            found, name = default, (m if model else product_code)
    if not found:
        raise OSError(f"Samsung has no picture for {model or product_code}")
    images = found.get("images") or []
    image = next((i for i in images if i.get("resolution") == RESOLUTION), images[0])
    url = image.get("url") or ""
    if urllib.parse.urlsplit(url).hostname != urllib.parse.urlsplit(STORE).hostname:
        raise OSError("Samsung's product store pointed somewhere else")
    status, data = _get(url)
    if status != 200 or not data.startswith(b"\x89PNG"):
        raise OSError(f"Samsung image download failed ({status})")
    directory = cache_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{name}.png"
    temporary = path.with_suffix(".part")
    temporary.write_bytes(data)
    os.replace(temporary, path)
    return path
