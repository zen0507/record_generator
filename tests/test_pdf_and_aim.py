"""Automated tests for AIM numbering, LaTeX package handling, and real PDF generation."""

from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path

import fitz

import app as web_app
from src.compiler import LatexCompileError, compile_tex
from src.config import load_config
from src.latex_utils import format_aim_latex
from src.layout_engine import generate_record_pdf
from src.models import CodeBlock, Experiment, OutputItem

REFERENCE_AIM = """To develop a static webpage for the college that displays essential information about the institution. The webpage should include:

1. College Name
   - Display the name of the college using a main heading placed at the center of the page.

2. Vision and Mission
   - Present the vision and mission statements of the college using scrolling text.

3. About Us Section
   - Provide an "About Us" heading.
   - Insert an image of the college and place it at the center of the page.
   - Add a paragraph describing the college in detail.

4. Courses Offered Section
   - Include headings for the courses offered.
   - Add a paragraph explaining the admission process and seat distribution.
   - Provide a table listing the courses, their specializations, and the number of seats available.

5. Contact Us Section
   - Add a heading for the contact information.
   - Provide the complete address for communication.
   - Include a link to the official website of the college."""


class TestAimAndPdfPipeline(unittest.TestCase):
    def test_aim_latex_hierarchy(self) -> None:
        tex = format_aim_latex(REFERENCE_AIM, 0.5, 12, 16)
        self.assertLess(tex.index("To develop a static webpage"), tex.index(r"\begin{enumerate}"))
        self.assertEqual(tex.count(r"\begin{enumerate}"), 1)
        self.assertEqual(tex.count(r"\begin{itemize}"), 5)

    def test_real_pdf_generation_and_text(self) -> None:
        root = Path(__file__).resolve().parent.parent
        cfg = load_config(root / "record_config.json")
        exps = [
            Experiment(
                cycle=1,
                experiment=1,
                title="STATIC WEBPAGE FOR COLLEGE",
                date="18/09/2025",
                aim=REFERENCE_AIM,
                program=[CodeBlock("<html>\n<body>\n  <h1>College Name</h1>\n</body>\n</html>")],
                outputs=[OutputItem(str(root / "sample_data" / "outputs" / "exp1_college.png"))],
            ),
            Experiment(
                cycle=2,
                experiment=2,
                title="MOUSE CLICK EVENTS",
                date="23/10/2025",
                aim="Develop a web page with click events.\n1. Single click turns red.\n2. Double click turns green.",
                program=[CodeBlock("<script>console.log('ok');</script>")],
                outputs=[
                    OutputItem(str(root / "sample_data" / "outputs" / "exp2_red.png"), caption="Red", caption_position="below"),
                    OutputItem(str(root / "sample_data" / "outputs" / "exp2_green.png"), caption="Green", caption_position="below"),
                ],
            ),
        ]
        with tempfile.TemporaryDirectory() as td:
            out_pdf = Path(td) / "full_test.pdf"
            pdf_path = generate_record_pdf(exps, out_pdf, config=cfg, templates_dir=root / "templates")
            self.assertTrue(pdf_path.exists())
            self.assertGreater(pdf_path.stat().st_size, 5000)
            with fitz.open(pdf_path) as doc:
                self.assertGreaterEqual(len(doc), 4)
                full_text = "\n".join(p.get_text("text") for p in doc)
                for expected in [
                    "1. College Name",
                    "2. Vision and Mission",
                    "3. About Us Section",
                    "4. Courses Offered Section",
                    "5. Contact Us Section",
                    "Display the name of the college",
                    "Include a link to the official website",
                ]:
                    self.assertIn(expected, full_text)

    def test_compiler_structured_error(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bad_tex = Path(td) / "bad.tex"
            bad_tex.write_text(r"\documentclass{article}\begin{document}\nonexistentcommand\end{document}", encoding="utf-8")
            with self.assertRaises(LatexCompileError) as ctx:
                compile_tex(bad_tex, Path(td), engine="xelatex", passes=1)
            self.assertIn("reason", ctx.exception.details)
            self.assertIn("technical_log", ctx.exception.details)
            self.assertNotEqual(ctx.exception.details["exit_code"], 0)

    def test_flask_routes(self) -> None:
        client = web_app.app.test_client()
        for path in ["/", "/styles.css", "/settings.js", "/editor.js", "/aim_studio.js", "/api/experiments", "/api/settings", "/api/pdf-info"]:
            r = client.get(path)
            self.assertEqual(r.status_code, 200, f"{path} returned {r.status_code}")


if __name__ == "__main__":
    unittest.main()
