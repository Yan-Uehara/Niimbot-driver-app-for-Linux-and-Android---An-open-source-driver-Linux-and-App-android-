'use strict';
// Physical CSS pixel coordinate system. No screenshot/image intermediary.
const PX_MM=96/25.4, PX_PT=96/72;
const measureCanvas=document.createElement('canvas').getContext('2d');
const FONT='Roboto, sans-serif';
const clamp=(v,min,max,def)=>Number.isFinite(Number(v))&&v!==''?Math.min(max,Math.max(min,Number(v))):def;
const clone=o=>JSON.parse(JSON.stringify(o));
function newId(){return (globalThis.crypto?.randomUUID?.()||Date.now().toString(36)+'-'+Math.random().toString(36).slice(2));}
const fieldSpecs=[['name',true,10,false,true],['origin',true,7,true,false],['variety',true,8,true,true],['process',true,8,true,true],['sensory',true,7,true,false],['quantity',true,7,false,true],['roastDate',true,6,true,false],['expiryDate',true,6,true,false],['roaster',false,8,true,true],['producer',false,7,true,false],['altitude',false,7,true,false],['lot',false,7,true,false]];
const legacyTitlePt=pt=>Math.max(4,Math.min(6,clamp(pt,4,72,8)*.75));
function defaultFields(){return fieldSpecs.map(([key,enabled,pt,heading,bold])=>({id:key,key,enabled,pt,titlePt:legacyTitlePt(pt),heading,bold,title:'',value:key==='quantity'?'250 g':''}));}
function customField(){return{id:newId(),key:'custom',enabled:true,pt:8,titlePt:6,heading:true,bold:false,title:t('custom'),value:''};}
function fieldTitle(f){return f.title||t(f.key);}
function fieldHeading(f){return f.title|| (f.key==='roastDate'?t('roastShort'):f.key==='expiryDate'?t('expiryShort'):t(f.key));}
function createLabel(paper,blank=false){return {id:newId(),name:t(blank?'blank':'coffeeLabel'),paper:clone(paper),paperId:'',fields:blank?[customField()]:defaultFields(),margin:1.5,columnGap:1,rowGap:.6,minFont:5,updatedAt:Date.now()};}
function textMetrics(s,pt,bold){const px=pt*PX_PT;measureCanvas.font=`${bold?700:400} ${px}px ${FONT}`;const m=measureCanvas.measureText(s||' ');const asc=m.fontBoundingBoxAscent??px*.8,desc=m.fontBoundingBoxDescent??px*.2;return{width:s?m.width:0,ascent:asc,descent:desc,px,lineHeight:Math.max(px*1.12,asc+desc)};}
function wrapText(value,pt,bold,maxWidth){const out=[];for(const para of String(value).split(/\r?\n/)){if(!para){out.push('');continue;}let line='';const words=para.trim().split(/\s+/);for(let word of words){if(!word)continue;const joined=line?line+' '+word:word;if(textMetrics(joined,pt,bold).width<=maxWidth){line=joined;continue;}if(line){out.push(line);line='';}if(textMetrics(word,pt,bold).width<=maxWidth){line=word;continue;}for(const char of Array.from(word)){if(line&&textMetrics(line+char,pt,bold).width>maxWidth){out.push(line);line='';}line+=char;}}out.push(line);}return out;}
// Both sizes are requested independently; only reduce them when the whole
// label cannot fit. Use measured, complete rows rather than clipping cells.
function cellLayout(f,width,height,minPt,ratio=1){
  const raw=String(f.value??'');
  const value=(f.key==='roastDate'||f.key==='expiryDate')&&/^\d{4}-\d{2}-\d{2}$/.test(raw)?raw.slice(8,10)+'/'+raw.slice(5,7)+'/'+raw.slice(2,4):raw;
  const title=f.heading?(f.title?String(f.title).normalize('NFC'):fieldHeading(f).toUpperCase()):'';
  const bodyStart=clamp(f.pt,4,72,8),titleStart=clamp(f.titlePt,4,72,legacyTitlePt(bodyStart));
  const fitSize=start=>Math.min(start,minPt)+Math.max(0,start-minPt)*ratio;
  const pt=fitSize(bodyStart),titlePt=fitSize(titleStart),items=[];
  // Reserve a small horizontal safety margin for glyph overhang and font metrics.
  const usable=Math.max(0,width-.5);
  if(title)for(const text of wrapText(title,titlePt,true,usable))items.push({text,pt:titlePt,bold:true,role:'title'});
  if(value)for(const text of wrapText(value,pt,!!f.bold,usable))items.push({text,pt,bold:!!f.bold,role:'body'});
  let y=0;const lines=items.map(item=>{const m=textMetrics(item.text,item.pt,item.bold);const l={...item,x:0,top:y,y:y+(m.lineHeight-m.ascent-m.descent)/2+m.ascent,w:m.width,h:m.lineHeight,px:m.px};y+=m.lineHeight;return l;});
  return {lines,height:y,pt,titlePt,fit:y<=height+.01&&lines.every(l=>l.w<=width+.01)};
}
function layoutLabel(label){
  const w=Number(label.paper.width)*PX_MM,h=Number(label.paper.length)*PX_MM,fields=label.fields.filter(f=>f.enabled);
  const margin=label.margin*PX_MM,cg=label.columnGap*PX_MM,rg=label.rowGap*PX_MM;
  const rows=Math.ceil(fields.length/2),cw=(w-2*margin-cg)/2,available=h-2*margin-Math.max(0,rows-1)*rg;
  const plan={w,h,lines:[],cells:[],bad:[],small:false,adjusted:false,empty:!fields.some(f=>String(f.value||'').trim()),spacing:!Number.isFinite(cw)||!Number.isFinite(available)||cw<=0||available<=0,overflow:false};
  if(!rows||plan.spacing)return plan;
  if(fields.reduce((n,f)=>n+String(f.value||'').length+String(f.title||'').length,0)>50000||fields.length>500){plan.overflow=true;return plan;}
  const build=ratio=>{const cells=fields.map(f=>cellLayout(f,cw,Infinity,label.minFont,ratio));const heights=Array.from({length:rows},(_,r)=>Math.max(1,cells[r*2].height,cells[r*2+1]?.height||0));return{cells,heights,total:heights.reduce((a,b)=>a+b,0),fit:cells.every(c=>c.fit)};};
  const fits=b=>b.fit&&b.total<=available+.0001;
  let result=build(1);
  if(!fits(result)){
    const minimum=build(0);
    if(fits(minimum)){
      // Search for a feasible common interpolation, retaining each field's
      // independent requested size and never going below the chosen floor.
      let lo=0,hi=1;result=minimum;
      for(let i=0;i<14;i++){const mid=(lo+hi)/2,next=build(mid);if(fits(next)){lo=mid;result=next;}else hi=mid;}
      plan.adjusted=true;
    }else{result=minimum;plan.adjusted=true;}
  }
  const extra=Math.max(0,available-result.total)/rows;let top=margin;
  for(let r=0;r<rows;r++){
    const ch=result.heights[r]+extra;
    for(let c=0;c<2;c++){
      const f=fields[r*2+c];if(!f)continue;
      const res=result.cells[r*2+c],x=margin+c*(cw+cg),bad=!res.fit||top+res.height>h-margin+.001;
      if(bad)plan.bad.push(fieldTitle(f));
      if(res.lines.some(l=>l.pt<5))plan.small=true;
      const lines=res.lines.map(l=>({...l,x:x+l.x,top:top+l.top,y:top+l.y}));
      plan.cells.push({id:f.id,x,top,w:cw,h:ch,lines,bad,pt:res.pt,titlePt:res.titlePt});plan.lines.push(...lines);
    }
    top+=ch+rg;
  }
  if(plan.lines.length>5000||plan.lines.reduce((s,l)=>s+l.text.length,0)>50000)plan.overflow=true;
  return plan;
}
// SVG is text, not a bitmap. Its viewBox is the same physical coordinate
// system as the native print plan. Constrain advance widths explicitly, so
// WebView font substitutions cannot move text into neighbouring cells.
const SVG_NS='http://www.w3.org/2000/svg';
function svgElement(tag,attrs={}){const el=document.createElementNS(SVG_NS,tag);for(const [key,value] of Object.entries(attrs))el.setAttribute(key,String(value));return el;}
function renderSheet(frame,plan,cap=500){
  frame.replaceChildren();if(!(plan.w>0&&plan.h>0))return;
  const sheet=svgElement('svg',{class:'label-sheet',viewBox:`0 0 ${plan.w} ${plan.h}`,role:'img','aria-label':'Label preview'});
  for(const cell of plan.cells){
    const box=svgElement('svg',{class:'label-cell'+(cell.bad?' label-cell-overflow':''),x:cell.x,y:cell.top,width:cell.w,height:cell.h,overflow:'hidden'});
    for(const line of cell.lines){
      if(!line.text)continue;
      const el=svgElement('text',{class:'label-line label-line-'+line.role,x:line.x-cell.x,y:line.y-cell.top,'font-size':line.px,'font-weight':line.bold?700:400,'xml:space':'preserve'});
      if(line.w>0){el.setAttribute('textLength',line.w);el.setAttribute('lengthAdjust','spacingAndGlyphs');}
      el.textContent=line.text;box.append(el);
    }
    if(cell.bad)box.append(svgElement('rect',{x:.5,y:.5,width:Math.max(0,cell.w-1),height:Math.max(0,cell.h-1),fill:'none',stroke:'#c44','stroke-width':1,'stroke-dasharray':'2 2'}));
    sheet.append(box);
  }
  const fw=frame.clientWidth||150,scale=Math.min(fw/plan.w,cap/plan.h);
  sheet.style.width=plan.w*scale+'px';sheet.style.height=plan.h*scale+'px';sheet.style.left=(fw-plan.w*scale)/2+'px';frame.style.height=plan.h*scale+'px';frame.append(sheet);
}
