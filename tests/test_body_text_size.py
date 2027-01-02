"""Summaries on listing pages and paragraphs in a story share one text size.

Run: python3 -m unittest discover -s tests
"""

import re
import unittest
from pathlib import Path

STYLESHEET = (Path(__file__).resolve().parent.parent / "web" / "css" / "site-theme.css").read_text(encoding="utf-8")
STORY_TEXT = "ds-prose"
LISTING_SUMMARIES = (
    "ds-lead-story__dek",
    "ds-board-ruling__summary",
    "ds-commentary-card__dek",
    "ds-notable-hero__dek",
    "ds-notable-card__dek",
    "ds-ruling-row__summary",
    "ds-guide-card__dek",
    "ds-wire-card__take",
    "ds-wire-row__take",
)


class SharedBodyTextSizeTests(unittest.TestCase):
    def test_story_text_and_every_listing_summary_use_the_shared_pair(self):
        for class_name in (STORY_TEXT, *LISTING_SUMMARIES):
            with self.subTest(class_name=class_name):
                declarations = " ".join(re.findall(rf"(?m)^\s*\.{class_name} \{{([^}}]*)\}}", STYLESHEET))
                self.assertEqual(re.findall(r"font-size: ([^;]+);", declarations), ["var(--papyrus-text-body-size)"])
                self.assertEqual(re.findall(r"line-height: ([^;]+);", declarations), ["var(--papyrus-text-body-line)"])


if __name__ == "__main__":
    unittest.main()
