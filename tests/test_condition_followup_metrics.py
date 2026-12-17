import unittest,sys
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from run_condition_followup import binding_score

class MetricTests(unittest.TestCase):
    def setUp(self):
        self.task=dict(target='admission_min',scope={'year':'2024','major':'英语'},action='clarify',missing_fields=['province','subject_track'])
        self.ref=dict(expected=[self.task])
    def test_retaining_known_fields_matters(self):
        t=deepcopy(self.task);t['scope']={};self.assertFalse(binding_score(dict(tasks=[t]),self.ref)['exact'])
    def test_duplicate_requests_not_silently_deduplicated(self):
        self.assertFalse(binding_score(dict(tasks=[self.task]),dict(expected=[self.task,self.task]))['exact'])
    def test_wrong_execution_counted(self):
        t=deepcopy(self.task);t['action']='execute';self.assertEqual(binding_score(dict(tasks=[t]),self.ref)['wrong_executions'],1)
    def test_missing_field_order_irrelevant(self):
        t=deepcopy(self.task);t['missing_fields'].reverse();self.assertTrue(binding_score(dict(tasks=[t]),self.ref)['exact'])
    def test_extra_background_request_fails(self):
        t=deepcopy(self.task);t['action']='execute';self.assertFalse(binding_score(dict(tasks=[self.task,t]),self.ref)['exact'])
    def test_correctly_skipped_background_does_not_count_as_request(self):
        t=dict(self.task,role='background',action='skip');self.assertTrue(binding_score(dict(tasks=[self.task,t]),self.ref)['exact'])

if __name__=='__main__':unittest.main()
