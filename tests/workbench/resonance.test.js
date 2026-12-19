'use strict';

const assert = require('node:assert/strict');

global.window = {
  McLab: {
    register(suite) { global.registeredSuite = suite; }
  }
};

require('../../web/lab/resonance.js');
const suite = global.registeredSuite;
assert.ok(suite, 'suite registers itself');
assert.equal(suite.id, 'resonance');
assert.equal(suite.tools.length, 5);
assert.deepEqual(suite.tools.map(t => t.id), ['resonance-1', 'resonance-2', 'resonance-3', 'resonance-4', 'resonance-5']);
assert.equal(typeof suite.engine, 'object');

const e = suite.engine;

function chat(messages, events) {
  return { id: 'test', title: 'test', messages: messages.map((text, i) => ({ role: i % 2 ? 'assistant' : 'user', text })), events: events || [] };
}

// 1. Parallel universe merge: exact shared steps align, divergent work remains selectable,
// and the handoff fails safely when nothing is selected.
{
  const a = chat([
    'install schema and configure sqlite',
    'create alpha importer',
    'current-only retry design'
  ]);
  const b = chat([
    'install schema and configure sqlite',
    'create alpha importer',
    'other-only queue design'
  ]);
  const aligned = e.alignHistories(a, b);
  assert.equal(aligned.commonPrefix.length, 2);
  assert.ok(aligned.uniqueA.some(x => x.text.includes('retry design')));
  assert.ok(aligned.uniqueB.some(x => x.text.includes('queue design')));
  const empty = e.mergeHandoff(aligned.commonPrefix, []);
  assert.match(empty, /No divergent blocks selected/);
  const merged = e.mergeHandoff(aligned.commonPrefix, [{ side: 'other', step: aligned.uniqueB[0] }]);
  assert.match(merged, /other-only queue design/);
  const noShared = e.alignHistories(chat(['alpha one']), chat(['completely different zeta']));
  assert.equal(noShared.commonPrefix.length, 0);
}

// 2. Translation stone: overlapping usage suggests renamed terms, identical terms are not
// self-mapped, empty input produces no fake mappings, and translation reports applications.
{
  const aText = 'alpha service validates token. alpha service writes database. alpha service retries queue.';
  const bText = 'omega service validates token. omega service writes database. omega service retries queue.';
  const mappings = e.suggestTermMappings(aText, bText);
  const alpha = mappings.find(x => x.from === 'alpha' && x.to === 'omega');
  assert.ok(alpha, 'expected alpha to map to omega');
  assert.ok(alpha.evidence.includes('service'));
  assert.ok(!mappings.some(x => x.from === x.to));
  assert.deepEqual(e.suggestTermMappings('', ''), []);
  const translated = e.translateTerms('Alpha uses alpha today.', [{ from: 'alpha', to: 'omega' }]);
  assert.equal(translated.text, 'Omega uses omega today.');
  assert.equal(translated.applied[0].count, 2);
  const unchanged = e.translateTerms('nothing here', [{ from: 'alpha', to: 'omega' }]);
  assert.equal(unchanged.applied.length, 0);
}

// 3. Blindspot exchange: risks are categorized with evidence, uncertainty is detected,
// and only categories missing on the opposite side transfer.
{
  const a = chat(['The auth token flow should work. I assume empty database rows are already handled.']);
  const b = chat(['Concurrent async queue imports may race when simultaneous workers run.']);
  const aRisks = e.riskyAssumptions(a);
  assert.ok(aRisks.some(x => x.category === 'authentication'));
  assert.ok(aRisks.some(x => x.category === 'data integrity' && x.uncertainty));
  const transfer = e.blindspotTransfer(a, b);
  assert.ok(transfer.fromA.some(x => x.category === 'authentication' && x.missingIn === 'other'));
  assert.ok(transfer.fromB.some(x => x.category === 'concurrency' && x.missingIn === 'current'));
  const identical = e.blindspotTransfer(a, a);
  assert.equal(identical.fromA.length, 0);
  assert.equal(identical.fromB.length, 0);
  assert.deepEqual(e.riskyAssumptions({ messages: [], events: [] }), []);
}

// 4. Failure fingerprint donor: paths and numbers normalize away, matching is lexical,
// nearby fixes are recovered, and unrelated errors score below threshold.
{
  const donor = chat([
    'unrelated setup',
    'TypeError: batch undefined at /tmp/donor/server/sync.js:99',
    'Resolved by serializing the queue and exposing batch as a method; added a race regression test.'
  ]);
  const failures = e.extractFailures(donor);
  assert.equal(failures.length, 1);
  assert.match(failures[0].fix, /serializing the queue/);
  const left = e.normalizeError('TypeError: batch undefined at C:/work/server/sync.js:42');
  const right = e.normalizeError('TypeError: batch undefined at /tmp/other/server/sync.js:99');
  assert.equal(left, right);
  const result = e.matchFailure('TypeError: batch undefined at C:/new/server/sync.js:7', donor);
  assert.ok(result.matches.length > 0);
  assert.ok(result.matches[0].score > 0.5);
  assert.match(result.matches[0].failure.fix, /batch as a method/);
  const miss = e.matchFailure('ENOTFOUND database.example.internal', donor);
  assert.equal(miss.matches.length, 0);
  assert.equal(e.matchFailure('', donor).normalizedQuery, '');
}

// 5. Unfinished bridges: explicit written artifacts count as produced, request-like path
// mentions bridge across chats, evidence is retained, and absent paths produce no bridge.
{
  const requester = chat(['We need warehouseSync.js before the storefront can use it.']);
  const producer = chat(['Produced the bridge artifact.'], [
    { type: 'write', tool: 'edit', modified_files: ['warehouseSync.js'], result: 'written' }
  ]);
  const artifacts = e.artifactMentions(producer, 'other');
  assert.ok(artifacts.some(x => x.path === 'warehouseSync.js' && x.kind === 'produced'));
  const bridges = e.findBridges(requester, producer);
  assert.equal(bridges.length, 1);
  assert.equal(bridges[0].requester, 'current');
  assert.equal(bridges[0].producer, 'other');
  assert.equal(bridges[0].sourcePath, 'warehouseSync.js');
  assert.match(bridges[0].requestEvidence, /need warehouseSync/);
  assert.deepEqual(e.findBridges(chat(['no files here']), chat(['still no files'])), []);
}

// Paired demo exercises all instruments together and every mount is a synchronous function.
{
  const demo = e.demoPair();
  assert.ok(e.alignHistories(demo.current, demo.other).commonPrefix.length >= 1);
  assert.ok(e.extractFailures(demo.other).length >= 1);
  assert.ok(e.findBridges(demo.current, demo.other).length >= 1);
  suite.tools.forEach(tool => assert.equal(typeof tool.mount, 'function'));
}

console.log('resonance tests passed');
