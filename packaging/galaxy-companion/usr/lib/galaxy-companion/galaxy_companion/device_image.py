# SPDX-License-Identifier: MIT
"""The device's official product image, as Samsung shows it for a device.

Samsung Account (com.osp.app.signin) shows a registered device's picture
from a public file store, without an account or a token:

    GET https://resources.samsungosp.com/v1/products/<model code>.json
        {"modelName", "modelCode", "marketingName",
         "images": [{"url": ".../images/<code>_330x330.png", "resolution"}]}

<model code> is a full product code (SM-T970NDBECHN: model, colour, market)
or a bare model (SM-T970: its default colour). The store keeps a colour
under some markets' codes only, which need not include this device's, so
the device's colour is looked for in this order:

1. the device's own code (SM-X910NZEIEUX);
2. the same code in other markets, the last three letters
   (SM-X910NZEIEUX -> SM-X910NZEIEUB);
3. the default product's code with this device's colour letters in it
   (SM-T970NZKECHN -> SM-T970NDBECHN), in its own and in other markets.

Then comes the model's default picture, and with no picture at all the
caller keeps its generic icon. A colour can take a few dozen small requests,
once: the result is cached, and asked for again only when it is missing.

The product code comes from the EFS partition (imei/prodcode.dat; One UI
reads it as ril.product_code); galaxy-companion-product-code copies it once
to PRODUCT_CODE_FILE (a profile may name another file). It also gives the
model of a device without a profile.
"""
import json
import os
from pathlib import Path
import re
import threading
import urllib.error
import urllib.parse
import urllib.request

from gi.repository import GLib

STORE = "https://resources.samsungosp.com/v1/products/"
TIMEOUT = 20
RESOLUTION = "330x330"
PRODUCT_CODE_FILE = "/var/lib/galaxy-companion/product-code"
CODE_RE = re.compile(r"[A-Z0-9-]{4,24}")
# Market (CSC) suffixes the store most often keeps colours under, most likely
# first: Europe, the Americas, Asia. The Tab S9 Ultra's beige is under EUB,
# XAR, XSA, KOO and INS, not under its EUX or the default product's XID.
MARKETS = ("EUB", "XAR", "XSA", "KOO", "INS", "EUX", "XEF", "DBT", "XEO",
           "ITV", "XEU", "PHE", "XXV", "XID", "ZTO", "XME", "XNZ", "TGY",
           "XTC", "CHN")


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


def other_markets(code):
    """The same model, colour and variant in the other MARKETS: a product
    code ends in its three-letter market (SM-X910NZEI EUX)."""
    code = (code or "").strip().upper()
    if len(code) < 11 or not code[-3:].isalpha():
        return []
    return [code[:-3] + market for market in MARKETS if code[:-3] + market != code]


def _cache_name(model, product_code):
    """One picture per device: named after its product code when it has one,
    so a default colour cached before the code was known is not kept for it."""
    return (product_code or model) + ".png"


def cached(model, product_code=""):
    """The cached image for this device, or None."""
    model = (model or "").strip().upper()
    product_code = (product_code or "").strip().upper()
    if not model and not product_code:
        return None
    path = cache_dir() / _cache_name(model, product_code)
    if path.is_file() and path.stat().st_size > 0:
        return path
    return None


def _first(codes, tried):
    """The store's product for the first of codes it keeps, or None; codes
    already asked for are skipped."""
    for code in codes:
        if code in tried:
            continue
        tried.add(code)
        found = product(code)
        if found:
            return found
    return None


def fetch(model, product_code=""):
    """Download the image into the cache; returns its path. Raises OSError,
    and a network error caches nothing, so the next start tries again.

    With a model, the product code only picks the colour; without one, the
    model comes from the product code too."""
    model = (model or "").strip().upper()
    product_code = (product_code or "").strip().upper()
    if not model and not product_code:
        raise OSError("neither a model number nor a product code")
    tried = set()
    found = None
    if product_code:
        found = _first([product_code] + other_markets(product_code), tried)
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
        swapped = _swapped(default.get("modelCode") or "", m, colours)
        found = (_first(swapped, tried)
                 or _first([c for code in swapped for c in other_markets(code)], tried)
                 or default)
    if not found:
        raise OSError(f"Samsung has no picture for {model or product_code}")
    name = _cache_name(model, product_code)[:-len(".png")]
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


def load(device, settings, on_ready):
    """Call on_ready(path) with this device's picture, from the cache at once
    or downloaded on a thread and delivered through the GLib main loop.
    Nothing happens when the picture is turned off or cannot be had: the
    caller keeps its generic icon."""
    if not settings.get_boolean("official-device-image"):
        return
    code = product_code(device)
    if not device.model and not code:
        return
    path = cached(device.model, code)
    if path:
        on_ready(path)
        return

    def worker():
        try:
            found = fetch(device.model, code)
        except (OSError, ValueError, KeyError, StopIteration) as error:
            print(f"No device image: {error}", flush=True)
            return
        GLib.idle_add(lambda: on_ready(found) and False)

    threading.Thread(target=worker, daemon=True).start()
