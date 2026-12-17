"""Import C as an initial submission, retaining all sources and pending adjudication."""
from pathlib import Path
import sys,json,re,shutil,hashlib
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from openpyxl import Workbook,load_workbook
from make_human_review_workbooks import style,body
from import_review_b_compare import scopes,actions,evidence,NAMES
BASE=ROOT/'reports/independent_review_20261211_01';OUT=BASE/'提交C及ABC对照'
SOURCE=Path("C:/Users/ha'ha'ha/.codex/attachments/a28764ad-bacf-4ab9-a9a7-67d367af74a0/Pasted text.txt")
def ls(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines() if s.strip()]
def write(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def main():
    OUT.mkdir(exist_ok=True);text=SOURCE.read_text(encoding='utf-8');shutil.copyfile(SOURCE,OUT/'C_原始提交文本.txt');aliases={'子任务（逐项编号）：':'子任务：','预期动作（逐任务）：':'预期动作：','证据编号（逐任务）：':'证据编号：'}
    for old,new in aliases.items():text=text.replace(old,new)
    parts=re.split(r'(?m)^(IV\d{3})\s*[|｜]\s*',text);questions={r['id']:r for r in ls(BASE/'questions.jsonl')};a={r['id']:r for r in ls(BASE/'提交A_初标与复核/A_结构化初标.jsonl')};b={r['id']:r for r in ls(BASE/'提交B及AB对照/B_结构化初标.jsonl')};rows=[];comparison=[]
    for i in range(1,len(parts),2):
        id=parts[i];block=parts[i+1];fields={}
        for name in NAMES:
            match=re.search(r'(?ms)^'+re.escape(name)+r'：\s*(.*?)(?=\n(?:'+'|'.join(re.escape(n) for n in NAMES)+r')：|\Z)',block);fields[name]=match.group(1).strip() if match else ''
        q=block.splitlines()[0].strip();assert q==questions[id]['question'],id;assert all(fields.values()),id
        row=dict(id=id,question=q,annotator_id='C',annotation_origin='independent_initial_submission_reported_in_context',origin_record='用户按C表单提交；独立性按提交语境记录，不由文本相似度推断或技术证明',annotation_date=None,date_note='原文未填日期，不代填',submitted_fields=fields,parsed_condition_objects=scopes(fields),cited_evidence_ids=evidence(fields),submitted_completed=fields['本人独立核验状态']=='已完成',content_adjudicated=False);rows.append(row)
        fs=[a[id]['submitted_fields'],b[id]['submitted_fields'],fields];check={name:fn(fs[0])==fn(fs[1])==fn(fs[2]) for name,fn in [('conditions',scopes),('actions',actions),('evidence_ids',evidence),('clarity',lambda f:f['题意清晰度'])]};comparison.append(dict(id=id,**check,all_core_fields_agree=all(check.values()),a_actions=actions(fs[0]),b_actions=actions(fs[1]),c_actions=actions(fs[2]),final_adjudicated=False))
    assert len(rows)==36 and len({r['id'] for r in rows})==36
    with (OUT/'C_结构化初标.jsonl').open('w',encoding='utf-8') as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    issues=json.loads((BASE/'提交A_初标与复核/复核清单.json').read_text(encoding='utf-8'));c={r['id']:r for r in rows};summary=dict(submissions_received=['A','B','C'],initial_rows_received=108,questions_each=36,all_ids_aligned=True,all_fields_present=True,agreement_counts={k:sum(r[k] for r in comparison) for k in ['conditions','actions','evidence_ids','clarity']},agreement_denominator=36,core_differences=[r['id'] for r in comparison if not r['all_core_fields_agree']],submission_type='initial_annotation_not_explicit_adjudication',shared_material_or_rule_review_cases=sorted({x['id'] for x in issues}),formal_reference_release=False,final_adjudicated_rows=0,interpretation='描述性条件/动作/引用ID一致性；不是事实正确性、独立性证明，也不是多数票冻结参考。C仍称前12题缺计划资料，未体现补充证据后的复核。',per_case=comparison);write(OUT/'ABC一致性检查.json',summary)
    wb=Workbook();s=wb.active;s.title='说明与状态';style(s,['项目','记录'],dict(A=30,B=115))
    notes=[('C提交性质','36题完整初标，未提供裁决人、日期或明确的最终裁决记录，因此不认定为15题裁决版。保留原“已完成”初标声明。'),('来源','按用户C表提交语境记录，原文本未填姓名/日期，不代填；不根据相似文字判断是否实际独立。'),('一致性','条件、动作、引用证据ID集合及题意清晰度的三方一致数量见ABC一致性检查.json。原始文字分别保留。'),('材料缺口','IV001—IV012三份均写无计划资料；初始资料包确实漏放了知识库已有的12条匹配计划，现补充后仍须实际人员逐条核对批次、科类及人数。'),('范围未知','IV027、IV031、IV035三份均排除省份缺失的变体。未知不能直接当作不适用；原记录与变体同值时是否能采用，应明确规则和理由，不能只按程序输出或人数投票决定。'),('下一步','实际复核人查看补充计划后填写“共同待复核”黄色列，记录最终条件、动作、证据、理由、代号和日期。A/B/C初标保留，未冻结正式参考。')]
    for row in notes:s.append(row)
    body(s)
    for r in range(2,s.max_row+1):s.row_dimensions[r].height=75
    s=wb.create_sheet('C原始填写导入');style(s,['题号','题目']+NAMES,dict(A=12,B=65,C=20,D=40,E=50,F=55,G=30,H=48,I=90,J=85,K=25))
    for row in rows:s.append([row['id'],row['question']]+[row['submitted_fields'][n] for n in NAMES])
    body(s)
    for r in range(2,s.max_row+1):s.row_dimensions[r].height=155
    s=wb.create_sheet('ABC标签对照');style(s,['题号','题目','A条件','B条件','C条件','A动作','B动作','C动作','A证据','B证据','C证据','条件一致','动作一致','证据一致','是否待复核'],dict(A=12,B=65,C=50,D=50,E=50,F=28,G=28,H=28,I=45,J=45,K=45,L=18,M=18,N=18,O=22))
    pending={i['id'] for i in issues}
    for comp in comparison:
        id=comp['id'];fs=[a[id]['submitted_fields'],b[id]['submitted_fields'],c[id]['submitted_fields']];s.append([id,c[id]['question']]+[f['各子任务条件'] for f in fs]+[f['预期动作'] for f in fs]+[f['证据编号'] for f in fs]+['是' if comp[k] else '否' for k in ['conditions','actions','evidence_ids']]+['需补资料/规则裁决' if id in pending else '未最终裁决'])
    body(s)
    for r in range(2,s.max_row+1):s.row_dimensions[r].height=140
    s=wb.create_sheet('共同待复核');style(s,['题号','原题','A动作','B动作','C动作','复核问题','补充证据编号','最终任务与条件','最终动作','最终证据与回答要点','裁决理由','实际裁决人','实际裁决日期'],dict(A=12,B=65,C=26,D=26,E=26,F=105,G=48,H=55,I=30,J=75,K=90,L=25,M=23))
    for issue in issues:
        id=issue['id'];s.append([id,c[id]['question'],a[id]['submitted_fields']['预期动作'],b[id]['submitted_fields']['预期动作'],c[id]['submitted_fields']['预期动作'],issue['detail'],'\n'.join(issue.get('candidate_plan_ids',[]))]+[None]*6)
    body(s,range(8,14))
    for r in range(2,s.max_row+1):s.row_dimensions[r].height=140
    s=wb.create_sheet('补充计划原记录');style(s,['证据编号','招生年度','省份','科类','专业','计划人数','批次/选科/类别','官方出处','原始记录'],dict(A=40,B=15,C=15,D=18,E=30,F=18,G=60,H=70,I=110))
    for f in ls(BASE/'提交A_初标与复核/补充招生计划证据.jsonl'):
        s.append([f['id'],f['admission_year'],f['province'],f['subject_track'],f['major_norm'],f['planned_count'],json.dumps({k:f.get(k) for k in ['batch_raw','subject_req_raw','category_family']},ensure_ascii=False),f['source_url'],json.dumps(f,ensure_ascii=False)]);s.cell(s.max_row,8).hyperlink=f['source_url']
    body(s)
    for r in range(2,s.max_row+1):s.row_dimensions[r].height=130
    path=OUT/'C初标及ABC对照复核.xlsx';wb.save(path);w=load_workbook(path,read_only=True,data_only=True);assert w['C原始填写导入'].max_row==37;assert w['共同待复核'].max_row==16;assert all(w['共同待复核'].cell(r,col).value is None for r in range(2,17) for col in range(8,14));w.close()
    write(OUT/'导入状态.json',dict(source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),C_initial_rows=36,all_initial_submissions=['A','B','C'],total_initial_rows=108,final_adjudicated_rows=0,formal_reference_release=False,initial_submission_not_final_adjudication=True,field_label_aliases_only=aliases))
    (OUT/'对照说明.txt').write_text('C的36题初标已导入，保留原文本与字段标签别名映射。C仍按原资料包给前12题计划未决，不作为补充材料后的裁决版。ABC核心一致性见检查文件；共有15题需实际复核。三人一致不能自动消除原资料缺口，不能以多数票代替证据与规则裁决。\n',encoding='utf-8')
    p=BASE/'status.json';old=json.loads(p.read_text(encoding='utf-8'));write(OUT/'材料状态变更前.json',old);old.update(status='three_initial_submissions_received_adjudication_pending',human_completed=108,human_completed_definition='A/B/C各36条初标提交，不代表最终参考已裁决',actual_human_annotators=3,actual_human_annotators_definition='按用户提交的核验者代号计数，不技术证明实际人员身份及独立性',final_reference_adjudicated=0,formal_test_frozen=False,submission_c=str(OUT/'C_结构化初标.jsonl'));write(p,old)
    p=BASE/'formal_execution_gate.json';gate=json.loads(p.read_text(encoding='utf-8'));write(OUT/'执行门槛变更前.json',gate);gate.update(status='not_released',actual_human_completed=3,actual_human_completed_definition='初标提交代号数，不代表实际独立性经技术验证或裁决已完成');write(p,gate)
    write(OUT/'delivery_hashes.json',{str(p.relative_to(OUT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.iterdir() if p.is_file() and p.name!='delivery_hashes.json'});print(json.dumps(dict(path=str(path),C_rows=36,agreement_counts=summary['agreement_counts'],differences=summary['core_differences'],pending=15,final_adjudicated=0),ensure_ascii=False))
if __name__=='__main__':main()
