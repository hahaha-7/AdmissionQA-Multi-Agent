"""24 AI-authored development pressure probes; no real logs or human labels."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.evidence_adjudication import canon
from reports.condition_fragments_v2.schema import validate
from reports.condition_fragments_v1.core import infer
from reports.condition_fragments_v1.schema import FIELDS

A=dict(year='2024',province='安徽',subject_track='历史',major='英语')
B=dict(year='2025',province='江苏',subject_track='物理',major='工商管理')
C=dict(year='2024',province='江苏',subject_track='历史',major='金融学')
D=dict(year='2025',province='安徽',subject_track='历史',major='工商管理')
def text(s):return s['year']+'年'+s['province']+s['subject_track']+'类'+s['major']

class Example:
    def __init__(self,id,family,q,control=None):
        self.id=id;self.family=family;self.q=q;self.control=control
        self.frame=dict(fragments=[],tasks=[],attachments=[],shares=[],unknowns=[]);self.expected=[]
    def fragment(self,quote,scope):
        id='f'+str(len(self.frame['fragments'])+1);self.frame['fragments'].append(dict(id=id,quote=quote,occurrence=0,values=scope));return id
    def task(self,target,quote,scope=None,role='requested',action='execute',missing=()):
        id='t'+str(len(self.frame['tasks'])+1);self.frame['tasks'].append(dict(id=id,quote=quote,occurrence=0,role=role,target=target))
        if role=='requested':self.expected.append(dict(task_id=id,target=target,scope=canon(scope or {}),action=action,missing_fields=sorted(missing),request_quote=quote))
        return id
    def attach(self,t,fragments,mode='assert',fields=()):
        self.frame['attachments'].append(dict(id='a'+str(len(self.frame['attachments'])+1),quote=self.q,task_id=t,fragment_ids=fragments,mode=mode,fields=list(fields)))
    def share(self,a,b,fields=FIELDS):
        self.frame['shares'].append(dict(id='s'+str(len(self.frame['shares'])+1),quote=self.q,source_task=a,target_task=b,fields=list(fields)))
    def unknown(self,t,fields,quote):self.frame['unknowns'].append(dict(id='u'+str(len(self.frame['unknowns'])+1),quote=quote,task_id=t,fields=fields))
    def root(self,target,scope,quote,role='requested'):
        t=self.task(target,quote,scope,role);f=self.fragment(text(scope),scope);self.attach(t,[f]);return t
    def finish(self):
        graph=validate(self.q,self.frame);pred=infer(graph);actual=[dict(target=t['target'],scope=t['scope'],action=t['action'],missing_fields=sorted(t['missing_fields'])) for t in pred['tasks'] if t['role']=='requested'];expected=[{k:t[k] for k in ['target','scope','action','missing_fields']} for t in self.expected]
        assert actual==expected,(self.id,actual,expected)
        return dict(id=self.id,family=self.family,question=self.q,control=self.control,source='AI_authored_development_stress_not_real_log',human_verified=False),dict(id=self.id,frame=self.frame,graph=graph,expected=self.expected,source='AI_provisional_reference_not_human_gold',human_verified=False)

def build():
    cases=[]
    def new(family,q,control=None):
        e=Example('PS'+str(len(cases)+1).zfill(3),family,q,control);cases.append(e);return e
    # Multiple people and a competing background packet.
    q=f'先替小林查{text(A)}最低分。小周的信息是{text(B)}，只作背景，不查询。随后给小林同条件招生计划，最后按小林计划中的专业介绍存档培养特点。'
    e=new('multiple_people',q);a=e.root('admission_min',A,'先替小林查'+text(A)+'最低分');e.root('admission_min',B,'小周的信息是'+text(B)+'，只作背景，不查询',role='background');p=e.task('planned_count','随后给小林同条件招生计划',A);e.share(a,p);r=e.task('major_profile','最后按小林计划中的专业介绍存档培养特点',{'major':'英语'});e.share(p,r,['major'])
    q=f'小林按{text(A)}先查最低分；小周的条件为{text(B)}，第二项只按他自己的年度解释新生复查政策。第三项回到小林，沿用小林最低分的条件查招生计划；第四项按小林计划中的专业给存档培养介绍。'
    e=new('multiple_people',q);a=e.root('admission_min',A,'小林按'+text(A)+'先查最低分');b=e.task('policy','第二项只按他自己的年度解释新生复查政策',{'year':'2025'});f=e.fragment(text(B),B);e.attach(b,[f],fields=['year']);p=e.task('planned_count','第三项回到小林，沿用小林最低分的条件查招生计划',A);e.share(a,p);r=e.task('major_profile','第四项按小林计划中的专业给存档培养介绍',{'major':'英语'});e.share(p,r,['major'])
    q=f'小陈的信息是{text(B)}，本次不查询。先替小林按{text(A)}查招生计划；第二项沿用小林计划条件查最低分；第三项介绍第二项那个专业的存档培养特点。'
    e=new('multiple_people',q);e.root('planned_count',B,'小陈的信息是'+text(B)+'，本次不查询',role='background');p=e.root('planned_count',A,'先替小林按'+text(A)+'查招生计划');a=e.task('admission_min','第二项沿用小林计划条件查最低分',A);e.share(p,a);r=e.task('major_profile','第三项介绍第二项那个专业的存档培养特点',{'major':'英语'});e.share(a,r,['major'])
    q=f'我的条件是2024年历史类英语，省份还没定。朋友的信息为{text(B)}，只作背景。先查我的最低分，随后同条件查招生计划，最后介绍英语专业的存档培养特点。'
    e=new('multiple_people',q,'user_missing_province');e.root('admission_min',B,'朋友的信息为'+text(B)+'，只作背景',role='background');partial={k:v for k,v in A.items() if k!='province'};a=e.task('admission_min','先查我的最低分',partial,action='clarify',missing=['province']);f=e.fragment('2024年历史类英语',partial);e.attach(a,[f]);e.unknown(a,['province'],'省份还没定');p=e.task('planned_count','随后同条件查招生计划',partial,action='clarify',missing=['province']);e.share(a,p);r=e.task('major_profile','最后介绍英语专业的存档培养特点',{'major':'英语'});e.share(a,r,['major'])
    # Explicit ordering prevents same-metric comparisons from hiding swaps.
    A25=dict(A,year='2025')
    for v,(left,right) in enumerate([(A,A25),(A,A25),(A,D),(A,B)]):
        if v==0:q=f'先查{text(left)}最低分，再查{text(right)}最低分。接着按这两项的先后顺序，分别给出各自同条件的招生计划，不要把两年的条件互换。'
        elif v==1:q=f'先给{text(left)}招生计划；第二项只把年度改为2025年，也查招生计划。随后依次给出第一项同条件最低分、第二项同条件最低分。'
        else:q=f'第一项查{text(left)}最低分，第二项查{text(right)}最低分；第三项只沿用第一项条件查计划，第四项只沿用第二项条件查计划。'
        e=new('two_year_comparison',q)
        if v==1:
            a=e.root('planned_count',left,'先给'+text(left)+'招生计划');b=e.task('planned_count','第二项只把年度改为2025年，也查招生计划',right);e.share(a,b);f=e.fragment('只把年度改为2025年',{'year':'2025'});e.attach(b,[f],'override');c=e.task('admission_min','随后依次给出第一项同条件最低分',left);e.share(a,c);d=e.task('admission_min','第二项同条件最低分',right);e.share(b,d)
        else:
            a=e.root('admission_min',left,('先查' if v==0 else '第一项查')+text(left)+'最低分');b=e.root('admission_min',right,('再查' if v==0 else '第二项查')+text(right)+'最低分');c=e.task('planned_count','接着按这两项的先后顺序' if v==0 else '第三项只沿用第一项条件查计划',left);e.share(a,c);d=e.task('planned_count','分别给出各自同条件的招生计划' if v==0 else '第四项只沿用第二项条件查计划',right);e.share(b,d)
    # Explicit field overrides followed by additional dependants.
    q=f'先查{text(A)}最低分。第二项查计划，沿用首项但仅把年度改为2025年。第三项完全沿用第二项计划条件查最低分；第四项按第三项的专业介绍存档培养特点。'
    e=new('single_field_override',q);a=e.root('admission_min',A,'先查'+text(A)+'最低分');p=e.task('planned_count','第二项查计划，沿用首项但仅把年度改为2025年',A25);e.share(a,p);e.attach(p,[e.fragment('仅把年度改为2025年',{'year':'2025'})],'override');b=e.task('admission_min','第三项完全沿用第二项计划条件查最低分',A25);e.share(p,b);r=e.task('major_profile','第四项按第三项的专业介绍存档培养特点',{'major':'英语'});e.share(b,r,['major'])
    AM=dict(A,major='工商管理')
    q=f'第一项查{text(A)}最低分。第二项查招生计划，只把专业改为工商管理，其余沿用第一项。第三项按第二项专业介绍存档培养特点；第四项按第二项的年度解释新生复查政策。'
    e=new('single_field_override',q);a=e.root('admission_min',A,'第一项查'+text(A)+'最低分');p=e.task('planned_count','第二项查招生计划，只把专业改为工商管理，其余沿用第一项',AM);e.share(a,p);e.attach(p,[e.fragment('只把专业改为工商管理',{'major':'工商管理'})],'override');r=e.task('major_profile','第三项按第二项专业介绍存档培养特点',{'major':'工商管理'});e.share(p,r,['major']);pol=e.task('policy','第四项按第二项的年度解释新生复查政策',{'year':'2024'});e.share(p,pol,['year'])
    AP=dict(A,province='江苏')
    q=f'先给{text(A)}最低分。随后查计划，省份改为江苏，年度科类专业仍用首项。再按这项计划的完整条件给最低分，最后介绍这项计划对应专业的存档培养特点。'
    e=new('single_field_override',q);a=e.root('admission_min',A,'先给'+text(A)+'最低分');p=e.task('planned_count','随后查计划，省份改为江苏，年度科类专业仍用首项',AP);e.share(a,p);e.attach(p,[e.fragment('省份改为江苏',{'province':'江苏'})],'override');b=e.task('admission_min','再按这项计划的完整条件给最低分',AP);e.share(p,b);r=e.task('major_profile','最后介绍这项计划对应专业的存档培养特点',{'major':'英语'});e.share(p,r,['major'])
    q=f'第一项查{text(A)}最低分；第二项沿用第一项，但年度改为2025年查计划。第三项回到第一项，仅把专业改为工商管理查最低分；第四项介绍第三项专业的存档培养特点。'
    e=new('single_field_override',q);a=e.root('admission_min',A,'第一项查'+text(A)+'最低分');p=e.task('planned_count','第二项沿用第一项，但年度改为2025年查计划',A25);e.share(a,p);e.attach(p,[e.fragment('年度改为2025年',{'year':'2025'})],'override');b=e.task('admission_min','第三项回到第一项，仅把专业改为工商管理查最低分',AM);e.share(a,b);e.attach(b,[e.fragment('仅把专业改为工商管理',{'major':'工商管理'})],'override');r=e.task('major_profile','第四项介绍第三项专业的存档培养特点',{'major':'工商管理'});e.share(b,r,['major'])
    # Forward references, interleaving and genuine unresolved reference.
    q=f'第一项招生计划的条件就是后面小林最低分那项。小周的信息是{text(B)}，仅作背景。第二项请查小林{text(A)}最低分；第三项按第一项计划对应的专业介绍存档培养特点。'
    e=new('cross_task_reference',q);p=e.task('planned_count','第一项招生计划的条件就是后面小林最低分那项',A);e.root('admission_min',B,'小周的信息是'+text(B)+'，仅作背景',role='background');a=e.root('admission_min',A,'第二项请查小林'+text(A)+'最低分');e.share(a,p);r=e.task('major_profile','第三项按第一项计划对应的专业介绍存档培养特点',{'major':'英语'});e.share(p,r,['major'])
    q=f'先查{text(A)}最低分；再查{text(B)}招生计划。第三项回到第一项，查第一项同条件计划；第四项沿用第三项计划条件，再查最低分。'
    e=new('cross_task_reference',q);a=e.root('admission_min',A,'先查'+text(A)+'最低分');e.root('planned_count',B,'再查'+text(B)+'招生计划');p=e.task('planned_count','第三项回到第一项，查第一项同条件计划',A);e.share(a,p);b=e.task('admission_min','第四项沿用第三项计划条件，再查最低分',A);e.share(p,b)
    q=f'先查{text(A)}最低分，然后沿用条件查计划。另一个人提到{text(B)}，这只是背景。最后仍承接刚才计划里的专业，介绍其存档培养特点。'
    e=new('cross_task_reference',q);a=e.root('admission_min',A,'先查'+text(A)+'最低分');p=e.task('planned_count','然后沿用条件查计划',A);e.share(a,p);e.root('planned_count',B,'另一个人提到'+text(B)+'，这只是背景',role='background');r=e.task('major_profile','最后仍承接刚才计划里的专业，介绍其存档培养特点',{'major':'英语'});e.share(p,r,['major'])
    q=f'先给小林{text(A)}最低分，再给小周{text(C)}招生计划。最后查“他”的最低分；这里的“他”到底指小林还是小周还没决定，请保留共同条件，先确认不同的条件。'
    e=new('cross_task_reference',q,'genuine_ambiguous_person');a=e.root('admission_min',A,'先给小林'+text(A)+'最低分');b=e.root('planned_count',C,'再给小周'+text(C)+'招生计划');r=e.task('admission_min','最后查“他”的最低分',{'year':'2024','subject_track':'历史'},action='clarify',missing=['province','major']);e.attach(r,[e.frame['fragments'][0]['id'],e.frame['fragments'][1]['id']],'alternative')
    # Background and cancellation are not new requests; explicit sharing remains legal.
    q=f'{text(B)}最低分只是以前聊过的背景，这次不查。实际先查{text(A)}最低分，随后查同条件计划，最后介绍该计划专业的存档培养特点。'
    e=new('background_negation',q);e.root('admission_min',B,text(B)+'最低分只是以前聊过的背景，这次不查',role='background');a=e.root('admission_min',A,'实际先查'+text(A)+'最低分');p=e.task('planned_count','随后查同条件计划',A);e.share(a,p);r=e.task('major_profile','最后介绍该计划专业的存档培养特点',{'major':'英语'});e.share(p,r,['major'])
    q=f'不要查{text(B)}最低分。请先查{text(A)}招生计划，再按这项计划条件查最低分，最后介绍这项计划对应专业的存档培养特点。'
    e=new('background_negation',q);e.root('admission_min',B,'不要查'+text(B)+'最低分',role='negated');p=e.root('planned_count',A,'请先查'+text(A)+'招生计划');a=e.task('admission_min','再按这项计划条件查最低分',A);e.share(p,a);r=e.task('major_profile','最后介绍这项计划对应专业的存档培养特点',{'major':'英语'});e.share(p,r,['major'])
    q=f'{text(A)}最低分这项取消，不执行，但这些条件仍保留。第一项实际请求是同条件招生计划；第二项按该计划的专业介绍存档培养特点；第三项按该计划年度解释新生复查政策。'
    e=new('background_negation',q,'cancelled_request_can_supply_explicit_conditions');a=e.root('admission_min',A,text(A)+'最低分这项取消，不执行，但这些条件仍保留',role='negated');p=e.task('planned_count','第一项实际请求是同条件招生计划',A);e.share(a,p);r=e.task('major_profile','第二项按该计划的专业介绍存档培养特点',{'major':'英语'});e.share(p,r,['major']);pol=e.task('policy','第三项按该计划年度解释新生复查政策',{'year':'2024'});e.share(p,pol,['year'])
    q=f'小周{text(B)}的最低分和计划都只是背景，不执行。先查我的{text(A)}最低分，再给同条件招生计划，最后介绍该专业存档的培养特点。'
    e=new('background_negation',q);f=e.fragment(text(B),B)
    for target in ['admission_min','planned_count']:
        b=e.task(target,'小周'+text(B)+'的最低分和计划都只是背景，不执行',B,role='background');e.attach(b,[f])
    a=e.root('admission_min',A,'先查我的'+text(A)+'最低分');p=e.task('planned_count','再给同条件招生计划',A);e.share(a,p);r=e.task('major_profile','最后介绍该专业存档的培养特点',{'major':'英语'});e.share(p,r,['major'])
    # Interleaved table/text tasks with distinct years and entity sharing.
    q=f'第一项查{text(A)}最低分；第二项同条件招生计划。第三项另按2025年招生章程解释新生复查；第四项回到第一项专业，介绍存档培养特点，不继承政策年度。'
    e=new('heterogeneous_interleaving',q);a=e.root('admission_min',A,'第一项查'+text(A)+'最低分');p=e.task('planned_count','第二项同条件招生计划',A);e.share(a,p);pol=e.task('policy','第三项另按2025年招生章程解释新生复查',{'year':'2025'});e.attach(pol,[e.fragment('另按2025年招生章程',{'year':'2025'})]);r=e.task('major_profile','第四项回到第一项专业，介绍存档培养特点，不继承政策年度',{'major':'英语'});e.share(a,r,['major'])
    q=f'先查{text(A)}招生计划；然后按2025年招生章程解释新生复查。第三项最低分只沿用第一项计划条件；第四项介绍第一项计划专业的存档培养特点。'
    e=new('heterogeneous_interleaving',q);p=e.root('planned_count',A,'先查'+text(A)+'招生计划');pol=e.task('policy','然后按2025年招生章程解释新生复查',{'year':'2025'});e.attach(pol,[e.fragment('按2025年招生章程',{'year':'2025'})]);a=e.task('admission_min','第三项最低分只沿用第一项计划条件',A);e.share(p,a);r=e.task('major_profile','第四项介绍第一项计划专业的存档培养特点',{'major':'英语'});e.share(p,r,['major'])
    q=f'第一项查{text(B)}最低分；第二项另按2024年章程解释新生复查。第三项回到第一项，沿用第一项条件查招生计划；第四项介绍第三项计划专业的存档培养特点。'
    e=new('heterogeneous_interleaving',q);a=e.root('admission_min',B,'第一项查'+text(B)+'最低分');pol=e.task('policy','第二项另按2024年章程解释新生复查',{'year':'2024'});e.attach(pol,[e.fragment('另按2024年章程',{'year':'2024'})]);p=e.task('planned_count','第三项回到第一项，沿用第一项条件查招生计划',B);e.share(a,p);r=e.task('major_profile','第四项介绍第三项计划专业的存档培养特点',{'major':'工商管理'});e.share(p,r,['major'])
    q=f'先查{text(A)}最低分，再按同条件查招生计划。第三项沿用这项计划的年度解释新生复查；第四项沿用这项计划的专业介绍存档培养特点，不能从第三项政策任务猜专业。'
    e=new('heterogeneous_interleaving',q);a=e.root('admission_min',A,'先查'+text(A)+'最低分');p=e.task('planned_count','再按同条件查招生计划',A);e.share(a,p);pol=e.task('policy','第三项沿用这项计划的年度解释新生复查',{'year':'2024'});e.share(p,pol,['year']);r=e.task('major_profile','第四项沿用这项计划的专业介绍存档培养特点，不能从第三项政策任务猜专业',{'major':'英语'});e.share(p,r,['major'])
    assert len(cases)==24
    pairs=[e.finish() for e in cases];return [x[0] for x in pairs],[x[1] for x in pairs]

if __name__=='__main__':
    a,b=build();print('24 development probes validated; AI provisional references')
