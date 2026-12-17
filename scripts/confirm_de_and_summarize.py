"""Record explicit human-origin confirmation; retain duplicates and pending content review."""
from pathlib import Path
import sys,json,hashlib
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from openpyxl import Workbook,load_workbook
from make_human_review_workbooks import style,body
from import_review_b_compare import scopes,actions,evidence
BASE=ROOT/'reports/independent_review_20261211_01';OUT=BASE/'五份初标汇总_来源已确认'
def ls(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines() if s.strip()]
def write(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def main():
    OUT.mkdir(exist_ok=True);paths={'A':BASE/'提交A_初标与复核/A_结构化初标.jsonl','B':BASE/'提交B及AB对照/B_结构化初标.jsonl','C':BASE/'提交C及ABC对照/C_结构化初标.jsonl','D':BASE/'提交D_重复内容待确认/D_待确认结构化记录.jsonl','E':BASE/'提交E_正文重复待确认/E_待确认结构化记录.jsonl'};data={}
    confirmation=dict(user_reply='是实际人员填写的',context='答复D、E是否分别由不同实际人员填写的来源确认问题',human_origin_confirmed_for=['D','E'],confirmation_type='user_report_not_technical_identity_verification',original_duplicate_checks_retained=True,content_adjudication_confirmed=False)
    write(OUT/'用户来源确认.json',confirmation)
    for who,path in paths.items():
        rows=ls(path);assert len(rows)==36
        if who in 'DE':
            for row in rows:
                row.update(annotation_origin='human_initial_submission_user_confirmed',human_origin_confirmed=True,origin_confirmation='用户回复：是实际人员填写的',independence_status='按独立填写要求提交；来源按用户确认记录，不以文本一致判定或否定实际独立性',content_adjudicated=False);row.pop('independent_submission_confirmed',None)
            dest=OUT/(who+'_来源确认后初标.jsonl')
            with dest.open('w',encoding='utf-8') as f:
                for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')
            paths[who]=dest
        data[who]={r['id']:r for r in rows}
    comparisons=[]
    for id in sorted(data['A']):
        fs=[data[who][id]['submitted_fields'] for who in 'ABCDE'];checks={name:all(fn(f)==fn(fs[0]) for f in fs[1:]) for name,fn in [('conditions',scopes),('actions',actions),('evidence_ids',evidence),('clarity',lambda f:f['题意清晰度'])]};comparisons.append(dict(id=id,**checks,final_adjudicated=False))
    issues=json.loads((BASE/'提交A_初标与复核/复核清单.json').read_text(encoding='utf-8'));summary=dict(reported_human_submissions=5,initial_annotation_records=180,unique_questions=36,source_confirmations_recorded=True,agreement_counts={k:sum(r[k] for r in comparisons) for k in ['conditions','actions','evidence_ids','clarity']},denominator=36,final_adjudicated_rows=0,formal_reference_release=False,pending_review_cases=15,duplicate_observation='C与D字节一致；E除标题外正文与C/D一致；观察保留，D/E人类来源按用户确认记录。',interpretation='五份核心标签描述性一致性，不等于事实正确率、独立性技术验证或最终参考裁决。',per_question=comparisons);write(OUT/'五份初标一致性汇总.json',summary)
    wb=Workbook();s=wb.active;s.title='汇总与来源';style(s,['项目','记录'],dict(A=30,B=118))
    for row in [('收到的初标','A—E各36题，共180条初标记录，实际问题数量36。'),('来源确认','用户已回复“是实际人员填写的”。D/E计入据用户报告的人工初标提交；不再重复要求来源确认。'),('重复观察','保留C/D字节相同、E正文相同的检查记录；不单凭一致性认定或否定谁实际填写。'),('内容状态','来源确认不等于15题已复核；正式参考仍未冻结。五份核心标签一致性详见汇总。'),('共同复核','IV001—IV012补充计划材料后核验；IV027/031/035裁决范围未知理由。'),('操作','实际复核人员在“15题待复核”黄色列填写最终判断、依据、理由、代号和日期。保留全部初标及修改轨迹。')]:s.append(row)
    body(s)
    for r in range(2,s.max_row+1):s.row_dimensions[r].height=65
    s=wb.create_sheet('五份核心标签');style(s,['题号','问题']+[who+'动作' for who in 'ABCDE']+['条件一致','动作一致','引用ID一致','题意清晰度一致'],dict(A=12,B=65,C=30,D=30,E=30,F=30,G=30,H=18,I=18,J=20,K=22))
    for c in comparisons:
        id=c['id'];s.append([id,data['A'][id]['question']]+[data[who][id]['submitted_fields']['预期动作'] for who in 'ABCDE']+['是' if c[k] else '否' for k in ['conditions','actions','evidence_ids','clarity']])
    body(s)
    for r in range(2,s.max_row+1):s.row_dimensions[r].height=95
    s=wb.create_sheet('15题待复核');style(s,['题号','原题','五份原动作','复核原因','补充证据编号','最终任务与条件','最终动作','最终证据与回答要点','裁决理由','实际复核人','实际复核日期'],dict(A=12,B=65,C=40,D=108,E=45,F=55,G=30,H=80,I=90,J=25,K=24))
    for issue in issues:
        id=issue['id'];s.append([id,data['A'][id]['question'],'\n'.join(who+'：'+data[who][id]['submitted_fields']['预期动作'] for who in 'ABCDE'),issue['detail'],'\n'.join(issue.get('candidate_plan_ids',[]))]+[None]*6)
    body(s,range(6,12))
    for r in range(2,s.max_row+1):s.row_dimensions[r].height=145
    s=wb.create_sheet('补充计划证据');style(s,['证据编号','招生年度','省份','科类','专业','计划人数','批次／选科／类别','官方出处','完整记录'],dict(A=40,B=16,C=14,D=18,E=30,F=20,G=65,H=70,I=110))
    for f in ls(BASE/'提交A_初标与复核/补充招生计划证据.jsonl'):
        s.append([f['id'],f['admission_year'],f['province'],f['subject_track'],f['major_norm'],f['planned_count'],json.dumps({k:f.get(k) for k in ['batch_raw','subject_req_raw','category_family']},ensure_ascii=False),f['source_url'],json.dumps(f,ensure_ascii=False)]);s.cell(s.max_row,8).hyperlink=f['source_url']
    body(s)
    for r in range(2,s.max_row+1):s.row_dimensions[r].height=125
    path=OUT/'五份初标汇总与15题复核.xlsx';wb.save(path);w=load_workbook(path,read_only=True,data_only=True);assert w['五份核心标签'].max_row==37;assert w['15题待复核'].max_row==16;assert all(w['15题待复核'].cell(r,c).value is None for r in range(2,17) for c in range(6,12));w.close()
    p=BASE/'status.json';status=json.loads(p.read_text(encoding='utf-8'));write(OUT/'材料状态变更前.json',status);status.update(status='five_initial_submissions_source_confirmed_content_review_pending',human_completed=180,human_completed_definition='五份各36条的初标提交记录；非180道不同问题，非最终参考裁决通过数',actual_human_annotators=5,actual_human_annotators_definition='据用户提交与实际人员来源确认记录的代号数，非技术独立性证明',pending_source_confirmation=[],submission_d=str(paths['D']),submission_e=str(paths['E']),formal_test_frozen=False,final_reference_adjudicated=0,source_confirmation_record=str(OUT/'用户来源确认.json'));write(p,status)
    p=BASE/'formal_execution_gate.json';gate=json.loads(p.read_text(encoding='utf-8'));write(OUT/'执行门槛变更前.json',gate);gate.update(status='not_released',actual_human_completed=5,actual_human_completed_definition='据用户报告的初标提交人数；不代表最终参考裁决完成',source_confirmation_pending=[],remaining=['material_gap_review','scope_unknown_rule_adjudication','final_reference_validation','frozen_system_and_final_references']);write(p,gate)
    (OUT/'说明.txt').write_text('已按用户确认记录D/E实际人员来源，五份初标均保留；内容重复观察仍保留。不再把D/E来源作为待答问题。五份条件、动作、证据及清晰度一致不代表15题已完成补材料复核。请实际复核人员填写新工作簿黄色列，正式参考尚未发布。\n',encoding='utf-8');write(OUT/'delivery_hashes.json',{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.iterdir() if p.is_file() and p.name!='delivery_hashes.json'});print(json.dumps(dict(path=str(path),submissions=5,initial_records=180,questions=36,agreement=summary['agreement_counts'],pending_content_review=15,final_adjudicated=0),ensure_ascii=False))
if __name__=='__main__':main()
