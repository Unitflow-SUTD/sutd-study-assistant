"""Render edition-pinned course pages to PNG, entirely on the local machine."""
from contextlib import closing
import hashlib
import math
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile, TemporaryDirectory
import threading

import pypdfium2 as pdfium

from .library import MAX_FILE_BYTES
from .presentation_preview import convert_presentation


# PDFium cannot be used concurrently, even on different documents.
_PDFIUM = threading.Lock()
_PREPARE_PDF = threading.Lock()
_PREPARE_SLIDES = threading.Lock()


class OriginalPages:
    def __init__(self, data_dir):
        self.root = Path(data_dir) / "original-pages" / "v1"

    def count(self, path, content_hash, extension):
        document = self._document(path, content_hash, extension)
        with _PDFIUM:
            return _page_count(document)

    def page(self, path, content_hash, extension, number):
        if type(number) is not int or number < 1:
            raise ValueError("请选择有效的原稿页码。")
        document = self._document(path, content_hash, extension)
        image = document.with_name(f"page-{number}.png")
        if image.is_file():
            return image.read_bytes()
        with _PDFIUM:
            if not image.is_file():
                _render(document, number, image)
        return image.read_bytes()

    def _document(self, path, content_hash, extension):
        kind = extension.lower().removeprefix(".")
        if kind not in {"pdf", "pptx", "ppt"} or not re.fullmatch(r"[0-9a-f]{64}", content_hash or ""):
            raise ValueError("这份资料缺少可预览的原稿版本。")
        directory = self.root / kind / content_hash
        document = directory / "document.pdf"
        if document.is_file():
            return document
        with (_PREPARE_PDF if kind == "pdf" else _PREPARE_SLIDES):
            if not document.is_file():
                if path is None:
                    raise ValueError("这个版本还没有原页缓存，请恢复对应的原文件。")
                try:
                    with Path(path).open("rb") as stream:
                        data = stream.read(MAX_FILE_BYTES + 1)
                except OSError as error:
                    raise ValueError("原文件无法访问，请检查课程资料目录。") from error
                if len(data) > MAX_FILE_BYTES or hashlib.sha256(data).hexdigest() != content_hash:
                    raise ValueError("原文件已更新，这个版本尚未缓存。请从课件目录打开新版。")
                directory.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(dir=directory) as temporary:
                    pending = Path(temporary) / "document.pdf"
                    if kind == "pdf":
                        pending.write_bytes(data)
                    else:
                        convert_presentation(Path(path), data, kind, pending)
                    with _PDFIUM:
                        _page_count(pending)
                    os.replace(pending, document)
        return document


def _page_count(document):
    try:
        with pdfium.PdfDocument(document) as pdf:
            if pdfium.raw.FPDF_GetSecurityHandlerRevision(pdf) >= 0:
                raise ValueError("PDF 受密码或权限保护，请在本机按许可导出后再试。")
            if len(pdf) > 0:
                return len(pdf)
    except pdfium.PdfiumError as error:
        raise ValueError("无法读取原稿，请检查 PDF 是否受密码保护或已损坏。") from error
    raise ValueError("原稿没有可显示的页面。")


def _render(document, number, target):
    temporary = None
    try:
        with pdfium.PdfDocument(document) as pdf:
            if number > len(pdf):
                raise ValueError("该页不在这份课件中。")
            with closing(pdf[number - 1]) as page:
                width, height = page.get_size()
                if not all(math.isfinite(value) and value > 0 for value in (width, height)):
                    raise ValueError("这一页的纸张尺寸无效。")
                # Fit the long edge as well as the width so oversized PDF pages stay bounded.
                scale = min(1600 / width, 2200 / height)
                with closing(page.render(scale=scale, draw_annots=True)) as bitmap, bitmap.to_pil() as image:
                    with NamedTemporaryFile(dir=target.parent, delete=False) as output:
                        temporary = Path(output.name)
                        image.save(output, format="PNG", compress_level=4)
        os.replace(temporary, target)
    except pdfium.PdfiumError as error:
        raise ValueError("这一页无法生成预览，请在本机打开原文件。") from error
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
