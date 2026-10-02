import subprocess
import unittest
from unittest.mock import patch

import pypdfium2 as pdfium

from nomos.documents import extract


class OcrRenderBoundTests(unittest.TestCase):
    def _rendered_pixels(self, width: float, height: float) -> list[float]:
        page = pdfium.PdfDocument.new().new_page(width, height)
        rendered = []
        original = pdfium.PdfPage.render

        def spy(self_page, *args, scale=1, **kwargs):
            rendered.append(width * height * scale * scale)
            if rendered[-1] > extract.MAX_OCR_PIXELS * 1.01:
                raise AssertionError("unbounded bitmap requested")
            return original(self_page, *args, scale=scale, **kwargs)

        done = subprocess.CompletedProcess([], 0, stdout=b"texto", stderr=b"")
        with patch.object(pdfium.PdfPage, "render", spy), patch.object(extract.subprocess, "run", return_value=done):
            extract._ocr(page)
        return rendered

    def test_huge_page_is_scaled_down_before_allocation(self):
        # 14400 pt is the PDF maximum; scale 2 would ask pdfium for ~830 M pixels.
        self.assertLessEqual(self._rendered_pixels(14400, 3000)[0], extract.MAX_OCR_PIXELS * 1.01)

    def test_a4_keeps_full_ocr_resolution(self):
        self.assertAlmostEqual(self._rendered_pixels(595, 842)[0], 595 * 842 * 4)

    def test_absurd_page_is_rejected_without_rendering(self):
        with self.assertRaisesRegex(ValueError, "page_too_large"):
            self._rendered_pixels(14400, 14400)


if __name__ == "__main__":
    unittest.main()
