from pathlib import Path
from docx import Document
from docx.oxml.ns import qn
import json,hashlib,re
P=Path(__file__).resolve().parents[1];D=P/'reports/revision_cycle_20261210_01/paper'
path=D/'招生咨询论文_机制与实测结果修订_20261210.docx';d=Document(path)
text='\n'.join(p.text for p in d.paragraphs)
headings=[p.text for p in d.paragraphs if re.match(r'^5\.[1-5] ',p.text)]
refs=[p.text for p in d.paragraphs if re.match(r'^\[\d+\]',p.text)]
image_parts=[p for p in d.part.related_parts.values() if p.content_type.startswith('image/')]
images=[dict(name=str(p.partname),content_type=p.content_type,png_bytes=p.blob.startswith(b'\x89PNG')) for p in image_parts]
fixed=[x.get(qn('w:hRule')) for x in d._element.xpath('.//w:trHeight') if x.get(qn('w:hRule'))=='exact']
claims=[s for s in ['91.6%','458条','5.6个百分点','4.89','30名学生','Ubuntu 22.04'] if s in text]
assert len(headings)==5 and len(set(headings))==5 and len(refs)==15 and not claims
log=json.loads((D/'revision_log.json').read_text(encoding='utf-8'));assert hashlib.sha256(Path(log['source']).read_bytes()).hexdigest()==log['source_sha256']
audit=dict(paragraphs=len(d.paragraphs),tables=len(d.tables),chapter5_headings=headings,reference_numbers=[int(re.match(r'^\[(\d+)\]',x)[1]) for x in refs],unsupported_old_claims_remaining=claims,images=images,fixed_height_rows=len(fixed),source_original_unchanged=True,visual_inspection_complete=False,
rendering_blockers=['Bundled runtime has no Windows LibreOffice executable.','Word COM initialization returned 0x80070520.','Native Word opened revised copy, but subsequent input repeatedly reported user input detected; window was also minimized. Input stopped after recovery failed.'],not_publication_ready=True)
(D/'structure_check.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(audit,ensure_ascii=False))
