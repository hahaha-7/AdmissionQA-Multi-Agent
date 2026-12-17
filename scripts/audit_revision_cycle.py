"""Read-only source/data integrity checks and append-only cycle report."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import revision_cycle as r

def main():
    r.verify();root=Path("C:/Users/ha'ha'ha/Documents/Codex/2026-12-02/new-chat")
    protected=r.read(root/'business18-cases-20261209-01/algorithm_branch_freeze.json')['protected_artifacts']
    bad=[p for p,h in protected.items() if not Path(p).exists() or r.file_sha(p)!=h]
    old=r.read(r.OLD/'protocol.json');old_inputs=[p for p,h in old['input_sha256'].items() if r.file_sha(r.OLD/p)!=h]
    changed=[]
    for f in (r.O/'before/src').rglob('*.py'):
        rel=f.relative_to(r.O/'before')
        if r.file_sha(f)!=r.file_sha(r.P/rel):changed.append(str(rel))
    audit=dict(frozen_revision_verified=True,protected_artifacts_checked=len(protected),protected_artifacts_changed=bad,old_phase4_inputs_changed=old_inputs,official_database_unchanged=r.file_sha(r.DEFAULT_DB)==old['official_database_sha256'],previous_conflict_resolver_unchanged=r.file_sha(r.P/'experiments/admissions_qa/algorithm/conflict_resolver.py')==old['source_sha256'][str(r.P/'experiments/admissions_qa/algorithm/conflict_resolver.py')],production_changed=changed,new_production_files=['src/evidence_attributes.py'],software_tests=dict(native=89,historical=242,total=331),new_training=0,model_API_calls=49,API_429_count=0,human_verified_questions=0,formal_independent_validation_complete=False)
    assert not bad and not old_inputs and audit['official_database_unchanged'] and audit['previous_conflict_resolver_unchanged']
    r.write(r.O/'integrity_audit.json',audit)
    text='''五部分推进结果（2026-12-10）

1. 已修复日期、网址与出处请求：关联前序证据，不制造额外冲突核验；对象不明则追问。
2. 已修复主题词硬排除：已知范围不符仍排除，主题采用固定0.15软加权。候选20、返回5，未启用向量或神经重排序。
3. 冻结复验：既有18道检索题Recall@5由15/18恢复至18/18、MRR由0.8333变为1；12道复合题证据完整覆盖由10/12变为12/12；64例字段裁决无回退。新增12道AI题目标集合全部匹配参考，但业务动作仅10/12。
4. 统一生成层：同一给定子任务、知识库存量、模型和阅读提示词，稀疏RAG/简单双通道/改进流程严格参考核查7/12、10/12、12/12；可回答题完整性5/9、9/9、9/9；非回答动作2/3、1/3、3/3。不能作为含规划的整体准确率或人工语义评分。
5. 论文副本内容已回写：删除重复第五章及缺少核验材料的500题、教师/学生评价结果，方法与第五章按实际执行路径改写，参考文献统一15项。原论文未改。逐页排版核验尚未完成。

保留失败：N04“2025级”未绑定年度；N10“宿舍”被误当具体房型。本轮冻结后未据此调参，应在新版本修复并另用新题验证。

本轮49次API调用（规划13、阅读36），无429。更正关系格式转换在模型调用前中断一次，格式修复留档，保留30次旧输出并追加剩余6次，无择优重跑。评分脚本在结果保存后实现。受控来源URN包含场景提示，仅作开发示例，不作为盲测。

贡献定位：任务条件贯穿工具和证据；范围约束与主题相关性分开处理；可追溯的采用/追问/未决流程。属于场景方法与系统机制改进；尚无充分证据主张新学习算法、普遍优势或原创性。候选条件绑定模型保持冻结。

正式验证仍缺：真实咨询输入、独立人工标注、无场景泄漏冲突题、端到端统一对照和语义审核，以及跨表达/年度/院校稳定性。AI题与AI标签不作为人工标注。

主要记录：protocol.json、cases/、results/、serialization_amendment.json、integrity_audit.json、paper/。
复核：项目Python以-B调用scripts/revision_cycle.py中的verify函数。
测试：python -B -m unittest discover -s tests；python -B -m unittest discover -s experiments/scope_binding_v1/tests。
实验脚本使用独占新建文件，阻止覆盖原结果；下一轮应使用新编号目录，不删除旧结果。
'''
    (r.O/'本轮结果与下一步.txt').write_text(text,encoding='utf-8')
    stage=r.read(r.P/'reports/business_pipeline_stage.json');stage['revision_cycle_20261210_01']=dict(status='development_comparison_complete_paper_content_revised_layout_pending',results_path=str(r.O),regression=r.read(r.O/'results/regression_report.json'),fresh_business_pass='10/12',common_generator_reference_checks={'sparse_RAG':'7/12','naive_dual':'10/12','revised':'12/12'},software_tests=331,LLM_API_calls=49,remaining_errors=['N04_grade_year_binding','N10_generic_dorm_as_room_type'],formal_independent_validation_complete=False,paper_layout_verified=False)
    (r.P/'reports/business_pipeline_stage.json').write_text(json.dumps(stage,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(audit,ensure_ascii=False))
if __name__=='__main__':sys.stdout.reconfigure(encoding='utf-8');main()
