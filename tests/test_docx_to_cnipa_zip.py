"""Compare CLI output with the two official-tool sample packages."""

import importlib.util
from io import BytesIO
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "chinese-patent-helper/scripts/docx_to_cnipa_zip.py"
SAMPLES = ROOT / "references/验证样稿"
NO_FIGURE = SAMPLES / "synthetic-no-figure.docx"
WITH_FIGURE = SAMPLES / "synthetic-with-figure.docx"
HAVE_IMAGES = all(importlib.util.find_spec(name) is not None for name in ("PIL", "matplotlib"))
DOCUMENT_XML = "word/document.xml"


def run_cli(source, output, *, env=None, no_site=False):
    interpreter = [sys.executable, "-S"] if no_site else [sys.executable]
    return subprocess.run(
        [*interpreter, str(SCRIPT), str(source), str(output)],
        cwd=output.parent if output.parent.is_dir() else output.parent.parent,
        capture_output=True,
        text=True,
        timeout=60,
        env=env,
    )


def text(node):
    return " ".join("".join(node.itertext()).split())


def book(archive, code):
    return ET.fromstring(archive.read(f"{code}/{code}.xml"))


def description_blocks(description):
    blocks = []
    for node in description:
        rows = node.findall("tables/table/tgroup/tbody/row")
        if rows:
            blocks.append(("table", [[text(entry) for entry in row] for row in rows]))
        elif node.find("maths/img") is not None:
            blocks.append(("maths", text(node)))
        else:
            blocks.append((node.tag, text(node)))
    return blocks


class ConversionTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="cnipa-test-")
        self.addCleanup(directory.cleanup)
        self.workdir = Path(directory.name)
        self.output = self.workdir / "out.zip"

    def assert_sample(self, source, *, has_figure):
        result = run_cli(source, self.output, no_site=not has_figure)
        self.assertEqual(result.returncode, 0, result.stderr)
        with ZipFile(self.output) as generated, ZipFile(source.with_suffix(".zip")) as official:
            self.assertIsNone(generated.testzip())
            self.assertEqual(set(generated.namelist()), set(official.namelist()))
            for code in ("100001", "100002", "100004", *(("100003",) if has_figure else ())):
                root = book(generated, code)
                self.assertEqual(root.tag, "cn-application-body")
                self.assertEqual(root.attrib, book(official, code).attrib)
            for code, path, project in (
                ("100001", "cn-claims/claim", lambda node: (node.get("num"), text(node))),
                ("100002", "description", description_blocks),
                ("100004", "cn-abstract/p", text),
                ("100003", "cn-drawings/figure", lambda node: node.get("figure-labels")),
            ):
                if code == "100003" and not has_figure:
                    continue
                with self.subTest(volume=code):
                    self.assertEqual(
                        [project(node) for node in book(generated, code).findall(path)],
                        [project(node) for node in book(official, code).findall(path)],
                    )
            if has_figure:
                from PIL import Image

                for code, path in (("100002", ".//maths/img"), ("100003", ".//figure/img")):
                    images = book(generated, code).findall(path)
                    self.assertEqual(len(images), 1)
                    with Image.open(BytesIO(generated.read(f"{code}/{images[0].attrib['file']}"))) as image:
                        self.assertEqual(image.format, "JPEG")
                        image.load()
                        self.assertLess(image.convert("L").getextrema()[0], 128)

    def test_text_only_without_optional_dependencies(self):
        self.assert_sample(NO_FIGURE, has_figure=False)

    @unittest.skipUnless(HAVE_IMAGES, "含图样稿需要 Pillow 与 Matplotlib")
    def test_table_formula_and_figure(self):
        self.assert_sample(WITH_FIGURE, has_figure=True)

    def rewrite(self, source, mutate=None, *, drop=()):
        target = self.workdir / "mutated.docx"
        with ZipFile(source) as original, ZipFile(target, "w") as copy:
            for member in original.namelist():
                if member in drop:
                    continue
                data = original.read(member)
                if mutate is not None and member == DOCUMENT_XML:
                    updated = mutate(data.decode("utf-8")).encode("utf-8")
                    self.assertNotEqual(data, updated)
                    data = updated
                copy.writestr(member, data)
        return target

    def assert_failure(self, source, code, *, output=None, env=None, location=None):
        target = output or self.output
        result = run_cli(source, target, env=env)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertFalse(target.exists())
        if location:
            self.assertIn(location, result.stderr)

    def test_invalid_input_and_output(self):
        broken = self.workdir / "broken.docx"
        broken.write_bytes(b"not a DOCX")
        self.assert_failure(broken, 1)
        self.assert_failure(self.workdir / "absent.docx", 1)
        self.assert_failure(NO_FIGURE, 1, output=self.workdir / "absent" / "out.zip")

    def test_existing_target_is_preserved(self):
        source = self.workdir / "source.docx"
        shutil.copyfile(NO_FIGURE, source)
        self.output.write_bytes(b"sentinel")
        for target in (self.output, source):
            with self.subTest(target=target):
                before = target.read_bytes()
                result = run_cli(source, target)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertEqual(target.read_bytes(), before)

    def test_missing_claims(self):
        def without_claims(xml):
            return re.sub(r"<w:p[ >].*?</w:p>", lambda m: "" if "其特征在于" in m[0] else m[0], xml, flags=re.S)

        self.assert_failure(self.rewrite(NO_FIGURE, without_claims), 1, location="权利要求书")

    @unittest.skipUnless(HAVE_IMAGES, "含图样稿需要 Pillow 与 Matplotlib")
    def test_missing_image(self):
        source = self.rewrite(WITH_FIGURE, drop={"word/media/synthetic-figure.png"})
        self.assert_failure(source, 1, location="说明书附图")

    def test_unsupported_objects(self):
        for name, mutate, location in (
            ("根式", lambda xml: xml.replace("m:f>", "m:rad>"), "说明书"),
            ("合并单元格", lambda xml: xml.replace("<w:tcPr>", '<w:tcPr><w:gridSpan w:val="2"/>', 1), "说明书"),
            ("浮动图形", lambda xml: xml.replace("wp:inline", "wp:anchor"), "说明书附图"),
        ):
            if name == "浮动图形" and not HAVE_IMAGES:
                continue
            with self.subTest(object=name):
                self.assert_failure(self.rewrite(WITH_FIGURE, mutate), 3, location=location)

    def test_missing_formula_dependency(self):
        (self.workdir / "matplotlib.py").write_text("raise ImportError('test')\n", encoding="utf-8")
        env = os.environ | {"PYTHONPATH": str(self.workdir)}
        self.assert_failure(WITH_FIGURE, 3, env=env, location="说明书")


if __name__ == "__main__":
    unittest.main()
