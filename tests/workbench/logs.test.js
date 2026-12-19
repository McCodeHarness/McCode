'use strict';
const assert=require('node:assert/strict');
global.window={McLab:{register:s=>{global.s=s}}};
const e=require('../../web/lab/logs.js');
assert.ok(global.s,'suite registers');
assert.equal(global.s.id,'logs');
assert.equal(global.s.tools.length,5);
assert.deepEqual(global.s.tools.map(x=>x.id),['logs-1','logs-2','logs-3','logs-4','logs-5']);
assert.equal(global.s.engine,e);

// 1. Log explorer parsing, histogram and filtering.
const p=e.parseLogs('2026-01-01T00:00:00Z INFO started\n{"timestamp":"2026-01-01T00:01:00Z","level":"ERROR","message":"failed 42"}\nnot a log');
assert.equal(p.entries.length,2);
assert.equal(p.bad,1);
assert.equal(p.entries[1].level,'error');
assert.deepEqual(e.hist(p.entries),{info:1,error:1});
assert.equal(e.filterLogs(p.entries,{q:'failed',levels:['error']}).length,1);
assert.equal(e.filterLogs(p.entries,{start:Date.parse('2026-01-01T00:00:30Z')}).length,1);
assert.equal(e.filterLogs(p.entries,{end:Date.parse('2025-12-31T00:00:00Z')}).length,0);

// 2. Template collapse, frequency comparison and novelty.
assert.equal(e.template('user 123 at 10.0.0.1 said "hi there"'),'user <num> at <ip> said <str>');
const cmp=e.compareTemplates('ERROR db timeout id=1\nINFO ok 1','ERROR db timeout id=2\nERROR cache miss key=abc');
const db=cmp.find(x=>x.template.includes('db timeout'));
assert.equal(db.baseline,1);
assert.equal(db.current,1);
assert.equal(db.novel,false);
const cache=cmp.find(x=>x.template.includes('cache miss'));
assert.equal(cache.novel,true);
assert.equal(cache.current,1);
assert.equal(e.compareTemplates('','').length,0);

// 3. Waterfall calculations and malformed structure checks.
const w=e.spansWaterfall([{id:'a',start:0,duration:100},{id:'b',parent:'a',start:10,duration:40},{id:'c',parent:'b',start:15,duration:10},{id:'d',parent:'a',start:50,duration:20}]);
assert.equal(w.error,'');
assert.equal(w.rows.find(x=>x.id==='a').self,40);
assert.equal(w.rows.find(x=>x.id==='b').self,30);
assert.deepEqual(w.critical,['a','b','c']);
const miss=e.spansWaterfall([{id:'x',parent:'absent',start:0,duration:1}]);
assert.deepEqual(miss.missing,['x']);
assert.throws(()=>e.spansWaterfall('[{"id":"x"}]'),/needs id,start/);
assert.throws(()=>e.spansWaterfall('{"x":1}'),/span array/);

// 4. Python/JavaScript stack grouping, deduplication and source context.
const py='Traceback (most recent call last):\n  File "/x/app.py", line 3, in main\n    x()\nValueError: broken';
const js='TypeError: boom\n    at load (/src/a.js:2:3)\n    at main (/src/i.js:1:1)';
const groups=e.groupStacks(py+'\n\n'+py+'\n\n'+js);
assert.equal(groups.length,2);
assert.equal(groups.find(g=>g.type==='python').count,2);
assert.equal(groups.find(g=>g.type==='javascript').frames[0].line,2);
const ctx=e.sourceContext({file:'/x/app.py',line:3},[{path:'other/app.py',content:'one\ntwo\nthree\nfour'}]);
assert.equal(ctx.lines.length,4);
assert.equal(ctx.lines.find(x=>x.current).text,'three');
assert.equal(e.sourceContext({file:'none.py',line:1},[]),null);
assert.equal(e.groupStacks('').length,0);

// 5. SLO budget parsing, burn, projection, incidents and input failures.
const rows=e.parseSeries('2026-01-01T00:00:00Z,100,0\n2026-01-01T00:30:00Z,100,5\n2026-01-01T01:00:00Z,100,5');
assert.equal(rows.length,3);
const slo=e.sloCalc(rows,{target:99,windowMin:60,incidents:[{start:'2026-01-01T00:20:00Z',end:'2026-01-01T00:40:00Z',note:'deploy'}]});
assert.equal(slo.total,200);
assert.equal(slo.bad,10);
assert.equal(slo.burn,5);
assert.equal(slo.state,'critical');
assert.equal(slo.incidents.length,1);
assert.equal(slo.exhaustsAt<=rows[2].ts,true);
const healthy=e.sloCalc(rows,{target:90,windowMin:60});
assert.equal(healthy.burn,0.5);
assert.equal(healthy.state,'healthy');
assert.throws(()=>e.parseSeries('2026-01-01T00:00:00Z,100,0'),/at least two/);
assert.throws(()=>e.parseSeries('x,100,0\ny,2,1'),/at least two/);

console.log('all logs suite tests passed');
