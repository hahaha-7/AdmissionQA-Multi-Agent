"""Official snapshot tools: read-only, source-linked; no inferred scope/adjudication."""
from pathlib import Path
from contextlib import closing
from functools import lru_cache
from collections import Counter
import hashlib,json,math,re,sqlite3

DEFAULT_DB=Path(__file__).resolve().parents[1]/'experiments/admissions_qa/evidence/official_knowledge.sqlite'
DATA_TABLES={'admission_scores','admission_plans'}
def file_sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

class EvidenceGateway:
    schema_version='official_evidence_v1'
    def __init__(self,path=DEFAULT_DB):
        self.path=Path(path).resolve();self.snapshot_sha256=file_sha(self.path)
        with self.connect() as con:
            self.sources={r['source_id']:dict(r) for r in con.execute('SELECT * FROM sources')}
            self.facts={f['id']:f for f in (json.loads(r[0]) for r in con.execute('SELECT payload_json FROM facts ORDER BY fact_id'))}
        self.text_ids=[fid for fid,f in self.facts.items() if f['kind'] in {'charter_clause','major_profile'}]
    def connect(self):
        con=sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True);con.row_factory=sqlite3.Row
        con.execute('PRAGMA query_only=ON');return closing(con)
    def check_snapshot(self):
        if file_sha(self.path)!=self.snapshot_sha256:raise ValueError('snapshot changed; explicitly recreate gateway')
    def evidence(self,fid):
        f=self.facts[fid];s=self.sources[f['source_id']]
        if s['sha256']!=f['source_sha256'] or s['url']!=f['source_url']:raise ValueError('source metadata mismatch')
        scope={k:f.get(k) for k in ['admission_year','province','subject_track','major_norm','category_family','batch_raw']}
        return dict(evidence_id=fid,kind=f['kind'],content=dict(f),
            source=dict(source_id=f['source_id'],url=f['source_url'],sha256=f['source_sha256'],published_date=f.get('published_date'),retrieved_at_utc=f.get('retrieved_at_utc'),locator=f.get('locator')),
            applicability=dict(values=scope,declared_fields=[k for k,v in scope.items() if v is not None],unspecified_fields=[k for k,v in scope.items() if v is None],
                unspecified_means='not_asserted_not_automatically_unrestricted',scope_note=f.get('scope_status'),published_date_is_admission_year=False),
            verification=dict(provenance_checked=True,human_verified=False,current_effectiveness_verified=False))
    def bundle(self,tool,status,records=(),evidence=(),issues=(),**extra):
        return dict(schema_version=self.schema_version,tool=tool,status=status,records=list(records),evidence=list(evidence),issues=list(issues),snapshot=dict(path=str(self.path),sha256=self.snapshot_sha256),**extra)
    def schema(self):
        self.check_snapshot()
        with self.connect() as con:
            return '\n'.join(r[0]+';' for r in con.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name IN ('admission_scores','admission_plans') ORDER BY name"))
    def execute_sql(self,sql,max_rows=100):
        self.check_snapshot()
        if not 1<=max_rows<=1000:raise ValueError('invalid row limit')
        if not re.match(r'^\s*(SELECT|WITH)\b',sql,re.I):return self.bundle('official_SQL','tool_error',issues=['read_only_select_required'])
        try:
            with self.connect() as con:
                allowed={sqlite3.SQLITE_SELECT,sqlite3.SQLITE_READ,sqlite3.SQLITE_FUNCTION,getattr(sqlite3,'SQLITE_RECURSIVE',33)}
                def authorize(action,arg1,arg2,*rest):
                    if action not in allowed:return sqlite3.SQLITE_DENY
                    if action==sqlite3.SQLITE_READ and arg1 not in DATA_TABLES:return sqlite3.SQLITE_DENY
                    if action==sqlite3.SQLITE_FUNCTION and str(arg2).lower()=='load_extension':return sqlite3.SQLITE_DENY
                    return sqlite3.SQLITE_OK
                con.set_authorizer(authorize);ticks=[0]
                def progress():ticks[0]+=1;return int(ticks[0]>2000)
                con.set_progress_handler(progress,1000);raw=con.execute(sql).fetchmany(max_rows+1)
            truncated=len(raw)>max_rows;records=[dict(r) for r in raw[:max_rows]]
        except (sqlite3.Error,sqlite3.Warning) as exc:return self.bundle('official_SQL','tool_error',issues=[type(exc).__name__+': '+str(exc)[:300]])
        if not records:return self.bundle('official_SQL','no_records',query=sql,truncated=False)
        ids=[]
        for row in records:
            fid=row.get('fact_id',row.get('evidence_id'))
            if fid not in self.facts:return self.bundle('official_SQL','unverified_result',issues=['return_fact_id_for_every_row; derived_aggregates_not_supported_in_phase1'],query=sql)
            f=self.facts[fid]
            for k,v in row.items():
                if k not in f and k not in {'fact_id','evidence_id'}:return self.bundle('official_SQL','unverified_result',issues=['unsupported_projection:'+k],query=sql)
                if k in f and f[k]!=v:return self.bundle('official_SQL','unverified_result',issues=['returned_value_disagrees_with_source:'+k],query=sql)
            ids.append(fid)
        return self.bundle('official_SQL','rows_returned',records,[self.evidence(fid) for fid in dict.fromkeys(ids)],query=sql,truncated=truncated)
    def lookup(self,kind,*,year,province,subject_track,major,category=None,batch=None,subject_requirement=None,group_code=None):
        if kind not in {'score','plan'}:raise ValueError('unsupported structured kind')
        self.check_snapshot();table='admission_scores' if kind=='score' else 'admission_plans'
        sql='SELECT * FROM '+table+' WHERE admission_year=? AND province=? AND subject_track=? AND major_norm=?'
        params=[year,province,subject_track,major]
        if category is not None:
            sql+=' AND category_family=?';params.append('普通' if category=='普通类' else category)
        if batch is not None:
            aliases=['本科批','本科批次','普通本科批'] if batch in {'本科批','本科批次','普通本科批'} else [batch]
            sql+=' AND batch_raw IN ('+','.join('?' for a in aliases)+')';params.extend(aliases)
        with self.connect() as con:
            rr=[dict(r) for r in con.execute(sql,params)]
        if subject_requirement is not None:rr=[r for r in rr if re.sub(r'\s+','',str(self.facts[r['fact_id']].get('subject_req_raw','')))==re.sub(r'\s+','',subject_requirement)]
        if group_code is not None:rr=[r for r in rr if str(self.facts[r['fact_id']].get('group_code',''))==group_code]
        return self.bundle('official_'+kind,'rows_returned' if rr else 'no_records',rr,[self.evidence(r['fact_id']) for r in rr])
    @staticmethod
    def tokens(text):
        chars=re.findall(r'[\u4e00-\u9fff]|[a-zA-Z]+|\d+',text.lower());return chars+[chars[i]+chars[i+1] for i in range(len(chars)-1)]
    def retrieve_text(self,query,k=5,kind=None,allowed_ids=None):
        self.check_snapshot()
        if kind not in {None,'charter_clause','major_profile'}:raise ValueError('unsupported text kind')
        if not 1<=k<=20:raise ValueError('invalid top-k')
        ids=[fid for fid in self.text_ids if kind is None or self.facts[fid]['kind']==kind]
        if allowed_ids is not None:
            allowed=set(allowed_ids);ids=[fid for fid in ids if fid in allowed]
        docs=[str(self.facts[fid].get('admission_year') or '')+' '+self.facts[fid].get('title','')+' '+self.facts[fid]['text'] for fid in ids]
        counts=[Counter(self.tokens(text)) for text in docs];df=Counter(t for c in counts for t in c)
        lengths=[sum(c.values()) for c in counts];average=sum(lengths)/max(len(lengths),1);q=set(self.tokens(query));scored=[]
        for fid,c,length in zip(ids,counts,lengths):
            score=sum(math.log(1+(len(ids)-df[t]+.5)/(df[t]+.5))*c[t]*2.5/(c[t]+1.5*(.25+.75*length/max(average,1))) for t in q if c[t])
            if score>0:scored.append((score,fid))
        ranked=sorted(scored,key=lambda x:(-x[0],x[1]))[:k]
        return self.bundle('official_text_BM25','candidates_returned' if ranked else 'no_records',[dict(evidence_id=fid,score=s) for s,fid in ranked],[self.evidence(fid) for s,fid in ranked],
            retrieval=dict(method='character_unigram_bigram_BM25',kind=kind,year_filter_applied=False,scope_candidate_filter_applied=allowed_ids is not None,semantic_support_verified=False))

@lru_cache(maxsize=1)
def get_evidence_gateway():return EvidenceGateway()
def render_tool_bundle(bundle):return json.dumps(bundle,ensure_ascii=False)
