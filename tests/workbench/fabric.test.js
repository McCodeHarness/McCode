'use strict';

const assert = require('node:assert/strict');

global.window = { McLab: { register: suite => { global.s = suite; } } };
const engine = require('../../web/lab/fabric.js');

assert.ok(global.s, 'suite registers with the host');
assert.equal(global.s.id, 'fabric');
assert.equal(global.s.tools.length, 5);
assert.deepEqual(global.s.tools.map(t => t.id), ['fabric-1', 'fabric-2', 'fabric-3', 'fabric-4', 'fabric-5']);
assert.ok(global.s.tools.every(t => typeof t.mount === 'function' && t.title && t.description));
assert.equal(engine, global.s.engine, 'Node receives the same pure engine object');

function maliciousTake() {
  const take = engine.sampleTake();
  take.title = 'Bad </script><script>alert(1)</script> title';
  take.steps = take.steps.map(step => ({ ...step, label: step.label + ' </script><img src=x>' }));
  return take;
}

// 1. State machine generation, merging, ambiguity resolution, reducer behavior.
{
  const machine = engine.buildStateMachine([engine.sampleTake(), engine.alternateTake()]);
  assert.ok(machine.states.length >= 3);
  assert.ok(machine.transitions.length >= 7);
  assert.equal(machine.traceCount, 2);
  assert.ok(machine.ambiguities.length >= 1, 'different values in equivalent traces create explicit ambiguity');
  assert.equal(machine.ambiguities[0].unresolved, true);

  const ambiguity = machine.ambiguities[0];
  const resolved = engine.buildStateMachine([engine.sampleTake(), engine.alternateTake()], { [ambiguity.key]: 1 });
  const resolvedAmbiguity = resolved.ambiguities.find(a => a.key === ambiguity.key);
  assert.equal(resolvedAmbiguity.selected, 1);
  assert.equal(resolvedAmbiguity.unresolved, false);

  const first = engine.availableTransitions(machine, machine.initial)[0];
  assert.ok(first, 'initial state has a legal action');
  const bad = engine.reduceMachine(machine, machine.initial, { type: 'not-real' });
  assert.equal(bad.ok, false);
  assert.equal(bad.state, machine.initial);
  assert.match(bad.error, /not available/);

  const fill = machine.transitions.find(t => t.kind === 'fill');
  const moved = engine.reduceMachine(machine, fill.from, { type: fill.id, value: 'override@example.test' });
  assert.equal(moved.ok, true);
  assert.equal(moved.state, fill.to);
  assert.equal(Object.values(moved.data)[0], 'override@example.test');

  const source = engine.reducerSource(machine);
  assert.match(source, /module\.exports/);
  assert.match(source, /function reduce/);
  assert.doesNotMatch(source, /eval\(|new Function/);
  const testSource = engine.reducerTestSource(machine);
  assert.match(testSource, /node:assert\/strict/);

  const empty = engine.buildStateMachine([]);
  assert.equal(empty.transitions.length, 0);
  assert.equal(engine.reduceMachine(empty, empty.initial, { type: 'x' }).ok, false);
}

// 2. Progressive form inference, validation, conditional behavior, safe export.
{
  const model = engine.inferFormModel([engine.sampleTake()]);
  assert.ok(model.steps.length >= 2, 'checkout paths become separate progressive steps');
  const ids = Object.keys(model.fields);
  assert.ok(ids.length >= 4);
  const email = ids.map(id => model.fields[id]).find(f => /email/i.test(f.label));
  assert.equal(email.type, 'email');

  const missing = engine.validateSubmission(model, {});
  assert.equal(missing.ok, false);
  assert.ok(Object.keys(missing.errors).length >= 1);

  const values = {};
  ids.forEach(id => { values[id] = model.fields[id].sample; });
  const valid = engine.validateSubmission(model, values);
  assert.equal(valid.ok, true, JSON.stringify(valid.errors));

  values[email.id] = 'not-an-email';
  const invalid = engine.validateSubmission(model, values);
  assert.equal(invalid.ok, false);
  assert.match(invalid.errors[email.id], /valid email/);

  const target = ids[0];
  model.fields[target].condition = email.id + '=person@example.test';
  const hidden = engine.validateSubmission(model, { ...values, [email.id]: 'other@example.test', [target]: '' });
  assert.equal(hidden.visible[target], false);
  assert.equal(hidden.errors[target], undefined, 'hidden conditional field is not required');

  const badModel = engine.inferFormModel([maliciousTake()]);
  const html = engine.formHtml(badModel);
  assert.match(html, /^<!doctype html>/i);
  assert.match(html, /offline multi-step form/i);
  assert.doesNotMatch(html, /<\/script><script>alert/);
  assert.doesNotMatch(html, /<img src=x>/);
  assert.doesNotMatch(html, /eval\(|new Function|document\.write|innerHTML/);

  const emptyForm = engine.inferFormModel([]);
  assert.equal(emptyForm.steps.length, 0);
  assert.equal(engine.validateSubmission(emptyForm, {}).ok, true);
}

// 3. React TypeScript component generation.
{
  const result = engine.reactTsx([engine.sampleTake()], 'checkout flow!');
  assert.equal(result.name, 'Checkout_flow');
  assert.ok(result.stages.length >= 2);
  assert.match(result.source, /export type Checkout_flowValues/);
  assert.match(result.source, /onStageChange\?/);
  assert.match(result.source, /onComplete\?/);
  assert.match(result.source, /useState<Checkout_flowValues>/);
  assert.match(result.source, /type="checkbox"/);
  assert.match(result.source, /disabled=\{Object\.keys\(errors\)\.length > 0\}/);
  assert.doesNotMatch(result.source, /dangerouslySetInnerHTML|eval\(|new Function/);

  const empty = engine.reactTsx([], 'x');
  assert.match(empty.source, /export function X/);
  assert.equal(empty.stages.length, 0);
}

// 4. Python CLI compilation and action constraints.
{
  const machine = engine.cliModel([engine.sampleTake()]);
  const py = engine.pythonCli(machine, 'Checkout CLI');
  assert.match(py, /^#!/);
  assert.match(py, /import json, sys/);
  assert.match(py, /Unavailable action/);
  assert.match(py, /json\.dumps\(\{"event"/);
  assert.match(py, /json\.dumps\(\{"transcript"/);
  assert.match(py, /if __name__ == "__main__"/);
  assert.doesNotMatch(py, /requests|urllib|socket|subprocess|eval\(|exec\(/);
  assert.match(py, /base64\.b64decode\("[A-Za-z0-9+/=]+"\)/, 'machine data is safely embedded');

  const malicious = engine.pythonCli(engine.cliModel([maliciousTake()]), 'x');
  assert.doesNotMatch(malicious, /<script>alert/);
}

// 5. Conversational twin model and offline HTML artifact.
{
  const model = engine.conversationModel([engine.sampleTake(), engine.alternateTake()]);
  assert.ok(model.slots.length >= 4);
  assert.ok(model.confirmations.length >= 1);
  assert.ok(model.alternatives.length >= 1, 'ambiguities become intent alternatives');
  assert.equal(model.finish, 'Thank you');
  assert.ok(model.slots.some(s => s.type === 'email'));

  const html = engine.chatHtml(model);
  assert.match(html, /^<!doctype html>/i);
  assert.match(html, /Undo/);
  assert.match(html, /Checkpoint/);
  assert.match(html, /restart/i);
  assert.doesNotMatch(html, /eval\(|new Function|document\.write|innerHTML/);

  const badHtml = engine.chatHtml(engine.conversationModel([maliciousTake()]));
  assert.doesNotMatch(badHtml, /<\/script><script>alert/);
  assert.doesNotMatch(badHtml, /<img src=x>/);

  const empty = engine.conversationModel([]);
  assert.equal(empty.slots.length, 0);
  assert.equal(empty.finish, 'Done');
}

// Input normalization limits and malformed data handling.
{
  const many = { id: 'many', title: 'many', steps: Array.from({ length: 200 }, (_, i) => ({ id: String(i), kind: 'click', label: 'x', selector: '#x', path: 'no-leading-slash', time: 200 - i })) };
  const normalized = engine.normalizeTakes([many]);
  assert.equal(normalized[0].steps.length, 160, 'large traces are capped');
  assert.equal(normalized[0].steps[0].path, '/no-leading-slash');
  assert.ok(normalized[0].steps.every((s, i, a) => i === 0 || a[i - 1].time <= s.time), 'steps sorted by elapsed time');
  assert.equal(engine.normalizeTakes(null).length, 0);
}

console.log('fabric suite tests passed');
