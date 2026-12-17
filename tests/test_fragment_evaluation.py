import unittest
from reports.condition_fragments_v1.evaluation import score

class AuxiliaryReviewTests(unittest.TestCase):
    def case(self,allow=True,extra_action='unresolved'):
        cards={i:dict(id=i,target=target,role='requested',status='ready',scope={'major':'英语'},source_text='介绍英语',operation='explain') for i,target in [('p','major_profile'),('r','evidence_review')]}
        execution=dict(trace=[],decisions=[dict(contract_id='p',decision='unresolved',selected_ids=[]),dict(contract_id='r',decision=extra_action,selected_ids=['wrong'] if extra_action=='adopt' else [])])
        reference=dict(tasks=[dict(target='major_profile',scope={'major':'英语'},action='unresolved',required_ids=[],missing_fields=[],attributes={},allow_auxiliary_unresolved_review=allow)])
        return {'task_contracts':cards},execution,reference
    def test_safe_auxiliary_review_allowed_but_strict_retained(self):
        result=score(*self.case());self.assertTrue(result['business_correct']);self.assertFalse(result['strict_business_correct'])
    def test_unrequested_adoption_never_excused(self):self.assertFalse(score(*self.case(extra_action='adopt'))['business_correct'])
    def test_without_predeclared_allowance_remains_failure(self):self.assertFalse(score(*self.case(allow=False))['business_correct'])

if __name__=='__main__':unittest.main()
