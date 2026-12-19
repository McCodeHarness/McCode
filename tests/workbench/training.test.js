'use strict';

const assert = require('node:assert/strict');

global.window = {
  McLab: {
    register(suite) { global.registeredSuite = suite; }
  }
};

const engine = require('../../web/lab/training.js');
const suite = global.registeredSuite;

assert.ok(engine, 'engine is exported');
assert.equal(suite.id, 'training');
assert.equal(suite.tools.length, 5);
assert.deepEqual(suite.tools.map((t) => t.id), [
  'training-1', 'training-2', 'training-3', 'training-4', 'training-5'
]);
assert.ok(suite.tools.every((t) => typeof t.mount === 'function' && t.title && t.description));

function testGrading() {
  const pass = engine.gradeText('Root cause found; smallest fix applied; regression test added.', [
    'root cause', 'smallest fix', 'regression'
  ], 2);
  assert.equal(pass.pass, true);
  assert.deepEqual(pass.missing, []);
  assert.equal(pass.required, 2);

  const fail = engine.gradeText('A patch was made.', ['root cause', 'smallest fix', 'regression'], 2);
  assert.equal(fail.pass, false);
  assert.deepEqual(fail.missing, ['root cause', 'smallest fix', 'regression']);

  const empty = engine.gradeText('anything', [], 1);
  assert.equal(empty.pass, false, 'empty expectations must never pass');
  assert.deepEqual(engine.normalizePhrases('alpha\n beta; alpha;;'), ['alpha', 'beta']);
}

function testPlanValidation() {
  const roster = { bots: [
    { id: 'worker', name: 'Worker', is_manager: false },
    { id: 'boss', name: 'Boss', is_manager: true }
  ] };
  const valid = {
    title: 'Valid',
    steps: [{ id: 's-1', bot_id: 'worker', task: 'Do work', after: [], checks: [], review: true }]
  };
  assert.deepEqual(engine.validatePlan(valid, roster), []);

  const emptyChoice = {
    title: 'Review choice',
    steps: [{ id: 'choose-me', bot_id: '', task: 'Choose a worker in review', after: [], checks: [], review: true }]
  };
  assert.deepEqual(engine.validatePlan(emptyChoice, roster), [], 'empty bot id is allowed for editable review');
  assert.ok(engine.validatePlan(valid, { bots: [] }).some((e) => e.includes('No non-manager bot')));
  assert.ok(engine.validatePlan({ title: 'Malformed', steps: [null] }, roster).some((e) => e.includes('malformed')));

  const invalid = {
    title: '',
    steps: [
      { id: 'bad id!', bot_id: 'missing', task: '', after: ['nowhere'], checks: 'bad', review: true },
      { id: 'boss-step', bot_id: 'boss', task: 'Manager misuse', after: [], checks: [], review: true }
    ]
  };
  const errors = engine.validatePlan(invalid, roster);
  assert.ok(errors.some((e) => e.includes('title')));
  assert.ok(errors.some((e) => e.includes('invalid id')));
  assert.ok(errors.some((e) => e.includes('missing or manager')));
  assert.ok(errors.some((e) => e.includes('unknown step')));
  assert.ok(errors.some((e) => e.includes('invalid checks')));

  const tooMany = { title: 'Too many', steps: Array.from({ length: 21 }, (_, i) => ({
    id: 's' + i, bot_id: 'worker', task: 'x', after: [], checks: [], review: true
  })) };
  assert.ok(engine.validatePlan(tooMany, roster).some((e) => e.includes('20')));
}

function testExams() {
  const cases = [
    { tag: 'one', prompt: 'First', expected: ['alpha'], minHits: 1 },
    { tag: 'two', prompt: 'Second', expected: ['beta'], minHits: 1 }
  ];
  const plan = engine.examPlan(cases, ['b1', 'b2'], 'Exam');
  assert.equal(plan.title, 'Exam');
  assert.equal(plan.steps.length, 4);
  assert.ok(plan.steps[0].task.includes('[EXAM:one]'));
  assert.ok(plan.steps.every((s) => s.review === true && s.after.length === 0));

  const graded = engine.gradeAssignments([
    { id: 'a1', bot_id: 'b1', bot_name: 'One', status: 'completed', task: '[EXAM:one] work', result: 'alpha is present' },
    { id: 'a2', bot_id: 'b2', bot_name: 'Two', status: 'failed', task: '[EXAM:one] work', result: 'alpha' },
    { id: 'a3', bot_id: 'b2', bot_name: 'Two', status: 'completed', task: 'untagged', result: 'alpha beta' },
    { id: 'a4', bot_id: 'b2', bot_name: 'Two', status: 'completed', task: '[EXAM:two] work', result: 'no match' }
  ], cases);
  const one = graded.find((x) => x.tag === 'one');
  assert.equal(one.results.length, 1, 'failed and untagged assignments are ignored');
  assert.equal(one.passRate, 1);
  const two = graded.find((x) => x.tag === 'two');
  assert.equal(two.passRate, 0);
  assert.deepEqual(two.results[0].missing, ['beta']);
  const summary = engine.examCoachingSummary(graded);
  assert.ok(summary.includes('two: 1/1 failing'));
  assert.ok(summary.includes('beta'));
  assert.equal(engine.examCoachingSummary(null), '');
}

function testPassport() {
  const assignments = [
    { id: '1', bot_id: 'bot', bot_name: 'Bot', status: 'completed', task: 'implement fix', result: 'code built and verification passed' },
    { id: '2', bot_id: 'bot', bot_name: 'Bot', status: 'completed', task: 'implement refactor', result: 'code changed' },
    { id: '3', bot_id: 'bot', bot_name: 'Bot', status: 'failed', task: 'write test coverage', result: 'test failed' },
    { id: '4', bot_id: 'other', bot_name: 'Other', status: 'completed', task: 'document report', result: 'readme summary' }
  ];
  const passports = engine.capabilityPassport(assignments);
  const bot = passports.bot;
  assert.equal(bot.assignments, 3);
  assert.ok(bot.skills.implementation.successes >= 2);
  assert.equal(bot.skills.testing.streak, 0);
  assert.ok(bot.skills.implementation.evidence.length > 0);
  assert.equal(bot.skills.implementation.evidence[0].assignmentId, '1');
  assert.ok(bot.specialties.some((s) => s.term === 'implement' || s.term === 'refactor'));
  assert.ok(bot.specialties.every((s) => s.examples.length > 0 && s.examples[0].assignmentId));
  assert.deepEqual(engine.extractTaskTerms('Fix the parser and fix parser regression'), ['parser', 'regression']);
  assert.ok(bot.gaps.includes('testing'), 'failed sparse testing history is a gap');
  assert.ok(passports.other.gaps.includes('implementation'));

  const empty = engine.capabilityPassport(null);
  assert.deepEqual(empty, {});

  const practice = engine.practicePlan(['testing', 'review'], 'bot');
  assert.equal(practice.steps.length, 2);
  assert.equal(practice.steps[0].bot_id, 'bot');
  assert.ok(practice.steps[0].task.includes('Testing'));
  const evidenced = engine.practicePlan(['testing'], 'bot', bot);
  assert.ok(evidenced.steps[0].task.includes('assignment 3'));
  assert.deepEqual(engine.practicePlan([], 'bot').steps, []);
}

function testLadder() {
  const plan = engine.ladderPlan('mentor', 'apprentice', 'reviewer', [
    { tag: 'cal', prompt: 'Demonstrate a verified fix' }
  ]);
  assert.equal(plan.steps.length, 3);
  assert.deepEqual(plan.steps.map((s) => s.bot_id), ['mentor', 'apprentice', 'reviewer']);
  assert.deepEqual(plan.steps[1].after, ['mentor-1']);
  assert.deepEqual(plan.steps[2].after, ['practice-1', 'mentor-1']);
  assert.deepEqual(plan.steps[2].checks, ['strength', 'missing', 'exercise']);

  const many = engine.ladderPlan('m', 'a', 'r', Array.from({ length: 8 }, (_, i) => ({ tag: 'c' + i, prompt: 'x' })));
  assert.equal(many.steps.length, 15, 'ladder cases are capped at five to respect step limits');
}

function testAB() {
  const rows = engine.compareScores([
    { label: 'A', clarity: 5, correctness: 5, verification: 5 },
    { label: 'A', clarity: 3, correctness: 3, verification: 3 },
    { label: 'B', clarity: 2, correctness: 2, verification: 2 },
    { label: 'B', clarity: 0, correctness: 99, verification: 'bad' }
  ]);
  assert.equal(rows[0].label, 'A');
  assert.equal(rows[0].count, 2);
  assert.equal(rows[0].average, 4);
  assert.equal(rows[1].label, 'B');
  assert.equal(rows[1].count, 1, 'out-of-range rubric values are ignored');
  assert.deepEqual(engine.compareScores(null), []);
}

function testFeedbackConstraints() {
  const text = engine.constraintsFromFeedback([
    { category: 'verification', polarity: 'negative', correction: 'Do not claim unrun tests.', passage: 'tests passed', include: true },
    { category: 'clarity', polarity: 'positive', correction: 'Keep the concise risk summary.', include: true },
    { category: 'ignored', polarity: 'negative', correction: 'Omitted', include: false }
  ]);
  assert.ok(text.includes('Avoid this problem'));
  assert.ok(text.includes('Repeat this pattern'));
  assert.ok(!text.includes('Omitted'));
  assert.ok(text.includes('Apply these constraints explicitly'));
  assert.ok(text.includes('tests passed'));
  assert.equal(engine.constraintsFromFeedback([]), '');
  assert.equal(engine.constraintsFromFeedback([{ correction: '   ' }]), '');

  const many = engine.constraintsFromFeedback(Array.from({ length: 15 }, (_, i) => ({
    category: 'c', polarity: 'negative', correction: 'item ' + i, include: true
  })));
  assert.ok(many.includes('item 11'));
  assert.ok(!many.includes('item 12'), 'constraints are capped');
}

function testSamples() {
  const samples = engine.sampleCases();
  assert.equal(samples.length >= 2, true);
  assert.ok(samples.every((c) => c.tag && c.prompt && c.expected && c.minHits));
}

testGrading();
testPlanValidation();
testExams();
testPassport();
testLadder();
testAB();
testFeedbackConstraints();
testSamples();

console.log('All training suite logic tests passed.');

