/* test.js */
'use strict';

global.window = { McLab: { register: s => { global.s = s; } } };
require('../../web/lab/testing.js');

const assert = require('node:assert/strict');
const s = global.s;
assert.ok(s, 'suite registered');
assert.equal(s.id, 'testing');
assert.equal(s.tools.length, 5);
assert.deepEqual(s.tools.map(t => t.id), ['testing-1', 'testing-2', 'testing-3', 'testing-4', 'testing-5']);

const E = s.engine;

/* pairwise designer */
{
  const r = E.pairwiseDesign('a: x,y\nb: m,n\nc: p,q', 'a=x,b=m');
  assert.ok(r.rows.length >= 3);
  assert.equal(r.uncovered.length, 0);
  assert.match(r.csv, /^a,b,c/m);
  assert.match(r.proofCsv, /coveringRow/);
  assert.equal(r.stats.coverage, 100);
  const impossible = E.pairwiseDesign('a: x,y\nb: m,n', 'a=x,b=m');
  assert.ok(impossible.excluded.includes('a=x|b=m'));
  assert.throws(() => E.pairwiseDesign('a: x\nb: m,n', ''), /at least two values/);
  assert.throws(() => E.pairwiseDesign('a: x,y\nb: m,n', 'z=x'), /unknown factor/);
  assert.throws(() => E.pairwiseDesign('a: x,y\nb: m,n', 'a=z'), /unknown value/);
  assert.throws(() => E.pairwiseDesign('bad line', ''), /name: value/);
}

/* finite state planner */
{
  const graph = 'idle -> load : start\nload -> ready : ok\nload -> error : fail\nerror -> load : retry\nready -> idle : reset\nlost -> nowhere : x';
  const r = E.fsmPlan(graph, 'idle');
  assert.deepEqual(r.unreachable, ['lost', 'nowhere']);
  assert.ok(r.route.length >= 5);
  assert.match(r.exportCsv, /idle,start/);
  assert.match(r.activationCsv, /UNREACHABLE/);
  const edge = r.perEdge.find(x => x.transition.from === 'error');
  assert.deepEqual(edge.steps.map(x => x.event), ['start', 'fail', 'retry']);
  assert.throws(() => E.fsmPlan('', 'idle'), /at least one/);
  assert.throws(() => E.fsmPlan('a -> b', 'a'), /must be/);
  assert.throws(() => E.fsmPlan('a -> b : x', 'missing'), /not present/);
}

/* JUnit XML */
{
  const xml = '<testsuite name="outer"><testsuite name="inner"><testcase classname="A" name="pass" time="0.1"/><testcase classname="A" name="fail" time="0.2"><failure message="boom">stack</failure></testcase><testcase classname="A" name="skip"><skipped/></testcase></testsuite></testsuite>';
  const a = E.parseJUnit(xml);
  assert.equal(a.total, 3);
  assert.equal(a.counts.passed, 1);
  assert.equal(a.counts.failure, 1);
  assert.equal(a.cases[0].suite, 'outer / inner');
  assert.match(a.cases[1].detail, /boom/);
  const xml2 = xml.replace('<failure message="boom">stack</failure>', '');
  const cmp = E.compareJUnit(a, E.parseJUnit(xml2));
  assert.equal(cmp.changed.length, 1);
  assert.equal(cmp.changed[0].before, 'failure');
  assert.equal(cmp.changed[0].after, 'passed');
  assert.equal(cmp.changed[0].flaky, true);
  assert.throws(() => E.parseJUnit(''), /empty/);
  assert.throws(() => E.parseJUnit('<testsuite><testsuite></testsuite></testsuite>'), /No testcase/);
  assert.throws(() => E.parseJUnit('<testsuite><testcase name="x">'), /unclosed/);
}

/* LCOV */
{
  const beforeText = 'TN:\nSF:a.js\nDA:1,1\nDA:2,0\nBRDA:1,0,0,1\nBRDA:1,0,1,0\nend_of_record\nSF:b.js\nDA:1,2\nend_of_record';
  const fs = E.parseLcov(beforeText);
  assert.equal(fs.length, 2);
  assert.equal(fs[0].linePct, 50);
  assert.equal(fs[0].branchPct, 50);
  assert.equal(fs[1].branchPct, null);
  const afterText = beforeText.replace('DA:2,0', 'DA:2,1');
  const cmp = E.compareLcov(E.parseLcov(beforeText), E.parseLcov(afterText));
  assert.equal(cmp.rows[0].lineDelta, 50);
  assert.equal(cmp.regressions.length, 0);
  const reg = E.compareLcov(E.parseLcov(afterText), E.parseLcov(beforeText));
  assert.equal(reg.regressions.length, 1);
  assert.throws(() => E.parseLcov(''), /empty/);
  assert.throws(() => E.parseLcov('DA:1,1'), /No SF/);
}

/* snapshot scrubber */
{
  assert.ok(E.defaultScrubRules.includes('<TIMESTAMP>'));
  const input = 'time=2026-12-18T10:11:12.123Z id=123e4567-e89b-42d3-a456-426614174000 path=C:\\work\\x\\file.txt';
  const r = E.scrubSnapshot(input, E.defaultScrubRules);
  assert.doesNotMatch(r.text, /2026-12-18/);
  assert.doesNotMatch(r.text, /123e4567/);
  assert.match(r.text, /<TIMESTAMP>/);
  assert.match(r.text, /<GUID>/);
  assert.equal(r.counts.length, 3);
  const literal = E.scrubSnapshot('abc abc', 'abc => x');
  assert.equal(literal.text, 'x x');
  const same = E.diffLines('a\nb', 'a\nb');
  assert.equal(same.equal, true);
  const diff = E.diffLines('a\nb\nc', 'a\nx\nc');
  assert.equal(diff.equal, false);
  assert.ok(diff.ops.some(x => x.type === 'remove' && x.text === 'b'));
  assert.ok(diff.ops.some(x => x.type === 'add' && x.text === 'x'));
  assert.throws(() => E.parseScrubRules('missing arrow'), /=>/);
  assert.throws(() => E.parseScrubRules('/[/g => x'), /invalid regex/);
  assert.throws(() => E.parseScrubRules(' => x'), /empty pattern/);
}

/* shared export sanity */
assert.equal(typeof E.parseFactors, 'function');
assert.equal(typeof E.fsmPlan, 'function');
assert.equal(typeof E.parseJUnit, 'function');
assert.equal(typeof E.compareJUnit, 'function');
assert.equal(typeof E.parseLcov, 'function');
assert.equal(typeof E.compareLcov, 'function');
assert.equal(typeof E.scrubSnapshot, 'function');
assert.equal(typeof E.diffLines, 'function');

console.log('testing studio: all engine tests passed');



