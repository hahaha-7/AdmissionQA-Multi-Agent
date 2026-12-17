"""Human-friendly blank forms; no model references or completed labels included."""
from pathlib import Path
import json,zipfile,hashlib
from openpyxl import Workbook,load_workbook
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.worksheet.datavalidation import DataValidation

ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'reports/independent_review_20261211_01';OUT=BASE/'人工填写材料'
def lines(name):return [json.loads(s) for s in (BASE/name).read_text(encoding='utf-8').splitlines() if s.strip()]
BLUE='DCEAF7';YELLOW='FFF2CC';DARK='234B70'
def style(sheet,headers,widths):
    sheet.append(headers)
    for c in sheet[1]:c.fill=PatternFill('solid',fgColor=DARK);c.font=Font(name='微软雅黑',color='FFFFFF',bold=True);c.alignment=Alignment(vertical='center',wrap_text=True)
    sheet.row_dimensions[1].height=32
    for k,v in widths.items():sheet.column_dimensions[k].width=v
    sheet.freeze_panes='D2';sheet.auto_filter.ref=sheet.dimensions
def body(sheet,fillcols=()):
    for row in sheet.iter_rows(min_row=2):
        for c in row:
            c.font=Font(name='微软雅黑',size=10);c.alignment=Alignment(vertical='top',wrap_text=True)
            c.fill=PatternFill('solid',fgColor=YELLOW if c.column in fillcols else BLUE)
    sheet.auto_filter.ref=sheet.dimensions
    sheet.sheet_view.zoomScale=85
    sheet.sheet_properties.pageSetUpPr.fitToPage=True;sheet.page_setup.orientation='landscape';sheet.page_setup.paperSize=sheet.PAPERSIZE_A3;sheet.page_setup.fitToWidth=1;sheet.page_setup.fitToHeight=0;sheet.print_title_rows='1:1'
def main():
    OUT.mkdir(exist_ok=True);questions=lines('questions.jsonl');facts=lines('official_evidence.jsonl');fixtures=lines('controlled_fixtures.jsonl');created=[]
    guide=[('填写人姓名或自定代号',''),('填写日期',''),('材料性质','题目由AI拟写，资料为待核验材料；没有完成的人工标签，不是正式冻结测试集。'),('填写方法','只填“填写表”的黄色列；每人独立填写一份，不查看其他人的答案或ai_provisional目录。'),('需要判断什么','用户要求哪些子任务；各任务的年度、省份、科类、专业及其他条件；共享/覆盖/缺失/歧义；依据与系统动作。'),('动作解释','采用：现有证据足以支持答复；追问：需补充用户条件；未决：证据不足或无法裁决；多任务请逐项写动作。'),('证据怎么找','查看“官方资料”中的证据编号、原始字段、摘录与可点击出处。所给资料不是标准答案，须核对适用范围和具体指标。'),('受控题怎么做','IV025—IV036结合“受控案例”填写；变体是人工控制实验材料，不是官网真实矛盾；同等权威身份仅为实验假设。'),('不清楚怎么办','在“题意清晰度”选不清晰，并说明原因；不要猜答案，不要自行修改原题。需要的资料没提供也如实说明。'),('标准回答要点','写出回答必须包含的事实、限制与追问内容，不要求润色完整长答案。'),('独立完成确认','实际逐题核对后才在对应行选择已完成；空白不计作人工完成。文件字母不代表已存在的标注者。'),('分工','A、B至少两位实际人员独立填写全部题，其他人员可复核/裁决分歧；如有五人，可各自填写A—E。'),('范围与口径提醒','不要把艺术类综合分、普通类录取分、最低位次等指标混同；官方快照不保证现行有效；发布日期不等于招生年度。'),('交回方式','保存原文件，将完成的xlsx放回本目录；保留原字母文件名。之后由程序导入并核对完成状态。')]
    for person in 'ABCDE':
        wb=Workbook();readme=wb.active;readme.title='填写说明';style(readme,['项目','说明/填写'],{'A':24,'B':105})
        for row in guide:readme.append(row)
        body(readme,(2,));readme['B2'].value=None;readme['B3'].value=None
        for row in range(2,readme.max_row+1):readme.row_dimensions[row].height=42
        ws=wb.create_sheet('填写表');headers=['题号','研究问题','题目（请勿改写）','题意清晰度','子任务（逐项编号）','各子任务条件','共享／覆盖／缺失／歧义','预期动作（逐任务）','证据编号（逐任务）','标准回答要点','判断理由／无法确认之处','本人独立核验状态']
        style(ws,headers,dict(A=12,B=20,C=65,D=16,E=30,F=44,G=38,H=30,I=35,J=48,K=46,L=20))
        names={'task_condition':'任务与条件','heterogeneous':'异构知识协同','scope_and_conflict':'范围与冲突（受控）'}
        for q in questions:ws.append([q['id'],names[q['family']],q['question']]+[None]*9)
        body(ws,range(4,13))
        for row in range(2,ws.max_row+1):ws.row_dimensions[row].height=110
        for formula,col in [('"清晰,不清晰,资料不足需核对"','D'),('"采用,追问,未决,多任务分别说明,无法判断"','H'),('"未完成,已完成"','L')]:
            dv=DataValidation(type='list',formula1=formula,allow_blank=True);dv.errorTitle='请选择或在理由列详细说明';dv.error='请使用下拉选项；多任务请在任务/理由列逐项说明。';dv.showErrorMessage=True;ws.add_data_validation(dv);dv.add(f'{col}2:{col}{ws.max_row}')
        ev=wb.create_sheet('官方资料');style(ev,['证据编号','类型','招生年度','省份','科类','专业','原始指标／条款','原始定位','官方出处'],dict(A=45,B=15,C=14,D=16,E=18,F=30,G=100,H=50,I=55))
        for f in facts:
            exclude={'id','source_url','locator','source_id','source_sha256','retrieved_at_utc'};content=f.get('text') or json.dumps({k:v for k,v in f.items() if k not in exclude},ensure_ascii=False)
            ev.append([f['id'],f['kind'],f.get('admission_year'),f.get('province'),f.get('subject_track'),f.get('major_norm'),content,json.dumps(f.get('locator'),ensure_ascii=False),f.get('source_url')]);url=ev.cell(ev.max_row,9)
            if url.value:url.hyperlink=url.value;url.font=Font(name='微软雅黑',color='0563C1',underline='single')
        body(ev)
        for row in range(2,ev.max_row+1):ev.row_dimensions[row].height=135
        cv=wb.create_sheet('受控案例');style(cv,['题号','情形（需自行核对）','原始证据编号','受控证据编号','修改记录','受控字段','身份与来源说明'],dict(A=12,B=30,C=45,D=28,E=75,F=85,G=65))
        for r in fixtures:
            f=r['fixture']['facts'][0];cv.append([r['id'],r['scenario'],r['inventory_ids'][0],f['id'],json.dumps(r['fixture']['mutation_log'],ensure_ascii=False),json.dumps({k:v for k,v in f.items() if k not in {'derived_from','locator'}},ensure_ascii=False),'非真实官方矛盾。synthetic_controlled=true，来源为urn:controlled；来源权威性由测试注册表假设，不能作为真实官网发布记录引用。'])
        body(cv)
        for row in range(2,cv.max_row+1):cv.row_dimensions[row].height=150
        wb.properties.creator='AI-prepared blank form; actual human review required';wb.active=0;path=OUT/f'核验表_{person}.xlsx';wb.save(path);created.append(path)
    note='需要填写的是核验表_A.xlsx至核验表_E.xlsx中的黄色列。每位实际人员独立用一份，先填姓名/代号与日期，再逐题填写。每份36题。至少两人独立核验，分歧由另一人复核。官方资料和受控案例均已放入工作簿，无需手改JSON。所有人工填写区初始为空，不包含AI标准答案；未完成的题不要选择已完成。填写后请保存xlsx文件。\n'
    (OUT/'先读我.txt').write_text(note,encoding='utf-8');created.append(OUT/'先读我.txt')
    for path in created:
        if path.suffix=='.xlsx':
            wb=load_workbook(path);assert wb['填写表'].max_row==37
            assert all(wb['填写表'].cell(r,c).value is None for r in range(2,38) for c in range(4,13));assert wb['官方资料'].max_row==len(facts)+1
    archive=BASE/'人工填写材料.zip'
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
        for path in created:z.write(path,path.name)
    (OUT/'生成检查.json').write_text(json.dumps(dict(workbooks=5,questions_per_workbook=36,official_records=len(facts),controlled_cases=len(fixtures),human_filled_cells=0,independent_human_completed=0,checks='All five files reopened and every annotation cell verified blank.',sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in created}),ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(output=str(OUT),archive=str(archive),workbooks=5,questions=36,human_completed=0,blank_cells_verified=True),ensure_ascii=False))
if __name__=='__main__':main()
