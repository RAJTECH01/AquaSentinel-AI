import io
import unittest
from pypdf import PdfReader
from pdf_export import Canvas, document


class PdfTests(unittest.TestCase):
    def test_literal_and_multipage(self):
        data = document('Report', ['Untrusted (text) \\ content'], ['Parameter', 'Value'],
                        [['NO3', '55']], ['Long reference '+ 'a'*120]*60)
        reader = PdfReader(io.BytesIO(data), strict=True)
        text = '\n'.join(p.extract_text() for p in reader.pages)
        self.assertGreater(len(reader.pages), 1)
        self.assertIn('Untrusted (text) \\ content', text)
        self.assertIn('NO3', text)
        self.assertNotIn('/JavaScript', str(reader.trailer))

    def test_quality_content(self):
        from quality_reports import pdf_bytes
        data = pdf_bytes([], dict(label='Fixture', units='mg/L', reference='a'*64), 'all', None, '', '2026-01-01')
        reader = PdfReader(io.BytesIO(data), strict=True)
        text = '\n'.join(p.extract_text() for p in reader.pages)
        for value in ['0 matching samples', 'NO3', 'Water safety is unverified', 'a'*64]:
            self.assertIn(value, text)
