"""Grounded task contract v1. LLM proposes semantics; code checks bounds/coverage.

These validators do not establish semantic correctness or policy applicability.
"""
from typing import Literal,Optional
from pydantic import BaseModel,Field,ConfigDict,StrictStr
import re
import json,hashlib

FIELDS=('year','province','subject_track','major')
EXTRA_FIELDS=('category','batch','room_type','subject_requirement','group_code')
NAMES=dict(year='招生年度',province='省份',subject_track='科类',major='专业',category='招生类别',batch='批次',room_type='宿舍类型',subject_requirement='具体选科要求',group_code='专业组',evidence_reference='需要查看来源属性的资料对象')
MAJOR_REFERENCE=r'该专业|同一专业|这个专业|这一专业|上述专业|其专业'

def contract_key(card):
    bound={k:card.get(k) for k in ['id','question','role','target','operation','source_text','scope','status','issues','metadata_fields','depends_on_cards']}
    return hashlib.sha256(json.dumps(bound,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

class ScopeProposal(BaseModel):
    model_config=ConfigDict(extra='forbid')
    id:StrictStr
    basis:StrictStr=Field(description='逐字引用原文的条件依据；包含足够上下文以唯一定位')
    occurrence:Optional[int]=None
    kind:Literal['query','evidence_description']='query'
    inherit_from:Optional[str]=None
    inherit_fields:Optional[list[Literal['year','province','subject_track','major','category','batch','room_type','subject_requirement','group_code']]]=None
    year:Optional[StrictStr]=None
    province:Optional[StrictStr]=None
    subject_track:Optional[StrictStr]=None
    major:Optional[StrictStr]=None
    category:Optional[StrictStr]=None
    batch:Optional[StrictStr]=None
    room_type:Optional[StrictStr]=Field(default=None,description='仅明确几人间，如5人间、五人间；宿舍/公寓等泛称不是具体房型')
    subject_requirement:Optional[StrictStr]=None
    group_code:Optional[StrictStr]=None
    unknown_fields:list[Literal['year','province','subject_track','major','category','batch','room_type','subject_requirement','group_code']]=Field(default_factory=list)

class TaskProposal(BaseModel):
    model_config=ConfigDict(extra='forbid')
    id:StrictStr
    source_text:StrictStr=Field(description='该请求或背景提及的连续原文，逐字引用，不自行改写')
    occurrence:Optional[int]=None
    role:Literal['requested','background','negated']
    target:Literal['admission_min','planned_count','policy','major_profile','evidence_review','evidence_metadata','chat','unsupported']
    operation:Literal['lookup','compare','explain','assess_evidence','attributes','chat']
    scope_refs:list[str]=Field(default_factory=list)
    metadata_fields:list[Literal['published_date','url']]=Field(default_factory=list)
    depends_on:Optional[StrictStr]=None

class Plan(BaseModel):
    model_config=ConfigDict(extra='forbid')
    scopes:list[ScopeProposal]=Field(default_factory=list)
    tasks:list[TaskProposal]=Field(min_length=1,description='必须包含至少一个请求或明确背景任务；不能只给条件而省略任务')

def locate(question,text,occurrence=None):
    if not text:raise ValueError('empty original quote')
    hits=[m.start() for m in re.finditer(re.escape(text),question)]
    if not hits:raise ValueError('quote not in question')
    if occurrence is None:
        if len(hits)!=1:raise ValueError('ambiguous repeated quote; give occurrence')
        index=0
    else:
        if isinstance(occurrence,bool) or occurrence<0 or occurrence>=len(hits):raise ValueError('invalid quote occurrence')
        index=occurrence
    return [hits[index],hits[index]+len(text)]

def compile_plan(question,proposal,major_names=(),province_names=()):
    p=Plan.model_validate(proposal) if isinstance(proposal,dict) else proposal
    from src.evidence_attributes import requested_attributes,attribute_fields,assesses_evidence
    p=p.model_copy(deep=True)
    for t in p.tasks:
        if t.role=='requested' and t.target=='evidence_metadata':
            if assesses_evidence(t.source_text):
                t.target='evidence_review';t.operation='assess_evidence';t.metadata_fields=[]
            elif not attribute_fields(t.source_text):
                t.role='background';t.metadata_fields=[]
        fields=requested_attributes(t.source_text)
        if t.role=='requested' and fields and t.target not in {'admission_min','planned_count','chat'}:
            t.target='evidence_metadata';t.operation='attributes';t.metadata_fields=fields
    scopes={};cards={};queue=[];displays=[];issues=[]
    if len({s.id for s in p.scopes})!=len(p.scopes) or len({t.id for t in p.tasks})!=len(p.tasks):raise ValueError('duplicate proposal IDs')
    for s in p.scopes:
        problems=[];all_spans=[];citation_resolution='explicit_quote';normalizations=[]
        try:span=locate(question,s.basis,s.occurrence)
        except ValueError as exc:
            span=None
            if str(exc)=='ambiguous repeated quote; give occurrence' and s.occurrence is None and s.kind=='query' and not s.inherit_from:
                owners=[];excluded=[]
                for t in p.tasks:
                    if s.id not in t.scope_refs:continue
                    try:owner=locate(question,t.source_text,t.occurrence)
                    except ValueError:continue
                    (owners if t.role=='requested' else excluded).append(owner)
                for match in re.finditer(re.escape(s.basis),question):
                    a,b=match.span()
                    if any(x<=a and b<=y for x,y in owners) and not any(x<=a and b<=y for x,y in excluded):all_spans.append([a,b])
                if all_spans:
                    span=all_spans[0];citation_resolution='equivalent_literal_owned_by_requested_tasks'
            if span is None:problems.append(str(exc))
        base={}
        if s.inherit_from:
            parent=scopes.get(s.inherit_from)
            if not parent or parent['issues'] or parent['kind']!='query':problems.append('invalid_or_future_inheritance')
            elif not re.search(r'沿用|仍按|不变|保持|改|换|前一|第一|最先|刚才|同年|该年|'+MAJOR_REFERENCE,s.basis):problems.append('inheritance_reference_not_explicit')
            else:
                selected=set(s.inherit_fields) if s.inherit_fields is not None else set(FIELDS)
                if re.search(r'同年|该年',s.basis) and not re.search(r'沿用|仍按|不变|保持|前一|第一|最先|刚才',s.basis) and selected-{'year'}:problems.append('same_year_does_not_share_other_fields')
                if re.search(MAJOR_REFERENCE,s.basis) and not re.search(r'沿用|仍按|不变|保持|前一|第一|最先|刚才|同年|该年',s.basis) and selected-{'major'}:problems.append('same_major_does_not_share_other_fields')
                for f in selected:
                    if f not in parent['values']:problems.append('inherited_field_not_known:'+f)
                    else:base[f]=parent['values'][f]
        elif s.inherit_fields is not None:problems.append('inherit_fields_without_parent')
        for field in FIELDS+EXTRA_FIELDS:
            value=getattr(s,field)
            if value is not None:
                if field=='room_type':
                    from src.scope_literals import normalize_room
                    normalized,room_issues=normalize_room(value,s.basis)
                    problems.extend(room_issues)
                    if normalized!=value:normalizations.append(dict(field=field,original=value,value=normalized,basis=s.basis,rule='explicit_room_size_or_generic_nonconstraint'))
                    if normalized is not None:base[field]=normalized
                    continue
                if not value or (value not in s.basis and value!=base.get(field)):problems.append('ungrounded_value:'+field)
                elif field=='year' and not re.fullmatch(r'\d{4}',value):problems.append('unsupported_year_literal')
                else:
                    from src.scope_literals import only_graduation_year
                    if field=='year' and only_graduation_year(s.basis,value):problems.append('graduation_year_not_admission_year')
                    else:base[field]=value
        for field in s.unknown_fields:
            word={'year':'年份|年度','province':'省份|地区','subject_track':'科类|选科','major':'专业','category':'类别|类型','batch':'批次','room_type':'宿舍|房型','subject_requirement':'选科|科目要求','group_code':'专业组'}[field]
            forward='(?:'+word+').{0,10}(?:未|没|缺|未知|待定|不知道|不确定)'
            reverse='(?:没有|还没|尚未|还未|未|没|不曾|不清楚|不知道|不确定)[^；;。？！?!]{0,8}(?:'+word+')'
            absence_grounded=bool(re.search(forward,s.basis) or re.search(reverse,s.basis))
            if not absence_grounded and span:
                left=max([0]+[m.end() for m in re.finditer(r'[；;。？！?!]',question[:span[0]])])
                right=min([len(question)]+[span[1]+m.start() for m in re.finditer(r'[；;。？！?!]',question[span[1]:])])
                sentence=question[left:right];owners=[]
                for task in p.tasks:
                    if task.role!='requested' or task.target not in {'admission_min','planned_count'}:continue
                    try:owner_span=locate(question,task.source_text,task.occurrence)
                    except ValueError:continue
                    if owner_span[0]<right and left<owner_span[1]:owners.append(task)
                # Only an absence annotation can use this enclosing literal sentence.
                # Do not import values, cross sentence boundaries, or share across queries.
                if len(owners)==1 and owners[0].scope_refs==[s.id] and (re.search(forward,sentence) or re.search(reverse,sentence)):
                    absence_grounded=True
                    normalizations.append(dict(field=field,value=None,basis=sentence,source_span=[left,right],rule='single_numeric_request_sentence_absence_quote'))
            if not absence_grounded:problems.append('unknown_field_without_quote:'+field)
            if getattr(s,field) is not None:problems.append('field_both_known_and_unknown:'+field)
            base.pop(field,None)
        # Mixed complete tuples need local support. Never construct a Cartesian product.
        years=list(re.finditer(r'\d{4}年?',s.basis))
        if len(years)>1 and len({m.group()[:4] for m in years})>1:
            variable_other=len(set(re.findall(r'历史|物理',s.basis)))>1 or len({v for v in province_names if v in s.basis})>1
            if variable_other and not s.inherit_from:
                chunks=[s.basis[m.start():years[i+1].start() if i+1<len(years) else len(s.basis)] for i,m in enumerate(years)]
                if not any(all(v in chunk for v in base.values()) for chunk in chunks):problems.append('cross_group_tuple_not_supported')
        scopes[s.id]=dict(id=s.id,kind=s.kind,values=base,basis=s.basis,source_span=span,source_spans=all_spans or ([span] if span else []),
            citation_resolution=citation_resolution,inherit_from=s.inherit_from,inherit_fields=s.inherit_fields,normalizations=normalizations,issues=problems)
    raw_tasks={}
    for t in p.tasks:
        problems=[]
        try:span=locate(question,t.source_text,t.occurrence)
        except ValueError as exc:span=None;problems.append(str(exc))
        refs=[]
        if len(set(t.scope_refs))!=len(t.scope_refs):problems.append('duplicate_scope_reference')
        for sid in t.scope_refs:
            if sid not in scopes:problems.append('unknown_scope_reference:'+sid)
            else:refs.append(scopes[sid]);problems.extend(scopes[sid]['issues'])
        if t.role=='requested' and t.target in {'admission_min','planned_count'} and t.operation in {'lookup','compare'} and any(s['kind']!='query' for s in refs):
            problems.append('evidence_description_scope_is_not_user_query_scope')
        bounds=None
        if span:
            starts=[0]+[m.end() for m in re.finditer(r'[；;。？！?!]',question) if m.end()<=span[0]]
            ends=[len(question)]+[m.start() for m in re.finditer(r'[；;。？！?!]',question) if m.start()>=span[1]]
            bounds=[max(starts),min(ends)]
        raw_tasks[t.id]=dict(proposal=t,refs=refs,span=span,coverage_bounds=bounds,issues=problems)
    # An omitted major may share the unique, grounded antecedent in a continuation.
    # This passes only the entity, not the query year/province as document validity.
    for entry in raw_tasks.values():
        t=entry['proposal'];span=entry['span']
        if t.role!='requested' or t.target!='major_profile' or not span:continue
        if set(entry['issues'])-{'ungrounded_value:major'}:continue
        if len(entry['refs'])>1 or any('major' in s['values'] for s in entry['refs']):continue
        if any(m in t.source_text for m in major_names):continue
        previous=[other for other in raw_tasks.values() if other['proposal'].role=='requested' and other['proposal'].target in {'admission_min','planned_count'} and other['span'] and other['span'][1]<=span[0]]
        sources=[(other,s) for other in previous for s in other['refs'] if not s['issues'] and s['kind']=='query' and 'major' in s['values']]
        names={s['values']['major'] for other,s in sources}
        if len(names)!=1:continue
        other,parent=max(sources,key=lambda pair:pair[0]['span'][1]);name=parent['values']['major']
        bridge=question[other['span'][1]:span[1]]
        if not re.search(r'再|随后|接着|然后|并|'+MAJOR_REFERENCE,bridge):continue
        if re.search(r'另一个专业|其他专业|还没|未定|没定|没告诉|没有告诉|尚未说明',bridge):continue
        originals=[getattr(s,'major') for s in p.scopes if s.id in t.scope_refs and getattr(s,'major') is not None]
        if any(v!=name for v in originals):continue
        entry['context_major']=dict(value=name,source_scope_id=parent['id'],source_task_id=other['proposal'].id,
            source_span=parent['source_span'],reference_span=span,rule='unique_requested_antecedent_major_only')
        entry['issues']=[i for i in entry['issues'] if i!='ungrounded_value:major']
    # Coverage is checked across sibling requests sharing the same original quote.
    for entry in raw_tasks.values():
        t=entry['proposal'];span=entry['span']
        if t.role!='requested' or t.target!='major_profile' or not span or not re.search(MAJOR_REFERENCE,t.source_text):continue
        if any(m in t.source_text for m in major_names):continue
        sentence_start=max([0]+[m.end() for m in re.finditer(r'[。？！?!]',question[:span[0]])])
        candidates={s['values']['major'] for other in raw_tasks.values() if other['proposal'].role=='requested' and other['span'] and sentence_start<=other['span'][0]<span[0]
            for s in other['refs'] if not s['issues'] and s['kind']=='query' and 'major' in s['values']}
        if len(candidates)>1:entry['issues'].append('ambiguous_shared_major_reference')
    for entry in raw_tasks.values():
        t=entry['proposal']
        if t.role!='requested' or not ((t.target in {'admission_min','planned_count'} and t.operation in {'lookup','compare'}) or (t.target=='policy' and t.operation=='compare')):continue
        siblings=[e for e in raw_tasks.values() if e['coverage_bounds']==entry['coverage_bounds'] and e['proposal'].target==t.target and e['proposal'].role=='requested']
        represented={f:{s['values'][f] for e in siblings for s in e['refs'] if f in s['values'] and not s['issues']} for f in FIELDS}
        text=question[slice(*entry['coverage_bounds'])] if entry['coverage_bounds'] else t.source_text
        years={m.group(1) for m in re.finditer(r'(\d{4})年?',text)}
        if len(years)>1 and (re.search(r'\d{4}年?\s*(?:和|与|、|及)\s*\d{4}',text) or t.operation=='compare') and not years<=represented['year']:
            entry['issues'].append('comparison_year_dropped')
        subject_pair=re.search(r'(历史|物理)类?\s*(?:和|与|、|及)\s*(历史|物理)类?',text)
        represented_subjects={v.removesuffix('类') for v in represented['subject_track']}
        if subject_pair and not set(subject_pair.groups())<=represented_subjects:entry['issues'].append('comparison_subject_dropped')
        found=[];occupied=[]
        for major in sorted(set(major_names),key=lambda x:(-len(x),x)):
            for m in re.finditer(re.escape(major),text):
                if any(m.start()<b and a<m.end() for a,b in occupied):continue
                found.append((m.start(),m.end(),major));occupied.append((m.start(),m.end()))
        found.sort()
        if any(re.fullmatch(r'(?:和|与|、|及)',text[a[1]:b[0]]) for a,b in zip(found,found[1:])):
            if not {m[2] for m in found}<=represented['major']:entry['issues'].append('comparison_major_dropped')
    for entry in raw_tasks.values():
        t=entry['proposal'];refs=entry['refs'] or [dict(id=None,values={},kind='query')]
        for index,scope in enumerate(refs,1):
            cid=t.id+':'+str(index);values=dict(scope['values']);missing=[];literal_bindings=[]
            if entry.get('context_major'):values['major']=entry['context_major']['value']
            if t.target=='policy' and t.role=='requested' and not entry['issues'] and 'year' not in values:
                from src.scope_literals import cohort_year_mentions
                cohort=cohort_year_mentions(t.source_text)
                if len({y for y,_ in cohort})==1:
                    values['year']=cohort[0][0]
                    literal_bindings.append(dict(field='year',value=cohort[0][0],quote=t.source_text[slice(*cohort[0][1])],source_span=[entry['span'][0]+x for x in cohort[0][1]],rule='explicit_admission_cohort_not_graduation_year'))
            if t.role!='requested':status='skip';channel='guard'
            elif entry['issues']:status='needs_review';channel='guard'
            elif t.target=='evidence_metadata':status='metadata_pending';channel='guard'
            elif t.target in {'admission_min','planned_count'} and t.operation in {'lookup','compare'}:
                missing=[f for f in FIELDS if f not in values]
                status='needs_clarification' if missing else 'ready';channel='guard' if missing else 'sql'
            elif t.target=='major_profile' and t.operation in {'explain','compare'} and 'major' not in values:
                missing=['major'];status='needs_clarification';channel='guard'
            elif (t.target=='policy' and t.operation in {'lookup','explain','compare'}) or (t.target=='major_profile' and t.operation in {'explain','compare'}):status='ready';channel='text'
            elif t.target=='chat':
                mixed=any(x.role=='requested' and x.target!='chat' for x in p.tasks)
                status='skip' if mixed else 'ready';channel='guard' if mixed else 'chat'
            else:status='needs_review';channel='guard'
            card=dict(id=cid,parent_task_id=t.id,scope_id=scope['id'],role=t.role,target=t.target,operation=t.operation,
                source_text=t.source_text,source_span=entry['span'],scope=values,status=status,channel=channel,
                missing_fields=missing,issues=list(dict.fromkeys(entry['issues'])),question=question,
                contextual_binding=entry.get('context_major'),literal_bindings=literal_bindings,metadata_fields=t.metadata_fields,depends_on_task=t.depends_on)
            cards[cid]=card;queue.append(cid)
            prefix={'sql':'调用SQL专员','text':'调用RAG专员','guard':'任务契约守卫','chat':'调用闲聊专员'}[channel]
            displays.append(prefix+'：'+t.source_text+'；已绑定口径='+str(values))
    if not queue:
        card=dict(id='unparsed:1',role='requested',target='unsupported',source_text=question,source_span=[0,len(question)],scope={},status='needs_review',channel='guard',missing_fields=[],issues=['no_tasks_extracted'])
        cards[card['id']]=card;queue=[card['id']];displays=['任务契约守卫：原问题尚未可靠拆解']
    # One assessment can compare several scopes. Preserve every scope while executing
    # the same parent assessment only once; separate parent requests stay separate.
    reviewed={}
    for card in cards.values():
        if card['role']!='requested' or card.get('operation')!='assess_evidence':continue
        parent=card.get('parent_task_id',card['id'])
        if parent in reviewed:
            card.update(role='supporting_scope',status='skip',channel='guard',assessed_by=reviewed[parent])
        else:reviewed[parent]=card['id']
    compiled=dict(contract_version='task_condition_v4',question=question,scopes=scopes,cards=cards,plan=displays,plan_task_ids=queue)
    from src.evidence_attributes import bind_attribute_tasks
    bind_attribute_tasks(compiled)
    return compiled

def active_card(state):
    ids=state.get('plan_task_ids') or [];cards=state.get('task_contracts') or {}
    if not ids:
        if cards and state.get('plan'):raise ValueError('active contract IDs missing')
        return None
    if len(ids)!=len(state.get('plan',[])):raise ValueError('contract queue and display queue disagree')
    return cards[ids[0]]

def advance(state):
    return dict(plan=state['plan'][1:],plan_task_ids=(state.get('plan_task_ids') or [])[1:])
