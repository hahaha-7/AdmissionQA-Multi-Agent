"""Export static experiment observations with the bundled Artifact Tool runtime."""
from pathlib import Path
import json,subprocess,sys

def export_workbook(out,specs):
    support=out/'export_support';support.mkdir(exist_ok=True)
    payload=support/'workbook_data.json';payload.write_text(json.dumps(specs,ensure_ascii=False),encoding='utf-8')
    runtime=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies'
    node=runtime/'node/bin/node.exe';packages=runtime/'node/node_modules'
    link=support/'node_modules'
    if not link.exists():
        quoted=lambda p:"'"+str(p).replace("'","''")+"'"
        subprocess.run(['powershell','-NoProfile','-Command','New-Item -ItemType Junction -Path '+quoted(link)+' -Target '+quoted(packages)+' | Out-Null'],check=True)
    builder=Path(__file__).with_name('build_unified_workbook.mjs')
    local=support/builder.name;local.write_bytes(builder.read_bytes())
    path=out/'统一对照结果与生成回答.xlsx'
    subprocess.run([str(node),str(local),str(payload),str(path)],check=True)
    skill=Path.home()/'.codex/plugins/cache/openai-primary-runtime/spreadsheets/26.1208.11412/skills/spreadsheets'
    # Vendor checks operate on saved XLSX; no application-level preferences are changed.
    vendor_python=str(runtime/'python/python.exe')
    # Vendor formatter preserves POSIX modes with fchmod; Windows has no such API.
    # Suppress only that permission-copy step, without altering vendor packages.
    compat="import os,runpy,sys; setattr(os,'fchmod',getattr(os,'fchmod',lambda fd,mode:None)); script=sys.argv.pop(1); runpy.run_path(script,run_name='__main__')"
    fmt=[vendor_python,'-c',compat,str(skill/'container_tools/set_default_font.py'),str(path),'--middle']
    check=[vendor_python,str(skill/'container_tools/check_style.py'),str(path),'--middle']
    for spec in specs:
        last=chr(ord('B')+len(spec['headers'])-1)
        fmt+=['--print-support',spec['name']]
        check+=['--print-support',spec['name'],'--title',spec['name']+'!B2:'+last+'2','--gutter',spec['name']+'!A','--neutral-header',spec['name']+'!B6:'+last+'6']
    for command in [fmt,check,[vendor_python,str(skill/'container_tools/check_formulas.py'),str(path)],[vendor_python,str(skill/'container_tools/check_worksheet_order.py'),str(path)]]:
        subprocess.run(command,check=True)
    from openpyxl import load_workbook
    saved=load_workbook(path,read_only=True,data_only=True)
    try:
        for spec in specs:
            sheet=saved[spec['name']]
            for i,row in enumerate(spec['rows'],7):
                actual=[sheet.cell(i,j).value for j in range(2,len(row)+2)]
                assert actual==row,(spec['name'],i)
    finally:saved.close()
    return path
