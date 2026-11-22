"""Convert supported CNIPA template DOCX documents into electronic filing ZIPs."""

import argparse
from collections import Counter
from io import BytesIO
from pathlib import Path
import posixpath
import re
import sys
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile


REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": REL,
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
}
BOOKS = {
    "权利要求书": ("100001", "cn-claims"),
    "说明书": ("100002", "description"),
    "说明书附图": ("100003", "cn-drawings"),
    "说明书摘要": ("100004", "cn-abstract"),
}
HEADINGS = {"技术领域", "背景技术", "发明内容", "附图说明", "具体实施方式"}
PROLOG = (
    '\ufeff<?xml version="1.0" encoding="UTF-8"?>\r\n'
    '<!DOCTYPE cn-application-body SYSTEM "/dtdandxsl/cn-application-body-20080416.dtd"[]>\r\n'
    '<?xml-stylesheet type="text/xsl" href="/dtdandxsl/showxml.xsl"?>\r\n'
)
CLAIM_NUMBER = re.compile(r"^\s*([0-9]+)[.．、]\s*")
DPI = 300


class InvalidDocument(ValueError):
    pass


class UnsupportedDocument(ValueError):
    pass


def qname(name):
    prefix, local = name.split(":")
    return f"{{{NS[prefix]}}}{local}"


def plain(parts):
    if all(isinstance(part, str) for part in parts):
        return "".join(parts)
    return None


def append_parts(element, parts):
    for part in parts:
        if isinstance(part, str):
            if len(element):
                element[-1].tail = (element[-1].tail or "") + part
            else:
                element.text = (element.text or "") + part
        else:
            element.append(part)


def math_tex(node):
    """Translate the supported OMML subset without treating source text as TeX."""
    tag = node.tag.removeprefix(f"{{{NS['m']}}}")
    if tag in {"oMathPara", "oMath", "num", "den", "e", "sub"}:
        children = list(node)
        if tag == "oMathPara":
            children = [child for child in children if child.tag != qname("m:oMathParaPr")]
            if [child.tag for child in children] != [qname("m:oMath")]:
                raise UnsupportedDocument("公式段落必须包含一个原生公式")
        result = "".join(math_tex(child) for child in children)
        if result.strip():
            return result
    elif tag == "r":
        children = [child for child in node if child.tag != qname("w:rPr")]
        if children and all(child.tag == qname("m:t") for child in children):
            value = "".join(child.text or "" for child in children)
            if re.fullmatch(r"[A-Za-z0-9Α-Ωα-ω +−=*/.,():\[\]<>-]+", value):
                return value
            raise UnsupportedDocument(f"公式包含超出支持范围的符号 {value!r}")
    elif tag == "f":
        children = list(node)
        if children and children[0].tag == qname("m:fPr"):
            properties = children.pop(0)
            kind = properties.find("m:type", NS)
            if kind is not None and kind.get(qname("m:val")) != "bar":
                raise UnsupportedDocument("公式分式不是水平分数线样式")
            if any(child.tag not in {qname("m:type"), qname("m:ctrlPr")} for child in properties):
                raise UnsupportedDocument("公式分式含有未支持的属性")
        if [child.tag for child in children] == [qname("m:num"), qname("m:den")]:
            return r"\frac{%s}{%s}" % tuple(map(math_tex, children))
    elif tag == "sSub":
        children = list(node)
        if children and children[0].tag == qname("m:sSubPr"):
            properties = children.pop(0)
            if any(child.tag != qname("m:ctrlPr") for child in properties):
                raise UnsupportedDocument("公式下标含有未支持的属性")
        if [child.tag for child in children] == [qname("m:e"), qname("m:sub")]:
            return "{%s}_{%s}" % tuple(map(math_tex, children))
    raise UnsupportedDocument(f"公式结构超出支持范围 {tag}")


class Document:
    def __init__(self, archive):
        self.archive = archive
        self.location = "DOCX"
        self.files = {}
        self.relationships = {}
        relationships = self.xml("word/_rels/document.xml.rels")
        if relationships.tag != f"{{{PKG}}}Relationships":
            raise InvalidDocument("无法识别 DOCX 主文档的关系文件")
        for relationship in relationships:
            key = relationship.get("Id")
            if not key or key in self.relationships:
                raise InvalidDocument("DOCX 主文档的关系 ID 缺失或重复")
            self.relationships[key] = relationship

    def read(self, path):
        try:
            return self.archive.read(path)
        except (KeyError, OSError, BadZipFile, RuntimeError, NotImplementedError) as exc:
            raise InvalidDocument(f"{self.location} 无法读取包内资源 {path}") from exc

    def xml(self, path):
        try:
            return ET.fromstring(self.read(path))
        except ET.ParseError as exc:
            raise InvalidDocument(f"{self.location} XML 损坏 {path} ({exc})") from exc

    def target(self, key, kind):
        relationship = self.relationships.get(key)
        if relationship is None or relationship.get("Type") != f"{REL}/{kind}":
            raise InvalidDocument(f"{self.location} 缺少有效的 {kind} 关系 {key}")
        target = relationship.get("Target", "")
        uri = urlsplit(target)
        if relationship.get("TargetMode", "Internal") != "Internal" or uri.scheme or uri.netloc:
            raise UnsupportedDocument(f"{self.location} 使用了外部 {kind} 关系 {key}")
        path = unquote(uri.path)
        if not path or "\\" in path or "\0" in path or uri.query or uri.fragment:
            raise InvalidDocument(f"{self.location} 包内资源路径无效 {target}")
        path = posixpath.normpath(path.lstrip("/") if path.startswith("/") else f"word/{path}")
        if path == ".." or path.startswith("../"):
            raise InvalidDocument(f"{self.location} 资源路径超出 DOCX {target}")
        return path

    def sections(self):
        body = self.xml("word/document.xml").find("w:body", NS)
        if body is None:
            raise InvalidDocument("DOCX 缺少主文档正文")
        blocks = []
        for index, node in enumerate(body, 1):
            if node.tag == qname("w:sectPr"):
                section = node
            else:
                blocks.append((index, node))
                section = node.find("w:pPr/w:sectPr", NS)
            if section is None:
                continue
            self.location = f"正文块 {index} 的分节"
            header_ref = section.find("w:headerReference[@w:type='default']", NS)
            if header_ref is None:
                raise UnsupportedDocument(f"{self.location} 缺少模板默认页眉")
            header = self.xml(self.target(header_ref.get(qname("r:id")), "header"))
            name = "".join(node.text or "" for node in header.iter(qname("w:t"))).strip()
            if name not in BOOKS and name != "摘要附图":
                raise UnsupportedDocument(f"{self.location} 无法识别页眉 {name!r}")
            yield name, blocks
            blocks = []
        if blocks:
            raise InvalidDocument("DOCX 结尾缺少正文分节属性")

    def paragraph(self, paragraph, *, maths=None, drawing=False):
        parts = []
        for node in paragraph:
            if node.tag == qname("w:pPr"):
                if node.find("w:numPr", NS) is not None:
                    raise UnsupportedDocument(f"{self.location} 使用了 Word 自动编号")
                if node.find("w:pPrChange", NS) is not None:
                    raise UnsupportedDocument(f"{self.location} 含有未处理的段落修订")
            elif node.tag == qname("w:r"):
                properties = node.find("w:rPr", NS)
                script = None
                if properties is not None:
                    if any(properties.find(f"w:{tag}", NS) is not None for tag in (
                        "rPrChange", "vanish", "webHidden", "position", "strike", "dstrike",
                    )):
                        raise UnsupportedDocument(f"{self.location} 含有隐藏、偏移、删除线或修订文字")
                    alignment = properties.find("w:vertAlign", NS)
                    if alignment is not None:
                        value = alignment.get(qname("w:val"))
                        if value not in {"subscript", "superscript", "baseline"}:
                            raise InvalidDocument(f"{self.location} 上下标属性无效")
                        script = {"subscript": "sub", "superscript": "sup", "baseline": None}[value]
                for child in node:
                    if child.tag == qname("w:rPr"):
                        continue
                    if child.tag in {qname("w:t"), qname("w:tab"), qname("w:noBreakHyphen")}:
                        value = {qname("w:tab"): "\t", qname("w:noBreakHyphen"): "‑"}.get(
                            child.tag, child.text or ""
                        )
                        if script:
                            part = ET.Element(script)
                            part.text = value
                            parts.append(part)
                        else:
                            parts.append(value)
                    elif child.tag == qname("w:cr") or (
                        child.tag == qname("w:br") and child.get(qname("w:type"), "textWrapping") == "textWrapping"
                    ):
                        parts.append(ET.Element("br"))
                    elif child.tag == qname("w:lastRenderedPageBreak"):
                        continue
                    elif child.tag == qname("w:drawing") and drawing:
                        parts.append(child)
                    else:
                        raise UnsupportedDocument(f"{self.location} 不支持 {child.tag.rsplit('}', 1)[-1]} 对象")
            elif node.tag in {qname("m:oMath"), qname("m:oMathPara")} and maths is not None:
                parts.append(maths(node))
            elif node.tag not in {qname("w:bookmarkStart"), qname("w:bookmarkEnd"), qname("w:proofErr")}:
                raise UnsupportedDocument(f"{self.location} 不支持 {node.tag.rsplit('}', 1)[-1]} 对象")
        return parts

    def table(self, table, index):
        if any(table.find(f".//w:{tag}", NS) is not None for tag in (
            "gridSpan", "vMerge", "hMerge", "gridBefore", "gridAfter", "tblpPr", "tblPrChange",
            "trPrChange", "tcPrChange", "cellIns", "cellDel", "cellMerge",
        )):
            raise UnsupportedDocument(f"{self.location} 表格包含合并、省略、浮动或有修订的单元格")
        if any(node.tag not in {qname("w:tblPr"), qname("w:tblGrid"), qname("w:tr")} for node in table):
            raise UnsupportedDocument(f"{self.location} 表格含有未支持的结构")
        rows = table.findall("w:tr", NS)
        grid = table.findall("w:tblGrid/w:gridCol", NS)
        if not rows or not grid:
            raise InvalidDocument(f"{self.location} 表格缺少行或列")
        widths = [int(col.get(qname("w:w"), "0")) for col in grid]
        if any(width <= 0 for width in widths):
            raise UnsupportedDocument(f"{self.location} 表格列宽不明确")
        tables = ET.Element("tables", id=f"tabl{index:04}", num=f"{index:04}")
        tgroup = ET.SubElement(ET.SubElement(tables, "table"), "tgroup", cols=str(len(grid)))
        total_width = sum(widths)
        for column, width in enumerate(widths, 1):
            ET.SubElement(tgroup, "colspec", colname=f"c{column:03}", colwidth=f"{width / total_width:.1%}")
        tbody = ET.SubElement(tgroup, "tbody")
        for row in rows:
            cells = [node for node in row if node.tag not in {qname("w:trPr"), qname("w:tblPrEx")}]
            if len(cells) != len(grid) or any(cell.tag != qname("w:tc") for cell in cells):
                raise UnsupportedDocument(f"{self.location} 表格不是普通矩形行列")
            out_row = ET.SubElement(tbody, "row")
            for cell in cells:
                entry = ET.SubElement(out_row, "entry", morerows="1")
                for node in cell:
                    if node.tag == qname("w:tcPr"):
                        continue
                    if node.tag != qname("w:p"):
                        raise UnsupportedDocument(f"{self.location} 表格含有未支持的单元格对象")
                    append_parts(entry, self.paragraph(node))
                    ET.SubElement(entry, "br")
        return tables

    def image(self, code, index, image, millimetres, *, inline):
        filename = f"{code}_{index}.jpg"
        output = BytesIO()
        image.save(output, "JPEG", dpi=(DPI, DPI), quality=95, subsampling=0)
        self.files[f"{code}/{filename}"] = output.getvalue()
        width, height = (str(max(1, int(value))) for value in millimetres)
        return ET.Element(
            "img", id=f"{'if' if inline else 'idf'}{index:04}", file=filename, wi=width, he=height,
            top="0", left="0", orientation="portrait", inline="yes" if inline else "no",
            **{"img-content": "drawing", "img-format": "jpg"},
        )

    def equation(self, node, code, index):
        try:
            tex = math_tex(node)
            from matplotlib.font_manager import FontProperties
            from matplotlib.mathtext import math_to_image
            from PIL import Image, ImageOps
        except (UnsupportedDocument, ImportError) as exc:
            raise UnsupportedDocument(f"{self.location} 公式转换失败 ({exc})") from exc
        output = BytesIO()
        try:
            math_to_image("$" + tex + "$", output, prop=FontProperties(size=12), dpi=DPI, format="png")
        except ValueError as exc:
            raise UnsupportedDocument(f"{self.location} 无法渲染原生公式 ({exc})") from exc
        with Image.open(output) as rendered:
            maths = ET.Element("maths", id=f"math{index:04}", num=f"{index:04}")
            image = ImageOps.expand(rendered.convert("RGB"), border=round(DPI / 25.4), fill="white")
            size = [pixels / DPI * 25.4 for pixels in image.size]
            maths.append(self.image(code, index, image, size, inline=False))
        return maths

    def figure(self, node, code, index, label):
        path = "wp:inline/a:graphic/a:graphicData/pic:pic"
        picture = node.find(path, NS)
        if len(node) != 1 or picture is None or len(node.findall(path, NS)) != 1:
            raise UnsupportedDocument(f"{self.location} 附图需要单个嵌入位图，浮动图形和绘图对象需另行转换")
        fill = picture.find("pic:blipFill", NS)
        blip = fill.find("a:blip", NS) if fill is not None else None
        if blip is not None and blip.get(qname("r:link")):
            raise UnsupportedDocument(f"{self.location} 附图链接到外部图件")
        if blip is None or not blip.get(qname("r:embed")):
            raise InvalidDocument(f"{self.location} 位图缺少嵌入关系")
        properties = picture.find("pic:spPr", NS)
        transform = properties.find("a:xfrm", NS) if properties is not None else None
        geometry = properties.find("a:prstGeom", NS) if properties is not None else None
        crop = fill.find("a:srcRect", NS)
        stretch = fill.find("a:stretch/a:fillRect", NS)
        if (
            (transform is not None and any(value not in {"0", "false"} for value in transform.attrib.values()))
            or (crop is not None and any(value != "0" for value in crop.attrib.values()))
            or (stretch is None or any(value != "0" for value in stretch.attrib.values()))
            or geometry is None or geometry.get("prst") != "rect"
            or any(child.tag not in {qname("a:xfrm"), qname("a:prstGeom")} for child in properties)
            or len(blip)
        ):
            raise UnsupportedDocument(f"{self.location} 附图包含裁切、旋转或其他未支持的图形处理")
        extent = node.find("wp:inline/wp:extent", NS)
        if extent is None:
            raise InvalidDocument(f"{self.location} 位图缺少显示尺寸")
        size = [int(extent.get(axis, "0")) / 36000 for axis in ("cx", "cy")]
        if not all(0 < mm <= 420 for mm in size):
            raise UnsupportedDocument(f"{self.location} 附图尺寸超出支持范围 {size} mm")
        data = self.read(self.target(blip.get(qname("r:embed")), "image"))
        try:
            from PIL import Image, ImageOps
        except ImportError as exc:
            raise UnsupportedDocument(f"{self.location} 位图转换需要 Pillow ({exc})") from exc
        try:
            with Image.open(BytesIO(data)) as source:
                if source.format not in {"PNG", "JPEG"}:
                    raise UnsupportedDocument(f"{self.location} 位图格式超出支持范围 {source.format}")
                if getattr(source, "is_animated", False):
                    raise UnsupportedDocument(f"{self.location} 位图包含多帧内容")
                raster = ImageOps.exif_transpose(source).convert("RGBA")
        except (OSError, Image.DecompressionBombError) as exc:
            raise InvalidDocument(f"{self.location} 无法读取 PNG 或 JPEG 位图 ({exc})") from exc
        pixels = tuple(max(1, round(mm / 25.4 * DPI)) for mm in size)
        raster = raster.resize(pixels, Image.Resampling.LANCZOS)
        white = Image.new("RGB", pixels, "white")
        white.paste(raster, mask=raster.getchannel("A"))
        result = ET.Element("figure", id=f"f{index:04}", num=f"{index:04}", **{"figure-labels": label})
        result.append(self.image(code, index, white, size, inline=True))
        return result

    def book(self, name, blocks, content, code):
        counts = Counter()
        pending_figure = None

        def add_formula(node):
            counts["maths"] += 1
            return self.equation(node, code, counts["maths"])

        def add_paragraph(parts):
            counts["p"] += 1
            number = f"{counts['p']:04}"
            append_parts(ET.SubElement(content, "p", id=f"p{number}", num=number, Italic="1"), parts)

        for index, node in blocks:
            self.location = f"{name}正文块 {index}"
            if node.tag == qname("w:tbl") and name == "说明书" and len(content):
                counts["table"] += 1
                add_paragraph([self.table(node, counts["table"])])
                continue
            if node.tag != qname("w:p"):
                raise UnsupportedDocument(f"{self.location} 不是受支持的段落或普通说明书表格")
            parts = self.paragraph(
                node, maths=add_formula if name == "说明书" and len(content) else None,
                drawing=name == "说明书附图",
            )
            text = plain(parts)
            if text is not None and not text.strip():
                continue
            if name == "权利要求书":
                claim_text = ET.Element("claim-text")
                append_parts(claim_text, parts)
                match = CLAIM_NUMBER.match(claim_text.text or "")
                if match is None or match[1] != str(len(content) + 1):
                    raise UnsupportedDocument(f"{self.location} 需要顺序编号且每项单独成段的权利要求")
                claim_text.text = claim_text.text[match.end():]
                if not "".join(claim_text.itertext()).strip():
                    raise InvalidDocument(f"{self.location} 权利要求正文为空")
                claim = ET.SubElement(content, "claim", id=f"cl{int(match[1]):03}", num=match[1])
                claim.append(claim_text)
            elif name == "说明书" and not len(content):
                if not any(part.strip() if isinstance(part, str) else "".join(part.itertext()) for part in parts):
                    raise InvalidDocument(f"{self.location} 缺少发明名称")
                append_parts(ET.SubElement(content, "invention-title"), parts)
            elif name == "说明书" and text is not None and text.strip() in HEADINGS:
                counts["heading"] += 1
                heading = ET.SubElement(content, "heading", id=f"h{counts['heading']:04}", level="2")
                heading.text = text.strip()
            elif name == "说明书附图":
                objects = [part for part in parts if not isinstance(part, str)]
                if pending_figure is None and len(objects) == 1 and objects[0].tag == qname("w:drawing") and all(
                    not part.strip() for part in parts if isinstance(part, str)
                ):
                    pending_figure = (objects[0], self.location)
                elif pending_figure is not None and text is not None and re.fullmatch(r"图\s*[1-9][0-9]*", text.strip()):
                    drawing, self.location = pending_figure
                    content.append(self.figure(drawing, code, len(content) + 1, text.strip()))
                    pending_figure = None
                else:
                    raise UnsupportedDocument(f"{self.location} 附图需要独立的嵌入图片段及紧随其后的图号段")
            else:
                add_paragraph(parts)
        if pending_figure is not None:
            raise UnsupportedDocument(f"{pending_figure[1]} 附图缺少图号")
        if name == "说明书" and not counts["p"]:
            raise InvalidDocument("说明书缺少正文")

    def package(self):
        seen = set()
        for name, blocks in self.sections():
            if name == "摘要附图":
                for index, node in blocks:
                    self.location = f"摘要附图正文块 {index}"
                    if node.tag != qname("w:p"):
                        raise UnsupportedDocument(f"{self.location} 需要在请求书中指定现有说明书附图")
                    text = plain(self.paragraph(node))
                    if text is None or text.strip():
                        raise UnsupportedDocument(f"{self.location} 需要在请求书中指定现有说明书附图")
                continue
            code, tag = BOOKS[name]
            root = ET.Element("cn-application-body", lang="zh", country="CN")
            content = ET.SubElement(root, tag)
            self.book(name, blocks, content, code)
            if not len(content):
                continue
            if name in seen:
                raise UnsupportedDocument(f"{name} 出现在多个非空 DOCX 节")
            seen.add(name)
            self.files[f"{code}/{code}.xml"] = PROLOG.encode("utf-8") + ET.tostring(root, encoding="utf-8")
        for name in ("权利要求书", "说明书", "说明书摘要"):
            if name not in seen:
                raise InvalidDocument(f"DOCX 缺少必要分册 {name}")
        output = BytesIO()
        with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
            for name, data in sorted(self.files.items()):
                archive.writestr(name, data)
        return output.getbuffer()


def main():
    parser = argparse.ArgumentParser(description="从五书模板 DOCX 生成 CNIPA 电子申请 XML ZIP")
    parser.add_argument("docx", type=Path)
    parser.add_argument("zip", type=Path)
    args = parser.parse_args()
    try:
        if args.zip.exists() or args.zip.is_symlink():
            raise FileExistsError(f"目标已存在 {args.zip}")
        with ZipFile(args.docx) as archive:
            document = Document(archive)
            try:
                data = document.package()
            except (InvalidDocument, UnsupportedDocument):
                raise
            except (ValueError, OSError) as exc:
                raise InvalidDocument(f"{document.location} ({exc})") from exc
        output = args.zip.open("xb")
        try:
            with output:
                output.write(data)
        except OSError:
            args.zip.unlink()
            raise
    except UnsupportedDocument as exc:
        print(f"{args.docx} · {exc}", file=sys.stderr)
        return 3
    except (OSError, BadZipFile, InvalidDocument) as exc:
        print(f"{args.docx} → {args.zip} · {exc}", file=sys.stderr)
        return 1
    print(args.zip)
    return 0


if __name__ == "__main__":
    sys.exit(main())
