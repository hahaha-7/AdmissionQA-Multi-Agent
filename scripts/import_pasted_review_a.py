"""Preserve a user-confirmed independent human submission; audit is separate."""
from pathlib import Path
import sys,json,re,shutil,hashlib
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from openpyxl import Workbook,load_workbook
from make_human_review_workbooks import style,body
from src.evidence_gateway import get_evidence_gateway
SOURCE=Path("C:/Users/ha'ha'ha/.codex/attachments/d3bfa204-b0bf-48fb-87d1-83150c9b7821/Pasted text.txt")
BASE=ROOT/'reports/independent_review_20261211_01';OUT=BASE/'提交A_初标与复核'
def lines(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines()]
def write(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def main():
    OUT.mkdir(exist_ok=True);text=SOURCE.read_text(encoding='utf-8');shutil.copyfile(SOURCE,OUT/'A_原始提交文本.txt');parts=re.split(r'(?m)^(IV\d{3})[｜|]',text)
    names=['题意清晰度','子任务','各子任务条件','共享／覆盖／缺失／歧义','预期动作','证据编号','标准回答要点','判断理由／无法确认之处','本人独立核验状态'];questions={r['id']:r for r in lines(BASE/'questions.jsonl')};fixtures={r['id']:r for r in lines(BASE/'controlled_fixtures.jsonl')};g=get_evidence_gateway();controlled={f['id']:f for r in fixtures.values() for f in r['fixture']['facts']};supplied={f['id'] for f in lines(BASE/'official_evidence.jsonl')};rows=[];issues=[];supplements={}
    for i in range(1,len(parts),2):
        id=parts[i];block=parts[i+1];fields={}
        for name in names:
            m=re.search(r'(?ms)^'+re.escape(name)+r'：\s*(.*?)(?=\n(?:'+'|'.join(re.escape(n) for n in names)+r')：|\Z)',block);fields[name]=m.group(1).strip() if m else ''
        q=block.splitlines()[0].strip();scopes=[json.loads(v) for v in re.findall(r'\{[^{}]+\}',fields['各子任务条件'])];cited=sorted(set(re.findall(r'(?:scores_[\w]+|plans_[\w]+|charter_\d+):F\d+|iv-controlled:IV\d+',fields['证据编号'])))
        row=dict(id=id,question=q,annotator_id='A',annotation_origin='independent_human_user_confirmed',origin_confirmation='用户明确回复：由实际人员独立填写',date='2026-12-11',submitted_fields=fields,parsed_condition_objects=scopes,cited_evidence_ids=cited,submitted_completed=fields['本人独立核验状态']=='已完成',content_adjudicated=False)
        missing=[k for k,v in fields.items() if not v]
        if missing:issues.append(dict(id=id,type='incomplete_submission',detail=str(missing)))
        if id not in questions or q!=questions[id]['question']:issues.append(dict(id=id,type='question_mismatch',detail=q))
        bad=[fid for fid in cited if fid not in g.facts and fid not in controlled]
        if bad:issues.append(dict(id=id,type='unknown_evidence_id',detail=str(bad)))
        if id<='IV012' and scopes:
            matches=[f for f in g.facts.values() if f['kind']=='plan' and all(str(f.get({'year':'admission_year','major':'major_norm'}.get(k,k)))==str(v) for k,v in scopes[0].items())]
            for f in matches:supplements[f['id']]=f
            issues.append(dict(id=id,type='provided_material_incomplete',submitted_action=fields['预期动作'],candidate_plan_ids=[f['id'] for f in matches],omitted_from_packet=[f['id'] for f in matches if f['id'] not in supplied],detail='原资料包未提供匹配计划，但完整快照中有候选；这是材料覆盖缺口，不能据有限材料将未决冻结为全系统标准。请补资料后独立复核计划口径与人数。'))
        if id in {'IV027','IV031','IV035'}:
            f=fixtures[id]['fixture']['facts'][0];original=g.facts[fixtures[id]['inventory_ids'][0]]
            issues.append(dict(id=id,type='scope_unknown_adjudication_needed',detail='省份未知不等于已知范围不匹配，不能无依据声称排除变体。变体和原记录当前最低分相同；若采用原证据，可论证值在可能适用状态下是否不变。应由规则裁决明确是否必须未决，不能仅按当前程序输出将人工标签判错。',original_value=original.get('min_score'),controlled_value=f.get('min_score')))
        rows.append(row)
    assert len(rows)==36 and len({r['id'] for r in rows})==36
    with (OUT/'A_结构化初标.jsonl').open('w',encoding='utf-8') as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    with (OUT/'补充招生计划证据.jsonl').open('w',encoding='utf-8') as f:
        for row in supplements.values():f.write(json.dumps(row,ensure_ascii=False)+'\n')
    write(OUT/'复核清单.json',issues)
    wb=Workbook();s=wb.active;s.title='来源与状态';style(s,['项目','记录'],dict(A=30,B=110))
    for r in [('来源确认','用户已明确确认：由实际人员独立填写。记录为A份人工初标，不推定其他四位已提交。'),('提交完整性','36题齐全，保留原“已完成”声明；来源确认不等于内容全部正确或已完成多人裁决。'),('材料缺口','我此前的资料包遗漏了前12题相关招生计划记录，现补充12条；原标注按有限材料判断未决，不能简单归咎于填写者。'),('冲突规则','IV027/031/035需复核范围未知处理：不能直接当作不适用排除；同值是否可采用应明确规则，人工参考不能照抄程序输出。'),('下一步','请核验者A阅读补充证据后仅复核待审项，保留原初标。B—E如已实际填写，可继续提交；至少需另一个独立初标及分歧裁决。')]:s.append(r)
    body(s)
    for i in range(2,s.max_row+1):s.row_dimensions[i].height=65
    s=wb.create_sheet('A_原始填写导入');style(s,['题号','题目']+names,dict(A=12,B=65,C=20,D=35,E=48,F=55,G=30,H=48,I=90,J=80,K=25))
    for r in rows:s.append([r['id'],r['question']]+[r['submitted_fields'][n] for n in names])
    body(s)
    for i in range(2,s.max_row+1):s.row_dimensions[i].height=160
    s=wb.create_sheet('待复核事项');style(s,['题号','问题类型','说明','补充证据编号','复核后动作（人工填）','复核理由（人工填）'],dict(A=12,B=35,C=100,D=45,E=30,F=85))
    for x in issues:s.append([x['id'],x['type'],x['detail'],'\n'.join(x.get('candidate_plan_ids',[])),None,None])
    body(s,[5,6])
    for i in range(2,s.max_row+1):s.row_dimensions[i].height=110
    s=wb.create_sheet('补充计划原记录');style(s,['证据编号','年度','省份','科类','专业','计划人数','批次/选科/类别','官方出处','完整原始字段'],dict(A=38,B=12,C=14,D=18,E=30,F=15,G=55,H=70,I=110))
    for f in supplements.values():
        s.append([f['id'],f['admission_year'],f['province'],f['subject_track'],f['major_norm'],f['planned_count'],json.dumps({k:f.get(k) for k in ['batch_raw','subject_req_raw','category_family']},ensure_ascii=False),f['source_url'],json.dumps(f,ensure_ascii=False)]);s.cell(s.max_row,8).hyperlink=f['source_url']
    body(s)
    for i in range(2,s.max_row+1):s.row_dimensions[i].height=130
    path=OUT/'核验A_导入及待复核.xlsx';wb.save(path);w=load_workbook(path,read_only=True,data_only=True);assert w['A_原始填写导入'].max_row==37 and w['补充计划原记录'].max_row==13;assert all(w['待复核事项'].cell(i,5).value is None for i in range(2,17));w.close()
    status=dict(status='one_human_initial_submission_received_content_review_pending',human_annotators_received=1,human_initial_rows_received=36,source_confirmed_by_user=True,completed_adjudication_rows=0,formal_reference_release=False,material_coverage_issues=12,scope_rule_review_cases=['IV027','IV031','IV035'],original_submission_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),original_xlsx_files_unchanged=True)
    write(OUT/'导入状态.json',status);(OUT/'导入与复核说明.txt').write_text('A份36题初标已导入，用户确认由实际人员独立填写。前12题需补充遗漏计划证据后复核；IV027、IV031、IV035需澄清范围未知处理规则。保留原标注，不按程序结果直接覆盖人工判断。当前1份人工初标，未完成第二位独立核验或最终裁决。\n',encoding='utf-8')
    write(OUT/'delivery_hashes.json',{str(p.relative_to(OUT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.iterdir() if p.is_file() and p.name!='delivery_hashes.json'});print(json.dumps(dict(path=str(path),rows=36,human_initial_annotators=1,supplemental_plan_records=len(supplements),pending_issues=len(issues),formal_reference_release=False),ensure_ascii=False))
if __name__=='__main__':main()
