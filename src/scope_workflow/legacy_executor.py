"""Frozen offline official-fact semantics and SQL templates; explicit connection only."""

import json

import re

FIELD_MAP={'year':'admission_year','province':'province','subject_track':'subject_track','major':'major_norm'}

METRICS={'admission_min':('admission_scores','min_score'),
         'admitted_count':('admission_scores','admitted_count'),
         'planned_count':('admission_plans','planned_count'),
         'subject_requirement':('admission_plans','subject_req_raw'),
         'tuition':('admission_plans','tuition_yuan_per_year')}

def subject_canonical(fact):
    text=fact.get('subject_req_raw') or ''
    track=fact.get('subject_track')
    if '化学' in text and '物理' in text:return '物理+化学'
    if track in ('物理','历史') and ('不限' in text or '不提科目要求' in text):return track+'+不限'
    return text

def semantic_value(fact,target):
    if target in METRICS:
        metric=METRICS[target][1]
        value=subject_canonical(fact) if target=='subject_requirement' else fact.get(metric)
        if value is None:return None
        return {'year':str(fact['admission_year']),'province':fact['province'],
            'subject_track':fact.get('subject_track'),'category_family':fact.get('category_family'),
            'major':fact['major_norm'],'metric':target,'value':value}
    if target=='major_profile':
        title=re.sub(r'^\d+-','',fact['title']).removesuffix('专业')
        return {'major':title,'metric':'major_profile','source_version':fact['published_date'],
                'content':fact['text']}
    text=re.sub(r'\s+','',fact['text'])
    if target=='policy_lodging':
        match=re.search(r'住宿费标准(?:为|：|:)(\d+)',text)
        if not match:return None
        return {'year':str(fact['admission_year']),'metric':target,'value':int(match[1]),
                'unit':'元/生/学年','adjustment_clause_present':'调整' in text}
    if target=='policy_reserve':
        match=re.search(r'不超过[^%]{0,80}?([0-9.]+)%',text)
        if not match:return None
        return {'year':str(fact['admission_year']),'metric':target,'value':float(match[1]),'operator':'<=','unit':'%'}
    if target=='policy_broadcast':
        if '广播电视编导' not in text or '普通类' not in text:return None
        return {'year':str(fact['admission_year']),'major':'广播电视编导','metric':target,'value':'普通类专业录取规则'}
    raise ValueError('unsupported target')

def fact_matches(fact,contract):
    target=contract['target'];slots=contract['slots']
    if target in METRICS:
        if fact['kind']!=('score' if METRICS[target][0]=='admission_scores' else 'plan'):return False
        return all(str(fact.get(FIELD_MAP[field])) in values for field,values in slots.items())
    if target=='major_profile':
        if fact['kind']!='major_profile':return False
        title=re.sub(r'^\d+-','',fact['title']).removesuffix('专业')
        return title in slots['major']
    if fact['kind']!='charter_clause' or str(fact['admission_year']) not in slots['year']:return False
    if target=='policy_broadcast' and not any(major in fact['text'] for major in slots['major']):return False
    return semantic_value(fact,target) is not None

def pack_results(facts,contract):
    grouped={}
    for fact in facts:
        if not fact_matches(fact,contract):continue
        semantic=semantic_value(fact,contract['target'])
        if semantic is None:continue
        key=json.dumps(semantic,ensure_ascii=False,sort_keys=True)
        grouped.setdefault(key,{'semantic':semantic,'fact_ids':[]})['fact_ids'].append(fact['id'])
    results=[grouped[key] for key in sorted(grouped)]
    return {'status':'rows_returned' if results else 'no_evidence','results':results}

def execute_contract(con,contract):
    if contract['state']!='ready':return {'status':'blocked','reason':contract['state'],'results':[]}
    if contract['target'] in METRICS:
        table,_=METRICS[contract['target']]
        clauses=[];params=[]
        if not set(contract['slots'])<=set(FIELD_MAP):raise ValueError('unmapped condition')
        for field,values in contract['slots'].items():
            clauses.append('a."'+FIELD_MAP[field]+'" IN ('+','.join('?' for _ in values)+')')
            params.extend(values)
        if not clauses:raise ValueError('unconstrained execution')
        sql='SELECT f.payload_json FROM '+table+' a JOIN facts f ON f.fact_id=a.fact_id WHERE '+' AND '.join(clauses)
        facts=[json.loads(row[0]) for row in con.execute(sql,params)]
    elif contract['target']=='major_profile':
        sql="SELECT payload_json FROM facts WHERE kind='major_profile'";params=[]
        facts=[json.loads(row[0]) for row in con.execute(sql)]
    else:
        years=contract['slots']['year'];params=list(years)
        sql="SELECT payload_json FROM facts WHERE kind='charter_clause' AND admission_year IN ("+','.join('?' for _ in years)+')'
        facts=[json.loads(row[0]) for row in con.execute(sql,params)]
    result=pack_results(facts,contract)
    result.update(sql=sql,parameters=params)
    return result
