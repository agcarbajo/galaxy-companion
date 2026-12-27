# SPDX-License-Identifier: MIT
"""Samsung's firmware server (FUS): newest version, file details, download.

The protocol follows Bifrost (github.com/zacharee/Bifrost, MIT, Zachary
Wander).  Requests are signed with a white-box AES table from Samsung's Smart
Switch that Bifrost ships as auth_param.dat; it is fetched from Bifrost at a
pinned commit and checked against its hash, never copied into this package.
"""
import hashlib
import re
import struct
import urllib.request
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

FUS = "https://neofussvr.sslcs.cdngc.net/"
CLOUD = "http://cloud-neofussvr.samsungmobile.com/"
VERSIONS = "https://fota-cloud-dn.ospserver.net/firmware/{region}/{model}/version.xml"
AUTH_PARAM_COMMIT = "78cbd05289c018e8c2de847ce70e25580791d2cb"
AUTH_PARAM_URL = ("https://raw.githubusercontent.com/zacharee/Bifrost/" + AUTH_PARAM_COMMIT +
                  "/common/src/commonMain/composeResources/files/auth_param.dat")
AUTH_PARAM_SHA256 = "6f969176bbe3eca193b51509313ca45d32366cf1825a907f04fde5b64d3f35b4"
USER_AGENT = "SMART 2.0"
SHIFT = (0, 5, 10, 15, 4, 9, 14, 3, 8, 13, 2, 7, 12, 1, 6, 11)


class FusError(Exception):
    pass


def fetch_auth_param():
    """Bifrost's copy of the table, checked against the pinned hash."""
    request = urllib.request.Request(AUTH_PARAM_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != AUTH_PARAM_SHA256:
        raise FusError("auth_param.dat does not match the expected hash")
    return data


class WhiteBox:
    """Samsung's table-driven AES: turns the server's nonce into the signature."""

    def __init__(self, data):
        sizes = struct.unpack_from("<14i", data, 0)
        self.block1, self.block2, self.block3 = sizes[3], sizes[5], sizes[11]
        self.table = memoryview(data)[56:]

    def encrypt(self, block):
        t, b1, b12 = self.table, self.block1, self.block1 + self.block2
        state = [0] * 320
        state[:16] = block[:16]
        mixed = [0] * 64
        for rnd in range(9):
            src, nxt, mid = rnd * 32, (rnd + 1) * 32, rnd * 32 + 16
            for i in range(16):
                state[mid + i] = state[src + SHIFT[i]]
            for i in range(4):
                i4, i16 = i << 2, i << 4
                tables = b12 + self.block3 + 6144 * (i + (rnd << 2))
                for k in range(4):
                    box = rnd * 16 + i4 + k
                    source = t[(box << 12) + (state[mid + i4 + k] << 4):][:16]
                    select = t[b12 + (box << 5):][:32]
                    for out in range(4):
                        acc = 0
                        for bit in range(8):
                            sel = select[(out << 3) + bit]
                            index = (sel >> 3) & 0x1f
                            byte = source[index] if index < 16 else 0
                            acc |= ((byte >> (7 - (sel & 7))) & 1) << (7 - bit)
                        mixed[i16 + (k << 2) + out] = acc
                for k in range(4):
                    a1, a2, a3, a4 = (mixed[i16 + k + n] for n in (0, 4, 8, 12))
                    x = t[tables + 1536 * k:][:1536]
                    v6 = ((16 * x[(a1 & 0xf0) | (a2 >> 4)]) ^ x[256 + (((a1 & 0xf) << 4) | (a2 & 0xf))]) & 0xff
                    v7 = ((16 * x[512 + ((a3 & 0xf0) | (a4 >> 4))]) ^ x[768 + (((a3 & 0xf) << 4) | (a4 & 0xf))]) & 0xff
                    state[nxt + i4 + k] = ((16 * x[1024 + ((v6 & 0xf0) | (v7 >> 4))]) ^
                                           x[1280 + (((v6 & 0xf) << 4) | (v7 & 0xf))]) & 0xff
        return bytes(t[b1 + (i << 8) + state[SHIFT[i] + 288]] for i in range(16))


def logic_check(value, nonce):
    return "" if len(value) < 16 else "".join(value[ord(c) & 0xf] for c in nonce)


def latest_version(model, region):
    """PDA/CSC/modem/PDA of the newest firmware; Wi-Fi models list no modem."""
    request = urllib.request.Request(VERSIONS.format(region=region, model=model),
                                     headers={"User-Agent": "Kiss2.0_FUS"})
    with urllib.request.urlopen(request, timeout=30) as response:
        text = ET.fromstring(response.read()).findtext("firmware/version/latest")
    if not text or not text.strip():
        raise FusError(f"Samsung lists no firmware for {model} in {region}")
    parts = text.strip().split("/")
    if len(parts) == 3:
        parts.append(parts[0])
    if parts[2] == "":
        parts[2] = parts[0]
    return "/".join(parts)


def _data(name, value):
    return f"<{name}><Data>{escape(value)}</Data></{name}>"


def _header():
    return "<FUSHdr><ProtoVer>1</ProtoVer><SessionID>0</SessionID><MsgID>1</MsgID></FUSHdr>"


class Client:
    def __init__(self, auth_param):
        self.box = WhiteBox(auth_param)
        self.nonce = self.signature = self.session = ""

    def authorization(self):
        return f'FUS nonce="{self.nonce}", signature="{self.signature}", nc="", type="", realm=""'

    def _post(self, what, body=""):
        request = urllib.request.Request(FUS + what, data=body.encode(), method="POST", headers={
            "Authorization": self.authorization(), "User-Agent": USER_AGENT,
            "Cookie": f"JSESSIONID={self.session};SESSION={self.session}"})
        with urllib.request.urlopen(request, timeout=60) as response:
            text = response.read().decode("utf-8", "replace")
            nonce = response.headers.get("NONCE")
            if nonce:
                self.nonce = nonce
                self.signature = self.box.encrypt(nonce[:16].ljust(16, "0").encode()).hex()
            for cookie in response.headers.get_all("Set-Cookie") or ():
                match = re.match(r"\s*(?:JSESSIONID|SESSION)=([^;]*)", cookie)
                if match:
                    self.session = match.group(1)
        return text

    def _status(self, text, what):
        xml = ET.fromstring(text)
        status = xml.findtext("FUSBody/Results/Status")
        if status not in ("200", "S00"):
            raise FusError(f"Samsung's server refused the {what} (status {status})")
        return xml

    def connect(self):
        self._post("NF_SmartDownloadGenerateNonce.do")
        if not self.nonce:
            raise FusError("Samsung's server sent no session")

    def inform(self, version, model, region):
        """Name, path, size and decryption key of a firmware file."""
        body = ("<FUSMsg>" + _header() + "<FUSBody><Put><CmdID>1</CmdID>" +
                _data("REQUEST_TYPE", "2") + _data("BINARY_SW_VERSION", version) +
                _data("DEVICE_SN_NUMBER", "") + _data("BINARY_LOCAL_CODE", region) +
                _data("BINARY_MODEL_NAME", model) + _data("ACCESS_MODE", "1") +
                _data("BINARY_NATURE", "1") + _data("LOGIC_CHECK", logic_check(version, self.nonce)) +
                "<CLIENT_LANGUAGE><Type>String</Type><Type>ISO 3166-1-alpha-3</Type><Data>1033</Data>"
                "</CLIENT_LANGUAGE></Put><Get><CmdID>2</CmdID><BINARY_SW_VERSION/></Get></FUSBody></FUSMsg>")
        xml = self._status(self._post("NF_SmartDownloadBinaryInform.do", body), "firmware request")

        def put(key):
            return xml.findtext(f"FUSBody/Put/{key}/Data")
        logic = put("LOGIC_VALUE_FACTORY") or put("LOGIC_VALUE_HOME")
        served = (xml.findtext("FUSBody/Results/LATEST_FW_VERSION/Data") or
                  xml.findtext("FUSBody/Results/BINARY_SW_VERSION/Data") or version)
        name, path, size = put("BINARY_NAME"), put("MODEL_PATH"), put("BINARY_BYTE_SIZE")
        if not (name and path and size and logic):
            raise FusError("Samsung's server has no file for this firmware")
        if not name.endswith(".enc4"):
            raise FusError(f"unsupported firmware encryption: {name}")
        return {"name": name, "path": path, "size": int(size), "crc": int(put("BINARY_CRC") or 0),
                "version": put("BINARY_SW_VERSION") or version, "model_type": put("DEVICE_MODEL_TYPE") or "",
                "key": hashlib.md5(logic_check(served, logic).encode()).hexdigest()}

    def init(self, info, region):
        name = info["name"]
        body = ("<FUSMsg>" + _header() + "<FUSBody><Put>" + _data("BINARY_NAME", name) +
                _data("BINARY_SW_VERSION", info["version"]) + _data("DEVICE_LOCAL_CODE", region) +
                (_data("DEVICE_MODEL_TYPE", info["model_type"]) if info["model_type"] else "") +
                _data("LOGIC_CHECK", logic_check(name[-25:-9], self.nonce)) + "</Put></FUSBody></FUSMsg>")
        self._status(self._post("NF_SmartDownloadBinaryInitForMass.do", body), "download")

    def open(self, info, start=0):
        headers = {"Authorization": self.authorization(), "User-Agent": USER_AGENT}
        if start:
            headers["Range"] = f"bytes={start}-"
        url = CLOUD + "NF_SmartDownloadBinaryForMass.do?file=" + info["path"] + info["name"]
        response = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60)
        if start and response.status != 206:
            response.close()
            raise FusError("the server cannot resume this download")
        return response
