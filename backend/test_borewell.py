import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from admin import require_admin
from main import app
from borewell import extract, normalized
import report_agent

BASE = '/api/admin/borewells'


class BorewellTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch('borewell_store.LOCAL', Path(folder)/'private.sqlite'))
        self.enterContext(patch('borewell_store.configured', return_value=False))
        self.enterContext(patch.dict(os.environ, {'OPENAI_API_KEY': '', 'AQUA_REPORT_MODEL': ''}))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def login(self):
        self.enterContext(patch.dict(app.dependency_overrides, {require_admin: lambda: 'admin'}))

    def source(self, name='Private apartment'):
        res = self.client.post(BASE, json={'name': name, 'location': 'Private street'})
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()['id']

    def save(self, source, date, value, **kw):
        body = dict(sampled_at=date, laboratory='Private lab', reviewed=True,
                    observations={'NO3': dict(value=value, unit='mg/L', **kw)})
        return self.client.post(f'{BASE}/{source}/reports', json=body)

    def test_auth(self):
        self.assertEqual(self.client.get(BASE).status_code, 401)
        self.assertEqual(self.client.post(BASE+'/extract?filename=x.csv', content=b'x').status_code, 401)
        self.assertEqual(self.client.get(BASE+'/agent/status').status_code, 401)

    def test_history_units_isolation_and_dates(self):
        self.login()
        a, b = self.source(), self.source('Other borewell')
        self.save(b, '2024-01-01', 999)
        later = self.save(a, '2024-03-01', 55)
        self.assertEqual(later.status_code, 200)
        self.assertIsNone(later.json()['analysis']['previous_report_id'])
        earlier = self.save(a, '2024-01-01', 30)
        rid = later.json()['report']['id']
        analysis = self.client.get(f'{BASE}/{a}/reports/{rid}/analysis').json()
        nitrate = next(f for f in analysis['findings'] if f['parameter']=='NO3')
        self.assertEqual(nitrate['delta'], 25)
        self.assertEqual(nitrate['status'], 'outside_limit')
        self.assertIsNone(earlier.json()['analysis']['previous_report_id'])
        self.assertEqual(self.save(a, '2024-01-01', 60).status_code, 409)
        self.assertEqual(self.save(a, '2999-01-01', 60).status_code, 422)
        self.assertEqual(self.client.get(f'{BASE}/{b}/reports/{rid}/analysis').status_code, 404)
        self.assertEqual(normalized('NO3', dict(value=10, unit='mg/L as N')), round(620/14, 8))
        self.assertEqual(normalized('fluoride', dict(value=1000, unit='ug/L')), 1)
        self.assertEqual(normalized('EC', dict(value=2, unit='mS/cm')), 2000)
        self.assertEqual(len(self.client.get(f'{BASE}/{a}/reports').json()), 2)

    def test_qualified_and_missing(self):
        self.login(); a = self.source()
        self.save(a, '2024-01-01', 10)
        report = self.save(a, '2024-02-01', 5, qualifier='<').json()
        findings = {r['parameter']: r for r in report['analysis']['findings']}
        self.assertIsNone(findings['NO3']['delta'])
        self.assertEqual(findings['NO3']['status'], 'qualified_result_review')
        self.assertEqual(findings['pH']['status'], 'missing')

    def test_extraction_is_review_only(self):
        self.login(); a = self.source()
        csv = b'parameter,value,unit\nNO3,55,mg/L\npH,7,unitless\n'
        res = self.client.post(BASE+'/extract?filename=lab.csv', content=csv)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()['requires_review'])
        self.assertEqual(self.client.get(f'{BASE}/{a}/reports').json(), [])
        ambiguous = extract(b'Nitrate 55 45 mg/L\nFluoride <0.5 mg/L', 'x.txt')
        self.assertNotIn('NO3', ambiguous['observations'])
        self.assertEqual(ambiguous['observations']['fluoride']['qualifier'], '<')
        duplicates = extract(b'parameter,value,unit\nNO3,20,mg/L\nNO3,50,mg/L', 'x.csv')
        self.assertEqual(duplicates['observations'], {})
        oversized = extract(('parameter,value,unit\nNO3,' + '9'*500 + ',mg/L').encode(), 'x.csv')
        self.assertEqual(oversized['observations'], {})
        self.assertEqual(self.client.post(BASE+'/extract?filename=x.csv', content=b'x'*(2*1024*1024+1)).status_code, 413)
        self.assertEqual(self.client.post(BASE+'/extract?filename=x.pdf', content=b'not PDF').status_code, 422)
        self.assertEqual(self.save(a, '2024-01-01', -1).status_code, 422)

    def test_pdf(self):
        from reportlab.pdfgen.canvas import Canvas
        data = io.BytesIO(); pdf = Canvas(data)
        pdf.drawString(20, 800, 'Nitrate: 55 mg/L'); pdf.save()
        self.assertEqual(extract(data.getvalue(), 'lab.pdf')['observations']['NO3']['value'], 55)

    def test_explanation_consent_and_privacy(self):
        self.login(); source = self.source()
        report = self.save(source, '2024-01-01', 55).json()['report']['id']
        path = f'{BASE}/{source}/reports/{report}/explain'
        self.assertEqual(self.client.post(path, json={'consent': False}).status_code, 422)
        fallback = self.client.post(path, json={'consent': True}).json()
        self.assertEqual(fallback['mode'], 'rules')
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'test-key', 'AQUA_REPORT_MODEL': 'test-model'}), \
             patch('report_agent._last_call', 0), patch('report_agent.request_explanation', return_value='Explanation') as provider:
            result = self.client.post(path, json={'consent': True})
            self.assertEqual(result.json()['mode'], 'openai')
            sent = json.dumps(provider.call_args.args[0])
            for private in ('Private', source, report, 'laboratory', 'filename', 'evidence'):
                self.assertNotIn(private, sent)
            self.assertEqual(self.client.post(path, json={'consent': True}).status_code, 429)
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'test-key', 'AQUA_REPORT_MODEL': 'test-model'}), \
             patch('report_agent._last_call', 0), patch('report_agent.request_explanation', side_effect=OSError('secret')):
            res = self.client.post(path, json={'consent': True})
            self.assertEqual(res.json()['reason'], 'provider_unavailable')
            self.assertNotIn('secret', res.text)


if __name__ == '__main__':
    unittest.main()
