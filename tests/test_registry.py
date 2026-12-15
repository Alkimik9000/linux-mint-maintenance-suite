"""Registry is the single source of truth for chapter metadata."""

from __future__ import annotations

import unittest

from mint_maintainer.registry import getChapterSpecs, getHandlerMap


class TestRegistry(unittest.TestCase):
    def test_exactly_twenty_one_chapters(self) -> None:
        specs = getChapterSpecs()
        self.assertEqual(len(specs), 21)
        self.assertEqual([spec.num for spec in specs], list(range(1, 22)))

    def test_summary_labels_unique_for_pipeline_chapters(self) -> None:
        specs = getChapterSpecs()
        labels = [spec.summary_label for spec in specs if spec.num < 21]
        self.assertEqual(len(labels), len(set(labels)))

    def test_handlers_cover_chapters_one_through_twenty(self) -> None:
        handlers = getHandlerMap()
        self.assertEqual(sorted(handlers.keys()), list(range(1, 21)))

    def test_toc_and_titles_present(self) -> None:
        for spec in getChapterSpecs():
            self.assertTrue(spec.toc_label)
            self.assertTrue(spec.title)
            self.assertTrue(spec.slug)


if __name__ == "__main__":
    unittest.main()
