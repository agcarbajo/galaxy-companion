# SPDX-License-Identifier: MIT
"""Stock firmware: Samsung's own firmware for this device, downloaded once.

Ports that run Samsung's Android binaries next to Linux (a GPS daemon, sensor
configurations, amplifier firmware) take them from the vendor and system
partitions.  When super holds a custom Android instead, this downloads the
device's stock firmware from Samsung, keeps only the partitions the device
profile names (as plain images in STORE) and runs the port's hooks, which
take what they need from there.  Nothing is redistributed: every byte comes
from Samsung, for the device it runs on.

The download needs root (it reads the region from EFS and writes STORE), so
the front ends run galaxy-companion-stock-firmware through pkexec and read
its progress as JSON lines; status() is readable by anyone.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import tarfile
import tempfile
import threading
import time
import zipfile
import zlib

from gi.repository import GLib

from . import device
from .i18n import _, N_

HELPER = "/usr/libexec/galaxy-companion-stock-firmware"
STORE = "/var/lib/galaxy-companion/stock"
INFO = STORE + "/info.json"
PRODUCT_CODE_FILE = "/var/lib/galaxy-companion/product-code"
CHUNK = 1 << 20
# Room for the firmware archive and the kept images on top of it
SPARE = 8 << 30

STAGE_TITLES = {
    "check": N_("Asking Samsung for the newest firmware…"),
    "download": N_("Downloading the stock firmware"),
    "verify": N_("Checking the download…"),
    "extract": N_("Unpacking the partitions"),
    "hooks": N_("Taking the device's files from it…"),
    "done": N_("Done"),
}


def available(dev=None):
    dev = dev or device.current()
    return dev.has("stock-firmware") and bool(dev.model) and os.path.exists(HELPER)


def status():
    """What is downloaded: version, model, region, date and images, or None."""
    try:
        with open(INFO) as f:
            info = json.load(f)
    except (OSError, ValueError):
        return None
    if not all(os.path.isfile(os.path.join(STORE, name)) for name in info.get("images", ())):
        return None
    return info


def describe(event):
    """One line for a progress event."""
    if event.get("stage") == "error":
        return event.get("message") or _("It did not finish.")
    text = _(STAGE_TITLES.get(event.get("stage"), N_("Working…")))
    if event.get("message"):
        text += "  ·  " + event["message"]
    return text


def run(args, on_event, on_done):
    """Run the helper as root; events and the result arrive on GLib's loop."""
    def worker():
        ok = False
        try:
            process = subprocess.Popen(["pkexec", HELPER, "--progress-json", *args],
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in process.stdout:
                try:
                    event = json.loads(line)
                except ValueError:
                    event = {"stage": "log", "message": line.rstrip()}
                GLib.idle_add(on_event, event)
            ok = process.wait() == 0
        except OSError as error:
            GLib.idle_add(on_event, {"stage": "error", "message": str(error)})
        GLib.idle_add(on_done, ok)
    threading.Thread(target=worker, daemon=True).start()


class Flow:
    """What both front ends show: the stored firmware and a running job."""

    def __init__(self, changed):
        self.changed = changed
        self.busy = False
        self.fraction = None   # None: no definite progress
        self.text = ""
        self.error = ""

    @property
    def summary(self):
        info = status()
        if not info:
            return _("Not downloaded")
        version = info["version"].split("/")[0]
        where = f" ({info['region']})" if info.get("region") else ""
        return _("{version}{region}, from {date}").format(version=version, region=where, date=info["date"])

    @property
    def stored(self):
        return status() is not None

    def download(self):
        self._start(["fetch"])

    def use_file(self, path):
        self._start(["import", os.path.abspath(path)])

    def remove(self):
        self._start(["remove"])

    def refresh(self):
        """Run the port's hooks again on the stored images (e.g. after an update)."""
        self._start(["hooks"])

    def _start(self, args):
        if self.busy:
            return
        self.busy, self.fraction, self.error = True, None, ""
        self.text = describe({"stage": {"fetch": "check", "hooks": "hooks"}.get(args[0], "extract")})
        self.changed()
        run(args, self._event, self._done)

    def _event(self, event):
        stage = event.get("stage")
        if stage == "error":
            self.error = describe(event)
        elif stage != "log":
            done, total = event.get("completed"), event.get("total")
            self.fraction = done / total if done is not None and total else None
            self.text = describe(event)
            if self.fraction is not None:
                self.text += f"  ·  {done / 1e9:.1f} / {total / 1e9:.1f} GB" if stage == "download" else \
                    f"  ·  {self.fraction:.0%}"
        self.changed()
        return False

    def _done(self, ok):
        self.busy, self.fraction = False, None
        if ok:
            self.text = _("Done. The device's files were taken from the stock firmware.")
        elif not self.error:
            self.error = _("It did not finish.")
        self.changed()
        return False


# -- the root side, run by the helper -------------------------------------------

class Job:
    def __init__(self, emit):
        self.emit = emit
        self.dev = device.current()
        self.config = self.dev.stock_firmware
        self.keep = tuple(self.config.get("keep", ("vendor", "system")))
        self.work = STORE + "/work"

    # identity

    def region(self):
        """The sales region (CSC) Samsung wrote to EFS, else the product code's tail."""
        for label in ("sec_efs", "efs"):
            dev = "/dev/disk/by-partlabel/" + label
            if not os.path.exists(dev):
                continue
            with tempfile.TemporaryDirectory(prefix="gc-efs-") as mnt:
                if subprocess.run(["mount", "-t", "ext4", "-o", "ro,noload,nodev,nosuid,noexec", dev, mnt],
                                  capture_output=True).returncode:
                    continue
                try:
                    with open(mnt + "/imei/mps_code.dat", "rb") as f:
                        code = f.read().split(b"\0")[0].decode("ascii", "replace").strip()
                except OSError:
                    code = ""
                finally:
                    subprocess.run(["umount", mnt], capture_output=True)
            if len(code) == 3 and code.isalnum():
                return code.upper()
        try:
            with open(PRODUCT_CODE_FILE) as f:
                code = f.read().strip()
            if len(code) > 3:
                return code[-3:].upper()
        except OSError:
            pass
        raise RuntimeError(_("The device's sales region is unknown"))

    # steps

    def auth_param(self, fus):
        path = STORE + "/auth_param.dat"
        try:
            with open(path, "rb") as f:
                data = f.read()
            if hashlib.sha256(data).hexdigest() == fus.AUTH_PARAM_SHA256:
                return data
        except OSError:
            pass
        data = fus.fetch_auth_param()
        with open(path + ".new", "wb") as f:
            f.write(data)
        os.replace(path + ".new", path)
        return data

    def fetch(self, force=False):
        from . import stock_fus as fus
        os.makedirs(STORE, mode=0o755, exist_ok=True)
        self.emit(stage="check")
        model, region = self.dev.model, self.region()
        version = fus.latest_version(model, region)
        current = status()
        if current and not force and current.get("version") == version and current.get("model") == model:
            self.emit(stage="check", message=_("Already the newest: {version}").format(version=version.split("/")[0]))
            self.hooks()
            self.emit(stage="done", version=version)
            return
        client = fus.Client(self.auth_param(fus))
        client.connect()
        info = client.inform(version, model, region)
        self.emit(stage="check", message=f"{model} {region} {version.split('/')[0]}")
        os.makedirs(self.work, exist_ok=True)
        archive = self.download(client, info, region)
        self.extract(archive)
        self.install(version, region, info["name"])
        self.hooks()
        self.emit(stage="done", version=version)

    def download(self, client, info, region):
        """The decrypted firmware archive; a stopped download continues where it was."""
        part, state = self.work + "/firmware.zip.part", self.work + "/download.json"
        try:
            with open(state) as f:
                same = json.load(f).get("name") == info["name"]
        except (OSError, ValueError):
            same = False
        if not same:
            for path in (part, state):
                if os.path.exists(path):
                    os.unlink(path)
            with open(state, "w") as f:
                json.dump({"name": info["name"]}, f)
        start = os.path.getsize(part) if os.path.exists(part) else 0
        start -= start % 16
        total = info["size"]
        free = shutil.disk_usage(STORE).free
        if free < total - start + SPARE:
            raise RuntimeError(_("Not enough free space: {need} GB needed").format(
                need=round((total - start + SPARE) / 1e9)))
        if start < total:
            client.init(info, region)
            with open(part, "r+b" if start else "wb") as out:
                out.truncate(start)
                out.seek(start)
                decrypt = subprocess.Popen(["openssl", "enc", "-d", "-aes-128-ecb", "-nopad", "-K", info["key"]],
                                           stdin=subprocess.PIPE, stdout=out)
                crc, done, last = 0, start, 0.0
                with client.open(info, start) as response:
                    while True:
                        chunk = response.read(CHUNK)
                        if not chunk:
                            break
                        decrypt.stdin.write(chunk)
                        if not start:
                            crc = zlib.crc32(chunk, crc)
                        done += len(chunk)
                        if time.monotonic() - last > 0.5:
                            last = time.monotonic()
                            self.emit(stage="download", completed=done, total=total)
                decrypt.stdin.close()
                if decrypt.wait():
                    raise RuntimeError(_("Decrypting the firmware failed"))
            if done != total:
                raise RuntimeError(_("The download stopped early; start it again to continue"))
            self.emit(stage="download", completed=total, total=total)
            if not start and info["crc"] and crc != info["crc"]:
                os.unlink(part)
                raise RuntimeError(_("The download is damaged; start it again"))
            if start and info["crc"]:
                self.verify(part, info)
        return part

    def verify(self, part, info):
        """A resumed download: encrypt it again for the server's checksum."""
        self.emit(stage="verify")
        encrypt = subprocess.Popen(["openssl", "enc", "-e", "-aes-128-ecb", "-nopad", "-K", info["key"],
                                    "-in", part], stdout=subprocess.PIPE)
        crc = 0
        for chunk in iter(lambda: encrypt.stdout.read(CHUNK), b""):
            crc = zlib.crc32(chunk, crc)
        if encrypt.wait() or crc != info["crc"]:
            os.unlink(part)
            raise RuntimeError(_("The download is damaged; start it again"))

    def extract(self, archive):
        """vendor, system, ... out of super in the AP tar, streamed.  archive is
        Samsung's whole firmware zip, a zip holding the AP tar, or the AP tar."""
        if zipfile.is_zipfile(archive):
            with zipfile.ZipFile(archive) as z:
                tars = [n for n in z.namelist() if n.endswith((".tar", ".tar.md5"))]
                ap = [n for n in tars if os.path.basename(n).startswith("AP_")] or tars
                if not ap:
                    raise RuntimeError(_("The firmware has no AP part"))
                with z.open(ap[0]) as stream:
                    self._from_tar(stream)
            return
        with open(archive, "rb") as stream:
            self._from_tar(stream)

    def _from_tar(self, stream):
        try:
            with tarfile.open(fileobj=stream, mode="r|") as tar:
                for member in tar:
                    if member.name in ("super.img.lz4", "super.img"):
                        self.unpack_super(tar.extractfile(member), member.name.endswith(".lz4"), member.size)
                        return
        except tarfile.ReadError:
            raise RuntimeError(_("This is not a Samsung firmware file (zip or AP tar)")) from None
        raise RuntimeError(_("The firmware has no super image"))

    def import_file(self, path):
        """A firmware file downloaded by hand (e.g. the AP part from a mirror)."""
        path = os.path.abspath(path)
        if not os.path.isfile(path):
            raise RuntimeError(_("{path} does not exist").format(path=path))
        name = os.path.basename(path)
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                inner = [os.path.basename(n) for n in z.namelist() if os.path.basename(n).startswith("AP_")]
            name = inner[0] if inner else name
        short = self.dev.model.removeprefix("SM-")
        match = re.search(r"AP_(" + re.escape(short) + r"[A-Z0-9]{8,})", name)
        if not match:
            raise RuntimeError(_("This file is not firmware for the {model}").format(model=self.dev.model))
        version = match.group(1)
        os.makedirs(self.work, exist_ok=True)
        self.emit(stage="extract", message=version)
        self.extract(path)
        self.install(version, "", name)
        self.hooks()
        self.emit(stage="done", version=version)

    def install(self, version, region, name):
        images = [part + ".img" for part in self.keep]
        for image in images:
            os.replace(os.path.join(self.work, image), os.path.join(STORE, image))
        with open(INFO + ".new", "w") as f:
            json.dump({"version": version, "model": self.dev.model, "region": region, "file": name,
                       "date": time.strftime("%Y-%m-%d"), "images": images}, f, indent=1)
        os.replace(INFO + ".new", INFO)
        shutil.rmtree(self.work, ignore_errors=True)

    def unpack_super(self, source, compressed, size):
        sink = SuperSink(self.work, self.keep)
        if not compressed:
            feed_sparse(source, sink)
            sink.close()
            return
        lz4 = subprocess.Popen(["lz4", "-dc"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        failure = []

        def pump():
            done, last = 0, 0.0
            try:
                for chunk in iter(lambda: source.read(CHUNK), b""):
                    lz4.stdin.write(chunk)
                    done += len(chunk)
                    if time.monotonic() - last > 0.5:
                        last = time.monotonic()
                        self.emit(stage="extract", completed=done, total=size)
            except Exception as error:  # reported by the main thread
                failure.append(error)
            finally:
                try:
                    lz4.stdin.close()
                except OSError:
                    pass
        thread = threading.Thread(target=pump, daemon=True)
        thread.start()
        try:
            feed_sparse(lz4.stdout, sink)
        finally:
            lz4.stdout.read()
            thread.join()
        if lz4.wait() or failure:
            raise RuntimeError(_("Unpacking super failed") + (f": {failure[0]}" if failure else ""))
        sink.close()

    def hooks(self):
        """The port's own steps that take files from STORE."""
        for hook in self.config.get("after", ()):
            if not os.access(hook, os.X_OK):
                continue
            self.emit(stage="hooks", message=os.path.basename(hook))
            result = subprocess.run([hook], env=dict(os.environ, GALAXY_COMPANION_STOCK=STORE),
                                    capture_output=True, text=True)
            for line in (result.stdout + result.stderr).splitlines()[-5:]:
                self.emit(stage="log", message=line)
            if result.returncode:
                raise RuntimeError(_("{hook} failed").format(hook=os.path.basename(hook)))

    def remove(self):
        for name in os.listdir(STORE) if os.path.isdir(STORE) else ():
            if name in ("auth_param.dat", ".lock"):
                continue
            path = os.path.join(STORE, name)
            shutil.rmtree(path) if os.path.isdir(path) and not os.path.islink(path) else os.unlink(path)
        self.emit(stage="done")


# -- android sparse image -> logical partitions --------------------------------

SPARSE_MAGIC = 0xed26ff3a
HEAD = 1 << 20  # LP geometry and metadata all sit in the first MiB


def read_exact(stream, n):
    data = bytearray()
    while len(data) < n:
        chunk = stream.read(min(n - len(data), CHUNK))
        if not chunk:
            raise RuntimeError(_("The super image ends early"))
        data += chunk
    return bytes(data)


def feed_sparse(stream, sink):
    """Hand a sparse (or raw) image to sink as data and zero/fill ranges."""
    head = stream.read(28)
    magic, = struct.unpack_from("<I", head, 0) if len(head) >= 4 else (0,)
    if magic != SPARSE_MAGIC:
        pos = 0
        data = head
        while data:
            sink.data(pos, data)
            pos += len(data)
            data = stream.read(CHUNK)
        return
    fields = struct.unpack("<IHHHHIIII", head)
    file_header, chunk_header, block, chunks = fields[3], fields[4], fields[5], fields[7]
    read_exact(stream, file_header - 28)
    pos = 0
    for unused in range(chunks):
        kind, unused, count, unused = struct.unpack("<HHII", read_exact(stream, 12))
        read_exact(stream, chunk_header - 12)
        length = count * block
        if kind == 0xcac1:
            left = length
            while left:
                piece = read_exact(stream, min(left, CHUNK))
                sink.data(pos, piece)
                pos += len(piece)
                left -= len(piece)
            continue
        if kind == 0xcac2:
            pattern = read_exact(stream, 4)
            if pattern != b"\0\0\0\0":
                sink.fill(pos, length, pattern)
        elif kind == 0xcac4:
            read_exact(stream, 4)
            continue
        elif kind != 0xcac3:
            raise RuntimeError(f"unknown sparse chunk {kind:#x}")
        pos += length


class SuperSink:
    """Writes the wanted logical partitions of a super image out as files."""

    def __init__(self, work, names):
        self.work, self.names = work, names
        self.head = bytearray()
        self.pieces = None   # [(super start, super end, file, file offset)]
        self.files = {}

    def data(self, pos, data):
        if self.pieces is None and pos < HEAD:
            cut = HEAD - pos
            self.head[len(self.head):pos] = bytes(max(0, pos - len(self.head)))
            self.head[pos:pos + min(cut, len(data))] = data[:cut]
            data, pos = data[cut:], HEAD
            if not data:
                return
        if self.pieces is None:
            self._layout()
        self._write(pos, data)

    def fill(self, pos, length, pattern):
        if self.pieces is None and pos < HEAD:
            part = min(length, HEAD - pos)
            self.data(pos, pattern * (part // 4))
            pos, length = pos + part, length - part
            if not length:
                return
        if self.pieces is None:
            self._layout()
        for start in range(pos, pos + length, CHUNK):
            self._write(start, pattern * (min(CHUNK, pos + length - start) // 4))

    def _write(self, pos, data):
        end = pos + len(data)
        for start, stop, f, offset in self.pieces:
            lo, hi = max(pos, start), min(end, stop)
            if lo < hi:
                f.seek(offset + lo - start)
                f.write(data[lo - pos:hi - pos])

    def _layout(self):
        extents = lp_extents(bytes(self.head))
        self.pieces = []
        for name in self.names:
            found = extents.get(name) or extents.get(name + "_a")
            if not found:
                raise RuntimeError(_("super has no {name} partition").format(name=name))
            f = open(os.path.join(self.work, name + ".img"), "wb")
            self.files[name] = (f, sum(count for count, _ in found) * 512)
            offset = 0
            for count, sector in found:
                self.pieces.append((sector * 512, (sector + count) * 512, f, offset))
                offset += count * 512
        head, self.head = bytes(self.head), None
        self._write(0, head)

    def close(self):
        if self.pieces is None:
            self._layout()
        for f, size in self.files.values():
            f.truncate(size)
            f.close()


def lp_extents(head):
    """{partition: [(sectors, first sector)]} from super's LP metadata."""
    geometry = head[4096:8192]
    if geometry[:4] != b"gDla":
        raise RuntimeError(_("super has no partition table"))
    meta_max, slots = struct.unpack_from("<II", geometry, 40)
    for offset in (4096 * 3 + i * meta_max for i in range(slots)):
        header = head[offset:offset + 256]
        if header[:4] != b"0PLA":
            continue
        header_size, = struct.unpack_from("<I", header, 8)
        tables_size, = struct.unpack_from("<I", header, 44)
        header = head[offset:offset + header_size]
        tables = head[offset + header_size:offset + header_size + tables_size]
        p_off, p_num, p_size = struct.unpack_from("<III", header, 80)
        e_off, e_num, e_size = struct.unpack_from("<III", header, 92)
        result = {}
        for i in range(p_num):
            entry = tables[p_off + i * p_size:p_off + (i + 1) * p_size]
            name = entry[:36].split(b"\0")[0].decode()
            first, count = struct.unpack_from("<IIII", entry, 36)[1:3]
            parts = []
            for j in range(first, first + count):
                sectors, kind, data = struct.unpack_from("<QIQI", tables, e_off + j * e_size)[:3]
                if kind != 0:
                    raise RuntimeError("unexpected LP extent type")
                parts.append((sectors, data))
            if parts:
                result[name] = parts
        return result
    raise RuntimeError(_("super has no partition table"))
