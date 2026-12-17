"""AI-authored, source-linked development probes. No human labels are claimed."""
from copy import deepcopy
from collections import Counter
import hashlib,json
from src.evidence_gateway import get_evidence_gateway
from src.evidence_adjudication import canon
import phase4_dataset as old

def expected(target,scope,*,action='adopt',ids=(),missing=()):
    return dict(target=target,scope=canon(scope),action=action,required_ids=list(ids),missing_fields=list(missing))

def cases():
    g=get_evidence_gateway();rows=[]
    def add(panel,question,items,split='holdout',**kw):
        i=len(rows)+1;rows.append(dict(id=f'Q{i:03d}',panel=panel,split=split,question=question,reference=dict(tasks=items),source='AI_authored_source_linked_not_human',human_verified=False,**kw))
    ah=dict(year='2024',province='安徽',subject_track='历史',major='英语')
    def fid(scope,kind='score'):
        matches=[f['id'] for f in g.facts.values() if f['kind']==kind and all(str(f.get({'year':'admission_year','major':'major_norm'}.get(k,k)))==str(v) for k,v in canon(scope).items())]
        assert len(matches)==1,(scope,kind,len(matches));return matches[0]
    score=fid(ah);ah25=dict(ah,year='2025');score25=fid(ah25)
    p='professional_i25721:F001';f='professional_i25727:F001'
    e=lambda target,scope,**kw:expected(target,scope,**kw)
    add('task','2025级新生入校后要不要再核验资格和身体情况？',[e('policy',{'year':'2025'},ids=['charter_2025:F018'])],'development')
    add('task','2026年的宿舍每学年住宿费是多少？',[e('policy',{'year':'2026'},ids=['charter_2026:F019'])],'development')
    add('task','介绍英语专业，并附该介绍页面的发布日期。',[e('major_profile',{'major':'英语'},ids=[p]),e('evidence_metadata',{},ids=[p])],'development')
    add('task','想查2024年英语历史类最低分，我还没确定省份。',[e('admission_min',{'year':'2024','subject_track':'历史','major':'英语'},action='clarify',missing=['province'])],'development')
    add('task','请把安徽历史类英语2024年与2025年的最低分并排列出。',[e('admission_min',ah,ids=[score]),e('admission_min',ah25,ids=[score25])])
    add('task','查2025年安徽历史类英语最低分；再沿用省份、科类和专业，把年度换成2024年查询。',[e('admission_min',ah25,ids=[score25]),e('admission_min',ah,ids=[score])])
    add('task','2024年安徽历史类英语的最低分只作背景；现在只介绍金融学的培养方向。',[e('major_profile',{'major':'金融学'},ids=[f])])
    add('task','不要查2025年安徽历史类英语最低分，改为查询2024年安徽历史类英语最低分。',[e('admission_min',ah,ids=[score])])
    add('task','2024年安徽历史类英语最低分是多少？请再说说该专业的培养特点。',[e('admission_min',ah,ids=[score]),e('major_profile',{'major':'英语'},ids=[p])])
    add('task','查询2024年安徽历史类英语最低分，并列出这条录取数据的原文网址。',[e('admission_min',ah,ids=[score]),e('evidence_metadata',{},ids=[score])])
    add('task','请说明2026年预留计划上限，并附这条规定的发布日期和出处。',[e('policy',{'year':'2026'},ids=['charter_2026:F008']),e('evidence_metadata',{},ids=['charter_2026:F008'])])
    add('task','请查安徽历史类英语最低分，年份还未确定。',[e('admission_min',{'province':'安徽','subject_track':'历史','major':'英语'},action='clarify',missing=['year'])])
    add('task','2024年安徽英语最低分是多少？我尚未说明科类。',[e('admission_min',{'year':'2024','province':'安徽','major':'英语'},action='clarify',missing=['subject_track'])])
    add('task','2024年安徽历史类最低分是多少？专业还没选。',[e('admission_min',{'year':'2024','province':'安徽','subject_track':'历史'},action='clarify',missing=['major'])])
    add('task','请提供原文发布日期，尚未指定要看哪份资料。',[e('evidence_metadata',{},action='clarify',missing=['evidence_reference'])])
    add('task','分别介绍英语与金融学，各自按专业介绍存档回答。',[e('major_profile',{'major':'英语'},ids=[p]),e('major_profile',{'major':'金融学'},ids=[f])])
    add('task','先说金融学的培养方向，再给出金融学介绍页面的来源网址。',[e('major_profile',{'major':'金融学'},ids=[f]),e('evidence_metadata',{},ids=[f])])
    add('task','2025年安徽历史类英语最低分是多少？另外请按2026年章程说明入学复查。',[e('admission_min',ah25,ids=[score25]),e('policy',{'year':'2026'},ids=['charter_2026:F018'])])
    add('task','2026年招生计划由谁确定和公布？不要查询某专业具体人数。',[e('policy',{'year':'2026'},ids=['charter_2026:F007'])])
    add('task','英语专业的介绍页面发布日期是否能直接当作2025年招生政策生效依据？只评估资料，不要另查分数。',[e('review',{},action='unresolved')])

    # Compound cases: reference subtasks and supporting IDs are authored before predictions.
    texts=[
      ('根据2024年章程，招生名额在省份和专业之间如何安排并由谁对外发布？','2024','charter_2024:F008'),
      ('按照2025年章程，留作调节的预留计划最多占多少？','2025','charter_2025:F008'),
      ('按2026年章程说明新生资格与身体情况的复查。','2026','charter_2026:F018'),
      ('2025级同学报到之后，学校会不会再次检查入学资格？','2025','charter_2025:F018'),
      ('2026级新生入校后，身体与录取资格如何再检查？','2026','charter_2026:F018'),
      ('2026年五人间的住宿费每学年是多少？','2026','charter_2026:F019'),
      ('2025年学生公寓的住宿收费标准怎样规定？','2025','charter_2025:F019'),
      ('2024年学校规定的住宿费标准是多少？','2024','charter_2024:F017'),
      ('2026年调整各地生源差异的机动名额，比例上限是多少？','2026','charter_2026:F008'),
      ('2025年新同学进校之后的资格核验与身体检查怎么做？','2025','charter_2025:F018'),
      ('按照2026年章程，各省各专业的招生人数方案由谁制定和发布？','2026','charter_2026:F007'),
      ('2025年章程里，分省分专业计划需要经过什么审批与公布程序？','2025','charter_2025:F007'),
      ('请依据存档介绍说说英语培养目标。',None,p),
      ('金融学专业存档页面介绍的培养特点是什么？',None,f),
      ('请按官方存档介绍计算机科学与技术的培养方向。',None,'professional_i25800:F001'),
      ('根据专业介绍存档，工商管理侧重培养什么能力？',None,'professional_i25794:F001'),
      ('2026年住宿费每生每学年多少钱，适用什么房型？','2026','charter_2026:F019'),
      ('按2024年章程说说新生入学后如何复查。','2024','charter_2024:F016'),
      ('2026年预留计划的占比能否超过百分之一？','2026','charter_2026:F008'),
      ('2026年四人间的住宿费是多少？','2026',None)]
    # Use existing official score/plan facts, but new compound expressions.
    anchors=old.anchors()
    for index,(text,year,ref) in enumerate(texts):
        base=anchors[index%len(anchors)];scope=old.scope_of(base);target='admission_min' if base['kind']=='score' else 'planned_count'
        numeric=str(scope['year'])+'年'+scope['province']+scope['subject_track']+'类'+scope['major']+('最低分' if target=='admission_min' else '招生计划人数')+'请查一下。'
        ttarget='policy' if year else 'major_profile';tscope=dict(year=year) if year else {'major':g.facts[ref].get('major_norm') or {'professional_i25721:F001':'英语','professional_i25727:F001':'金融学','professional_i25800:F001':'计算机科学与技术','professional_i25794:F001':'工商管理'}[ref]}
        if '五人间' in text:tscope['room_type']='5人间'
        if '四人间' in text:tscope['room_type']='4人间'
        items=[e(target,scope,ids=[base['id']]),e(ttarget,tscope,ids=[ref] if ref else [],action='adopt' if ref else 'unresolved')]
        oracle=[dict(id='numeric',target=target,scope=scope),dict(id='text',target=ttarget,scope=tscope,source_text=text)]
        add('knowledge',numeric+'另外，'+text,items,'development' if index<3 else 'holdout',oracle_tasks=oracle)

    # New numeric anchor IDs; all synthetic relationships remain explicit and isolated.
    previous={f['id'] for f in old.anchors()};eligible=[]
    for kind in ['score','plan']:
        fs=[f for f in g.facts.values() if f['kind']==kind];counts=Counter(tuple(f.get(k) for k in ['admission_year','province','subject_track','major_norm']) for f in fs)
        good=[f for f in fs if f['id'] not in previous and all(f.get(k) is not None for k in ['admission_year','province','subject_track','major_norm','category_family','batch_raw','subject_req_raw']) and f['category_family']=='普通' and f['subject_track'] in {'历史','物理'} and not f.get('group_code') and counts[tuple(f[k] for k in ['admission_year','province','subject_track','major_norm'])]==1]
        good.sort(key=lambda f:hashlib.sha256(('readiness:'+f['id']).encode()).hexdigest());eligible.extend(good[:2])
    original=old.anchors
    try:old.anchors=lambda:eligible;raw=old.decision_cases()
    finally:old.anchors=original
    families=['different_year','same_scope_conflict','missing_province','certified_correction','missing_user_province']
    for aidx,anchor in enumerate(eligible):
        for family in families:
            row=next(x for x in raw if x['anchor_id']==anchor['id'] and x['scenario']==family)
            # Recursively rename controlled IDs/URLs in facts, registry and reference.
            fixture=deepcopy(row['fixture']);gold=deepcopy(row['gold']);opaque='R'+hashlib.sha256(('record:'+row['id']).encode()).hexdigest()[:12]
            if fixture:
                f=fixture['facts'][0];oldid=f['id'];oldurl=f['source_url'];newurl='urn:controlled:'+opaque
                mapping={oldid:opaque,oldurl:newurl}
                def replace(v):
                    if isinstance(v,str):return mapping.get(v,v)
                    if isinstance(v,list):return [replace(x) for x in v]
                    if isinstance(v,dict):return {mapping.get(k,k):replace(x) for k,x in v.items()}
                    return v
                fixture=replace(fixture);gold=replace(gold);f=fixture['facts'][0];f['locator']={'record':opaque}
                if f.get('correction_basis'):f['correction_basis']['locator']={'record':opaque,'relation':'supersede'}
                fixture['mutation_log'].append(dict(field='display_identity',before=oldid,after=opaque,purpose='remove_scenario_names_from_method_inputs'))
            scope=row['scope'];q='请查'+scope['year']+'年'+scope.get('province','')+scope['subject_track']+'类'+scope['major']+('最低分。' if row['target']=='admission_min' else '计划人数。')
            add('conflict',q,[],split='development' if aidx==0 else 'holdout',target=row['target'],scope=scope,inventory_ids=row['inventory_ids'],fixture=fixture,decision_reference=gold,scenario=family,anchor_id=anchor['id'])
    assert len(rows)==60 and sum(r['split']=='development' for r in rows)==12
    assert all(r['anchor_id'] not in previous for r in rows if r['panel']=='conflict')
    return rows
