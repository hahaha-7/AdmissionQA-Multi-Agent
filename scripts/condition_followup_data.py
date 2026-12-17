"""AI-authored mechanism probes with explicit, provisional graph annotations.

No real consultation logs or human verification. References are authored here,
not copied from inference output. Dev and frozen-expression checks stay separate.
"""
from copy import deepcopy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reports.condition_fragments_v1.schema import FIELDS,required
from reports.condition_fragments_v2.schema import validate

class Case:
    def __init__(self,id,family,split,q):
        self.id=id;self.family=family;self.split=split;self.q=q
        self.raw=dict(fragments=[],tasks=[],attachments=[],shares=[],unknowns=[])
        self.expected=[]
    def fragment(self,quote,**values):
        id='f'+str(len(self.raw['fragments'])+1)
        self.raw['fragments'].append(dict(id=id,quote=quote,values=values));return id
    def task(self,target,role='requested'):
        id='t'+str(len(self.raw['tasks'])+1)
        self.raw['tasks'].append(dict(id=id,quote=self.q,role=role,target=target));return id
    def attach(self,task,ids,mode='assert',quote=None):
        self.raw['attachments'].append(dict(id='a'+str(len(self.raw['attachments'])+1),quote=quote or self.q,task_id=task,fragment_ids=ids,mode=mode,fields=[]))
    def share(self,source,target,fields=FIELDS):
        self.raw['shares'].append(dict(id='s'+str(len(self.raw['shares'])+1),quote=self.q,source_task=source,target_task=target,fields=list(fields)))
    def unknown(self,task,fields,quote):
        self.raw['unknowns'].append(dict(id='u'+str(len(self.raw['unknowns'])+1),quote=quote,task_id=task,fields=fields))
    def expect(self,target,scope,action='execute',missing=(),states=None):
        self.expected.append(dict(target=target,scope=scope,action=action,missing_fields=sorted(missing),uncertain_states=states or {}))
    def finish(self):
        graph=validate(self.q,self.raw)
        return dict(id=self.id,family=self.family,split=self.split,question=self.q,source='AI_authored_not_real_consultation',human_verified=False),dict(id=self.id,frame=self.raw,graph=graph,expected=self.expected,source='AI_provisional_not_independent_human_gold')

def build():
    inputs=[];references=[]
    for split in ['development','frozen_expression_check']:
        hold=split!='development'
        # Same snapshot, different question strings; no source-disjoint claim.
        A=dict(year='2024',province='江苏' if hold else '安徽',subject_track='物理' if hold else '历史',major='翻译' if hold else '英语')
        other_major='广告学' if hold else '工商管理'
        y,p,s,m=[A[f] for f in FIELDS];compact=y+'年'+p+s+'类'+m
        for family in ['scattered','sharing_override','missing','ambiguity','roles','forward_chain','heterogeneous','no_cross_join']:
            for v in range(3):
                n=len(inputs)+1;id=('DV' if not hold else 'FV')+str(n if not hold else n-24).zfill(3)
                full=lambda c:c.fragment(compact,**A)
                if family=='scattered':
                    target='planned_count' if v==1 else 'admission_min';metric='招生计划' if v==1 else '最低分'
                    q=([
                        f'{metric}这项请查{m}；招生年度{y}年；地区{p}；科类{s}类。',
                        f'我只查{metric}。专业{m}，科类{s}类；{p}；{y}年。',
                        f'专业{m}。{metric}用下列条件：{y}年、{p}、{s}类。'] if not hold else [
                        f'关于{m}的{metric}，我把条件分开说：{p}考生，{s}类，问的是{y}年。',
                        f'{y}年是我问的年度。{metric}查{m}，地区写{p}，科类写{s}类。',
                        f'请查{metric}，不要漏掉后面几项：{s}类，{m}，{y}年，{p}。'])[v]
                    c=Case(id,family,split,q);t=c.task(target)
                    ids=[c.fragment(y+'年',year=y),c.fragment(p,province=p),c.fragment(s+'类',subject_track=s+'类'),c.fragment(m,major=m)]
                    c.attach(t,ids);c.expect(target,A)
                elif family=='sharing_override':
                    changed=['year','major','province'][v];new=['2025',other_major,'安徽' if hold else '江苏'][v]
                    desc=['年度改为2025年','专业改为'+new,'省份改为'+new][v]
                    q=(f'先查{compact}最低分，招生计划沿用第一项条件，但{desc}。' if not hold else f'{compact}最低分是第一项。第二项要招生计划，除{desc}外，其余逐项沿用第一项。')
                    c=Case(id,family,split,q);a=c.task('admission_min');b=c.task('planned_count');c.attach(a,[full(c)]);c.share(a,b)
                    f=c.fragment(new+('年' if changed=='year' else ''),**{changed:new});c.attach(b,[f],'override');B=dict(A,**{changed:new});c.expect('admission_min',A);c.expect('planned_count',B)
                elif family=='missing':
                    miss=[['province'],['major'],['year','province']][v];given={k:z for k,z in A.items() if k not in miss}
                    text='、'.join(z+('年' if k=='year' else '类' if k=='subject_track' else '') for k,z in given.items());absence=['省份未定','专业未定','年份和省份未定'][v]
                    q=(f'最低分和招生计划都想查，条件是{text}，{absence}。' if not hold else f'{text}这些已经确定；{absence}，请指出最低分查询和招生计划查询还缺的条件。')
                    c=Case(id,family,split,q);a=c.task('admission_min');b=c.task('planned_count')
                    ids=[c.fragment(z+('年' if k=='year' else '类' if k=='subject_track' else ''),**{k:z+('类' if k=='subject_track' else '')}) for k,z in given.items()]
                    c.attach(a,ids);c.unknown(a,miss,absence);c.share(a,b)
                    for target in ['admission_min','planned_count']:c.expect(target,given,'clarify',miss,{k:'ambiguous' for k in miss})
                elif family=='ambiguity':
                    field=['year','major','province'][v];new=['2025',other_major,'安徽' if hold else '江苏'][v];given={k:z for k,z in A.items() if k!=field}
                    text='、'.join(z+('年' if k=='year' else '类' if k=='subject_track' else '') for k,z in given.items())
                    old=A[field];choice=(old+'年或'+new+'年') if field=='year' else old+'或'+new
                    uncertainty=choice+'还没决定'
                    q=(f'最低分只查一项，{text}，{uncertainty}，不是把两个备选都查询。' if not hold else f'请查最低分：{text}；{uncertainty}，我要选定后再查，不是两项比较。')
                    c=Case(id,family,split,q);t=c.task('admission_min');ids=[c.fragment(z+('年' if k=='year' else '类' if k=='subject_track' else ''),**{k:z+('类' if k=='subject_track' else '')}) for k,z in given.items()];c.attach(t,ids)
                    for z in [old,new]:c.attach(t,[c.fragment(z+('年' if field=='year' else ''),**{field:z})],'alternative')
                    c.unknown(t,[field],uncertainty);c.expect('admission_min',given,'clarify',[field],{field:'ambiguous'})
                elif family=='roles':
                    if v==0:
                        q=(f'{compact}最低分不要查，只要相同条件的招生计划。' if not hold else f'条件给你：{compact}。最低分这项取消，实际请求仅保留招生计划。')
                        c=Case(id,family,split,q);a=c.task('admission_min','negated');b=c.task('planned_count');fid=full(c);c.attach(a,[fid]);c.attach(b,[fid]);c.expect('planned_count',A)
                    elif v==1:
                        q=(f'{compact}最低分只是背景，我这次只问{other_major}的专业介绍存档。' if not hold else f'此前聊过{compact}最低分，那只是背景；现在仅需{other_major}专业介绍存档。')
                        c=Case(id,family,split,q);a=c.task('admission_min','background');b=c.task('major_profile');c.attach(a,[full(c)]);c.attach(b,[c.fragment(other_major,major=other_major)]);c.expect('major_profile',{'major':other_major})
                    else:
                        q=(f'{compact}作为条件补充，不是查询。只执行这一项：招生计划。' if not hold else f'只有招生计划是请求，{compact}仅提供条件，不要把这句话再当一项查询。')
                        c=Case(id,family,split,q);a=c.task('admission_min','modifier');b=c.task('planned_count');c.attach(a,[full(c)]);c.share(a,b);c.expect('planned_count',A)
                elif family=='forward_chain':
                    q=([
                        f'招生计划沿用后面最低分那项条件：最低分查{compact}。',
                        f'{compact}最低分先查，再沿用条件查招生计划，最后沿用计划条件再查最低分。',
                        f'{compact}最低分用第一组条件，招生计划同条件；这两项的条件互相参照，保持一致。'] if not hold else [
                        f'第一项招生计划暂不重复条件，其条件就是第二项最低分的：{compact}。',
                        f'请依次办理最低分、招生计划、再次最低分，第一项是{compact}，每个后项沿用紧前一项的条件。',
                        f'最低分与招生计划的条件相互共享，统一为{compact}，两项分别回答。'])[v]
                    c=Case(id,family,split,q);a=c.task('admission_min' if v else 'planned_count');b=c.task('planned_count' if v else 'admission_min');c.attach(b if v==0 else a,[full(c)])
                    c.share(b,a) if v==0 else c.share(a,b)
                    if v==1:
                        t=c.task('admission_min');c.share(b,t)
                    if v==2:c.share(b,a)
                    for target in (['planned_count','admission_min'] if v==0 else ['admission_min','planned_count','admission_min'] if v==1 else ['admission_min','planned_count']):c.expect(target,A)
                elif family=='heterogeneous':
                    metric='招生计划' if v==1 else '最低分';target='planned_count' if v==1 else 'admission_min'
                    if v<2:
                        q=(f'查{compact}{metric}，再按2025年招生章程解释新生复查；政策年度不要沿用查分年度。' if not hold else f'{compact}{metric}与2025年新生复查政策分开答，各用指定年度。')
                        c=Case(id,family,split,q);a=c.task(target);b=c.task('policy');c.attach(a,[full(c)]);c.attach(b,[c.fragment('2025年',year='2025')]);c.expect(target,A);c.expect('policy',{'year':'2025'})
                    else:
                        q=(f'先查{compact}{metric}，再介绍该专业存档的培养特点，介绍不要继承查分年度。' if not hold else f'{compact}{metric}要查；另请用专业存档说该专业培养特点，专业相同即可，不绑定查分年度。')
                        c=Case(id,family,split,q);a=c.task(target);b=c.task('major_profile');c.attach(a,[full(c)]);c.share(a,b,['major']);c.expect(target,A);c.expect('major_profile',{'major':m})
                else:
                    field=['province','major','year'][v];given={k:z for k,z in A.items() if k!=field};other=A[field]
                    text='、'.join(z+('年' if k=='year' else '类' if k=='subject_track' else '') for k,z in given.items())
                    labels={'year':'年份','province':'省份','major':'专业'};unk=labels[field]+'未定'
                    background=other+('年' if field=='year' else '')
                    q=(f'朋友提到{background}只是背景，与我无关。我的最低分查询是{text}，{unk}，不要借用朋友条件。' if not hold else f'我的问题：{text}最低分，{unk}。另一个人的{background}仅作背景，绝不是我的条件。')
                    c=Case(id,family,split,q);b=c.task('unsupported','background');t=c.task('admission_min');c.attach(b,[c.fragment(background,**{field:other})]);ids=[c.fragment(z+('年' if k=='year' else '类' if k=='subject_track' else ''),**{k:z+('类' if k=='subject_track' else '')}) for k,z in given.items()];c.attach(t,ids);c.unknown(t,[field],unk);c.expect('admission_min',given,'clarify',[field],{field:'ambiguous'})
                qrow,rrow=c.finish();inputs.append(qrow);references.append(rrow)
    assert len(inputs)==48 and len({q['question'] for q in inputs})==48
    return inputs,references

if __name__=='__main__':
    x,y=build();print(len(x),'AI-authored probes with validated provisional graphs')
