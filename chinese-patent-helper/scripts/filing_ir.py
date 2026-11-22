"""Content accepted by both filing renderers, independent of the input format."""

from dataclasses import dataclass
import re


HEADINGS = frozenset({"技术领域", "背景技术", "发明内容", "附图说明", "具体实施方式"})
FIGURE_LABEL = re.compile(r"图\s*[1-9][0-9]*")
EMU_PER_MM = 36000
MAX_FIGURE_EMU = 420 * EMU_PER_MM
INVALID_XML_CHAR = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


class InvalidDocument(ValueError):
    pass


class UnsupportedDocument(ValueError):
    pass


@dataclass(frozen=True)
class Script:
    text: str
    position: str


@dataclass(frozen=True)
class Break:
    pass


@dataclass(frozen=True)
class Fraction:
    numerator: "Math"
    denominator: "Math"


@dataclass(frozen=True)
class Subscript:
    base: "Math"
    index: "Math"


type Math = tuple[str | Fraction | Subscript, ...]


def valid_math_text(text: str) -> bool:
    return re.fullmatch(r"[A-Za-z0-9Α-Ωα-ω +−=*/.,():\[\]<>-]+", text) is not None


@dataclass(frozen=True)
class Equation:
    expression: Math
    display: bool


@dataclass(frozen=True)
class Paragraph:
    parts: tuple[str | Script | Break | Equation, ...]
    location: str

    def has_text(self):
        return any(
            (part if isinstance(part, str) else part.text).strip()
            for part in self.parts
            if isinstance(part, (str, Script))
        )


@dataclass(frozen=True)
class Heading:
    text: str
    location: str


@dataclass(frozen=True)
class Table:
    """Column widths are relative weights in each writer."""

    rows: tuple[tuple[tuple[Paragraph, ...], ...], ...]
    widths: tuple[int, ...]
    location: str


@dataclass(frozen=True)
class Claim:
    number: int
    paragraph: Paragraph


@dataclass(frozen=True)
class Figure:
    label: str
    data: bytes
    format: str
    width_emu: int
    height_emu: int
    location: str


@dataclass(frozen=True)
class Filing:
    title: Paragraph
    claims: tuple[Claim, ...]
    description: tuple[Paragraph | Heading | Table, ...]
    abstract: tuple[Paragraph, ...]
    figures: tuple[Figure, ...]

    def validate(self):
        for name, present in (
            ("权利要求书", bool(self.claims)),
            ("说明书", self.title.has_text() and any(isinstance(block, (Paragraph, Table)) for block in self.description)),
            ("说明书摘要", any(paragraph.has_text() for paragraph in self.abstract)),
        ):
            if not present:
                raise InvalidDocument(f"缺少必要分册或正文 {name}")
        for index, claim in enumerate(self.claims, 1):
            if claim.number != index:
                raise UnsupportedDocument(f"{claim.paragraph.location} 权利要求应从 1 开始顺序编号")
            if not claim.paragraph.has_text():
                raise InvalidDocument(f"{claim.paragraph.location} 权利要求正文为空")
        for figure in self.figures:
            if not all(0 < size <= MAX_FIGURE_EMU for size in (figure.width_emu, figure.height_emu)):
                raise UnsupportedDocument(f"{figure.location} 附图显示尺寸超出支持范围")
        paragraphs = [self.title, *self.abstract, *(claim.paragraph for claim in self.claims)]
        for block in self.description:
            if isinstance(block, Paragraph):
                paragraphs.append(block)
            elif isinstance(block, Table):
                paragraphs.extend(paragraph for row in block.rows for cell in row for paragraph in cell)
        for paragraph in paragraphs:
            for part in paragraph.parts:
                text = part if isinstance(part, str) else part.text if isinstance(part, Script) else ""
                if INVALID_XML_CHAR.search(text):
                    raise InvalidDocument(f"{paragraph.location} 正文含有 XML 无法表示的字符")
