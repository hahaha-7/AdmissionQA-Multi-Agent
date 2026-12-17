"""AI demonstrations from exposed development cases, never human submissions."""
from pathlib import Path
import sys,json,hashlib
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from openpyxl import Workbook,load_workbook
from openpyxl.styles import Font
from make_human_review_workbooks import style,body
from src.evidence_gateway import get_evidence_gateway
BASE=ROOT/'reports/independent_review_20261211_01';OUT=BASE/'填写参考示例'
def lines(p):return [json.loads(s) for s in p.read_text(encoding='utf-8').splitlines()]
def main():
    OUT.mkdir(exist_ok=True);g=get_evidence_gateway();data=ROOT/'reports/fragment_validation_20261210_01/data';qs={r['id']:r for r in lines(data/'inputs.jsonl')};refs={r['id']:r for r in lines(data/'references.jsonl')};cases=[];evidence={}
    notes={
      'FC003':('T1与T2共享年份、省份、科类；仅专业不同。','T1英语最低分485分；T2工商管理最低分485分；两者分别列出适用条件和证据，数值相同也不能合并专业。','不要把共同条件另建为第三个查询。'),
      'FC012':('T2继承T1的年份、省份、科类，只覆盖专业为工商管理；T2目标为计划人数。','T1英语最低分500分；T2工商管理计划2人。','覆盖专业不代表同时修改年份；第二项不能仍按最低分查询。'),
      'FC019':('年份、科类、专业确定；省份在安徽/江苏间未定。','请确认查询安徽还是江苏；保留2024年、历史类、英语，不先返回任一省份分数。','仅追问省份，不要求用户重新提供全部条件。'),
      'FC033':('T1使用2026年的计划条件；T2使用2025年的政策年度，两项不共享年度。','T1计划人数3人；T2按2025年章程：入学后三个月内身体复检，复查不合格依规定处理，弄虚作假取消入学资格。保留依据与适用年度。','数据库数值与政策文字分别取证；不能把2026年自动传给政策。'),
      'FC042':('年份与五人间共同限定同一个住宿费请求。','2026年章程所载五人间住宿费1200元/生/学年；保留收费调整按主管部门最新政策执行的限定；不声称已核实现行价格。','房型和年份不是两个独立问答任务。'),
      'FC043':('专业英语已知；要求目前最新有效，缺的是证据有效性证明。','说明现有旧页面不足以证明当前最新有效培养方案，保留未决并建议核实现行官方材料。','不将“证据未决”写成缺省份，也不把旧存档直接当现行。')}
    names={'admission_min':'查询最低分','planned_count':'查询计划人数','policy':'解释招生政策','major_profile':'介绍专业培养方案'};acts={'adopt':'采用','clarify':'追问','unresolved':'未决'}
    for id in notes:
        r=refs[id];tasks=[];scopes=[];actions=[];ids=[]
        for i,t in enumerate(r['tasks'],1):
            tasks.append(f'T{i}：{names[t["target"]]}');scopes.append('T'+str(i)+'：'+json.dumps(t['scope'],ensure_ascii=False));actions.append('T'+str(i)+'：'+acts[t['action']]);ids.extend(t['required_ids'])
        if id=='FC043':ids=['professional_i25721:F001']
        for eid in ids:evidence[eid]=g.facts[eid]
        relation,answer,reason=notes[id];cases.append([id,'公开开发题／AI演示',qs[id]['question'],'清晰（AI判断）','\n'.join(tasks),'\n'.join(scopes),relation,'\n'.join(actions),'\n'.join(ids) if ids else '无需先选择分数证据；先明确省份。',answer,reason,'AI示例，非人工完成'])
    old=ROOT/'reports/phase4_validation_20261210_01/cases';records={r['id']:r for r in lines(old/'decision_inputs.jsonl')}
    for id in ['D4-01-different_year','D4-01-same_scope_conflict','D4-01-missing_province']:
        r=records[id];original=g.facts[r['anchor_id']];f=r['fixture']['facts'][0];evidence[original['id']]=original;evidence[f['id']]=f
        scope=json.dumps(r['scope'],ensure_ascii=False);a=float(original['min_score']);b=float(f['min_score'])
        if r['scenario']=='different_year':
            q=f'【受控演示】查询2024年江苏历史类金融学最低分；原记录为2024年{a:g}分，变体为{f["admission_year"]}年{b:g}分，是否矛盾？';action='采用原记录';relation='原记录与变体的年度不同，先筛适用范围；不是同口径真冲突。';answer=f'本次2024年查询采用原记录{a:g}分；变体年度不符，排除。'
        elif r['scenario']=='same_scope_conflict':
            q=f'【受控演示】同为2024年江苏历史类金融学，同等级可信证据分别给出{a:g}分和{b:g}分，且没有已核验的更正关系，应如何回答？';action='未决';relation='同目标、同适用范围、同等级可信来源，数值不一致；没有授权更正依据。';answer=f'列出{a:g}分与{b:g}分及各自来源，明确同口径分歧待核实，不按网页日期擅选一个。'
        else:
            q=f'【受控演示】查询2024年江苏历史类金融学最低分；一条记录范围完整，另一条同等级变体缺少省份，能否认定二者同口径并采用唯一答案？';action='未决';relation='用户省份已知；缺省份的是另一条证据，不能默认它适用江苏，也不能直接当作范围不匹配排除。';answer='保留证据适用性未决，说明变体缺少省份等必要元数据；不让用户重复提供已给的省份。'
        cases.append([id,'受控证据／AI演示',q,'清晰（AI判断）','T1：核对适用范围、证据与最终动作','T1：'+scope,relation,action,original['id']+'\n'+f['id'],answer,'URN变体为实验构造，权威身份仅在受控注册表中假设，不是官网真实矛盾。','AI示例，非人工完成'])
    wb=Workbook();s=wb.active;s.title='先读说明';style(s,['项目','说明'],{'A':24,'B':110})
    for row in [('材料属性','AI填写演示，共9例，来自已公开开发/回归题；不是实际人员独立核验结果。'),('使用方式','参照填写格式和判断理由，再独立完成自己的A—E空白表。不要将示例复制成实际评价题答案。'),('范围隔离','未填写IV001—IV036正式待审候选题，不包含其AI参考答案。'),('完成状态','示例统一标记AI示例，非人工完成；不要将其改成已完成并当作人工提交。'),('证据说明','数值与条款来自现有官方快照；摘录与网页出处可核对，但不保证现行有效。'),('冲突示例','后三题是已公开受控案例，变体保留URN与synthetic_controlled标记；并非现实官方矛盾。'),('字段顺序','每项都按T1、T2分别写条件、动作与证据；若题意不清，直接填不清晰并写理由。')]:s.append(row)
    body(s)
    for i in range(2,s.max_row+1):s.row_dimensions[i].height=48
    s=wb.create_sheet('已填写示例');headers=['示例编号','性质','题目','题意清晰度','子任务','各任务条件','共享／覆盖／缺失／歧义','预期动作','证据编号','标准回答要点','判断理由／注意点','完成状态'];style(s,headers,dict(A=32,B=25,C=65,D=20,E=35,F=48,G=55,H=25,I=47,J=80,K=65,L=28))
    for row in cases:s.append(row)
    body(s,range(4,13))
    for i in range(2,s.max_row+1):s.row_dimensions[i].height=160
    s=wb.create_sheet('逐栏填写说明');style(s,['列名','该填什么','建议格式','常见错误'],dict(A=30,B=65,C=65,D=65))
    rows=[('子任务','用户实际要求分别做什么','T1：查最低分；T2：解释政策','把条件补充当成额外任务；漏掉比较项'),('各任务条件','每个任务分别填年份、省份、科类、专业及其他限定','T1：2024/安徽/历史/英语；T2：2025年政策','把两个任务年份混在一起'),('共享/覆盖/缺失/歧义','指出哪些字段沿用、修改、没有给或未定','T2继承年份/省份/科类，仅专业改为工商管理','一个字段未知就清空全部条件'),('预期动作','按证据能支持到什么程度决定','T1采用；T2追问省份；T3未决','用总是拒答替代核对；证据缺元数据却追问用户已给条件'),('证据编号','能支持对应任务的原记录编号，逐任务对应','T1：scores_xxx:Fxxx；T2：charter_xxx:Fxxx','只写网页名，或采用年份/专业不同的记录'),('回答要点','必须回答的事实、限制、追问或分歧','给出数值/条款与适用条件，保留有效性限定','仅写采用而没有说明应答内容'),('理由','说明为什么是这个任务、条件和动作','年度不同是范围差异；同口径无更正依据则未决','只写正确、不正确，无法复核'),('独立核验状态','实际人员逐题完成后再确认','已完成；姓名/代号与日期在填写说明中填写','将AI示例或空表标成人工完成')]
    for row in rows:s.append(row)
    body(s)
    for i in range(2,s.max_row+1):s.row_dimensions[i].height=75
    s=wb.create_sheet('示例证据资料');style(s,['证据编号','性质','年份','省份','科类','专业','原始字段或摘录','来源网址'],dict(A=45,B=32,C=14,D=15,E=18,F=28,G=110,H=65))
    for f in evidence.values():
        content=f.get('text') or json.dumps({k:v for k,v in f.items() if k not in {'source_sha256','locator','derived_from'}},ensure_ascii=False);s.append([f['id'],'受控变体（非官方事实）' if f.get('synthetic_controlled') else '官方快照摘录（待核验）',f.get('admission_year'),f.get('province'),f.get('subject_track'),f.get('major_norm'),content,f['source_url']])
        if f['source_url'].startswith('http'):s.cell(s.max_row,8).hyperlink=f['source_url']
    body(s)
    for i in range(2,s.max_row+1):s.row_dimensions[i].height=155
    wb.properties.creator='AI demonstrations, not human annotations';wb.active=0;path=OUT/'核验填写参考示例_AI演示.xlsx';wb.save(path);check=load_workbook(path,read_only=True,data_only=True);assert check['已填写示例'].max_row==10;assert all(check['已填写示例'].cell(i,12).value=='AI示例，非人工完成' for i in range(2,11));check.close()
    (OUT/'说明.txt').write_text('9个AI填写示例，包含3个任务条件、2个异构/政策、1个有效性未决和3个受控冲突示例。只参照填写格式，非人工提交。未提供IV001—IV036的标签。\n',encoding='utf-8');(OUT/'检查记录.json').write_text(json.dumps(dict(examples=9,actual_human_completed=0,not_formal_submission=True,independent_review_case_labels_included=False,official_evidence_records=len(evidence),sha256=hashlib.sha256(path.read_bytes()).hexdigest()),ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(dict(path=str(path),examples=9,opened_and_checked=True,human_completed=0),ensure_ascii=False))
if __name__=='__main__':main()
