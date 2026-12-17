独立结构化任务入口的冻结官网知识库与预标注示例。
不替换原admissions.db，不切换原聊天页面。
项目目录下可运行：
.venv\Scripts\python.exe -m src.scope_workflow.cli --input data\scope_workflow\example_groups.json --knowledge data\scope_workflow\official_knowledge.sqlite
LangGraph入口：from src.scoped_graph import create_scoped_app
app=create_scoped_app("data/scope_workflow/official_knowledge.sqlite")
app.invoke({"scope_input":item,"messages":[]})
item从示例JSON读取。自由文本仍需结构化标注回调，不能据示例声称已完成自由文本识别。
