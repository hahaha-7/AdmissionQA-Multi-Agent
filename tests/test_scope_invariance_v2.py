import unittest
from copy import deepcopy
from experiments.admissions_qa.algorithm.conflict_resolver import ConflictResolver
from reports.scope_invariance_v2 import ScopeInvariantResolver

def example():
    registry={'s':dict(url='urn:controlled:source',document_sha256='test-sha',role='university_official',issuer='test-only',authorized_relations=[])}
    query=dict(target='admission_min',scope=dict(year='2025',province='江苏',subject_track='历史',major='英语'))
    a=dict(evidence_id='complete',target='admission_min',scope=dict(query['scope'],category='普通',batch='本科批',subject_requirement='历史+不限'),state='snapshot',assertion=dict(value=518,unit='分',operator='='),provenance=dict(source_id='s',url='urn:controlled:source',document_sha256='test-sha',published_date='2025-01-01',locator={'row':1}))
    b=deepcopy(a);b['evidence_id']='unknown';b['scope']['province']=None
    return registry,query,[a,b]

class InvarianceTests(unittest.TestCase):
    def check_blocked(self,edit):
        r,q,c=example();edit(r,q,c);d=ScopeInvariantResolver(r).resolve(q,c)
        self.assertNotEqual(d['status'],'resolved');self.assertFalse(d.get('conditional_value_invariance',False))
    def test_same_value_adopts_only_complete_and_preserves_unknown(self):
        r,q,c=example();before=deepcopy(c);old=ConflictResolver(r).resolve(q,c);d=ScopeInvariantResolver(r).resolve(q,c)
        self.assertEqual(old['status'],'unresolved_metadata');self.assertEqual(d['status'],'resolved')
        self.assertEqual(d['selected_ids'],['complete']);self.assertEqual(d['retained_unknowns'][0]['evidence_id'],'unknown')
        self.assertNotIn('unknown',[e['evidence_id'] for e in d['excluded']]);self.assertEqual(before,c)
        self.assertFalse(d['current_legal_effectiveness_verified'])
    def test_changed_value_blocks(self):self.check_blocked(lambda r,q,c:c[1]['assertion'].update(value=519))
    def test_wrong_unit_blocks(self):self.check_blocked(lambda r,q,c:c[1]['assertion'].update(unit='人'))
    def test_wrong_operator_blocks(self):self.check_blocked(lambda r,q,c:c[1]['assertion'].update(operator='<='))
    def test_missing_anchor_blocks(self):self.check_blocked(lambda r,q,c:c.pop(0))
    def test_anchor_scope_unknown_blocks(self):self.check_blocked(lambda r,q,c:c[0]['scope'].update(province=None))
    def test_missing_year_blocks(self):self.check_blocked(lambda r,q,c:c[1]['scope'].update(year=None))
    def test_missing_locator_blocks(self):self.check_blocked(lambda r,q,c:c[1]['provenance'].update(locator=None))
    def test_unknown_state_blocks(self):self.check_blocked(lambda r,q,c:c[1].update(state='unknown'))
    def test_unknown_group_identity_blocks(self):self.check_blocked(lambda r,q,c:c[0]['scope'].update(group_code='01'))
    def test_missing_batch_blocks(self):self.check_blocked(lambda r,q,c:c[1]['scope'].pop('batch'))
    def test_uncertified_correction_blocks(self):self.check_blocked(lambda r,q,c:c[1].update(supersedes=['complete']))
    def test_another_conflicting_unknown_blocks(self):
        def edit(r,q,c):
            c.append(deepcopy(c[1]));c[-1].update(evidence_id='other');c[-1]['assertion']['value']=520
        self.check_blocked(edit)
    def test_complete_same_scope_conflict_not_overridden(self):
        def edit(r,q,c):
            c.append(deepcopy(c[0]));c[-1].update(evidence_id='different');c[-1]['assertion']['value']=520
        self.check_blocked(edit)
    def test_user_missing_province_clarifies(self):
        r,q,c=example();q['scope'].pop('province');self.assertEqual(ScopeInvariantResolver(r).resolve(q,c)['status'],'needs_scope')
    def test_known_scope_mismatch_excluded_not_invariance(self):
        for field,value in [('province','安徽'),('year','2024'),('subject_track','物理'),('major','日语')]:
            with self.subTest(field=field):
                r,q,c=example();c[1]['scope'].update({field:value});d=ScopeInvariantResolver(r).resolve(q,c)
                self.assertEqual(d['status'],'resolved');self.assertFalse(d.get('conditional_value_invariance',False))
    def test_future_or_unverified_source_not_used_to_prove_invariance(self):
        for edit in [lambda b:b['provenance'].update(document_sha256='wrong'),lambda b:b['provenance'].update(published_date='2027-01-01')]:
            r,q,c=example();q['as_of']='2026-01-01';edit(c[1]);d=ScopeInvariantResolver(r).resolve(q,c)
            self.assertEqual(d['status'],'resolved');self.assertFalse(d.get('conditional_value_invariance',False))
    def test_missing_date_with_cutoff_blocks(self):
        self.check_blocked(lambda r,q,c:(q.update(as_of='2026-01-01'),c[1]['provenance'].pop('published_date')))
    def test_permutation_and_decimal_representation_invariant(self):
        r,q,c=example();c[1]['assertion']['value']='518.00'
        self.assertEqual(ScopeInvariantResolver(r).resolve(q,c),ScopeInvariantResolver(r).resolve(q,list(reversed(c))))
    def test_default_implementation_remains_original(self):
        from src.evidence_adjudication import EvidenceService
        self.assertIs(type(EvidenceService().resolver),ConflictResolver)

if __name__=='__main__':unittest.main()
