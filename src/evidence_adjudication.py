"""Native snapshot applicability adapter over the existing field-level resolver.

No learned conflict detector or general textual entailment is claimed here.
The app owns the source/correction registry; question text cannot authorize it.
"""
from copy import deepcopy
from functools import lru_cache
from urllib.parse import urlparse
import re
from src.evidence_gateway import get_evidence_gateway
from experiments.admissions_qa.algorithm.conflict_resolver import ConflictResolver

MAP={'year':'admission_year','province':'province','subject_track':'subject_track','major':'major_norm'}
REQUIRED=('year','province','subject_track','major')
NAMES={'year':'招生年度','province':'省份','subject_track':'科类','major':'专业','batch':'批次','category':'招生类别','room_type':'宿舍类型','subject_requirement':'具体选科要求','group_code':'专业组'}
TOPICS={'lodging':('住宿费',),'reserve':('预留计划',),'reinspection':('复查',),'plan_rules':('分省分专业招生计划','公布')}

def canon(scope):
    result={k:(str(v).removesuffix('类') if k=='subject_track' else str(v)) for k,v in scope.items() if v is not None}
    if result.get('category')=='普通类':result['category']='普通'
    if result.get('batch') in {'普通本科批','本科批次'}:result['batch']='本科批'
    if 'subject_requirement' in result:result['subject_requirement']=re.sub(r'\s+','',result['subject_requirement'])
    return result

def outcome(status,decision='unresolved',**kwargs):
    return dict(status=status,decision=decision,selected_ids=[],missing_fields=[],current_effectiveness_verified=False,**kwargs)

def profile_major(fact):
    return fact.get('major_norm') or re.sub(r'^\s*\d+\s*[-－、.]\s*','',fact.get('title','')).strip()

def profile_entities(fact):return [s.strip() for s in re.split(r'[、,，]',profile_major(fact)) if s.strip()]

def topic_of(text):
    if '住宿' in text:return 'lodging'
    if '预留' in text:return 'reserve'
    if '复查' in text:return 'reinspection'
    if '计划' in text and re.search(r'确定|公布|制定|编制',text):return 'plan_rules'
    return None

def card_scope(card):
    scope=canon(card.get('scope',{}));text=card.get('source_text','')
    years=set(re.findall(r'(?<!\d)(\d{4})年',text))
    if card['target']=='major_profile':
        # Reusing a SQL entity does not assert that its profile applies in that year.
        scope={k:v for k,v in scope.items() if k=='major'}
        segments=re.split(r'[，,；;。]|(?:然后|随后|接着|再)(?=介绍|按|说明|说)',text)
        explicit=[y for segment in segments if re.search(r'介绍|培养|课程|就业|专业信息',segment) for y in re.findall(r'(\d{4})年',segment)]
        if len(set(explicit))==1:scope['year']=explicit[0]
        elif '同年' in text and card.get('scope',{}).get('year') is not None:scope['year']=str(card['scope']['year'])
    else:
        if card['target']=='policy':
            from src.scope_literals import room_mentions
            rooms={canonical for _,canonical,_ in room_mentions(text)}
            scope={k:v for k,v in scope.items() if k=='year' or v in text or (k=='room_type' and v in rooms)}
        if 'year' not in scope and len(years)==1:scope['year']=next(iter(years))
    return scope

class EvidenceService:
    def __init__(self,gateway=None,*,fixture=None):
        self.gateway=gateway or get_evidence_gateway();self.facts=deepcopy(self.gateway.facts)
        self.registry={sid:dict(url=s['url'],document_sha256=s['sha256'],issuer='南京师范大学中北学院',
            role='university_official' if urlparse(s['url']).hostname=='zs.nnudy.edu.cn' else 'third_party',authorized_relations=[])
            for sid,s in self.gateway.sources.items()}
        self.controlled=fixture is not None;self.fixture=deepcopy(fixture)
        if fixture:
            for fid in fixture.get('omit_ids',[]):self.facts.pop(fid,None)
            for f in fixture.get('facts',[]):
                if f['id'] in self.facts or not f.get('synthetic_controlled') or not f['source_url'].startswith('urn:controlled:'):raise ValueError('invalid controlled evidence')
                self.facts[f['id']]=deepcopy(f)
            for sid,source in fixture.get('sources',{}).items():
                if sid in self.registry:raise ValueError('cannot override official registry')
                self.registry[sid]=deepcopy(source)
        self.resolver=ConflictResolver(self.registry)

    def evidence(self,fid):
        f=self.facts[fid]
        if not f.get('synthetic_controlled'):return self.gateway.evidence(fid)
        registered=self.registry.get(f['source_id'],{})
        verified=registered.get('url')==f['source_url'] and registered.get('document_sha256')==f['source_sha256']
        return dict(evidence_id=fid,kind=f['kind'],content=deepcopy(f),
            source=dict(source_id=f['source_id'],url=f['source_url'],sha256=f['source_sha256'],published_date=f.get('published_date'),locator=f.get('locator')),
            verification=dict(provenance_checked=verified,human_verified=False,current_effectiveness_verified=False),synthetic_controlled=True)

    def candidate(self,f,target):
        if target in {'admission_min','planned_count'}:
            expected='score' if target=='admission_min' else 'plan'
            if f['kind']!=expected:return None
            value=f.get('min_score' if target=='admission_min' else 'planned_count');unit='分' if target=='admission_min' else '人';operator='='
            if target=='admission_min' and value is not None and f.get('max_score') is not None:
                try:
                    if float(value)>float(f['max_score']):value=None
                except (ValueError,TypeError):value=None
        else:
            if f['kind']!='charter_clause':return None
            text=re.sub(r'\s+','',f.get('text',''))
            pattern=r'住宿费(?:标准)?为(\d+(?:\.\d+)?)元/(?:生|人)/学年' if target=='policy_lodging' else r'(?:不超过|不得超过)[^。；]*?(\d+(?:\.\d+)?)%'
            match=re.search(pattern,text)
            if not match or (target=='policy_reserve' and '预留计划' not in text):return None
            value=match[1];unit='元/生/学年' if target=='policy_lodging' else '%';operator='=' if target=='policy_lodging' else '<='
        scope=canon({k:f.get(v) for k,v in MAP.items()})
        if f.get('category_family'):scope['category']=f['category_family']
        if f.get('batch_raw'):scope['batch']=f['batch_raw']
        if f.get('group_code'):scope['group_code']=str(f['group_code'])
        if f.get('subject_req_raw'):scope['subject_requirement']=f['subject_req_raw']
        if target=='policy_lodging':
            room=re.search(r'(\d+)人间',re.sub(r'\s+','',f.get('text','')))
            if room:scope['room_type']=room[0]
        scope=canon(scope)
        return dict(evidence_id=f['id'],target=target,scope=scope,state=f.get('evidence_state','snapshot'),status_basis=f.get('status_basis'),
            assertion=dict(value=value,unit=unit,operator=operator),
            provenance=dict(source_id=f['source_id'],url=f['source_url'],document_sha256=f['source_sha256'],published_date=f.get('published_date'),locator=f.get('locator')),
            supersedes=f.get('supersedes',[]),correction_basis=f.get('correction_basis'))

    def resolve(self,target,scope):
        self.gateway.check_snapshot();scope=canon(scope)
        if target not in {'admission_min','planned_count','policy_lodging','policy_reserve'}:return outcome('unsupported_metric')
        required=REQUIRED if target in {'admission_min','planned_count'} else ('year',)
        missing=[k for k in required if k not in scope]
        if missing:
            result=outcome('query_scope_missing','clarify');result['missing_fields']=missing;return result
        candidates=[];excluded=0
        for f in self.facts.values():
            c=self.candidate(f,target)
            if c is None:continue
            if any(c['scope'].get(k) is not None and c['scope'][k]!=v for k,v in scope.items()):excluded+=1;continue
            candidates.append(c)
        if target=='policy_lodging' and 'room_type' not in scope:
            rooms={c['scope'].get('room_type') for c in candidates}
            if len(rooms)>1:
                result=outcome('different_room_scopes','clarify');result['missing_fields']=['room_type'];return result
        if target in {'admission_min','planned_count'} and len(candidates)>1:
            for field in ['subject_requirement','group_code']:
                if field in scope:continue
                values={c['scope'].get(field) for c in candidates}
                known=values-{None}
                if len(known)>1:
                    result=outcome('different_comparison_scopes','clarify');result['missing_fields']=[field];return result
                if known and None in values:return outcome('unresolved_metadata',reason='comparison_identity_incomplete:'+field,controlled=self.controlled)
        raw=self.resolver.resolve(dict(target=target,scope=scope),candidates)
        decision='adopt' if raw['status']=='resolved' else 'clarify' if raw['status']=='needs_scope' else 'unresolved'
        result=outcome(raw['status'],decision,query_scope=scope,target=target,resolution=raw,known_scope_mismatch_count=excluded,
            controlled=self.controlled,candidate_ids=[c['evidence_id'] for c in candidates])
        result['selected_ids']=raw['selected_ids']
        if raw['status']=='needs_scope':
            keys=set().union(*(a.get('scope',{}).keys() for a in raw.get('alternatives',[])))
            result['missing_fields']=[k for k in sorted(keys) if k not in scope and len({a['scope'].get(k) for a in raw['alternatives']})>1]
        result['evidence']=[self.evidence(c['evidence_id']) for c in candidates]
        result['conditions']=[c['scope'] for c in candidates if c['evidence_id'] in result['selected_ids']]
        return result

    def text(self,card):
        self.gateway.check_snapshot();scope=card_scope(card);target=card['target'];query=card['source_text']
        expected='major_profile' if target=='major_profile' else 'charter_clause';topic=topic_of(query)
        if topic is None:
            full=card.get('question','');topics=set()
            if '住宿' in full:topics.add('lodging')
            if '预留' in full:topics.add('reserve')
            if '复查' in full:topics.add('reinspection')
            if '计划' in full and re.search(r'确定|公布|制定|编制',full):topics.add('plan_rules')
            if len(topics)==1:
                topic=next(iter(topics));query+='\n所问主题：'+TOPICS[topic][0]
        if target=='major_profile':query+='\n所问专业：'+scope.get('major','')
        required=('major',) if target=='major_profile' else ('year',)
        missing=[k for k in required if k not in scope]
        if missing:
            result=outcome('query_scope_missing','clarify');result['missing_fields']=missing
            return result,self.gateway.bundle('official_text_scoped','no_adoptable_evidence',issues=['query_scope_missing'])
        if re.search(r'现行|最新|今年|(?:目前|当前)有效|现在(?![，,]?(?:请|只|先|再|介绍|查询|说明|帮|说))',card['source_text']):
            return outcome('current_effectiveness_unverified'),self.gateway.bundle('official_text_scoped','no_adoptable_evidence',issues=['snapshot_not_current_verification'])
        allowed=[];audit=[];topic_matches={}
        for fid,f in self.facts.items():
            if f['kind']!=expected:continue
            reasons=[];unknown=[]
            if expected=='major_profile':
                entities=profile_entities(f)
                if not entities:unknown.append('profile_major_unknown')
                elif scope['major'] not in entities:reasons.append('different_major')
            if 'year' in scope:
                year=f.get('admission_year')
                if year is None:unknown.append('applicability_year_unknown_not_publication_year')
                elif str(year)!=scope['year']:reasons.append('different_admission_year')
            if expected=='charter_clause':
                for field in scope:
                    if field=='year':continue
                    actual=f.get(MAP.get(field,{'category':'category_family','batch':'batch_raw','subject_requirement':'subject_req_raw'}.get(field,field)))
                    if field=='room_type':
                        room=re.search(r'(\d+)人间',re.sub(r'\s+','',f.get('text','')));actual=room[0] if room else None
                    if actual is None:unknown.append('applicability_unknown:'+field)
                    elif canon({field:actual})[field]!=scope[field]:reasons.append('different_scope:'+field)
                topic_matches[fid]=bool(topic and all(word in f.get('text','') for word in TOPICS[topic]))
            state='inapplicable' if reasons else 'unknown' if unknown else 'applicable_snapshot_excerpt'
            audit.append(dict(evidence_id=fid,state=state,reasons=reasons+unknown,
                derived_entity=dict(majors=profile_entities(f),basis_field='title',basis=f.get('title'),method='exact_delimited_title_after_numeric_prefix') if expected=='major_profile' else None))
            if state=='applicable_snapshot_excerpt':allowed.append(fid)
        bundle=self.gateway.retrieve_text(query,k=20,kind=expected,allowed_ids=allowed)
        for row in bundle['records']:row['soft_score']=row['score']*(1.15 if topic_matches.get(row['evidence_id']) else 1.)
        bundle['records'].sort(key=lambda row:(-row['soft_score'],row['evidence_id']))
        bundle['records']=bundle['records'][:5]
        bundle['evidence']=[self.evidence(row['evidence_id']) for row in bundle['records']]
        bundle['retrieval'].update(topic_is_hard_gate=False,topic_boost=0.15,candidate_k=20,returned_k=5)
        bundle.update(tool='official_text_scoped',contract_id=card['id'],requested_scope=scope,retrieval_query=query,
            applicability_audit=audit,adoption_level='literal_snapshot_context_not_general_entailment')
        stop=['学校','学院','招生','专业','请问','说明','什么','如何','标准','规定','多少','2024','2025','2026']
        topical=query
        for word in stop:topical=topical.replace(word,'')
        tokens={t for t in self.gateway.tokens(topical) if len(t)>1 and not t.isdigit()}
        ids=[e['evidence_id'] for e in bundle['evidence'] if expected=='major_profile' or topic_matches.get(e['evidence_id']) or tokens.intersection(self.gateway.tokens(e['content'].get('text','')))]
        if expected=='major_profile':
            for e in bundle['evidence']:
                if len(profile_entities(e['content']))>1:e['entity_scope_note']='页面合并介绍多个专业；共同介绍不能自动视为某个专业独有的特征。'
        result=outcome('snapshot_excerpt_supported' if ids else 'text_scope_unknown_or_no_evidence','adopt' if ids else 'unresolved',
            query_scope=scope,evidence=bundle['evidence'],applicability_audit=audit,controlled=self.controlled)
        result['selected_ids']=ids
        if expected=='charter_clause' and topic is None and bundle['evidence']:
            inferred=topic_of(bundle['evidence'][0]['content'].get('text',''))
            if inferred=='reserve' and re.search(r'占比|比例|上限|最多|%',query):topic=inferred
            elif inferred=='lodging' and re.search(r'住宿|宿舍|住校|公寓',query):topic=inferred
        if expected=='charter_clause' and topic in {'lodging','reserve'}:
            result=self.resolve('policy_lodging' if topic=='lodging' else 'policy_reserve',scope)
            result['applicability_audit']=audit
        return result,bundle

    def review(self,card,state):
        text=card['question']
        if re.search(r'元数据缺失|缺省份|省份.{0,8}缺失',text):return outcome('unresolved_metadata',reason='Evidence metadata is absent; this is not a missing user province.',controlled=self.controlled,unknown_evidence_fields=['province'])
        if re.search(r'实际预留|算出.{0,8}预留',text):return outcome('unsupported_derived_quantity',reason='A major plan is not the institution total; a proportion ceiling is not an actual count.')
        if not self.controlled and re.search(r'受控资料|同级有效记录|有效更正|被取代记录',text):return outcome('described_evidence_not_supplied',reason='Claimed records or correction relations are not supplied as trusted evidence.')
        siblings=[c for c in state['task_contracts'].values() if c.get('parent_task_id')==card.get('parent_task_id')]
        scopes=[]
        for c in siblings:
            s=state.get('condition_scopes',{}).get(c.get('scope_id'),{})
            q=canon(c.get('scope',{}))
            if s.get('kind')=='evidence_description':
                if not self.controlled or not all(k in q and q[k] in c['source_text'] for k in REQUIRED):continue
            if q and q not in scopes:scopes.append(q)
        if not scopes:
            for c in state['task_contracts'].values():
                if c['role']!='requested' or c['target'] not in {'admission_min','planned_count'} or c['issues']:continue
                q=canon(c.get('scope',{}))
                if all(k in q and q[k] in card['source_text'] for k in REQUIRED) and q not in scopes:scopes.append(q)
        if not scopes:return outcome('review_scope_not_grounded',reason='The planner did not provide grounded comparison scopes; do not ask for fields already in the question.')
        metrics={c['target'] for c in state['task_contracts'].values() if c['role']=='requested' and c['target'] in {'admission_min','planned_count'} and c['operation'] in {'lookup','compare'}}
        if not metrics:
            if '最低分' in text:metrics={'admission_min'}
            elif '住宿' in text:metrics={'policy_lodging'}
            elif '预留' in text:metrics={'policy_reserve'}
        if len(metrics)!=1:return outcome('comparison_metric_ambiguous')
        target=next(iter(metrics));groups=[self.resolve(target,s) for s in scopes]
        if len(groups)==1:return groups[0]
        if any(g['decision']!='adopt' for g in groups):return outcome('group_not_resolved',groups=groups,controlled=self.controlled)
        if len(scopes)>1:
            return outcome('scope_difference','adopt',groups=groups,controlled=self.controlled,
                reason='Distinct requested scopes are answered separately; differing values across them are not a same-scope contradiction.')
        return groups[0]

@lru_cache(maxsize=1)
def get_evidence_service():return EvidenceService()

def render_decision(decision):
    prefix='【受控实验资料，非真实招生事实】\n' if decision.get('controlled') else ''
    status=decision['status']
    if status=='evidence_attributes':
        labels={'published_date':'发布日期','url':'来源网址'}
        return '以下仅列出对应资料的来源属性，不代表已经核实现行有效性。\n'+'\n'.join(a['evidence_id']+'：'+ '；'.join(labels[k]+'：'+str(v or '未提供') for k,v in a['values'].items()) for a in decision['attributes'])
    if status=='scope_difference':return prefix+'这些记录适用范围不同，不能据此判定为同口径冲突。\n'+'\n'.join(render_decision(g) for g in decision['groups'])
    if 'groups' in decision:return prefix+'各条件组尚不能全部裁决：\n'+'\n'.join(render_decision(g) for g in decision['groups'])
    if decision['decision']=='clarify':return prefix+'请确认'+('、'.join(NAMES.get(f,f) for f in decision.get('missing_fields',[])) or '查询适用范围')+'，再分别查询。'
    if decision['decision']=='adopt':
        lines=['以下依据所用资料快照，不代表已核实现行有效性。']
        if decision.get('query_scope'):lines.append('条件：'+str(decision['query_scope']))
        raw=decision.get('resolution')
        if raw:
            a=raw['assertion'];lines.append(a['operator']+str(a['value'])+a['unit'])
            if decision.get('conditions'):lines.append('记录适用条件：'+str(decision['conditions']))
        for e in decision.get('evidence',[]):
            if e['evidence_id'] not in decision['selected_ids']:continue
            lines.append('['+e['evidence_id']+']('+e['source']['url']+')，发布日期：'+str(e['source'].get('published_date')))
            if e.get('entity_scope_note'):lines.append(e['entity_scope_note'])
            if e['content'].get('text'):
                text=e['content']['text'];anchor={'policy_lodging':'住宿费','policy_reserve':'预留计划'}.get(decision.get('target'))
                start=max(0,text.find(anchor)-40) if anchor and anchor in text else 0
                lines.append('存档摘录：'+text[start:start+240])
        return prefix+'\n'.join(lines)
    if status=='unresolved_conflict':
        lines=['同口径同级依据的数值不一致，缺少可核验的更正关系，暂不采用唯一数值。']
        sources={e['evidence_id']:e['source']['url'] for e in decision.get('evidence',[])}
        for alternative in decision['resolution']['alternatives']:
            a=alternative['assertion'];lines.append(a['operator']+str(a['value'])+a['unit']+'：'+
                '、'.join('['+eid+']('+sources.get(eid,'')+')' for eid in alternative['evidence_ids']))
        return prefix+'\n'.join(lines)
    if status=='unresolved_metadata' and decision.get('resolution',{}).get('reason')=='uncertified_or_incompatible_correction_relation':
        return prefix+'更正关系尚无可核验依据，不能仅凭新旧日期采用唯一数值，暂保留未决。'
    reasons={'unresolved_metadata':'证据适用元数据不足，暂不输出唯一结论；这不表示用户缺省份。',
        'current_effectiveness_unverified':'存档资料无法证明现行或最新有效状态，暂保留未决。',
        'described_evidence_not_supplied':'所描述的记录或更正依据尚未作为可核验资料提供，暂保留未决。',
        'unsupported_derived_quantity':'专业招生计划和预留比例上限不能据以推算学院实际预留人数。',
        'review_scope_not_grounded':'比较范围尚未可靠绑定，暂保留未决，不要求补充已经给出的省份。'}
    return prefix+reasons.get(status,'现有快照证据不足以支持该项结论，暂保留未决。')
