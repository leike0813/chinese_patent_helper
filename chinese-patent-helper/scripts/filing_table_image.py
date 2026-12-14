"""Lay out a rectangular description table at its final print size."""

from math import ceil
from itertools import accumulate
import re

from filing_ir import Break, Equation, Script, UnsupportedDocument


def table_fonts(table, em):
    from matplotlib.font_manager import fontManager, get_font
    from PIL import ImageFont

    chars = {
        ord(char) for row in table.rows for cell in row for paragraph in cell
        for part in paragraph.parts if isinstance(part, (str, Script))
        for char in (part if isinstance(part, str) else part.text) if not char.isspace()
    }
    families = ("Songti SC", "SimSun", "Noto Serif CJK SC", "Noto Serif CJK JP",
                "Microsoft YaHei", "Noto Sans CJK SC", "Noto Sans CJK JP", "DejaVu Serif")
    for family in families:
        for face in fontManager.ttflist:
            if face.name != family or face.style != "normal" or face.weight != 400:
                continue
            font = get_font(face.fname)
            if not all(font.get_char_index(code) for code in chars):
                continue
            # Matplotlib lists the first face of a TTC. Prefer its Simplified Chinese face.
            index = 0
            if face.fname.lower().endswith(".ttc") and family.startswith("Noto"):
                for i in range(font.num_faces):
                    if ImageFont.truetype(face.fname, em, index=i).getname()[0].endswith(" SC"):
                        index = i
                        break
            return tuple(ImageFont.truetype(face.fname, size, index=index) for size in (em, round(em * .7)))
    raise UnsupportedDocument(f"{table.location} 没有覆盖表中文字的字体，请核对缺字或使用官方编辑器")


def render_table(table, render_math, dpi):
    from PIL import Image, ImageDraw

    points = 10.5
    em = round(points * dpi / 72)
    normal, small = table_fonts(table, em)
    width, limit = (round(mm * dpi / 25.4) for mm in (150, 235))
    pad = round(em * .32)
    total = sum(table.widths)
    edges = [round((width - 1) * pos / total) for pos in accumulate(table.widths, initial=0)]
    if any(right - left <= 2 * pad for left, right in zip(edges, edges[1:])):
        raise UnsupportedDocument(f"{table.location} 表格列宽不足")

    def pieces(paragraph):
        for part in paragraph.parts:
            if isinstance(part, Break):
                yield None
            elif isinstance(part, Equation):
                image, baseline = render_math(part, paragraph.location, points)
                yield image, baseline, False
            else:
                script = isinstance(part, Script)
                font = small if script else normal
                shift = round(em * (.23 if part.position == "sub" else -.38)) if script else 0
                # Keep numbers, decimal points and trailing Latin units together.
                tokens = [part.text] if script else re.findall(
                    r"[+\-−]?\d+(?:[.,]\d+)*(?:[Ee][+\-−]?\d+)?(?: *[A-Za-z%°μ/]+)?|[A-Za-z]+|.", part, re.S
                )
                for token in tokens:
                    if "\n" in token or "\t" in token or "\r" in token:
                        raise UnsupportedDocument(f"{paragraph.location} 表图内的制表符或换行需显式排版")
                    left, top, right, bottom = font.getbbox(token, anchor="ls")
                    left = min(0, left)
                    size = max(right, ceil(font.getlength(token))) - left, max(1, bottom - top)
                    if not 0 < size[0] <= width:
                        raise UnsupportedDocument(f"{paragraph.location} 表格文字无法按原字号排入")
                    image = Image.new("RGB", size, "white")
                    ImageDraw.Draw(image).text((-left, -top), token, font=font, anchor="ls", fill="black")
                    yield image, -top - shift, script

    def layout(cell, available):
        lines = []
        for paragraph in cell:
            line = []
            used = 0
            for item in pieces(paragraph):
                if item is None:
                    lines.append(line)
                    line, used = [], 0
                    continue
                image, baseline, attached = item
                if used + image.width > available and line:
                    previous = line.pop() if attached else None
                    if line:
                        lines.append(line)
                    line = [previous] if previous else []
                    used = previous[0].width if previous else 0
                if used + image.width > available:
                    raise UnsupportedDocument(f"{paragraph.location} 数值或公式超出列宽")
                line.append((image, baseline))
                used += image.width
            lines.append(line)
            if len(lines) * em > limit:
                raise UnsupportedDocument(f"{paragraph.location} 单元格超出版心高度")
        height = 0
        placed = []
        for line in lines:
            above = max([round(.82 * em), *(base for _, base in line)])
            below = max([round(.22 * em), *(img.height - base for img, base in line)])
            x = 0
            for image, base in line:
                placed.append((image, x, height + above - base))
                x += image.width
            height += above + below + pad
            if height > limit:
                raise UnsupportedDocument(f"{table.location} 单元格超出版心高度")
        return placed, height

    canvas = Image.new("RGB", (width, limit), "white")
    draw = ImageDraw.Draw(canvas)
    y = 0
    for number, row in enumerate(table.rows, 1):
        cells = [layout(cell, right - left - 2 * pad) for cell, left, right in zip(row, edges, edges[1:])]
        height = max(h for _, h in cells) + pad
        if y + height >= limit:
            raise UnsupportedDocument(f"{table.location} 第 {number} 行超出版心高度")
        for (images, h), left, right in zip(cells, edges, edges[1:]):
            draw.rectangle((left, y, right, y + height), outline="black", width=2)
            for image, x, offset in images:
                canvas.paste(image, (left + pad + x, y + (height - h + pad) // 2 + offset))
        y += height
    return canvas.crop((0, 0, width, y + 1))
