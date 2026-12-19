(() => {
'use strict';

const clamp=(n,a,b)=>Math.min(b,Math.max(a,n));
const round=(n,p=3)=>Number(n.toFixed(p));
const hexToRgb=h=>{
  h=String(h).trim().replace(/^#/, '');
  if(/^[0-9a-f]{3}$/i.test(h)) h=h.split('').map(x=>x+x).join('');
  if(!/^[0-9a-f]{6}$/i.test(h)) return null;
  return [0,2,4].map(i=>parseInt(h.slice(i,i+2),16));
};
const rgbToHex=a=>'#'+a.map(v=>clamp(Math.round(v),0,255).toString(16).padStart(2,'0')).join('');
const relLum=rgb=>{
  const f=v=>{v/=255;return v<=.04045?v/12.92:Math.pow((v+.055)/1.055,2.4)};
  const [r,g,b]=rgb.map(f);return .2126*r+.7152*g+.0722*b;
};
const contrast=(a,b)=>{
  const x=hexToRgb(a),y=hexToRgb(b);if(!x||!y)return NaN;
  const l1=relLum(x),l2=relLum(y);return (Math.max(l1,l2)+.05)/(Math.min(l1,l2)+.05);
};
const rgbToHsl=([r,g,b])=>{
  r/=255;g/=255;b/=255;const M=Math.max(r,g,b),m=Math.min(r,g,b),d=M-m;
  let h=0;if(d){if(M===r)h=((g-b)/d)%6;else if(M===g)h=(b-r)/d+2;else h=(r-g)/d+4;h*=60;if(h<0)h+=360}
  const l=(M+m)/2,s=d?d/(1-Math.abs(2*l-1)):0;return [h,s*100,l*100];
};
const hslToRgb=([h,s,l])=>{
  s/=100;l/=100;const c=(1-Math.abs(2*l-1))*s,x=c*(1-Math.abs((h/60)%2-1)),m=l-c/2;
  let v=h<60?[c,x,0]:h<120?[x,c,0]:h<180?[0,c,x]:h<240?[0,x,c]:h<300?[x,0,c]:[c,0,x];
  return v.map(n=>(n+m)*255);
};
function adjustColor(fg,bg,target=4.5){
  const base=hexToRgb(fg),back=hexToRgb(bg);
  if(!base||!back)return {ok:false,error:'Invalid hexadecimal color'};
  const start=contrast(fg,bg);
  if(start>=target)return {ok:true,hex:fg.toLowerCase(),ratio:round(start,2),changed:false,distance:0};
  const hsl=rgbToHsl(base);let best=null;
  for(let dl=0;dl<=100;dl++)for(const sign of[1,-1]){
    const L=clamp(hsl[2]+sign*dl,0,100),hsl2=[hsl[0],hsl[1],L],rgb=hslToRgb(hsl2),hex=rgbToHex(rgb),ratio=contrast(hex,bg);
    if(ratio>=target){
      const dist=rgb.reduce((s,v,i)=>s+(v-base[i])**2,0);
      if(!best||dist<best.dist)best={hex,ratio,dist};
    }
    if(best&&dl>25)break;
  }
  if(!best)return {ok:false,error:'No accessible candidate found at this hue/saturation'};
  return {ok:true,hex:best.hex,ratio:round(best.ratio,2),changed:true,distance:round(Math.sqrt(best.dist),1),note:'Nearest lightness-preserving hue candidate; manually verify brand fit'};
}
function paletteMatrix(colors,backgrounds,target=4.5){
  colors=colors.map(x=>x.trim()).filter(Boolean).slice(0,30);
  backgrounds=backgrounds.map(x=>x.trim()).filter(Boolean).slice(0,20);
  const rows=[];
  for(const fg of colors)for(const bg of backgrounds){
    const ratio=contrast(fg,bg),valid=Number.isFinite(ratio);
    rows.push({fg,bg,ratio:valid?round(ratio,2):NaN,pass:valid&&ratio>=target,adjust:valid?adjustColor(fg,bg,target):{ok:false,error:'Invalid color'}});
  }
  return {target,rows,failures:rows.filter(r=>!r.pass).length};
}
function cssColorExport(rows){
  const vars=rows.filter(r=>r.pass).slice(0,100).map((r,i)=>`  --pair-${i+1}-fg: ${r.fg};\n  --pair-${i+1}-bg: ${r.bg};`);
  return ':root {\n'+vars.join('\n')+'\n}';
}

function resolveTokens(obj){
  const out={},errors={},visiting=new Set(),done=new Set();
  const isObj=v=>v&&typeof v==='object'&&!Array.isArray(v);
  function flat(o,p='',map={}){for(const[k,v]of Object.entries(o||{})){const key=p?p+'.'+k:k;if(isObj(v))flat(v,key,map);else map[key]=v}return map}
  const src=flat(obj);
  function get(k,path=[]){
    if(done.has(k))return out[k];
    if(visiting.has(k)){const cyc=[...visiting,k].slice([...visiting].indexOf(k)).join(' -> ');errors[k]='Cycle: '+cyc;throw new Error(errors[k])}
    if(!(k in src))throw new Error('Unknown token: '+k);
    visiting.add(k);let v=src[k];
    try{
      if(typeof v==='string'){
        const m=/^\{([^}]+)\}$/.exec(v.trim());
        if(m)v=get(m[1].trim(),path.concat(k));
      }
      out[k]=v;done.add(k);visiting.delete(k);return v;
    }catch(e){errors[k]=errors[k]||e.message;visiting.delete(k);throw e}
  }
  for(const k of Object.keys(src))try{get(k)}catch(e){}
  const unresolved=Object.keys(src).filter(k=>!(k in out));
  return {resolved:out,errors,unresolved};
}
function diffTokens(light,dark){
  const keys=[...new Set([...Object.keys(light),...Object.keys(dark)])].sort();
  return keys.map(k=>({key:k,light:light[k],dark:dark[k],status:!(k in light)?'dark-only':!(k in dark)?'light-only':String(light[k])===String(dark[k])?'same':'changed'}));
}
function tokenCss(diff,selector=':root'){
  return selector+' {\n'+diff.filter(d=>d.status!=='dark-only').slice(0,500).map(d=>`  --${d.key.replace(/[^a-z0-9]+/gi,'-')}: ${d.light};`).join('\n')+'\n}';
}

function evalLayout(cfg,width){
  const cols=Math.max(1,Math.floor(+cfg.columns||0)),margin=+cfg.margin||0,gap=+cfg.gap||0;
  const content=width-2*margin,colWidth=(content-(cols-1)*gap)/cols;
  const items=(cfg.items||[]).slice(0,80).map((it,i)=>{
    const span=clamp(Math.floor(+it.span||1),1,cols),min=+it.min||0,actual=span*colWidth+(span-1)*gap;
    return {name:it.name||'Item '+(i+1),span,min,actual:round(actual,1),pass:actual>=min&&content>0};
  });
  const failures=[];
  if(content<=0)failures.push('Margins consume the viewport');
  if(colWidth<=0)failures.push('Column width is zero or negative');
  items.forEach(x=>{if(!x.pass)failures.push(`${x.name}: needs ${x.min}px, gets ${x.actual}px`)});
  return {width,content,colWidth:round(colWidth,1),items,pass:!failures.length,failures};
}
function layoutReport(cfg,widths){
  const bad=[];
  const rows=[...new Set(widths.map(Number).filter(n=>n>=240&&n<=4000))].sort((a,b)=>a-b).slice(0,30).map(w=>{
    const r=evalLayout(cfg,w);if(!r.pass)bad.push(w);return r;
  });
  return {rows,breakpoints:bad,css:`display:grid;\ngrid-template-columns:repeat(${Math.max(1,+cfg.columns||1)}, minmax(0, 1fr));\ngap:${+cfg.gap||0}px;\npadding-inline:${+cfg.margin||0}px;`};
}

function fluidType(o){
  const min=+o.min,max=+o.max,minVw=+o.minVw,maxVw=+o.maxVw,step=+o.rounding||0;
  if(!(min>0&&max>=min&&minVw>0&&maxVw>minVw))return {error:'Require 0 < min <= max and max viewport > min viewport'};
  const slope=(max-min)/(maxVw-minVw),intercept=min-slope*minVw;
  const rnd=v=>step?Math.round(v/step)*step:v;
  const lo=rnd(min),hi=rnd(max);
  return {
    slope,intercept,
    css:`font-size: clamp(${round(lo,3)}rem, ${round(intercept,3)}rem + ${round(slope*1600,5)}vw, ${round(hi,3)}rem);`,
    at(width){
      let px=clamp((intercept+slope*width)*16,min*16,max*16);
      if(step)px=clamp(Math.round(px/(step*16))*(step*16),lo*16,hi*16);
      return round(px/16,3);
    }
  };
}

function splitList(s){return String(s).split(/[\n,]+/).map(x=>x.trim()).filter(Boolean)}
function specCalc(sel){
  sel=String(sel).trim();let a=0,b=0,c=0;
  function maxSpec(text){
    const parts=[];let depth=0,cur='';
    for(const ch of text){if(ch==='(')depth++;if(ch===')' )depth--;if(ch===','&&!depth){parts.push(cur);cur=''}else cur+=ch}
    parts.push(cur);return parts.reduce((m,p)=>{const x=specCalc(p);return cmpSpec(x,m)>0?x:m},[0,0,0]);
  }
  function stripFn(name,zero){
    let i;const open=':'+name+'(';
    while((i=sel.indexOf(open))>=0){
      let d=1,j=i+open.length;for(;j<sel.length&&d;j++){if(sel[j]==='(')d++;if(sel[j]===')')d--}
      const inner=sel.slice(i+open.length,j-1),sp=zero?[0,0,0]:maxSpec(inner);
      a+=sp[0];b+=sp[1];c+=sp[2];sel=sel.slice(0,i)+' '+sel.slice(j);
    }
  }
  stripFn('where',true);stripFn('is',false);stripFn('not',false);stripFn('has',false);
  a+=(sel.match(/#[\w-]+/g)||[]).length;
  b+=(sel.match(/\.[\w-]+|\[[^\]]+\]|(?<!:):(?!:)[a-zA-Z-]+/g)||[]).length;
  c+=(sel.match(/(^|[\s>+~])([a-zA-Z][\w-]*)/g)||[]).length+(sel.match(/::[a-zA-Z-]+/g)||[]).length;
  return [a,b,c];
}
function cmpSpec(a,b){for(let i=0;i<3;i++)if(a[i]!==b[i])return a[i]-b[i];return 0}
function parseRules(text){
  return String(text).split('\n').map((line,i)=>{
    line=line.trim();if(!line)return null;
    const m=/^(?:(?:layer=([\w-]+)\s+)?(!important\s+)?(\S(?:.*)?))$/.exec(line);
    if(!m||!m[3]||m[3].includes('{'))return {line:i+1,error:'Use: [layer=name] [!important] selector'};
    return {line:i+1,layer:m[1]||'',important:!!m[2],selector:m[3].trim(),spec:specCalc(m[3]),order:i};
  }).filter(Boolean);
}
function compound(sel){return sel.split(/[\s>+~]+/).pop()||sel}
function matchesTarget(rule,target){
  const r=compound(rule.selector),t=compound(target);
  const tid=(t.match(/#[\w-]+/)||[''])[0],tc=new Set(t.match(/\.[\w-]+/g)||[]),tt=(t.match(/^[a-zA-Z][\w-]*/)||[''])[0];
  for(const x of r.match(/#[\w-]+/g)||[])if(x!==tid)return false;
  for(const x of r.match(/\.[\w-]+/g)||[])if(!tc.has(x))return false;
  const type=(r.match(/^[a-zA-Z][\w-]*/)||[''])[0];if(type&&type!==tt)return false;
  return true;
}
function cascadeWinner(text,target=''){
  const rules=parseRules(text).filter(r=>!r.error),errors=parseRules(text).filter(r=>r.error);
  const layers=[...new Set(rules.map(r=>r.layer).filter(Boolean))];
  let candidates=target?rules.filter(r=>matchesTarget(r,target)):rules;
  const rank=r=>{
    const li=layers.indexOf(r.layer),normalLayer=r.layer?li+1:layers.length+1;
    const layerScore=r.important?(r.layer?layers.length-li+1:0):(r.layer?normalLayer:layers.length+10);
    return [r.important?1:0,layerScore,...r.spec,r.order];
  };
  candidates=candidates.map(r=>({...r,rank:rank(r)})).sort((x,y)=>{
    for(let i=0;i<x.rank.length;i++)if(x.rank[i]!==y.rank[i])return y.rank[i]-x.rank[i];return 0;
  });
  return {rules,candidates,errors,layers,winner:candidates[0]||null,heuristic:'Simplified matching checks only the final compound selector; pseudo-state and DOM ancestry are not evaluated.'};
}

function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n}
function button(text,fn,primary){const b=el('button',primary?'primary':'' ,text);b.type='button';b.onclick=fn;return b}
function area(label,value,rows=6){const l=el('label','stack',label),t=el('textarea');t.rows=rows;t.value=value;l.append(t);return[l,t]}
function input(label,value,type='text'){const l=el('label','stack',label),i=el('input');i.type=type;i.value=value;if(type==='number')i.step='any';l.append(i);return[l,i]}
function preBox(root){const p=el('pre','card');root.append(p);return p}
function sampleState(ctx,key,def){try{return Object.assign({},def,ctx.load(key,{}))}catch(e){return def}}
function outputActions(row,text,ctx){row.append(button('Copy',()=>ctx.copy(text)),button('Send to composer',()=>ctx.put(text),true),button('Download',()=>ctx.download('design-output.css',text)))}
function panel(root,ctx,key,title,desc,build){
  root.className='stack';root.append(el('h2','',title),el('p','muted',desc));
  const state=sampleState(ctx,key,{}),view=el('div','stack');root.append(view);
  const rerun=()=>{if(!ctx.alive())return;view.textContent='';build(view,state,rerun)};
  rerun();
}

const tools=[
{id:'design-1',title:'Eyedropper & contrast matrix',description:'Tests foreground/background palettes against WCAG contrast and proposes nearby accessible colors.',mount(root,ctx){
 panel(root,ctx,'palette','Palette contrast matrix','WCAG ratios are exact for opaque sRGB colors; automatic fixes preserve hue and saturation but still require design review.',(v,s,rerun)=>{
  if(!s.fg)s.fg='#f5eefc\n#b78cff\n#352042';if(!s.bg)s.bg='#17101f\n#fff7ff';if(!s.target)s.target=4.5;
  const [lf,tf]=area('Foreground colors, one per line',s.fg,5),[lb,tb]=area('Background colors',s.bg,4),[li,it]=input('Minimum ratio',s.target,'number');
  const grid=el('div','grid');v.append(el('div','row'),grid);
  v.firstChild.append(lf,lb,li,button('Sample',()=>{tf.value='#f5eefc\n#b78cff\n#352042';tb.value='#17101f\n#fff7ff';it.value=4.5;update()}),button('Analyze',update,true));
  const sampler=el('div','card stack'),buttons=el('div','row'),chip=el('strong','','Pick two colors for a live contrast comparison.');
  const file=document.createElement('input');file.type='file';file.accept='image/png,image/jpeg,image/webp';file.hidden=true;
  const canvas=document.createElement('canvas');canvas.hidden=true;canvas.style.cssText='max-width:100%;max-height:320px;width:auto;align-self:start;cursor:crosshair';
  const paint=canvas.getContext('2d',{willReadFrequently:true});
  let which='foreground',first=null;
  function sample(hex){
   if(which==='foreground'){first=hex;tf.value=hex;which='background';chip.textContent=hex+' foreground · Pick a background'}
   else{tb.value=hex;chip.textContent=first+' on '+hex+' · '+contrast(first,hex).toFixed(2)+':1';which='foreground'}
   chip.style.borderLeft='18px solid '+hex;chip.style.paddingLeft='10px';pick.textContent='Pick '+which;update()
  }
  const pick=button('Pick foreground',async()=>{
   const value=await window.mcPickColor(()=>file.click());
   if(value&&ctx.alive())sample(value)
  },true);
  file.onchange=async()=>{
   const f=file.files[0];if(!f)return;
   try{const img=await createImageBitmap(f);
    if(img.width*img.height>32000000){img.close();return ctx.note('Use an image under 32 megapixels.')}
    canvas.width=img.width;canvas.height=img.height;paint.fillStyle='white';paint.fillRect(0,0,img.width,img.height);
    paint.drawImage(img,0,0);img.close();canvas.hidden=false;
   }catch{ctx.note('Could not read that image.')}finally{file.value=''}
  };
  canvas.onclick=e=>{
   const r=canvas.getBoundingClientRect();
   const x=clamp(Math.floor((e.clientX-r.left)*canvas.width/r.width),0,canvas.width-1);
   const y=clamp(Math.floor((e.clientY-r.top)*canvas.height/r.height),0,canvas.height-1);
   sample(rgbToHex([...paint.getImageData(x,y,1,1).data].slice(0,3)))
  };
  buttons.append(pick,button('Open screenshot',()=>file.click()),button('Restart pair',()=>{which='foreground';pick.textContent='Pick foreground';chip.textContent='Choose a new foreground.'}),button('Full color tools',()=>window.McLab?.open('innovation-51')));
  sampler.append(buttons,chip,el('small','Select foreground then background from the screen or click a screenshot twice. The pair replaces the matrix inputs. Transparency uses white.'),file,canvas);
  v.prepend(sampler);

  function update(){
    s.fg=tf.value;s.bg=tb.value;s.target=+it.value||4.5;ctx.save('palette',s);grid.textContent='';
    const r=paletteMatrix(splitList(tf.value),splitList(tb.value),s.target);
    if(!r.rows.length){grid.append(el('p','warn','Enter at least one foreground and background.'));return}
    const summary=el('div','card '+(r.failures?'warn':'good'),`${r.rows.length-r.failures}/${r.rows.length} pairs pass ${s.target}:1. ${r.failures} need attention.`);grid.append(summary);
    r.rows.slice(0,150).forEach(x=>{
      const c=el('div','card stack'),sw=el('div','row');
      const chip=el('span','',`${x.fg} on ${x.bg}`);chip.style.background=x.bg;chip.style.color=x.fg;chip.style.padding='.5rem';chip.style.borderRadius='.4rem';
      sw.append(chip,el('strong',x.pass?'good':'bad',Number.isFinite(x.ratio)?x.ratio+':1':'invalid'));c.append(sw);
      if(!x.pass&&x.adjust.ok){c.append(el('p','muted',`Nearest candidate ${x.adjust.hex} gives ${x.adjust.ratio}:1 (RGB distance ${x.adjust.distance}).`));c.append(button('Use adjusted foreground',()=>{tf.value=tf.value.replace(x.fg,x.adjust.hex);update()},true))}
      else if(!x.pass)c.append(el('p','bad',x.adjust.error||'Cannot adjust'));
      grid.append(c);
    });
    const css=cssColorExport(r.rows),out=preBox(grid);out.textContent=css;const row=el('div','row');grid.append(row);outputActions(row,css,ctx);
  }
  update();
 });
}},
{id:'design-2',title:'Token dependency editor',description:'Resolves JSON design-token aliases, reports cycles, compares themes, and exports CSS variables.',mount(root,ctx){
 panel(root,ctx,'tokens','Token dependency editor','Aliases use exact values such as "{color.brand}". Unresolved references and cycles are shown rather than guessed.',(v,s)=>{
  const dl='{"color":{"brand":"#b78cff","surface":"#17101f"},"button":{"bg":"{color.brand}","text":"{color.surface}"}}';
  const dd='{"color":{"brand":"#d8c2ff","surface":"#fff7ff"},"button":{"bg":"{color.brand}","text":"{color.surface}"}}';
  const [la,ta]=area('Light tokens JSON',s.light||dl,8),[da,td]=area('Dark tokens JSON',s.dark||dd,8),out=el('div','grid');v.append(el('div','row'),out);
  v.firstChild.append(la,da,button('Sample',()=>{ta.value=dl;td.value=dd;update()}),button('Resolve',update,true));
  function parse(t,label){try{return{obj:JSON.parse(t)}}catch(e){return{error:label+' JSON: '+e.message}}}
  function update(){
    out.textContent='';ctx.save('tokens',{light:ta.value,dark:td.value});
    const a=parse(ta.value,'Light'),b=parse(td.value,'Dark');
    if(a.error||b.error){out.append(el('p','bad',a.error||b.error));return}
    const ra=resolveTokens(a.obj),rb=resolveTokens(b.obj);
    [...Object.entries(ra.errors),...Object.entries(rb.errors)].slice(0,20).forEach(([k,e])=>out.append(el('div','card bad',k+': '+e)));
    const d=diffTokens(ra.resolved,rb.resolved),changed=d.filter(x=>x.status!=='same');
    out.append(el('div','card '+(changed.length?'warn':'good'),`${d.length} tokens resolved; ${changed.length} differ between themes.`));
    changed.slice(0,100).forEach(x=>out.append(el('div','card',`${x.key}: ${x.light??'missing'} → ${x.dark??'missing'} (${x.status})`)));
    const css=tokenCss(d)+'\n\n@media (prefers-color-scheme: dark) {\n'+tokenCss(d.map(x=>({...x,light:x.dark??x.light})),':root').replace(/^/gm,'  ')+'\n}';
    const p=preBox(out);p.textContent=css;const row=el('div','row');out.append(row);outputActions(row,css,ctx);
  }
  update();
 });
}},
{id:'design-3',title:'Responsive grid simulator',description:'Checks numeric grid constraints across viewport widths and visualizes failing responsive breakpoints.',mount(root,ctx){
 panel(root,ctx,'layout','Responsive grid simulator','Calculates fixed CSS grid track sizes and minimum component widths; it does not model intrinsic browser content sizing.',(v,s)=>{
  const widths='320, 480, 768, 1024, 1440';
  const [lc,nc]=input('Columns',s.columns??3,'number'),[lm,nm]=input('Outer margin px',s.margin??24,'number'),[lg,ng]=input('Gap px',s.gap??16,'number'),[lw,tw]=input('Widths CSV',s.widths||widths),[li,ti]=area('Items as name|span|minpx per line',s.items||'Card|1|220\nFeature|2|420',5),out=el('div','stack');v.append(el('div','row'),out);
  v.firstChild.append(lc,lm,lg,lw,li,button('Sample',()=>{nc.value=3;nm.value=24;ng.value=16;tw.value=widths;ti.value='Card|1|220\nFeature|2|420';update()}),button('Simulate',update,true));
  function update(){
    out.textContent='';const items=ti.value.split('\n').map(x=>x.split('|')).filter(a=>a.length).map(a=>({name:a[0]||'Item',span:+a[1]||1,min:+a[2]||0}));
    const cfg={columns:+nc.value,margin:+nm.value,gap:+ng.value,items};ctx.save('layout',{...cfg,widths:tw.value,items:ti.value});
    const rep=layoutReport(cfg,tw.value.split(','));
    out.append(el('p',rep.breakpoints.length?'warn':'good',rep.breakpoints.length?`Constraints fail at ${rep.breakpoints.join(', ')}px. Reduce spans/minimums, increase gaps budget, or add a breakpoint.`:'All tested widths satisfy the numeric constraints.'));
    rep.rows.forEach(r=>{
      const c=el('div','card stack'),scale=Math.min(1,260/r.width),box=el('div');box.style.width=(r.width*scale)+'px';box.style.height='72px';box.style.border='1px solid currentColor';box.style.display='grid';box.style.gridTemplateColumns=`repeat(${cfg.columns},1fr)`;box.style.gap=(cfg.gap*scale)+'px';box.style.padding='4px';
      r.items.slice(0,12).forEach(i=>{const x=el('div','',i.name);x.style.gridColumn=`span ${i.span}`;x.style.border='1px solid currentColor';x.style.overflow='hidden';x.style.fontSize='10px';x.style.opacity=i.pass?'.9':'.45';box.append(x)});
      c.append(el('strong',r.pass?'good':'bad',`${r.width}px — column ${r.colWidth}px`),box);r.failures.forEach(f=>c.append(el('span','bad',f)));out.append(c);
    });
    const p=preBox(out);p.textContent=rep.css;const row=el('div','row');out.append(row);outputActions(row,rep.css,ctx);
  }
  update();
 });
}},
{id:'design-4',title:'Fluid type scale',description:'Generates clamp() typography and previews rounded sizes across viewport widths.',mount(root,ctx){
 panel(root,ctx,'type','Fluid type scale','Linear viewport interpolation is exact before rounding; rounding is explicit so design and implementation can share values.',(v,s)=>{
  const defs={min:1,max:1.5,minVw:320,maxVw:1200,rounding:.0625,widths:'320,480,768,1200,1600'};
  const names=[['min','Minimum rem'],['max','Maximum rem'],['minVw','Minimum viewport px'],['maxVw','Maximum viewport px'],['rounding','Round to rem increment'],['widths','Preview widths CSV']],ins={};
  const row=el('div','row');v.append(row);for(const[k,label]of names){const[l,n]=input(label,s[k]??defs[k],k==='widths'?'text':'number');ins[k]=n;row.append(l)}
  row.append(button('Sample',()=>{for(const k in defs)ins[k].value=defs[k];update()}),button('Calculate',update,true));const out=el('div','grid');v.append(out);
  function update(){
    out.textContent='';const o={};for(const k of names.map(x=>x[0]))o[k]=k==='widths'?ins[k].value:+ins[k].value;ctx.save('type',o);
    const f=fluidType(o);if(f.error){out.append(el('p','bad',f.error));return}
    out.append(el('div','card good',f.css));
    o.widths.split(',').map(Number).filter(n=>n>0).slice(0,20).forEach(w=>{
      const rem=f.at(w),c=el('div','card stack'),t=el('div','',`Aa responsive text — ${rem}rem at ${w}px`);t.style.fontSize=rem*16+'px';t.style.lineHeight='1.15';c.append(el('span','muted',w+'px viewport'),t);out.append(c);
    });
    const css=':root {\n  --fluid-copy: '+f.css.replace('font-size: ','').replace(/;$/,'')+';\n}\nbody {\n  '+f.css+'\n}';
    const p=preBox(out);p.textContent=css;const actions=el('div','row');out.append(actions);outputActions(actions,css,ctx);
  }
  update();
 });
}},
{id:'design-5',title:'Cascade specificity debugger',description:'Parses matching selectors, layers, importance, specificity, and source order to explain the winning rule.',mount(root,ctx){
 panel(root,ctx,'cascade','Cascade specificity debugger','Paste one already-authored rule per line as: optional layer=name, optional !important, then selector. Pseudo-state and DOM ancestry are heuristic limits.',(v,s)=>{
  const sample='layer=base button.primary\nlayer=components !important .panel button\nlayer=utilities .primary\nbutton#save.primary';
  const [lt,tt]=input('Target compound selector',s.target||'button#save.primary'),[lr,tr]=area('Rules, one per line',s.rules||sample,8),out=el('div','stack');v.append(el('div','row'),out);
  v.firstChild.append(lt,lr,button('Sample',()=>{tt.value='button#save.primary';tr.value=sample;update()}),button('Debug cascade',update,true));
  function update(){
    out.textContent='';ctx.save('cascade',{target:tt.value,rules:tr.value});
    const r=cascadeWinner(tr.value,tt.value.trim());
    r.errors.forEach(e=>out.append(el('p','bad','Line '+e.line+': '+e.error)));
    if(!r.candidates.length){out.append(el('p','warn','No supplied rule matches the target under the simplified final-compound matcher.'));return}
    if(r.winner)out.append(el('div','card good',`Winner: ${r.winner.selector}${r.winner.important?' !important':''} — specificity ${r.winner.spec.join('-')}, layer "${r.winner.layer||'unlayered'}", source line ${r.winner.line}.`));
    r.candidates.forEach((x,i)=>{
      const c=el('div','card '+(i?'':'good'));
      c.textContent=`${i+1}. line ${x.line}: ${x.selector} | specificity ${x.spec.join('-')} | ${x.important?'important':'normal'} | ${x.layer||'unlayered'}`;
      out.append(c);
    });
    out.append(el('p','muted',r.heuristic+' Action: edit the losing rule rather than adding importance unless the winner intentionally belongs to a utility layer.'));
    const report=JSON.stringify({target:tt.value,winner:r.winner&&{selector:r.winner.selector,line:r.winner.line,specificity:r.winner.spec},candidates:r.candidates.map(x=>({selector:x.selector,line:x.line,specificity:x.spec,layer:x.layer,important:x.important}))},null,2);
    const p=preBox(out);p.textContent=report;const row=el('div','row');out.append(row);outputActions(row,report,ctx);
  }
  update();
 });
}}];

const engine={hexToRgb,rgbToHex,contrast,adjustColor,paletteMatrix,cssColorExport,resolveTokens,diffTokens,tokenCss,evalLayout,layoutReport,fluidType,specCalc,parseRules,cascadeWinner,matchesTarget};
const api=typeof window!=='undefined'&&window.McLab;
if(api&&typeof api.register==='function')api.register({id:'design',title:'Frontend design workflow tools',tools,engine});
if(typeof module!=='undefined'&&module.exports)module.exports=engine;
})();



