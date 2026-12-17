按组拆分与SQL/文本双通道：工程接入包
日期：2026-12-04

本轮将开放组名解析结果变为结构化任务卡，分别查询SQL与文本证据，保留每个条件组的字段配对。
条件片段、标准化值、任务指标和允许字段仍需由上游提供；不是已完成自由文本端到端理解。
数据与题目为官网资料支持的人工构造/AI标注提议，未经独立教师审定，不是真实历史咨询或正式测试集。

主要文件
project_overlay/src/scope_workflow：可独立导入的运行模块，导入时不读取密钥、不初始化原在线模型。
project_overlay/src/scoped_graph.py：可选LangGraph入口，原src.graph.app及原聊天页面不切换。
data/integration_inputs.jsonl：16道构造集成案例。
references/integration_proposed.jsonl：35个预期子任务范围及冻结证据参考，不是人工金标准。
references/counterfactual_citation_supplements.jsonl：两条旧变体引文遗漏的补充提议，旧文件未覆盖。
results/integration_runs.jsonl：结构化计划、每组证据、来源、部分成功状态和模板回答。
reports/cross_product_bug.json：在真实冻结数据上复现错误展平后的两条多余记录；仅为故障复现，不是已有方法排行榜。
reports/development_iteration_01、02：开发中暴露的问题及修复前记录，未删除。
reports/workflow_checks.json：19项工作流功能检查。
reports/graph_checks.json：5项真实LangGraph检查，含16案例逐项对照和30子任务循环。
reports/old_data_regression.json：已见109条训练和14条开发的父任务证据回归。
install_plan.json、reports/install_preflight.json：待复制的新文件及检查，安装状态以reports/project_installation.json为准。

运行边界
SQL通道是参数化只读模板，未调用旧LLM Text-to-SQL生成器，因此不报告Text-to-SQL算法效果。
文本通道为主题/元数据约束的字符BM25，未使用向量检索或重排序模型。
两个通道通过任务队列顺序执行，本轮不声称并发加速。
最终文本由确定性模板展示事实与来源，未评价大模型答案生成或专家满意度。
专业介绍发布日期不是其在某招生年度有效的保证；明确要求历史介绍但缺适用元数据时不强行匹配。
未知条件、缺必需槽位和未实现指标阻断查询；查空不放宽年份、地区或专业。
一个多字段多值范围缺少组内对应关系时保留review，不生成笛卡尔积。

项目接入方式
新增模块与数据位于原工程的新子目录；不替换原planner/router/SQL/RAG/汇总节点，不修改原招生数据库。
可从src.scoped_graph导入create_scoped_app，显式传入新知识库路径。
自由文本调用仍须提供annotator(question)回调返回question/conditions/tasks；未配置时保留系统不可用，不伪装成用户闲聊。
离线样例直接提供scope_input，可运行实际LangGraph和只读取证。

复现开发验收（工作区或解压目录）
python grouped_dual_channel/scripts/run_acceptance.py
python grouped_dual_channel/scripts/test_workflow.py
使用安装了langgraph/langchain-core的解释器运行：
python grouped_dual_channel/scripts/test_graph_adapter.py
python grouped_dual_channel/scripts/verify_stage.py

prepare_stage.py及build_integration_cases.py只在建立初始材料时运行，已有数据不应覆盖。
本轮验收可用于开发修复，不应将修复后满分改写为独立泛化效果或算法原创性证明。
原留出内容未用于阅读、编码或预测。
