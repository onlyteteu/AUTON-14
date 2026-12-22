import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from auton import handoff_lab as lab, storage


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=storage.ROOT)
        self.patch = patch.object(storage, 'DATA', Path(self.tmp.name))
        self.patch.start()
        storage.init()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_fake_compact_passage_and_persistence(self):
        report = lab.run()
        self.assertTrue(all(r['passed'] for r in report['results'].values()))
        self.assertLess(report['results']['compact']['context_chars'], report['results']['full']['context_chars'])
        self.assertIsNone(report['savings'])
        self.assertEqual(lab.history()[0]['id'], report['id'])

    def test_block_and_failed_planner(self):
        with self.assertRaises(ValueError):
            lab.run(risk='high')
        def fail(*args):
            raise TimeoutError()
        report = lab.run(planner=fail)
        self.assertIsNone(report['attempts'][0]['input'])
        self.assertIsNone(report['savings'])
        self.assertFalse(report['results']['full']['passed'])

    def test_invalid_plan_never_executes(self):
        report = lab.run(planner=lambda *args: ({'steps': ['unsafe']}, None, None))
        self.assertFalse(any(a['role'] == 'executor' for a in report['attempts']))

    def test_approved_link_only_and_single_plan(self):
        import json
        with patch('auton.siwc.model_allowed', return_value=True), patch('auton.siwc.status', return_value={'live_available': True}):
            tid = lab.propose('fake-plus')
        self.assertFalse(lab.tick())
        from auton import agent
        agent.decide(tid, 'approve')
        with patch('auton.siwc.infer', return_value=(json.dumps(lab.fake_plan(lab.FACTS)),10,5,2)):
            self.assertTrue(agent.tick())
        result = lab.fake_plan(lab.FACTS)
        with patch.object(lab, 'execute_model', return_value=(result, dict(input=20,output=10,ms=2,status='ok'))) as execute:
            self.assertTrue(lab.tick())
            self.assertFalse(lab.tick())
            self.assertEqual(execute.call_count, 2)
        report = lab.history()[0]
        self.assertEqual(report['actual_total_tokens'], 75)
        self.assertEqual(report['scenario_tokens'], {'full':45,'compact':45})

    def test_cancelled_turn_never_executes(self):
        from auton import agent
        with patch('auton.siwc.model_allowed', return_value=True), patch('auton.siwc.status', return_value={'live_available': True}):
            tid = lab.propose('fake-plus')
        agent.decide(tid, 'cancel')
        self.assertFalse(lab.tick())

    def test_malformed_refs_rejected(self):
        for refs in (None, [['F1']], {}, 12, ['F1','F2',None]):
            self.assertFalse(lab.check(dict(refs=refs, steps=['12 revisão'], uncertainty='Preço e comprador não validados')))

    def test_invalid_json_preserves_usage(self):
        from io import BytesIO
        response = BytesIO(b'{"message":{"content":"{"},"prompt_eval_count":12,"eval_count":64}')
        with patch.object(lab, 'urlopen', return_value=response):
            result, usage = lab.execute_model(lab.fake_plan(lab.FACTS), None)
        self.assertIsNone(result)
        self.assertEqual((usage['input'], usage['output'], usage['status']), (12,64,'invalid_json'))

    def test_factual_rubric(self):
        plan = lab.fake_plan(lab.FACTS)
        self.assertTrue(lab.check(plan))
        for steps, uncertainty in [(['Conferir 120 fichas', 'Registrar revisão'], plan['uncertainty']),
                                  (plan['steps'], 'Preço validado e comprador não validado'),
                                  (plan['steps'], 'Não há dúvidas: preço e comprador validados'),
                                  (['Não conferir 12 fichas', 'Registrar revisão'], plan['uncertainty']),
                                  (['Conferir 12 fichas'], plan['uncertainty'])]:
            self.assertFalse(lab.check(dict(plan, steps=steps, uncertainty=uncertainty)))
        self.assertTrue(lab.check(dict(plan, steps=['Verificar 12 fichas', 'Registrar revisão'],
                                       uncertainty='Comprador e preço não validados')))
        self.assertTrue(lab.check(dict(plan, uncertainty='Não há preço nem comprador validado')))
        self.assertFalse(lab.check(dict(plan, uncertainty='Preço e comprador não validados, mas comprador confirmado')))
