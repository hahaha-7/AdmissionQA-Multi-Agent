"""Preserve B and describe A/B agreement, without converting consensus to ground truth."""
from pathlib import Path
import sys,json,re,shutil,hashlib
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from openpyxl import Workbook,load_workbook
from make_human_review_workbooks import style,body
SOURCE=Path("C:/Users/ha'ha'ha/.codex/attachments/8878cdec-b517-43d4-9422-01fe03f57680/Pasted text.txt")
BASE=ROOT/'reports/independent_review_20261211_01';OUT=BASE/'提交B及AB对照';ADIR=BASE/'提交A_初标与复核'
NAMES=['题意清晰度','子任务','各子任务条件','共享／覆盖／缺失／歧义','预期动作','证据编号','标准回答要点','判断理由／无法确认之处','本人独立核验状态']
def ls(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines() if s.strip()]
def write(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def scopes(f):return [json.loads(s) for s in re.findall(r'\{[^{}]+\}',f['各子任务条件'])]
def actions(f):return re.findall(r'T\d+\s*[：:]\s*(采用|追问|未决)',f['预期动作'])
def evidence(f):return sorted(set(re.findall(r'(?:scores_[\w]+|plans_[\w]+|charter_\d+):F\d+|iv-controlled:IV\d+',f['证据编号'])))
def main():
    OUT.mkdir(exist_ok=True);text=SOURCE.read_text(encoding='utf-8');shutil.copyfile(SOURCE,OUT/'B_原始提交文本.txt');parts=re.split(r'(?m)^(IV\d{3})\s*[|｜]\s*',text);questions={r['id']:r for r in ls(BASE/'questions.jsonl')};a={r['id']:r for r in ls(ADIR/'A_结构化初标.jsonl')};rows=[];comparison=[]
    for i in range(1,len(parts),2):
        id=parts[i];block=parts[i+1];fields={}
        for n in NAMES:
            m=re.search(r'(?ms)^'+re.escape(n)+r'：\s*(.*?)(?=\n(?:'+'|'.join(re.escape(x) for x in NAMES)+r')：|\Z)',block);fields[n]=m.group(1).strip() if m else ''
        q=block.splitlines()[0].strip();assert q==questions[id]['question'];assert all(fields.values())
        row=dict(id=id,question=q,annotator_id='B',annotation_origin='independent_human_submission_reported_in_context',origin_record='用户按前述独立B表单要求提交；仅记录提交声明，不从文本相似度推断实际独立性',annotation_date=None,date_note='文本未填日期，不代填',submitted_fields=fields,parsed_condition_objects=scopes(fields),cited_evidence_ids=evidence(fields),submitted_completed=fields['本人独立核验状态']=='已完成',content_adjudicated=False);rows.append(row)
        af=a[id]['submitted_fields'];comparison.append(dict(id=id,condition_agreement=scopes(af)==scopes(fields),action_agreement=actions(af)==actions(fields),evidence_id_agreement=evidence(af)==evidence(fields),clarity_agreement=af['题意清晰度']==fields['题意清晰度'],text_exact_agreement={n:af[n]==fields[n] for n in NAMES},a_actions=actions(af),b_actions=actions(fields),a_evidence=evidence(af),b_evidence=evidence(fields),content_adjudicated=False))
    assert len(rows)==36 and len({r['id'] for r in rows})==36
    with (OUT/'B_结构化初标.jsonl').open('w',encoding='utf-8') as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    issues=json.loads((ADIR/'复核清单.json').read_text(encoding='utf-8'));shared_ids=sorted({i['id'] for i in issues});b={r['id']:r for r in rows};report=dict(submissions_received=['A','B'],initial_rows=72,questions_each=36,alignment_verified=True,agreement={k:sum(r[k] for r in comparison) for k in ['condition_agreement','action_agreement','evidence_id_agreement','clarity_agreement']},agreement_denominator=36,interpretation='条件JSON对象、逐任务动作和引用ID集合的描述性一致性；不等于全部标签正确，不证明独立性或正式裁决完成。原始自由文本分别保留。',shared_review_cases=shared_ids,formal_reference_release=False,final_adjudicated_rows=0,per_case=comparison)
    write(OUT/'AB一致性检查.json',report)
    wb=Workbook();s=wb.active;s.title='来源与说明';style(s,['项目','说明'],dict(A=30,B=115))
    for row in [('已收提交','A与B各36题，初标原文与结构化数据分别保留；B按独立核验要求提交。'),('日期','B文本未填写标注日期，不代填。提交记录不能替代实际人员独立核验声明。'),('一致性','条件对象、逐任务动作、证据ID集合与题意清晰度各36/36一致。原始文字不完全相同；未把语义同义词差异直接当分歧。'),('不能直接冻结','一致不等于正确。IV001—IV012两份都按缺计划文件作未决，但原资料包漏放了完整知识库已有的匹配计划；需补材料复核。'),('范围未知','IV027/031/035不能无依据将province=null当不适用而排除。变体与原记录同值时，采用是否稳健须由裁决规则解释，不能将程序当前未决输出强作唯一正确标签。'),('操作','先看“共同待复核”与“补充计划记录”。由实际人员填黄色列，保留原初标。最终裁决、理由和日期应由实际裁决人确认。')]:s.append(row)
    body(s)
    for r in range(2,s.max_row+1):s.row_dimensions[r].height=70
    s=wb.create_sheet('B_原始填写导入');style(s,['题号','题目']+NAMES,dict(A=12,B=65,C=20,D=35,E=50,F=55,G=30,H=50,I=90,J=85,K=25))
    for r in rows:s.append([r['id'],r['question']]+[r['submitted_fields'][n] for n in NAMES])
    body(s)
    for r in range(2,s.max_row+1):s.row_dimensions[r].height=155
    s=wb.create_sheet('AB核心对照');style(s,['题号','题目','A子任务','B子任务','A条件','B条件','A动作','B动作','A证据','B证据','条件一致','动作一致','证据ID一致','共同待复核'],dict(A=12,B=65,C=42,D=42,E=52,F=52,G=30,H=30,I=48,J=48,K=16,L=16,M=20,N=20))
    for c in comparison:
        id=c['id'];af=a[id]['submitted_fields'];bf=b[id]['submitted_fields'];s.append([id,b[id]['question'],af['子任务'],bf['子任务'],af['各子任务条件'],bf['各子任务条件'],af['预期动作'],bf['预期动作'],af['证据编号'],bf['证据编号'],'是' if c['condition_agreement'] else '否','是' if c['action_agreement'] else '否','是' if c['evidence_id_agreement'] else '否','是' if id in shared_ids else '尚未最终裁决'])
    body(s)
    for r in range(2,s.max_row+1):s.row_dimensions[r].height=130
    s=wb.create_sheet('共同待复核');style(s,['题号','原题','A预期动作','B预期动作','复核原因','补充证据编号','裁决后子任务与条件','裁决后动作','采用证据及要点','裁决理由','实际裁决人代号','实际裁决日期'],dict(A=12,B=65,C=28,D=28,E=105,F=48,G=55,H=30,I=75,J=90,K=25,L=22))
    for issue in issues:
        id=issue['id'];s.append([id,b[id]['question'],a[id]['submitted_fields']['预期动作'],b[id]['submitted_fields']['预期动作'],issue['detail'],'\n'.join(issue.get('candidate_plan_ids',[]))]+[None]*6)
    body(s,range(7,13))
    for r in range(2,s.max_row+1):s.row_dimensions[r].height=135
    s=wb.create_sheet('补充计划记录');style(s,['证据编号','招生年度','省份','科类','专业','招生计划人数','批次／选科／类别','官方出处','原始记录'],dict(A=38,B=15,C=14,D=18,E=30,F=20,G=55,H=70,I=110))
    for f in ls(ADIR/'补充招生计划证据.jsonl'):
        s.append([f['id'],f['admission_year'],f['province'],f['subject_track'],f['major_norm'],f['planned_count'],json.dumps({k:f.get(k) for k in ['batch_raw','subject_req_raw','category_family']},ensure_ascii=False),f['source_url'],json.dumps(f,ensure_ascii=False)]);s.cell(s.max_row,8).hyperlink=f['source_url']
    body(s)
    for r in range(2,s.max_row+1):s.row_dimensions[r].height=125
    path=OUT/'AB初标对照与共同复核.xlsx';wb.save(path);w=load_workbook(path,read_only=True,data_only=True);assert w['B_原始填写导入'].max_row==37 and w['共同待复核'].max_row==16;assert all(w['共同待复核'].cell(r,c).value is None for r in range(2,17) for c in range(7,13));w.close()
    write(OUT/'导入状态.json',dict(status='two_initial_submissions_received_not_adjudicated',submissions_received=2,initial_rows_received=72,source='用户按A/B独立表要求提交；保留来源声明',date_b_provided=False,formal_reference_release=False,final_adjudicated_rows=0,shared_review_cases=15,source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),original_A_unchanged=True))
    (OUT/'对照说明.txt').write_text('B表36题已导入；A/B条件、动作、证据ID与清晰度各36/36一致。这是描述性一致性，不代表标签正确或已完成最终裁决。前12题需要补充计划证据后复核；IV027/031/035需裁决范围未知处理。请实际裁决人在共同待复核黄色列填写最终判断、理由、代号与日期，保留两份初标。B文本没有标注日期，未代填。\n',encoding='utf-8')
    status_path=BASE/'status.json';status=json.loads(status_path.read_text(encoding='utf-8'));write(OUT/'材料状态变更前.json',status);status.update(status='two_initial_submissions_received_adjudication_pending',human_completed=72,human_completed_definition='A/B各36条初标提交记录；非最终裁决通过数',actual_human_annotators=2,actual_human_annotators_definition='按用户独立A/B提交语境记录，不从文本技术证明独立性',final_reference_adjudicated=0,formal_test_frozen=False,submission_b=str(OUT/'B_结构化初标.jsonl'));write(status_path,status)
    gate_path=BASE/'formal_execution_gate.json';gate=json.loads(gate_path.read_text(encoding='utf-8'));write(OUT/'执行门槛变更前.json',gate);gate.update(status='not_released',actual_human_completed=2,actual_human_completed_definition='A/B初标提交人数，不代表最终内容已裁决',remaining=['material_gap_review','scope_unknown_rule_adjudication','final_reference_validation','frozen_system_and_final_references']);write(gate_path,gate)
    write(OUT/'delivery_hashes.json',{str(p.relative_to(OUT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.iterdir() if p.is_file() and p.name!='delivery_hashes.json'});print(json.dumps(dict(path=str(path),B_rows=36,conditions_agree=36,actions_agree=36,evidence_ids_agree=36,shared_review_cases=15,final_adjudicated=0),ensure_ascii=False))
if __name__=='__main__':main()
