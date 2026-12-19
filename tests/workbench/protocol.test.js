'use strict';

const assert = require('node:assert/strict');

global.window = {
  McLab: {
    register(suite) { global.s = suite; }
  }
};
require('../../web/lab/protocol.js');

const suite = global.s;
const engine = suite.engine;
assert.equal(suite.id, 'protocol');
assert.equal(suite.tools.length, 5);
assert.deepEqual(suite.tools.map(t => t.id), ['protocol-1', 'protocol-2', 'protocol-3', 'protocol-4', 'protocol-5']);
assert.equal(typeof suite.tools[0].mount, 'function');
assert.equal(typeof engine.compileFileSplit, 'function');

function ids(plan) { return plan.steps.map(s => s.id); }
function step(plan, id) { return plan.steps.find(s => s.id === id); }
function noCyclesOrShapeErrors(result) {
  assert.deepEqual(result.shapeErrors, []);
  assert.equal(result.ok, true, result.errors.join('\n'));
}

const validPlan = {
  title: 'valid',
  steps: [
    { id: 'a', bot_id: 'bot-a', task: 'first', after: [], checks: [], review: false },
    { id: 'b', bot_id: 'bot-b', task: 'second', after: ['a'], checks: ['done'], review: true }
  ]
};
assert.deepEqual(engine.validatePlan(validPlan), []);
assert.ok(engine.validatePlan({ title: 'bad', steps: [
  { id: 'a', bot_id: 'x', task: 'x', after: ['b'], checks: [], review: false },
  { id: 'b', bot_id: 'x', task: 'x', after: ['a'], checks: [], review: false }
] }).some(e => e.includes('cycle')));
assert.ok(engine.validatePlan({ title: 'bad', steps: [
  { id: 'bad id!', bot_id: 'x', task: 'x', after: ['missing'], checks: [], review: false }
] }).some(e => e.includes('alphanumeric')));

assert.equal(engine.globOverlap('src/**', 'src/ui/*.ts'), true);
assert.equal(engine.globOverlap('src/ui/*.ts', 'tests/ui/*.ts'), false);
assert.equal(engine.globOverlap('src/ui/app.ts', 'src/ui/*.ts'), true);
assert.deepEqual(engine.findConflicts(['a/**', 'b/**']).length, 0);

const fileResult = engine.compileFileSplit({
  feature: 'Add saved search',
  claims: 'src/search/**\nsrc/ui/**\nsrc/ui/search/**\ntests/search/**',
  maxClaims: 6,
  architect: 'architect-bot',
  writers: ['writer-a', 'writer-b'],
  integrator: 'integrator-bot'
});
noCyclesOrShapeErrors(fileResult);
assert.equal(fileResult.plan.steps.length, 6);
assert.equal(fileResult.meta.conflicts.length, 1);
assert.deepEqual(step(fileResult.plan, 'write-1').after, ['scope']);
assert.ok(step(fileResult.plan, 'write-3').after.includes('write-2'));
assert.deepEqual(step(fileResult.plan, 'integrate').after, ['write-1', 'write-2', 'write-3', 'write-4']);
assert.equal(step(fileResult.plan, 'scope').review, true);
assert.equal(step(fileResult.plan, 'integrate').review, true);
const fileFailure = engine.compileFileSplit({ feature: '', claims: 'src/**', architect: '', writers: [], integrator: '' });
assert.equal(fileFailure.ok, false);
assert.ok(fileFailure.errors.some(e => e.includes('Feature')));
assert.ok(fileFailure.errors.some(e => e.includes('At least two')));
assert.ok(fileFailure.errors.some(e => e.includes('writer bot')));

const contractResult = engine.compileContractBuild({
  contract: 'GET /health returns {ok:boolean}',
  providerScope: 'Implement provider in server/**',
  consumers: 'Web status panel\nCLI health command',
  maxConsumers: 4,
  architect: 'architect',
  provider: 'provider',
  consumerBots: ['consumer-a', 'consumer-b'],
  integrator: 'integrator'
});
noCyclesOrShapeErrors(contractResult);
assert.deepEqual(ids(contractResult.plan), ['contract', 'provider', 'consumer-1', 'consumer-2', 'integrate']);
assert.deepEqual(step(contractResult.plan, 'provider').after, ['contract']);
assert.deepEqual(step(contractResult.plan, 'consumer-1').after, ['contract']);
assert.deepEqual(step(contractResult.plan, 'integrate').after, ['provider', 'consumer-1', 'consumer-2']);
assert.equal(step(contractResult.plan, 'contract').review, true);
const contractFailure = engine.compileContractBuild({ contract: 'x', providerScope: '', consumers: '', architect: 'a', provider: 'p', consumerBots: [], integrator: 'i' });
assert.equal(contractFailure.ok, false);
assert.ok(contractFailure.errors.some(e => e.includes('Provider scope')));
assert.ok(contractFailure.errors.some(e => e.includes('consumer surface')));

const bugResult = engine.compileBugHunt({
  bug: 'Filter state disappears',
  repro: 'Open two tabs and reload',
  areas: 'src/store',
  seeds: 'race condition\ncache invalidation',
  maxHypotheses: 3,
  reproducer: 'repro',
  minimizer: 'minimizer',
  investigators: ['hyp-a', 'hyp-b', 'hyp-c'],
  regression: 'regression',
  fixer: 'fixer',
  proof: 'proof'
});
noCyclesOrShapeErrors(bugResult);
assert.deepEqual(ids(bugResult.plan), ['reproduce', 'minimize', 'hypothesis-1', 'hypothesis-2', 'hypothesis-3', 'diagnose', 'regression', 'fix', 'proof']);
assert.deepEqual(step(bugResult.plan, 'hypothesis-1').after, ['reproduce']);
assert.deepEqual(step(bugResult.plan, 'diagnose').after, ['minimize', 'hypothesis-1', 'hypothesis-2', 'hypothesis-3']);
assert.deepEqual(step(bugResult.plan, 'fix').after, ['regression']);
assert.equal(step(bugResult.plan, 'proof').review, true);
const bugFailure = engine.compileBugHunt({
  bug: 'x', repro: 'y', reproducer: 'same', minimizer: 'same', investigators: ['only'], regression: 'r', fixer: 'f', proof: 'f'
});
assert.equal(bugFailure.ok, false);
assert.ok(bugFailure.errors.some(e => e.includes('two distinct')));
assert.ok(bugFailure.errors.some(e => e.includes('independent from the reproducer')));
assert.ok(bugFailure.errors.some(e => e.includes('independent from the fixer')));

const estimateResult = engine.compileBlindEstimation({
  scope: 'Migrate search indexing',
  items: 'schema\napi\nui\nrollback',
  estimates: 'low: 5\nmiddle: 10\nhigh: 18',
  threshold: 30,
  estimators: ['est-a', 'est-b', 'est-c'],
  reconciler: 'reconcile',
  decider: 'decide',
  implementer: 'implement'
});
noCyclesOrShapeErrors(estimateResult);
assert.deepEqual(ids(estimateResult.plan), ['estimate-1', 'estimate-2', 'estimate-3', 'reconcile', 'decision', 'implement']);
assert.deepEqual(step(estimateResult.plan, 'estimate-1').after, []);
assert.deepEqual(step(estimateResult.plan, 'reconcile').after, ['estimate-1', 'estimate-2', 'estimate-3']);
assert.equal(step(estimateResult.plan, 'decision').review, true);
assert.deepEqual(step(estimateResult.plan, 'implement').after, ['decision']);
assert.equal(estimateResult.meta.stats.spreadPct, 130);
assert.deepEqual(estimateResult.meta.stats.outliers.map(x => x.label).sort(), ['high', 'low']);
const estimateFailure = engine.compileBlindEstimation({
  scope: 'x', items: 'one', estimators: ['a', 'a', 'b'], reconciler: '', decider: 'd', implementer: 'i'
});
assert.equal(estimateFailure.ok, false);
assert.ok(estimateFailure.errors.some(e => e.includes('three distinct')));
assert.ok(estimateFailure.errors.some(e => e.includes('Reconciler')));

const localeResult = engine.compileLocaleFactory({
  source: 'Localize the settings panel',
  locales: 'fr-fr, de-DE, fr-FR, bad locale!',
  glossary: 'saved filter | fr-FR=filtre enregistré\nrollback | de-DE=Rollback',
  maxLocales: 4,
  includeRelease: false,
  glossaryLead: 'glossary',
  translators: ['translator-a', 'translator-b'],
  qaBots: ['qa-a', 'qa-b'],
  releaseLead: 'release'
});
assert.equal(localeResult.ok, false);
assert.ok(localeResult.errors.some(e => e.includes('Invalid locale')));
const localeValid = engine.compileLocaleFactory({
  source: 'Localize the settings panel',
  locales: 'fr-fr, de-DE, es',
  glossary: 'saved filter | fr-FR=filtre enregistré | de-DE=gespeicherter Filter',
  maxLocales: 4,
  includeRelease: true,
  glossaryLead: 'glossary',
  translators: ['translator-a', 'translator-b'],
  qaBots: ['qa-a', 'qa-b'],
  releaseLead: 'release'
});
noCyclesOrShapeErrors(localeValid);
assert.deepEqual(localeValid.meta.locales, ['fr-FR', 'de-DE', 'es']);
assert.equal(localeValid.meta.glossaryGaps.some(g => g.term === 'saved filter' && g.locale === 'es'), true);
assert.equal(ids(localeValid.plan).includes('release'), true);
assert.deepEqual(step(localeValid.plan, 'roundtrip-fr-fr').after, ['translate-fr-fr']);
assert.deepEqual(step(localeValid.plan, 'release').after, ['release-gate']);
assert.equal(step(localeValid.plan, 'release-gate').review, true);
assert.equal(localeValid.plan.steps.length <= 20, true);
const localeNoRelease = engine.compileLocaleFactory({
  source: 'x', locales: 'fr,de', glossaryLead: 'g', translators: ['t'], qaBots: ['q'], releaseLead: 'r'
});
noCyclesOrShapeErrors(localeNoRelease);
assert.equal(ids(localeNoRelease.plan).includes('release'), false);

console.log('protocol suite tests passed');

