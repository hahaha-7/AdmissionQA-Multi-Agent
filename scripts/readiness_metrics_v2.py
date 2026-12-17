"""Keep literal quote checks and additionally normalize PDF whitespace only."""
from copy import deepcopy
import re
from readiness_metrics import reader_score as literal_score,native_score

def reader_score(parsed,context,mapping,reference):
    literal=literal_score(parsed,context,mapping,reference)
    normalized=deepcopy(parsed);ctx=deepcopy(context)
    for e in ctx.get('evidence',[]):e['text']=re.sub(r'\s+','',e['text'])
    if isinstance(normalized,dict):
        for claim in normalized.get('claims',[]):
            if isinstance(claim,dict) and isinstance(claim.get('quote'),str):claim['quote']=re.sub(r'\s+','',claim['quote'])
    result=literal_score(normalized,ctx,mapping,reference)
    return dict(result,literal_quote_strict_correct=literal['correct'],quote_normalization='whitespace_only_no_digit_or_punctuation_changes')
