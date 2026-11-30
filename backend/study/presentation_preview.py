"""Convert a self-contained local slideshow using the installed Windows PowerPoint."""
import base64
import binascii
import hashlib
import io
import os
from pathlib import Path
import posixpath
import re
import struct
import subprocess
from xml.etree import ElementTree as ET
from urllib.parse import unquote
from zipfile import BadZipFile, ZipFile

import olefile

from .library import MAX_ARCHIVE_BYTES, MAX_XML_BYTES


_ACTIVE = "这份演示文稿包含外部资源或活动对象，请在本机将它导出为 PDF 后阅读原页。"
_INVALID = "无法读取演示文稿，它可能受保护或已损坏。请在本机导出 PDF 后再试。"
_HYPERLINK = {
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
    "http://purl.oclc.org/ooxml/officeDocument/relationships/hyperlink",
}
_RASTER = re.compile(r"data:image/(?:png|jpeg|gif|bmp|webp);base64,[A-Za-z0-9+/=\s]+", re.I)
_CSS_URL = re.compile(r"""url\(\s*(?:"([^"]*)"|'([^']*)'|([^()'"]*))\s*\)""", re.I)


def convert_presentation(source, data, kind, output):
    if os.name != "nt":
        raise ValueError("此设备需要本机 Windows PowerPoint 转换演示文稿，也可将课件另存为 PDF。")
    if source.suffix.lower() != "." + kind or source.resolve().as_posix().startswith("//"):
        raise ValueError(_INVALID)
    try:
        if kind == "ppt":
            _check_binary_presentation(data)
        else:
            _check_package(data, [MAX_ARCHIVE_BYTES], expected="ppt/presentation.xml")
    except (BadZipFile, KeyError, ET.ParseError, struct.error, OSError, RuntimeError) as error:
        raise ValueError(_INVALID) from error
    environment = {**os.environ, "UNITFLOW_SLIDE_SOURCE": str(source.resolve()),
                   "UNITFLOW_SLIDE_OUTPUT": str(output.resolve()), "UNITFLOW_SLIDE_HASH": hashlib.sha256(data).hexdigest()}
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        result = subprocess.run(
            [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", _EXPORT],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=environment,
            creationflags=subprocess.CREATE_NO_WINDOW, timeout=90, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError("本机 PowerPoint 转换未能完成，请重试或将课件导出为 PDF。") from error
    if result.returncode == 3:
        raise ValueError("本机未能启动 PowerPoint。请安装桌面版 PowerPoint，或将课件导出为 PDF。")
    if result.returncode == 4:
        raise ValueError("原文件已更新，请从课件目录重新打开。")
    if result.returncode == 5:
        raise ValueError("课件受学校或 Office 安全设置保护。请在本机打开并按学校许可导出 PDF。")
    if result.returncode or not output.is_file():
        raise ValueError(_INVALID)


def _check_package(data, budget, *, expected=None):
    # Inspect the relationships before handing the document to Office. Plain clickable
    # hyperlinks are inert during export. Linked images, templates and data are not.
    if not data.startswith(b"PK\x03\x04"):
        raise ValueError(_INVALID)
    with ZipFile(io.BytesIO(data)) as package:
        files = package.infolist()
        names = {item.filename for item in files}
        budget[0] -= sum(item.file_size for item in files)
        if budget[0] < 0 or len(files) > 20000 or len(names) != len(files) or expected and expected not in names:
            raise ValueError(_INVALID)
        for member in files:
            name = member.filename.lower()
            if any(part in name for part in ("vbaproject", "/activex/", "/externallinks/", "connections.xml", "/webextensions/")):
                raise ValueError(_ACTIVE)
            if "/embeddings/" in name and not member.is_dir():
                if not name.endswith(".xlsx") or expected != "ppt/presentation.xml":
                    raise ValueError(_ACTIVE)
                _check_package(package.read(member), budget, expected="xl/workbook.xml")
            elif name.endswith((".rels", ".svg", ".vml", ".xml")):
                if member.file_size > MAX_XML_BYTES:
                    raise ValueError(_INVALID)
                xml = package.read(member)
                markup = xml.replace(b"\0", b"").upper()
                if any(tag in markup for tag in (b"<!DOCTYPE", b"<!ENTITY", b"<?XML-STYLESHEET")):
                    raise ValueError(_ACTIVE)
                tree = ET.fromstring(xml)
                if name.endswith(".rels"):
                    for relation in tree:
                        target = unquote(relation.get("Target", "")).replace("\\", "/").strip()
                        directory = posixpath.dirname(posixpath.dirname(name))
                        location = posixpath.normpath(posixpath.join(directory, target))
                        external = (relation.get("TargetMode", "").lower() == "external" or
                                    re.match(r"^(?:[A-Za-z][\w+.-]*:|//)", target) or
                                    location == ".." or location.startswith("../"))
                        if external and relation.get("Type") not in _HYPERLINK:
                            raise ValueError(_ACTIVE)
                        if relation.get("Type", "").rsplit("/", 1)[-1].lower() in {
                            "vbaproject", "oleobject", "control", "webextension", "attachedtemplate", "externallink"
                        }:
                            raise ValueError(_ACTIVE)
                elif name.endswith((".svg", ".vml")):
                    _check_drawing(tree)
                elif any(element.tag.rsplit("}", 1)[-1].lower() in {
                    "webvideopr", "contentpart", "webpr", "ddelink", "olelink", "externalreference"
                } for element in tree.iter()):
                    raise ValueError(_ACTIVE)


def _drawing_reference(value):
    if value.startswith("#"):
        return True
    if not _RASTER.fullmatch(value):
        return False
    mime, payload = value.lower().split(";", 1)[0], value.split(",", 1)[1]
    try:
        header = base64.b64decode("".join(payload.split())[:24], validate=True)
    except binascii.Error:
        return False
    if mime == "data:image/webp":
        return header.startswith(b"RIFF") and header[8:12] == b"WEBP"
    return header.startswith({"data:image/png": b"\x89PNG\r\n\x1a\n", "data:image/jpeg": b"\xff\xd8\xff",
                              "data:image/bmp": b"BM", "data:image/gif": (b"GIF87a", b"GIF89a")}[mime])


def _check_style(value):
    # SVG paint servers may point at a gradient in the same image. CSS imports,
    # escapes and external url() references would require another resource.
    value = re.sub(r"/\*.*?\*/", "", value, flags=re.S)
    if "\\" in value or re.search(r"(?i)@import|expression\(|image-set\(|behavior\s*:", value):
        raise ValueError(_ACTIVE)
    for match in _CSS_URL.finditer(value):
        if not _drawing_reference(next(item for item in match.groups() if item is not None).strip()):
            raise ValueError(_ACTIVE)
    if re.search(r"(?i)url\s*\(", _CSS_URL.sub("", value)):
        raise ValueError(_ACTIVE)


def _check_drawing(tree):
    for element in tree.iter():
        tag = element.tag.rsplit("}", 1)[-1].lower()
        if tag in {"script", "foreignobject", "set", "animate", "animatemotion", "animatetransform"}:
            raise ValueError(_ACTIVE)
        if tag == "style":
            _check_style("".join(element.itertext()))
        for key, value in element.attrib.items():
            key = key.rsplit("}", 1)[-1].lower()
            if key.startswith("on") or key == "base" or key in {"href", "src"} and not _drawing_reference(value.strip()):
                raise ValueError(_ACTIVE)
            if key not in {"src", "href"}:
                _check_style(value)


def _check_binary_presentation(data):
    budget = [MAX_ARCHIVE_BYTES]
    with olefile.OleFileIO(io.BytesIO(data)) as document:
        streams = document.listdir()
        if not document.exists("PowerPoint Document") or any(
            part.lower() in {"encryptedpackage", "encryptedsummary", "vba", "encryptioninfo"} for path in streams for part in path
        ):
            raise ValueError(_INVALID)
        for path in streams:
            if path[-1] == "PowerPoint Document":
                _check_records(document.openstream(path).read(), budget)


def _check_records(data, budget):
    # MS-PPT record headers and OfficeArt property tables. Refuse embedded OLE,
    # controls, linked media and picture references for binary presentations.
    pending = [(0, len(data))]
    while pending:
        start, end = pending.pop()
        while start < end:
            if start + 8 > end:
                raise ValueError(_INVALID)
            options, kind, size = struct.unpack_from("<HHI", data, start)
            start += 8
            stop = start + size
            if stop > end:
                raise ValueError(_INVALID)
            if kind in {0x0FCC, 0x0FCE, 0x0FD1, 0x0FEE, 0x0FFB, 0x1011} or 0x1004 <= kind <= 0x1010:
                raise ValueError(_ACTIVE)
            if kind in {0xF00B, 0xF121, 0xF122}:
                count = options >> 4
                complex_start = start + 6 * count
                if complex_start > stop:
                    raise ValueError(_INVALID)
                for offset in range(start, start + 6 * count, 6):
                    key, value = struct.unpack_from("<HI", data, offset)
                    # These flags distinguish an embedded image from a filename or URL.
                    if key & 0x3FFF in {0x0106, 0x0111, 0x0188, 0x01C7} and value != 0:
                        raise ValueError(_ACTIVE)
                    if key & 0x8000:
                        if data[complex_start:complex_start + 4] == b"PK\x03\x04":
                            _check_package(data[complex_start:complex_start + value], budget)
                        complex_start += value
            elif data[start:start + 4] == b"PK\x03\x04":
                _check_package(data[start:stop], budget)
            if options & 15 == 15 and size:
                pending.append((start, stop))
            start = stop


# Open at the original location: a temporary byte copy could lose Mark of the Web or
# change Office's Protected View decision. Deny writes/replacement while Office reads.
_EXPORT = r"""
$ErrorActionPreference = 'Stop'
$source = $env:UNITFLOW_SLIDE_SOURCE
$zone = Get-Item -LiteralPath $source -Stream Zone.Identifier -ErrorAction SilentlyContinue
if ($zone -and (Get-Content -LiteralPath $source -Stream Zone.Identifier) -match '^ZoneId=[3-4]') { exit 5 }
$guard = [IO.File]::Open($source, 'Open', 'Read', 'Read')
try {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { $actual = [BitConverter]::ToString($sha.ComputeHash($guard)).Replace('-','') } finally { $sha.Dispose() }
    if ($actual -ne $env:UNITFLOW_SLIDE_HASH) { exit 4 }
    try { $app = New-Object -ComObject PowerPoint.Application } catch { exit 3 }
    $deck = $null
    $security = $app.AutomationSecurity
    $alerts = $app.DisplayAlerts
    try {
        $app.DisplayAlerts = 1
        $app.AutomationSecurity = 3
        # An untitled, hidden, read-only copy leaves an already open presentation alone.
        $deck = $app.Presentations.Open($source, -1, -1, 0)
    } finally {
        $app.AutomationSecurity = $security
        $app.DisplayAlerts = $alerts
    }
    try {
        $count = $deck.Slides.Count
        foreach ($slide in $deck.Slides) {
            if ($slide.SlideShowTransition.Hidden) { $slide.SlideShowTransition.Hidden = 0 }
        }
        $range = $deck.PrintOptions.Ranges.Add(1,$count)
        $deck.ExportAsFixedFormat($env:UNITFLOW_SLIDE_OUTPUT, 2, 2, 0, 1, 1, -1, $range)
    } finally {
        if ($deck) { $deck.Saved = -1; $deck.Close() }
    }
} finally {
    $guard.Dispose()
}
"""
