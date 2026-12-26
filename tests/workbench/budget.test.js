'use strict';

global.window = {
  McLab: {
    register: function (suite) { global.s = suite; }
  }
};

const assert = require('node:assert/strict');
const engine = require('../../web/lab/budget.js');

function tokensOf(text) {
  return engine.estimateTokens(text);
}

assert.equal(global.s.id, 'budget');
assert.equal(global.s.tools.length, 5);
assert.deepEqual(global.s.tools.map((tool) => tool.id), ['budget-1', 'budget-2', 'budget-3', 'budget-4', 'budget-5']);
assert.equal(global.s.engine, engine);
global.s.tools.forEach((tool) => assert.equal(typeof tool.mount, 'function'));

(function messagePacker() {
  const messages = [
    { role: 'system', text: 'Always preserve constraints and never send output automatically. ' + 'constraint '.repeat(20) },
    { role: 'user', text: 'Build a token budget packer for context engineering. ' + 'budget '.repeat(35) },
    { role: 'assistant', text: 'Unrelated discussion about lunch and weather. ' + 'noise '.repeat(30) },
    { role: 'user', text: 'Keep deterministic token estimation and original order. ' + 'token '.repeat(30) },
    { role: 'assistant', text: 'Recent implementation details for the deterministic estimator. ' + 'implementation '.repeat(25) }
  ];
  const result = engine.packMessages(messages, {
    budgetTokens: 260,
    query: 'deterministic token budget implementation',
    pins: [0],
    exclusions: [2],
    priorities: { 3: 2, 4: 2 }
  });
  assert.equal(result.error, null);
  assert.ok(result.selected.some((item) => item.index === 0), 'pinned message is retained');
  assert.ok(!result.selected.some((item) => item.index === 2), 'excluded message is never selected');
  assert.deepEqual(result.selected.map((item) => item.index), result.selected.map((item) => item.index).slice().sort((a, b) => a - b), 'original order is preserved');
  assert.ok(result.tokenCount <= result.budgetTokens, 'packed result fits the budget');
  assert.ok(result.handoff.includes('# Packed chat context'));
  assert.ok(result.omitted.some((item) => item.reason === 'budget') || result.selected.length < messages.length);

  const impossible = engine.packMessages(messages, { budgetTokens: 40, pins: [0] });
  assert.ok(impossible.error.includes('Pinned messages'));
  assert.equal(impossible.handoff, '');
  assert.throws(() => engine.packMessages(messages, { budgetTokens: 0 }), RangeError);
  assert.throws(() => engine.packMessages('not messages'), TypeError);
})();

(function duplicateDetector() {
  const repeated = 'Use vanilla JavaScript with no network calls. Preserve original chat text exactly and make the output reviewable.';
  const nearA = 'The parser should split semantic sections using headings blank lines declarations and fences while keeping overlap small and deterministic for every packet.';
  const nearB = 'The parser should split semantic sections using headings blank lines declarations and fences while keeping overlap small and deterministic for each packet.';
  const messages = [
    { role: 'user', text: repeated + '\n\nFirst unique paragraph.' },
    { role: 'assistant', text: 'Working on it.\n\n' + repeated },
    { role: 'user', text: nearA },
    { role: 'assistant', text: nearB }
  ];
  const info = engine.findDuplicateParagraphs(messages, { threshold: 0.65 });
  assert.ok(info.paragraphCount >= 6);
  assert.ok(info.exactGroups.length >= 1, 'exact repetition is detected');
  assert.equal(info.exactGroups[0].occurrenceCount, 2);
  assert.ok(info.exactGroups[0].occurrences[0].preview.length > 20);
  assert.ok(info.nearPairs.some((pair) => pair.similarity >= 0.65), 'near repetition is detected');
  assert.equal(info.truncated, false);

  const auto = engine.chooseDuplicateRemovals(info, 'keep-first');
  assert.ok(Object.keys(auto).length >= 1);
  const deduped = engine.deduplicateToHandoff(messages, info, { strategy: 'keep-first' });
  assert.equal(deduped.handoff.split(repeated).length - 1, 1, 'new handoff keeps one exact copy');
  assert.ok(deduped.removedCount >= 1);
  assert.ok(deduped.handoff.includes('First unique paragraph.'));

  const explicitRemoval = info.exactGroups[0].occurrences[1].id;
  const manual = engine.deduplicateToHandoff(messages, info, { removeIds: [explicitRemoval] });
  assert.deepEqual(manual.removalIds, [explicitRemoval]);
  assert.throws(() => engine.findDuplicateParagraphs(messages, { threshold: 1.2 }), RangeError);
  assert.throws(() => engine.chooseDuplicateRemovals(info, 'delete-all'), RangeError);
})();

(function capacityPlanner() {
  const models = [
    { id: 'small', name: 'Small', model: 'small', context: 2000, max_tokens: 1000, selected: false },
    { id: 'medium', name: 'Medium', model: 'medium', context: 8000, max_tokens: 2000, selected: true },
    { id: 'large', name: 'Large', model: 'large', context: 32000, max_tokens: 4000, selected: false }
  ];
  const plan = engine.planCapacity(models, { chatTokens: 1000, draftTokens: 500, overheadTokens: 100 }, {
    profile: 'standard',
    additionalTokens: 200,
    requiredTokens: 300
  });
  assert.equal(plan.usage.totalInputTokens, 1800);
  assert.ok(plan.models.length === 3);
  assert.ok(plan.models[0].fit, 'ranking places a fitting model first');
  assert.ok(plan.bestFit, 'a best fit exists');
  assert.ok(plan.models.some((row) => row.id === 'small' && !row.fit), 'small model correctly fails');
  assert.ok(plan.models.every((row) => typeof row.freeTokens === 'number'));
  assert.ok(engine.formatCapacityPlan(plan).includes('Best fit'));
  const withEvents = engine.planCapacity(models, { chatTokens: 1000, draftTokens: 500, eventTokens: 400, overheadTokens: 100 }, {});
  assert.equal(withEvents.usage.totalInputTokens, 2000);
  const cyclicEvent = { type: 'tool', result: 'ok' };
  cyclicEvent.self = cyclicEvent;
  assert.ok(engine.estimateEventTokens([cyclicEvent]) > 0);
  assert.throws(() => engine.estimateEventTokens({ type: 'not-an-array' }), TypeError);

  const overridden = engine.planCapacity(models, { chatTokens: 1000, draftTokens: 500, overheadTokens: 100 }, {
    contextOverrides: { small: 4200 },
    reserveOverrides: { small: 500 },
    additionalTokens: 200,
    requiredTokens: 300
  });
  const small = overridden.models.find((row) => row.id === 'small');
  assert.equal(small.context, 4200);
  assert.equal(small.reserveOutput, 500);
  assert.equal(small.overridden, true);
  assert.equal(small.fit, true);

  assert.throws(() => engine.planCapacity('bad', {}, {}), TypeError);
  assert.throws(() => engine.planCapacity(models, { chatTokens: -1 }, {}), RangeError);
  assert.throws(() => engine.planCapacity(models, {}, { profile: 'huge' }), RangeError);
})();

(function semanticChunker() {
  const source = [
    '# Project guide',
    '',
    'Local only behavior is required. '.repeat(18),
    '',
    '## Parser',
    '',
    'function parseSource(input) {',
    '  const lines = input.split("\\n");',
    '  return lines.map((line) => line.trim());',
    '}',
    '',
    'More implementation detail follows here. '.repeat(22),
    '',
    '## Output',
    '',
    'Packets need breadcrumbs and overlap. '.repeat(20)
  ].join('\n');
  const result = engine.chunkText(source, { budgetTokens: 180, overlapTokens: 25 });
  assert.ok(result.chunks.length > 1, 'large source is split into multiple packets');
  assert.ok(result.chunks.every((chunk) => chunk.text.length > 0));
  assert.ok(result.chunks.every((chunk) => chunk.endLine >= chunk.startLine));
  assert.ok(result.chunks.some((chunk) => chunk.breadcrumb.includes('Project guide')));
  assert.ok(result.chunks.slice(1).some((chunk) => chunk.overlapLines > 0), 'later packets receive overlap when it fits');
  assert.ok(result.totalTokens > 0);
  const packet = engine.formatChunkPacket(result.chunks[0], 0, result.chunks.length);
  assert.ok(packet.includes('Context packet 1 of'));
  assert.ok(packet.includes('Lines '));

  const empty = engine.chunkText('   ', { budgetTokens: 180 });
  assert.equal(empty.chunks.length, 0);
  assert.ok(empty.warnings.length > 0);
  assert.throws(() => engine.chunkText(null), TypeError);
  assert.throws(() => engine.chunkText(source, { budgetTokens: 20 }), RangeError);
})();

(function progressiveDistillation() {
  const messages = [
    { role: 'user', text: 'You must use vanilla JavaScript.\nNever call the network.\nWe decided to keep original order.' },
    { role: 'assistant', text: 'I inspected src/context.js before editing.\nDecision: use deterministic estimates.' },
    { role: 'user', text: 'The newest requirement is adjustable layer budgets.' },
    { role: 'assistant', text: 'Latest reply: previews are required before use.' }
  ];
  const snapshot = JSON.parse(JSON.stringify(messages));
  const result = engine.distillChat(messages, { constraints: 300, decisions: 300, files: 200, recent: 300 });
  assert.deepEqual(messages, snapshot, 'input messages are not mutated');
  assert.ok(result.layers.constraints.entries.some((entry) => /must use/i.test(entry.text)));
  assert.ok(result.layers.constraints.entries.some((entry) => /never call/i.test(entry.text)));
  assert.ok(result.layers.decisions.entries.some((entry) => /decided|decision/i.test(entry.text)));
  assert.ok(result.layers.files.entries.some((entry) => entry.text.includes('src/context.js')));
  assert.equal(result.layers.recent.entries[result.layers.recent.entries.length - 1].messageIndex, 3);
  assert.ok(result.totalTokens > 0);
  assert.ok(result.handoff.includes('# Progressive chat distillation'));
  assert.ok(result.handoff.includes('## Constraints'));

  const tight = engine.distillChat(messages, { constraints: 100, decisions: 100, files: 100, recent: 120 });
  assert.ok(tight.totalTokens <= 420 + 40, 'layer budgets bound the retained output within formatting slack');
  assert.throws(() => engine.distillChat(messages, { constraints: 0 }), RangeError);
  assert.throws(() => engine.distillChat('bad input', {}), TypeError);
})();

assert.ok(tokensOf('abcd') >= 1);
console.log('All budget suite tests passed.');
