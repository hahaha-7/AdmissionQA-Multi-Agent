"""Read-only SQL and metadata-constrained BM25 text evidence channels."""
from collections import Counter
from contextlib import closing
from pathlib import Path
import json
import math
import re
import sqlite3

from .legacy_executor import execute_contract,pack_results,METRICS

TOPICS={'policy_lodging':('住宿费',),'policy_reserve':('预留计划',),'policy_broadcast':('广播电视编导','普通类')}


def tokens(text):
    chars=re.findall(r'[\u4e00-\u9fff]|[a-z0-9]+',text.lower())
    return chars+[a+b for a,b in zip(chars,chars[1:])]


def bm25_scores(query,documents):
    if not documents:return []
    counts=[Counter(tokens(doc)) for doc in documents]
    lengths=[sum(row.values()) for row in counts];avg=sum(lengths)/len(lengths) or 1
    q=set(tokens(query));result=[];n=len(counts)
    df={token:sum(token in row for row in counts) for token in q}
    for count,length in zip(counts,lengths):
        score=0.
        for token in q:
            frequency=count[token]
            if frequency:
                idf=math.log(1+(n-df[token]+.5)/(df[token]+.5))
                score+=idf*frequency*2.5/(frequency+1.5*(.25+.75*length/avg))
        result.append(score)
    return result


class EvidenceStore:
    def __init__(self,path,top_k=5,record_history=False):
        self.path=Path(path).resolve()
        if not self.path.is_file():raise FileNotFoundError(self.path)
        if not isinstance(top_k,int) or top_k<=0:raise ValueError('positive top_k required')
        self.top_k=top_k;self.history=[];self.record_history=record_history

    def connect(self):
        con=sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True)
        con.execute('PRAGMA query_only=ON')
        return con

    def _provenance(self,con,result):
        ids=sorted({fid for row in result['results'] for fid in row['fact_ids']})
        sources=[]
        for fid in ids:
            fact=json.loads(con.execute('SELECT payload_json FROM facts WHERE fact_id=?',(fid,)).fetchone()[0])
            sources.append({'fact_id':fid,'source_id':fact['source_id'],'url':fact['source_url'],
                'admission_year':fact.get('admission_year'),'published_date':fact.get('published_date'),
                'locator':fact.get('locator'),'source_sha256':fact.get('source_sha256'),
                'scope_status':fact.get('scope_status')})
        result['provenance']=sources
        return result

    def sql(self,card):
        with closing(self.connect()) as con:
            result=execute_contract(con,card['contract'])
            return self._provenance(con,result)

    def text(self,card,apply_year_filter=True):
        contract=card['contract'];target=card['target'];scope=card['scope']
        with closing(self.connect()) as con:
            kind='major_profile' if target=='major_profile' else 'charter_clause'
            facts=[json.loads(row[0]) for row in con.execute('SELECT payload_json FROM facts WHERE kind=?',(kind,))]
            relevant=[];unknown_metadata=0
            for fact in facts:
                if kind=='major_profile':
                    name=re.sub(r'^\d+-','',fact['title']).removesuffix('专业')
                    if name not in scope.get('major',[]):continue
                    # A publication date is not an admission-year validity tag.
                    if any(field!='major' for field in scope):
                        unknown_metadata+=1;continue
                else:
                    if apply_year_filter and str(fact['admission_year']) not in scope.get('year',[]):continue
                    if any(field not in ('year','major') for field in scope):
                        unknown_metadata+=1;continue
                    compact=re.sub(r'\s+','',fact['text'])
                    if not all(word in compact for word in TOPICS[target]):continue
                    if 'major' in scope and not any(m in fact['text'] for m in scope['major']):continue
                relevant.append(fact)
            query=' '.join(TOPICS.get(target,('专业介绍','课程'))+tuple(v for values in scope.values() for v in values))
            scores=bm25_scores(query,[fact.get('title','')+' '+fact['text'] for fact in relevant])
            ranked=sorted(zip(scores,relevant),key=lambda row:(-row[0],row[1]['id']))[:self.top_k]
            selected=[row[1] for row in ranked]
            result=pack_results(selected,contract)
            result['retrieved_hits']=[{'fact_id':fact['id'],'score':score,'admission_year':fact.get('admission_year'),
                'published_date':fact.get('published_date'),'text':fact['text'],'source_url':fact['source_url']}
                for score,fact in ranked]
            result['retrieval']={'method':'metadata/topic constrained character BM25','top_k':self.top_k,
                'eligible_documents':len(relevant),'unknown_applicability_filtered':unknown_metadata,
                'year_filter':apply_year_filter,'embedding_or_reranker_used':False}
            return self._provenance(con,result)

    def execute(self,card):
        # Unresolved cards do not reach a database or retriever at all.
        if card['contract']['state']!='ready':
            return {'status':'blocked','reason':card['contract']['reason'],'results':[],'provenance':[]}
        if self.record_history:self.history.append({'child_id':card['child_id'],'channel':card['channel'],'scope':card['scope']})
        try:
            if card['channel']=='sql':return self.sql(card)
            if card['channel']=='text':return self.text(card)
            return {'status':'blocked','reason':'unsupported_channel','results':[],'provenance':[]}
        except Exception as exc:
            return {'status':'tool_error','error_type':type(exc).__name__,'detail':str(exc),'results':[],'provenance':[]}
