'use strict';
const assert=require('node:assert/strict');
global.window={McLab:{register:s=>{global.s=s}}};
const engine=require('../../web/lab/design.js');
assert.equal(global.s.id,'design');
assert.equal(global.s.tools.length,5);
assert.deepEqual(global.s.tools.map(t=>t.id),['design-1','design-2','design-3','design-4','design-5']);
assert.equal(engine,global.s.engine);

assert.equal(engine.contrast('#000000','#ffffff'),21);
assert.ok(Math.abs(engine.contrast('#777777','#777777')-1)<.001);
assert.ok(Number.isNaN(engine.contrast('xyz','#fff')));
const adj=engine.adjustColor('#777777','#ffffff',4.5);
assert.equal(adj.ok,true);
assert.ok(adj.ratio>=4.5);
assert.ok(adj.changed);
const already=engine.adjustColor('#000000','#ffffff',4.5);
assert.equal(already.changed,false);
assert.equal(engine.adjustColor('xyz','#fff').ok,false);
const pm=engine.paletteMatrix(['#000','xyz'],['#fff'],4.5);
assert.equal(pm.rows.length,2);
assert.equal(pm.rows[0].pass,true);
assert.equal(pm.rows[1].pass,false);
assert.match(engine.cssColorExport(pm.rows),/--pair-1-fg/);

const tr=engine.resolveTokens({color:{a:'#fff',b:'{color.a}'},x:'{color.b}'});
assert.equal(tr.resolved.x,'#fff');
assert.deepEqual(tr.unresolved,[]);
const cyc=engine.resolveTokens({a:'{b}',b:'{a}',ok:'1'});
assert.ok(cyc.errors.a.includes('Cycle')||cyc.errors.b.includes('Cycle'));
assert.equal(cyc.resolved.ok,'1');
const miss=engine.resolveTokens({x:'{nope}'});
assert.ok(miss.errors.x.includes('Unknown'));
const diff=engine.diffTokens({a:1,b:1},{a:2,c:3});
assert.deepEqual(diff.map(x=>x.status),['changed','light-only','dark-only']);
assert.match(engine.tokenCss(diff),/--a: 1/);

const lay=engine.evalLayout({columns:3,margin:20,gap:10,items:[{name:'wide',span:2,min:300}]},800);
assert.equal(lay.pass,true);
assert.equal(lay.items[0].span,2);
const badlay=engine.evalLayout({columns:2,margin:300,gap:10,items:[{span:2,min:100}]},320);
assert.equal(badlay.pass,false);
assert.ok(badlay.failures.some(x=>x.includes('Margins')));
const rep=engine.layoutReport({columns:2,margin:16,gap:16,items:[{span:2,min:500}]},[320,768,320]);
assert.equal(rep.rows.length,2);
assert.deepEqual(rep.breakpoints,[320]);
assert.match(rep.css,/grid-template-columns/);

const ft=engine.fluidType({min:1,max:2,minVw:320,maxVw:1280,rounding:.0625});
assert.equal(ft.error,undefined);
assert.equal(ft.at(320),1);
assert.equal(ft.at(1280),2);
assert.ok(ft.at(800)>1&&ft.at(800)<2);
assert.match(ft.css,/clamp\(1rem, .+vw, 2rem\)/);
assert.ok(engine.fluidType({min:2,max:1,minVw:320,maxVw:640}).error);
assert.ok(engine.fluidType({min:1,max:2,minVw:640,maxVw:640}).error);

assert.deepEqual(engine.specCalc('#id.cls[type=x]::before'),[1,2,1]);
assert.deepEqual(engine.specCalc(':where(#x.anything) button'),[0,0,1]);
assert.ok(engine.specCalc(':is(#a,.b)')[0]===1);
assert.ok(engine.specCalc('button:not(.x)')[1]===1);
const rules=engine.parseRules('layer=base button.x\nlayer=high !important #id\nbad { nope');
assert.equal(rules[0].layer,'base');
assert.equal(rules[1].important,true);
assert.ok(rules[2].error);
const cw=engine.cascadeWinner('layer=base button.x\nlayer=high button.x\nbutton.x','button.x');
assert.equal(cw.winner.layer,'');
assert.equal(cw.winner.selector,'button.x');
const imp=engine.cascadeWinner('layer=base !important button.x\nbutton.x#y','button.x#y');
assert.equal(imp.winner.important,true);
assert.equal(engine.matchesTarget({selector:'.panel button.save'},'button.save'),true);
assert.equal(engine.matchesTarget({selector:'#other.save'},'button.save'),false);
assert.ok(cw.heuristic.includes('Simplified'));

for(const tool of global.s.tools){
  assert.equal(typeof tool.mount,'function');
  assert.ok(tool.title.length>3);
  assert.ok(tool.description.length>20);
}
console.log('design suite tests passed');


