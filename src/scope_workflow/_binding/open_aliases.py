"""Text-defined scope identifiers and ordinal references, with no label/DB I/O."""
from collections import Counter
import re

NUM=r'[0-9零〇一二两三四五六七八九十百千]+'
ORDINAL=rf'第{NUM}(?:组|项)'
NUMBERED=rf'{NUM}号(?:组|项)'
SYMBOL=r'(?:[A-Za-z][A-Za-z0-9_-]*|[甲乙丙丁戊己庚辛壬癸])(?:组|项)'
RAW=r'[A-Za-z0-9_\-\u4e00-\u9fff]{1,24}?(?:组|项)'
RELATIVE={
    '前者':'relative:first','后者':'relative:second',
    '前一个':'relative:first','后一个':'relative:second',
    '前一组':'relative:first','后一组':'relative:second',
    '最后一组':'relative:last','最末一组':'relative:last','末组':'relative:last',
    '最前一组':'relative:head','首组':'relative:head',
    '前一项':'item:1','后一项':'item:2',
}
COLLECTIVE={'两组','三组','四组','五组','六组','多组','各组','每组','这组','那组','该组',
            '两项','三项','各项','每项','这些组','所有组','一组','一项','本组','本项'}
QUOTES='“”"「」『』‘’'
PUNCT=re.compile(r'[，,；;。！？!?：:]')


def positive_integer(text):
    if text.isascii() and text.isdigit():
        result=int(text)
    else:
        digit={'零':0,'〇':0,'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9}
        units={'十':10,'百':100,'千':1000}
        total,current=0,0
        if not all(ch in digit or ch in units for ch in text):raise ValueError('unsupported ordinal numeral')
        if not any(ch in units for ch in text):
            result=int(''.join(str(digit[ch]) for ch in text))
        else:
            for ch in text:
                if ch in digit:current=digit[ch]
                else:total+=(current or 1)*units[ch];current=0
            result=total+current
    if result<=0:raise ValueError('ordinal must be positive')
    return result


def canonical(text):
    text=text.strip(QUOTES+' ')
    if text in RELATIVE:return RELATIVE[text]
    match=re.fullmatch(rf'第({NUM})(组|项)',text)
    if match:return ('group:' if match[2]=='组' else 'item:')+str(positive_integer(match[1]))
    # Literal names remain distinct: A组 != 甲组; 一号组 != 第一组.
    return 'name:'+text


def safe_canonical(text):
    try:return canonical(text)
    except ValueError:return 'invalid_ordinal:'+text


class OpenAliasRegistry:
    def __init__(self,item):
        self.question=item['question']
        self.conditions=item['conditions']
        self.tasks=item['tasks']
        self.names=set()
        self.definition_evidence=[]
        q=self.question
        boundaries=[0]+[m.end() for m in PUNCT.finditer(q)]
        ends=[m.start() for m in PUNCT.finditer(q)]+[len(q)]
        # Discover a literal identifier only in an explicit definition position.
        # Quoted identifiers need not end in 组/项.
        head=re.compile(rf'^(?:(?:先|再|请)?(?:记下|定义|设定|将|把|记录|看))?\s*'
            rf'(?:[“"「『](?P<quoted>[^”"」』]{{1,24}})[”"」』]|(?P<bare>{RAW}))'
            rf'\s*(?:为|是|代表|对应)')
        tail=re.compile(rf'(?:称为|叫作|叫做|命名为|标为)\s*'
            rf'(?:[“"「『](?P<quoted>[^”"」』]{{1,24}})[”"」』]|(?P<bare>{RAW}))')
        quoted_colon=re.compile(r'(?:定义|记下|设定|将|把)?\s*[“"「『]([^”"」』]{1,24})[”"」』]\s*[:：]')
        def register(label,start,end,rule):
            label=label.strip(QUOTES+' ')
            if not label or label in COLLECTIVE:return
            self.names.add(label)
            self.definition_evidence.append({'name':label,'span':[start,end],'rule':rule})
        for start,end in zip(boundaries,ends):
            text=q[start:end]
            cs=[c for c in self.conditions if start<=c['start']<end]
            if not cs:continue
            match=head.search(text)
            if match and start+match.end()<=cs[0]['start']:
                register(match.group('quoted') or match.group('bare'),start+match.start(),start+match.end(),'explicit_definition_before_conditions')
            for match in tail.finditer(text):
                if any(c['end']<=start+match.start() for c in cs):
                    register(match.group('quoted') or match.group('bare'),start+match.start(),start+match.end(),'explicit_postposed_name')
        for match in quoted_colon.finditer(q):
            following=[c for c in self.conditions if c['start']>=match.end()]
            if following and following[0]['start']-match.end()<=4:
                register(match[1],match.start(),match.end(),'quoted_definition_colon')
        # Recognize an undefined *reference* too, so it cannot silently inherit
        # a convenient common frame. This does not count as a group definition.
        references=set()
        def reference_token(label):
            if label in self.names:return label
            # Discourse framing is not part of a previously undefined name.
            # Do not strip arbitrary prefixes such as 新 from a literal name.
            return re.sub(r'^(?:(?:这次|本次|最终|现在|然后|接着|请|麻烦|先问|再问|先回答|再回答)|(?:(?:只|仅|只想|只需|想|希望)?(?:问|查|看|查询|回答)))+','',label)
        ref_patterns=[
            re.compile(rf'(?:按|取|用|问|回答)\s*[“"「『]?({RAW})[”"」』]?'),
            re.compile(rf'^(?:(?:这次|请|麻烦|然后|接着))?(?:先问|再问|先回答|再回答|问|查|看)?\s*({RAW})(?=的|要|问|查|按|取|用)')]
        for start,end in zip(boundaries,ends):
            text=q[start:end]
            for pattern in ref_patterns:
                for match in pattern.finditer(text):
                    left,right=start+match.start(1),start+match.end(1)
                    if any(left<row['end'] and row['start']<right for row in self.conditions+self.tasks):continue
                    label=match[1].strip(QUOTES+' ')
                    # A conjunction between complete group names denotes more
                    # than one reference, not a newly invented compound name.
                    for token in re.split(r'(?<=[组项])(?:和|与|以及|及|、)',label):
                        token=reference_token(token)
                        if token not in COLLECTIVE:references.add(token)
        quoted_reference=re.compile(r'(?:[“"「『]([^”"」』]{1,24})[”"」』]\s*(?=要|的|问|查)|'
                                    r'(?:按|用|取|问)\s*[“"「『]([^”"」』]{1,24})[”"」』])')
        for match in quoted_reference.finditer(q):
            label=match[1] or match[2]
            if label not in COLLECTIVE:references.add(label)
        alternatives=[ORDINAL,NUMBERED,SYMBOL]+[re.escape(x) for x in RELATIVE]
        alternatives += [re.escape(x) for x in self.names|references if x.endswith(('组','项'))]
        # A quoted suffixless identifier is only matched inside its quotes.
        for x in self.names|references:
            if not x.endswith(('组','项')):
                alternatives += [re.escape('“'+x+'”'),re.escape('"'+x+'"'),re.escape('「'+x+'」'),re.escape('『'+x+'』')]
        alternatives += ['最后一项','最末一项']
        # Longest literal first prevents 后一组 being recognized only as 一号-like
        # fragments; numerical expressions themselves are handled generically.
        literal=sorted(set(alternatives[3:]),key=lambda x:(-len(x),x))
        self.pattern=re.compile('|'.join(literal+alternatives[:3]))
        self._matches=[]
        for match in self.pattern.finditer(q):
            if any(match.start()<c['end'] and c['start']<match.end() for c in self.conditions):continue
            if any(match.start()<t['end'] and t['start']<match.end() for t in self.tasks):continue
            raw=match.group()
            if raw in COLLECTIVE:continue
            try:
                key='item:'+str(len(self.tasks)) if raw in ['最后一项','最末一项'] else canonical(raw)
            except ValueError:
                key='invalid_ordinal:'+raw
            self._matches.append((key,match.start(),raw))
        self.declared_keys={safe_canonical(x) for x in self.names}
        counts=Counter(safe_canonical(row['name']) for row in self.definition_evidence)
        self.duplicate_keys={key for key,count in counts.items() if count>1}

    def aliases(self,start,end):
        return [x for x in self._matches if start<=x[1]<end]

    def unknown_literal(self,key,assigned):
        return key.startswith('invalid_ordinal:') or (key.startswith('name:') and key not in self.declared_keys and not assigned)

    def resolve_relative(self,key,definitions):
        if key in ['relative:first','relative:second']:
            return definitions[0 if key.endswith('first') else 1] if len(definitions)==2 else None
        if key=='relative:last':return definitions[-1] if definitions else None
        if key=='relative:head':return definitions[0] if definitions else None
        return None

    def multiple_group_task_requests(self,parts):
        result={}
        for part in parts:
            if len(part['tasks'])!=1 or len({a[0] for a in part['aliases']})<2:continue
            aliases=part['aliases']
            for a,b in zip(aliases,aliases[1:]):
                between=self.question[a[1]+len(a[2]):b[1]]
                if re.fullmatch(r'\s*(?:和|与|及|以及|、)\s*',between):
                    result[part['tasks'][0]['id']]=list(dict.fromkeys(x[0] for x in aliases))
        return result
