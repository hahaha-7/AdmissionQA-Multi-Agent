import fs from 'node:fs/promises';
import path from 'node:path';
import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';

const [payload,destination]=process.argv.slice(2);
const specs=JSON.parse(await fs.readFile(payload,'utf8'));
const wb=Workbook.create();
const font='Helvetica Neue';
for(const spec of specs){
  const s=wb.worksheets.add(spec.name);const last=String.fromCharCode(65+spec.headers.length);const end=spec.rows.length+6;
  s.showGridLines=false;
  s.getRange(`B2:${last}${end}`).format.font={name:font,size:10,color:'#222222'};
  s.getRange(`B2:${last}${end}`).format.verticalAlignment='center';
  s.getRange('B2').values=[[spec.name]];s.getRange('B3').values=[[spec.name]];
  s.getRange(`B2:${last}2`).format.font={name:font,size:14,color:'#233B50'};
  s.getRange(`B2:${last}2`).format.borders={bottom:{style:'thin',color:'#CAD8E0'}};
  s.getRangeByIndexes(5,1,1,spec.headers.length).values=[spec.headers];
  s.getRangeByIndexes(6,1,spec.rows.length,spec.headers.length).values=spec.rows;
  const header=s.getRange(`B6:${last}6`);header.format.fill='#F2F2F2';header.format.font.bold=true;header.format.horizontalAlignment='center';header.format.wrapText=true;
  s.getRange(`B7:${last}${end}`).format.wrapText=true;
  for(let c=0;c<spec.headers.length;c++)s.getRangeByIndexes(0,c+1,end,1).format.columnWidth=spec.widths[c];
  s.getRange(`A1:A${end}`).format.columnWidth=2.83203125;
  s.getRange(`B6:${last}${end}`).format.rowHeight=14;
  header.format.rowHeight=28;
  for(let r=0;r<spec.rows.length;r++){
    let lines=1;
    for(let c=0;c<spec.headers.length;c++){
      const text=String(spec.rows[r][c]??'');
      const width=Math.max(8,spec.widths[c]-3);
      const n=text.split('\n').reduce((sum,p)=>sum+Math.max(1,Math.ceil([...p].reduce((k,ch)=>k+(ch.charCodeAt(0)>255?2:1),0)/width)),0);
      lines=Math.max(lines,n);
    }
    s.getRangeByIndexes(r+6,1,1,spec.headers.length).format.rowHeight=Math.min(409,Math.max(14,lines*15+5));
  }
  if(spec.name==='结果与边界')s.getRange(`D7:F${end}`).format.horizontalAlignment='right';
  s.freezePanes.freezeRows(6);s.freezePanes.freezeColumns(2);
}
wb.recalculate();
const inspect=await wb.inspect({kind:'table',range:'结果与边界!B6:F17',include:'values',tableMaxRows:12,tableMaxCols:5,maxChars:3500});
await fs.writeFile(path.join(path.dirname(payload),'workbook_inspection.jsonl'),inspect.ndjson);
for(const spec of specs){
  const range=spec.name==='72份生成回答'?'B2:E9':spec.name==='系统失败明细'?'B2:E8':`B2:${String.fromCharCode(65+spec.headers.length)}${Math.min(10,spec.rows.length+6)}`;
  const preview=await wb.render({sheetName:spec.name,range,scale:1,format:'png'});
  await fs.writeFile(path.join(path.dirname(payload),spec.name+'.png'),new Uint8Array(await preview.arrayBuffer()));
}
const file=await SpreadsheetFile.exportXlsx(wb);await file.save(destination);
console.log(JSON.stringify({workbook:destination,sheets:specs.map(s=>({name:s.name,rows:s.rows.length}))}));
