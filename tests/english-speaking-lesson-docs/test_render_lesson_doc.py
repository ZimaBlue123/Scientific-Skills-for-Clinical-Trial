"""Unit tests for skills/english-speaking-lesson-docs/scripts/render_lesson_doc.py."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from docx import Document

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = REPO_ROOT / "skills" / "english-speaking-lesson-docs" / "scripts"
REFS_DIR = REPO_ROOT / "skills" / "english-speaking-lesson-docs" / "references"
sys.path.insert(0, str(SCRIPT_DIR))

import render_lesson_doc  # noqa: E402


class TestVocabHighlighter(unittest.TestCase):
    def test_longest_match_first_and_three_tiers(self) -> None:
        hl = render_lesson_doc.VocabHighlighter(
            {
                "trouble": "green",
                "in times of trouble": "blue",
                "spot on": "red",
            }
        )
        doc = Document()
        para = doc.add_paragraph()
        hl.add_highlighted_runs(para, "Spot on! Stay calm in times of trouble.")

        colored_runs = [
            (r.text, str(r.font.color.rgb))
            for r in para.runs
            if r.font.color and r.font.color.rgb
        ]
        self.assertIn(("Spot on", "B91C1C"), colored_runs)
        self.assertIn(("in times of trouble", "1D4ED8"), colored_runs)
        # Ensure 'trouble' was NOT matched separately inside 'in times of trouble'
        self.assertNotIn(("trouble", "15803D"), colored_runs)


class TestRenderEndToEnd(unittest.TestCase):
    def test_render_handout_and_transcript_docx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            handout_out = tmp_dir / "handout.docx"
            transcript_out = tmp_dir / "transcript.docx"

            rc1 = render_lesson_doc.main(
                [
                    "render",
                    "--spec",
                    str(REFS_DIR / "handout_schema_example.json"),
                    "--out-docx",
                    str(handout_out),
                    "--no-pdf",
                ]
            )
            self.assertEqual(rc1, 0)
            self.assertTrue(handout_out.is_file())

            doc1 = Document(str(handout_out))
            self.assertGreaterEqual(len(doc1.tables), 5)

            rc2 = render_lesson_doc.main(
                [
                    "render",
                    "--spec",
                    str(REFS_DIR / "transcript_schema_example.json"),
                    "--out-docx",
                    str(transcript_out),
                    "--no-pdf",
                ]
            )
            self.assertEqual(rc2, 0)
            self.assertTrue(transcript_out.is_file())

            doc2 = Document(str(transcript_out))
            self.assertGreaterEqual(len(doc2.tables), 4)

            extracted_txt = tmp_dir / "extracted_docx.txt"
            rc3 = render_lesson_doc.main(
                [
                    "extract-doc",
                    "--input",
                    str(transcript_out),
                    "--output",
                    str(extracted_txt),
                ]
            )
            self.assertEqual(rc3, 0)
            content = extracted_txt.read_text(encoding="utf-8")
            self.assertIn("Spot on! Let's begin.", content)
            self.assertIn("=== TABLES ===", content)


if __name__ == "__main__":
    unittest.main()
