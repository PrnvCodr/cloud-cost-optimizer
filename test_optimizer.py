import unittest
import os
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import cost_optimizer as app
from cost_optimizer import analyze, summarize
from llm import BILLING_PROVIDERS, extract_profile, validate_billing, validate_profile, validate_recommendations
from schemas import SERVICES


class AnalysisTests(unittest.TestCase):
    def test_over_budget(self):
        records = [{'month':'2026-12','service':'Compute','cost_inr':100} for _ in range(12)]
        result = analyze({'budget_inr_per_month':1000}, records)
        self.assertEqual(result['budget_variance'],200)
        self.assertTrue(result['is_over_budget'])
    def test_invalid_count(self):
        with self.assertRaises(ValueError): analyze({'budget_inr_per_month':1000}, [])
    def test_under_budget(self):
        records = [{'month':'2026-12','service':'Storage','cost_inr':10} for _ in range(12)]
        self.assertFalse(analyze({'budget_inr_per_month':1000}, records)['is_over_budget'])

    def test_overlapping_recommendations_count_once(self):
        analysis = {'total_monthly_cost': 1000, 'budget': 800}
        recommendations = [
            {'title': 'Compute option A', 'service': 'Compute', 'potential_savings': 150},
            {'title': 'Compute option B', 'service': 'Compute', 'potential_savings': 200},
            {'title': 'Storage option', 'service': 'Storage', 'potential_savings': 50},
        ]
        result = summarize(analysis, recommendations)
        self.assertEqual(result['total_potential_savings'], 250)
        self.assertEqual(result['projected_monthly_cost'], 750)
        self.assertEqual(result['projected_budget_variance'], -50)
        self.assertEqual(result['counted_recommendations'], ['Compute option B', 'Storage option'])


class ValidationTests(unittest.TestCase):
    def test_profile_rejects_boolean_budget(self):
        with self.assertRaisesRegex(ValueError, 'budget_inr_per_month.*type'):
            validate_profile({
                'name': 'Demo', 'description': 'A demo', 'budget_inr_per_month': True,
                'tech_stack': {}, 'non_functional_requirements': [],
            })

    def test_billing_requires_all_categories(self):
        records = [{
            'month': '2026-12', 'service': 'Compute', 'resource_id': f'worker-{index}',
            'region': 'India', 'usage_type': 'Workers', 'usage_quantity': 10,
            'unit': 'hours', 'cost_inr': 100, 'desc': 'Worker runtime', 'synthetic': True,
        } for index in range(12)]
        with self.assertRaisesRegex(ValueError, 'all five service categories'):
            validate_billing(records)

    def test_provider_billing_validates_products_and_region(self):
        for provider, config in BILLING_PROVIDERS.items():
            with self.subTest(provider=provider):
                records = []
                for index in range(12):
                    service = SERVICES[index % len(SERVICES)]
                    records.append({
                        'month': '2026-12', 'service': service, 'resource_id': f'item-{index}',
                        'region': config['region'], 'usage_type': 'Meter', 'usage_quantity': 10,
                        'unit': 'units', 'cost_inr': 100, 'desc': 'Synthetic meter', 'synthetic': True,
                        'cloud_provider': config['name'], 'cloud_product': config['products'][service][0],
                    })
                validate_billing(records, '2026-12', provider)
                with self.assertRaisesRegex(ValueError, 'omit provider'):
                    validate_billing(records, '2026-12')
                with self.assertRaisesRegex(ValueError, 'cloud_product'):
                    validate_billing([dict(records[0], cloud_product='Wrong product')] + records[1:],
                                     '2026-12', provider)
                with self.assertRaisesRegex(ValueError, 'region must be'):
                    validate_billing([dict(records[0], region='wrong')] + records[1:],
                                     '2026-12', provider)

    def test_recommendation_cannot_save_more_than_service_total(self):
        recommendation = {
            'title': 'Tune compute', 'service': 'Compute', 'recommendation_type': 'right_sizing',
            'description': 'Retune workers', 'current_cost': 100, 'potential_savings': 101,
            'implementation_effort': 'medium', 'risk_level': 'low',
            'steps': ['Measure utilization'], 'cloud_providers': ['AWS'],
            'affected_resource_ids': ['worker-1'],
        }
        with self.assertRaisesRegex(ValueError, 'at most current_cost'):
            validate_recommendations([recommendation] * 6, {'Compute': 100}, [])

    def test_recommendation_cannot_save_more_than_affected_resource(self):
        recommendation = {
            'title': 'Tune workers', 'service': 'Compute', 'recommendation_type': 'right_sizing',
            'description': 'Retune workers', 'current_cost': 100, 'potential_savings': 51,
            'implementation_effort': 'medium', 'risk_level': 'low',
            'steps': ['Measure utilization'], 'cloud_providers': ['AWS'],
            'affected_resource_ids': ['worker-1'],
        }
        billing = [
            {'service': 'Compute', 'resource_id': 'worker-1', 'cost_inr': 50},
            {'service': 'Compute', 'resource_id': 'worker-2', 'cost_inr': 50},
        ]
        with self.assertRaisesRegex(ValueError, 'affected resource total'):
            validate_recommendations([recommendation] * 6, {'Compute': 100}, billing)

    @patch.dict(os.environ, {'LLM_API_KEY': 'unit-test', 'LLM_MODEL': 'unit-test'})
    @patch('openai.OpenAI')
    def test_llm_retries_malformed_json_and_invalid_schema(self, client):
        valid = ('{"name":"Demo","description":"Demo workload","budget_inr_per_month":1000,'
                 '"tech_stack":{},"non_functional_requirements":[]}')
        responses = ['invalid JSON', '{"name":"Missing fields"}', valid]
        create = client.return_value.__enter__.return_value.chat.completions.create
        create.side_effect = [
            SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])
            for content in responses
        ]
        self.assertEqual(extract_profile('A demo with INR 1000 per month')['name'], 'Demo')
        self.assertEqual(create.call_count, 3)
        self.assertIn('Correct this validation error', create.call_args.kwargs['messages'][0]['content'])

    @patch.dict(os.environ, {'LLM_API_KEY': 'unit-test', 'LLM_MODEL': 'unit-test'})
    @patch('openai.OpenAI')
    def test_llm_reports_invalid_response_after_retries(self, client):
        create = client.return_value.__enter__.return_value.chat.completions.create
        create.return_value = SimpleNamespace(choices=[
            SimpleNamespace(message=SimpleNamespace(content='not JSON')),
        ])
        with self.assertRaisesRegex(ValueError, 'failed validation after 3 attempts'):
            extract_profile('A demo with INR 1000 per month')
        self.assertEqual(create.call_count, 3)


class PipelineTests(unittest.TestCase):
    def test_cli_generates_views_and_exports_report(self):
        profile = {'name': 'Demo', 'budget_inr_per_month': 1000}
        billing = [{'month': '2026-12', 'service': 'Compute', 'cost_inr': 100}] * 12
        recommendations = [{
            'title': 'Resize compute', 'service': 'Compute', 'potential_savings': 150,
            'implementation_effort': 'medium', 'risk_level': 'low',
            'cloud_providers': ['AWS'], 'description': '<script>untrusted()</script>',
            'steps': ['Measure worker utilization.'],
        }]
        with TemporaryDirectory() as directory:
            root = Path(directory)
            paths = {name: root / name for name in (
                'DESCRIPTION_PATH', 'PROFILE_PATH', 'BILLING_PATH', 'REPORT_PATH', 'EXPORT_PATH',
                'HTML_EXPORT_PATH',
            )}
            output = StringIO()
            with (
                patch.multiple(app, **paths),
                patch.object(app, 'extract_profile', return_value=profile) as extract,
                patch.object(app, 'generate_billing', return_value=billing) as generate,
                patch.object(app, 'recommend', return_value=recommendations),
                patch('builtins.input', side_effect=['1', 'Demo with INR 1000.', '', '2', '3', '4', '0']),
                redirect_stdout(output),
            ):
                app.main('gcp')
            extract.assert_called_once_with('Demo with INR 1000.\n')
            generate.assert_called_once_with(profile, 'gcp')
            self.assertTrue(paths['PROFILE_PATH'].exists())
            self.assertTrue(paths['BILLING_PATH'].exists())
            self.assertEqual(paths['REPORT_PATH'].read_bytes(), paths['EXPORT_PATH'].read_bytes())
            html = paths['HTML_EXPORT_PATH'].read_text(encoding='utf-8')
            self.assertIn('&lt;script&gt;untrusted()&lt;/script&gt;', html)
            self.assertNotIn('<script>', html)
            self.assertIn('Budget variance: INR +200.00', output.getvalue())
            self.assertIn('Resize compute', output.getvalue())

    def test_provider_failure_leaves_previous_outputs_intact(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            paths = {name: root / name for name in (
                'DESCRIPTION_PATH', 'PROFILE_PATH', 'BILLING_PATH', 'REPORT_PATH'
            )}
            for path in paths.values():
                path.write_text('previous', encoding='utf-8')
            with (
                patch.multiple(app, **paths),
                patch.object(app, 'extract_profile', return_value={'name': 'Next'}),
                patch.object(app, 'generate_billing', side_effect=RuntimeError('Provider unavailable')),
                redirect_stdout(StringIO()),
            ):
                with self.assertRaisesRegex(RuntimeError, 'Provider unavailable'):
                    app.run_pipeline()
            for path in paths.values():
                self.assertEqual(path.read_text(encoding='utf-8'), 'previous')


if __name__ == '__main__':
    unittest.main()
