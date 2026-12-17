"""Narrow, source-grounded admission-year and room-size literals."""
import re

ROOM_NUMBERS={'一':'1','二':'2','两':'2','三':'3','四':'4','五':'5','六':'6','七':'7','八':'8','九':'9','十':'10'}
ROOM_PATTERN=r'([1-9]\d?|[一二两三四五六七八九十])\s*人\s*间'
GENERIC_ROOMS={'宿舍','寝室','公寓','学生宿舍','学生公寓','住校','房间','房型','宿舍房型'}

def room_mentions(text):
    return [(m.group(),ROOM_NUMBERS.get(m[1],m[1])+'人间',m.span()) for m in re.finditer(ROOM_PATTERN,text)]

def normalize_room(value,basis):
    matches=room_mentions(value)
    if len(matches)==1 and matches[0][0]==value:
        canonical=matches[0][1]
        return (canonical,[]) if canonical in {x[1] for x in room_mentions(basis)} else (None,['ungrounded_value:room_type'])
    if value in GENERIC_ROOMS:
        concrete={x[1] for x in room_mentions(basis)}
        if len(concrete)>1:return None,['ambiguous_specific_room_type']
        return next(iter(concrete),None),[]
    return None,['unsupported_specific_room_type']

def cohort_year_mentions(text):
    # “2025届” normally names graduation and is deliberately not an admission year.
    return [(m[1],m.span()) for m in re.finditer(r'(?<!\d)((?:19|20)\d{2})\s*级(?!别)',text)]

def only_graduation_year(basis,value):
    return bool(re.search(re.escape(value)+r'\s*(?:届|年\s*毕业)',basis)) and not (
        any(y==value for y,_ in cohort_year_mentions(basis)) or
        re.search(re.escape(value)+r'\s*年\s*(?:入学|招生|录取)',basis))
