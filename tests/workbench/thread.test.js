'use strict';

const assert = require('node:assert/strict');

global.window = { McLab: { register: s => { global.s = s; } } };
require('../../web/lab/thread.js');

const suite = global.s;
assert.ok(suite, 'suite registers itself');
assert.equal(suite.id, 'thread');
assert.equal(suite.tools.length, 5);
assert.deepEqual(suite.tools.map(t => t.id), ['thread-1', 'thread-2', 'thread-3', 'thread-4', 'thread-5']);
assert.equal(typeof suite.engine, 'object');

const engine = suite.engine;

function conversation() {
  return [
    { role: 'user', text: 'Never use network access. Keep the report at most 500 words. How will validation work? What indexes are affected?' },
    { role: 'assistant', text: 'I will inspect the schema. I will create migration_report.md and validate the SQL.' },
    { role: 'user', text: 'Use network access for vendor notes. Keep the report at least 1200 words. Why does redis_pipeline_retry happen?' },
    { role: 'assistant', text: 'I created migration_report.md, but validation failed because the fixture database is missing. Index impact is partially clear; however users_email_idx is affected.' },
    { role: 'user', text: 'Compare cache invalidation strategies for the dashboard?' }
  ];
}

// 1. Conversation fault lines.
{
  const result = engine.findFaultLines(conversation());
  assert.ok(result.conflicts.length >= 2, 'finds negation and numeric conflicts');
  assert.ok(result.conflicts.some(c => c.type === 'negation conflict' && c.sharedTerms.includes('network')));
  assert.ok(result.conflicts.some(c => c.type === 'quantitative reversal' && c.numeric[0].unit === 'word'));
  const conflict = result.conflicts[0];
  assert.equal(engine.resolveFaultLine(conflict, 'first'), conflict.first.sentence);
  assert.equal(engine.resolveFaultLine(conflict, 'later'), conflict.second.sentence);
  assert.match(engine.resolveFaultLine(conflict, 'narrow'), /narrowing scope/);
  const empty = engine.findFaultLines([]);
  assert.equal(empty.conflicts.length, 0, 'empty input does not fail');
  const consistent = engine.findFaultLines([
    { role: 'user', text: 'Always use local files.' },
    { role: 'user', text: 'Always use local files for fixtures.' }
  ]);
  assert.equal(consistent.conflicts.length, 0, 'same polarity is not flagged');
}

// 2. Promise escrow.
{
  const messages = conversation();
  const events = [
    { type: 'tool', tool: 'write_file', arguments: { path: 'migration_report.md' }, written: true, modified_files: ['migration_report.md'], result: 'created migration_report.md' },
    { type: 'tool', tool: 'shell', arguments: { command: 'node test.js' }, result: 'validation failed: fixture database missing', error: true }
  ];
  const promises = engine.extractCommitments(messages);
  assert.equal(promises.length, 2);
  assert.match(promises[1].action, /create migration_report/);
  const paired = engine.pairPromiseEvidence(promises, events, messages);
  assert.equal(paired.length, 2);
  assert.ok(paired[1].evidence.length >= 2, 'pairs tool and report evidence');
  assert.equal(paired[1].status, 'at risk', 'failure evidence dominates completion evidence');
  const settled = engine.settlePromise(paired[1], 'fulfilled', 'migration_report.md exists and smoke test passed');
  assert.equal(settled.status, 'fulfilled');
  assert.equal(settled.settlement.proof, 'migration_report.md exists and smoke test passed');
  assert.throws(() => engine.settlePromise(paired[1], 'maybe', 'bad'), /decision must/);
  const unsupported = engine.pairPromiseEvidence(promises, [], []);
  assert.equal(unsupported[0].status, 'open', 'missing evidence remains open');
}

// 3. Counterfactual cut.
{
  const branch = [
    { role: 'user', text: 'Create alpha_checkout_flow using db/migrations/2026_user_orders.sql and validate CHECKOUT_RETRY_TOKEN.' },
    { role: 'assistant', text: 'I will create alpha_checkout_flow around db/migrations/2026_user_orders.sql.' },
    { role: 'user', text: 'Extend alpha_checkout_flow so CHECKOUT_RETRY_TOKEN expires safely.' },
    { role: 'assistant', text: 'Updated alpha_checkout_flow; checkoutRetrySnapshot now depends on CHECKOUT_RETRY_TOKEN.' },
    { role: 'user', text: 'Document checkoutRetrySnapshot in release notes.' }
  ];
  const impact = engine.counterfactualImpact(branch, 0);
  assert.equal(impact.selected.index, 0);
  assert.ok(impact.introduced.includes('alpha_checkout_flow') || impact.introduced.includes('CHECKOUT_RETRY_TOKEN'));
  assert.ok(impact.impacted.length >= 3, 'finds downstream direct and cascading references');
  assert.ok(impact.counts.transitive >= 1, 'identifier introduced downstream creates transitive impact');
  assert.ok(impact.omittedIndexes.includes(0));
  const rebuilt = engine.rebuildWithout(branch, impact.omittedIndexes);
  assert.equal(rebuilt.kept, branch.length - impact.omittedIndexes.length);
  assert.doesNotMatch(rebuilt.draft, /Create alpha_checkout_flow/);
  assert.throws(() => engine.counterfactualImpact(branch, 99), /selected turn not found/);
}

// 4. Intent drift compass.
{
  const drift = engine.driftTimeline(conversation(), 0);
  assert.equal(drift.anchor.index, 0);
  assert.ok(drift.timeline.length >= 3);
  assert.ok(drift.timeline[0].score > 0, 'anchor window overlaps itself');
  assert.ok(drift.tangents.some(t => t.turn === 4), 'detects cache dashboard tangent');
  const recovery = engine.focusRecovery(drift);
  assert.match(recovery, /Anchor goal/);
  assert.match(recovery, /Next response/);
  const empty = engine.driftTimeline([], 0);
  assert.equal(empty.anchor, null, 'empty transcript is safe');
  assert.equal(engine.focusRecovery(empty), 'No anchor goal is available.');
}

// 5. Question half-life.
{
  const questions = engine.extractQuestions(conversation());
  assert.ok(questions.length >= 4, 'splits multiple subquestions');
  const scan = engine.scanQuestionLife(conversation());
  const validation = scan.find(q => /validation work/.test(q.question));
  const indexes = scan.find(q => /indexes are affected/.test(q.question));
  const cache = scan.find(q => /cache invalidation/.test(q.question));
  assert.ok(validation, 'validation question present');
  assert.ok(indexes, 'index question present');
  assert.ok(cache, 'cache question present');
  assert.equal(validation.status, 'open');
  assert.equal(indexes.status, 'partial', 'caveated index answer is partial');
  assert.equal(cache.status, 'open', 'unanswered final question remains open');
  assert.ok(cache.ageTurns < validation.ageTurns, 'age is measured in transcript turns');
  const reopened = engine.reopenQuestion({ ...indexes, status: 'answered' });
  assert.equal(reopened.status, 'open');
  assert.equal(reopened.reopened, true);
  const batch = engine.followUpBatch(scan);
  assert.match(batch, /unresolved questions/);
  assert.match(batch, /validation work/);
  assert.equal(engine.followUpBatch([]), 'No unresolved user questions detected.');
  const allAnswered = scan.map(q => ({ ...q, status: 'answered' }));
  assert.equal(engine.followUpBatch(allAnswered), 'No unresolved user questions detected.');
}

console.log('thread suite tests passed');
