"""List and extract downloaded course documents without changing the originals."""
import os
from pathlib import Path
import posixpath
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from pypdf import PdfReader
from pypdf.errors import PyPdfError


SUPPORTED = {"txt", "md", "pdf", "docx", "pptx"}
PAGE_FORMATS = {"ppt", "pptx", "pdf"}
WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DRAWING = "http://schemas.openxmlformats.org/drawingml/2006/main"
PRESENTATION = "http://schemas.openxmlformats.org/presentationml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def file_stamp(stat):
    return f"{stat.st_dev}/{stat.st_ino}/{stat.st_size}/{stat.st_mtime_ns}/{stat.st_ctime_ns}"


def list_materials(output_dir: Path, *, omit_folders=(), with_stamp=False, with_file_details=False, formats=SUPPORTED) -> dict:
    root = Path(output_dir).resolve()
    files = []
    directories = []
    for directory, folders, names in os.walk(root):
        parent = Path(directory)
        folders[:] = [name for name in folders if name.casefold() not in omit_folders
            and not (parent / name).is_symlink() and not (parent / name).is_junction()]
        directories.extend((parent / name).relative_to(root).as_posix() for name in folders)
        for name in names:
            path = parent / name
            if name == ".unitflow-sync.lock" or path.match(".*.*.part") or path.match(".unitflow-layout-*.tmp"):
                continue
            resolved = path.resolve()
            if (not resolved.is_relative_to(root) or not path.is_file()
                    or any(part.casefold() in omit_folders for part in resolved.relative_to(root).parts)):
                continue
            relative = path.relative_to(root)
            extension = path.suffix.lower().lstrip(".")
            try:
                stat = path.stat()
            except OSError:
                continue  # A download may have been renamed during directory enumeration.
            files.append({"relativePath": relative.as_posix(), "name": path.name,
                "courseName": relative.parts[0] if len(relative.parts) > 1 else "未分类",
                "size": stat.st_size, "format": extension, "supported": extension in formats})
            if with_file_details:
                files[-1]["modifiedMs"] = stat.st_mtime_ns // 1_000_000
            if with_stamp:
                files[-1]["stamp"] = file_stamp(stat)
    return {"root": str(root), "files": sorted(files, key=lambda item: item["relativePath"].casefold()),
        "directories": sorted(directories, key=str.casefold)}


def read_material(output_dir: Path, relative_path: str) -> dict:
    path = _material_path(output_dir, relative_path)
    extension = path.suffix.lower().lstrip(".")
    if extension not in SUPPORTED:
        raise ValueError("暂不支持分析此格式，请选择 TXT、Markdown、PDF、DOCX 或 PPTX。")
    try:
        if extension in {"txt", "md"}:
            data = path.read_bytes()
            encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
            text = data.decode(encoding)
        elif extension == "pdf":
            with path.open("rb") as stream:
                reader = PdfReader(stream, strict=True)
                if reader.is_encrypted:
                    raise ValueError("PDF 已加密，请先解除密码保护后再导入。")
                text = "\n\n".join((page.extract_text() or "").strip() for page in reader.pages)
        elif extension == "docx":
            with ZipFile(path) as archive:
                document = ET.fromstring(archive.read("word/document.xml"))
                text = _paragraphs(document, WORD)
        else:
            text = _presentation_text(path)
    except (OSError, UnicodeError, BadZipFile, ET.ParseError, KeyError, PyPdfError):
        raise ValueError("无法读取该资料，请检查文件是否完整，文本文件需使用 UTF-8 或 UTF-16 编码。") from None
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        if extension == "pdf":
            raise ValueError("PDF 没有可提取文字，可能是扫描件；请先进行 OCR 文字识别后再导入。")
        raise ValueError("该资料没有可提取文字，请选择包含文字的文件。")
    return {"title": path.name, "origin": str(path), "text": text}


def _material_path(output_dir: Path, relative_path: str) -> Path:
    root = Path(output_dir).resolve()
    relative = Path(relative_path)
    if not relative_path or relative.anchor or ".." in relative.parts:
        raise ValueError("只能读取当前资料目录内的文件。")
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError("只能读取当前资料目录内的文件，不能使用指向外部的链接。")
    if not path.is_file():
        raise ValueError("资料文件不存在，请刷新资料列表。")
    return path


def _paragraphs(document: ET.Element, namespace: str) -> str:
    paragraphs = []
    for paragraph in document.iter(f"{{{namespace}}}p"):
        parts = []
        for element in paragraph.iter():
            if element.tag == f"{{{namespace}}}t":
                parts.append(element.text or "")
            elif element.tag == f"{{{namespace}}}tab":
                parts.append("\t")
            elif element.tag in {f"{{{namespace}}}br", f"{{{namespace}}}cr"}:
                parts.append("\n")
        paragraphs.append("".join(parts))
    return "\n".join(paragraphs)


def _presentation_text(path: Path) -> str:
    with ZipFile(path) as archive:
        presentation = ET.fromstring(archive.read("ppt/presentation.xml"))
        relationships = ET.fromstring(archive.read("ppt/_rels/presentation.xml.rels"))
        targets = {item.attrib["Id"]: item for item in relationships}
        slides = []
        for slide in presentation.findall(f"{{{PRESENTATION}}}sldIdLst/{{{PRESENTATION}}}sldId"):
            relation = targets[slide.attrib[f"{{{REL}}}id"]]
            if relation.get("TargetMode") == "External":
                raise ValueError("演示文稿包含外部幻灯片链接，请先保存为完整的本地 PPTX。")
            target = relation.attrib["Target"]
            member = posixpath.normpath(posixpath.join("ppt", target)) if not target.startswith("/") else target.lstrip("/")
            slides.append(_paragraphs(ET.fromstring(archive.read(member)), DRAWING))
        return "\n\n".join(slides)
