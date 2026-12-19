'use strict';

const assert = require('node:assert/strict');

global.window = {
  McLab: {
    register(suite) {
      global.registeredSuite = suite;
    }
  }
};

const engine = require('../../web/lab/remix.js');
const suite = global.registeredSuite;

assert.ok(suite, 'suite registers with McLab');
assert.equal(suite.id, 'remix');
assert.equal(suite.tools.length, 5, 'exactly five tools');
assert.deepEqual(suite.tools.map((tool) => tool.id), ['remix-1', 'remix-2', 'remix-3', 'remix-4', 'remix-5']);
for (const tool of suite.tools) {
  assert.equal(typeof tool.mount, 'function', tool.id + ' has mount');
  assert.ok(tool.title.length > 3, tool.id + ' has title');
  assert.ok(tool.description.length > 20, tool.id + ' has description');
}
assert.equal(suite.engine, engine, 'host receives exported engine');

const hostileTake = {
  id: 'hostile',
  title: 'Bad </script><script>alert(1)</script>',
  url: 'https://example.test',
  steps: [
    {
      id: 'one</script>',
      kind: 'click',
      label: 'Click <b>unsafe</b>',
      selector: 'x',
      path: '/<secret>',
      time: 1000,
      x: 2,
      y: -1,
      frame: 'data:image/jpeg;base64,aaaa',
      expected: 'Done & dusted'
    },
    {
      id: 'two',
      kind: 'fill',
      label: 'Fill form',
      time: 3000,
      x: 0.4,
      y: 0.5,
      frame: 'javascript:bad',
      expected: 'Saved'
    }
  ]
};

const normalized = engine.normalizeTake(hostileTake, 'fallback');
assert.equal(normalized.steps.length, 2);
assert.equal(normalized.steps[0].x, 1, 'x is clamped');
assert.equal(normalized.steps[1].y, 0.5);
assert.equal(normalized.steps[1].frame, '', 'non-image frame source rejected');
assert.equal(engine.normalizeTake({ steps: 'bad' }), null, 'invalid take rejected');
assert.equal(engine.normalizeTake({ steps: [] }), null, 'empty take rejected');
assert.equal(engine.normalizeTake({ steps: [null] }), null, 'take with no valid steps rejected');

const panels = engine.panelData(hostileTake);
assert.equal(panels.length, 2);
assert.equal(panels[0].number, 1);
assert.equal(panels[0].stepId, 'one</script>');
assert.ok(panels[0].dialogue.length > 0, 'default dialogue generated');
const comic = engine.comicHtml(hostileTake.title, panels);
assert.ok(comic.includes('&lt;/script&gt;'), 'comic escapes closing script in title');
assert.ok(!comic.includes('<script>alert(1)</script>'), 'hostile script is not embedded');
assert.ok(comic.includes('balloon'), 'comic includes dialogue balloons');

const ballot = { participant: 'p1', preference: 'A', reason: 'clearer', created: '2026-01-01T00:00:00Z' };
ballot.id = engine.stableBallotId(ballot);
const aggregate = engine.aggregateBallots([ballot, ballot, { preference: 'B', reason: 'faster', participant: 'p2', created: 'x' }, null, { preference: 'neither' }]);
assert.equal(aggregate.total, 3, 'deduplicated valid ballots counted');
assert.equal(aggregate.duplicates, 1, 'duplicate ignored');
assert.equal(aggregate.a, 1);
assert.equal(aggregate.b, 1);
assert.equal(aggregate.neither, 1);
assert.equal(aggregate.reasons.length, 2);
assert.equal(aggregate.byVariant.A, 1, 'positional votes remain available without a variant map');
const mapped = engine.aggregateBallots([{ preference: 'A', variantMap: { A: 'original-flow', B: 'experiment-flow' } }]);
assert.equal(mapped.byVariant['original-flow'], 1, 'randomized positions map back to underlying variants');
assert.equal(engine.aggregateBallots(null).total, 0, 'null ballot input safe');

const parsedBallots = engine.parseBallotText(JSON.stringify(ballot) + '\nnot json\n' + JSON.stringify({ preference: 'B' }));
assert.equal(parsedBallots.length, 2, 'newline ballot recovery');
assert.deepEqual(engine.parseBallotText('not json'), [], 'invalid ballot text returns empty');
const kitHtml = engine.variantTaskHtml('Kit </script>', engine.exampleTake('a', 'A'), engine.exampleTake('b', 'B'));
assert.ok(kitHtml.includes('Variant A'));
assert.ok(kitHtml.includes('VARIANT_MAP'), 'participant ballot carries anonymized variant mapping');
assert.ok(!kitHtml.includes('</script><script>alert'), 'kit title escaped');

const round = engine.bugRounds(hostileTake, 'two');
assert.equal(round.answerIndex, 1, 'selected divergence respected');
assert.equal(round.frames.length, 2);
const fallbackRound = engine.bugRounds(hostileTake, 'missing');
assert.ok(fallbackRound.answerIndex >= 0, 'missing divergence falls back safely');
const bugPage = engine.bugHtml('Hunt', round, 'Issue </script> here');
assert.ok(bugPage.includes('DATA='), 'bug page embeds data');
assert.ok(!bugPage.includes('Issue </script> here'), 'annotation cannot close script');
assert.ok(bugPage.includes('Issue \\u003c/script\\u003e'), 'annotation JSON is script-safe');

const takeA = engine.exampleTake('a', 'Alpha');
const takeB = engine.exampleTake('b', 'Beta');
takeA.steps.forEach((s,i)=>s.frame="data:image/jpeg;base64,"+i);const evidence = engine.collectEvidence([takeA, takeB], [
  { takeId: 'a', stepId: 'a-s2', claim: 'Create fast </script>', tags: ['speed'] },
  { takeId: 'b', stepId: 'b-s5', claim: 'Review before launch', tags: ['review'] },
  { takeId: 'missing', stepId: 'x', claim: 'ignored' }
]);
assert.equal(evidence.length, 2, 'missing evidence skipped');
assert.equal(evidence[0].takeTitle, 'Alpha');
assert.ok(evidence[0].beforeFrame.startsWith('data:image/'), 'before frame captured');
assert.notEqual(evidence[0].beforeFrame, evidence[0].afterFrame, 'before and after frames differ');
const release = engine.releaseNotesHtml('Release', evidence);
assert.ok(release.includes('type="range"'), 'release page has before-after slider');
assert.ok(release.includes('Expand evidence 1'), 'evidence is expandable');
assert.ok(!release.includes('Create fast </script>'), 'claim is escaped');

const cues = engine.makeCues(takeA.steps, ['Intro', 'Build']);
assert.equal(cues.length, takeA.steps.length);
assert.equal(cues[0].narration, 'Intro');
assert.equal(cues[1].narration, 'Build');
assert.match(cues[2].narration, /Show /, 'missing narration gets useful default');
assert.ok(cues.every((cue) => cue.duration >= 1000), 'cue durations positive');
const retimed = engine.proposeRetiming(cues, 120000);
assert.equal(retimed.length, cues.length);
assert.ok(retimed.every((cue) => cue.newDuration >= 1000), 'retimed cues bounded');
assert.deepEqual(engine.proposeRetiming([], 10000), [], 'empty retiming safe');
assert.deepEqual(engine.makeCues(null), [], 'invalid cue source rejected');
const vtt = engine.webVtt(cues);
assert.ok(vtt.startsWith('WEBVTT'), 'VTT header');
assert.ok(vtt.includes('-->'), 'VTT cue timings');
assert.ok(!vtt.includes('\r'), 'VTT normalizes carriage returns');
const maliciousCueVtt = engine.webVtt([{ stage: 'x', narration: 'bad --> injection', duration: 1000 }]);
assert.equal((maliciousCueVtt.match(/-->/g) || []).length, 1, 'narration cannot create timing arrow');
const presentation = engine.prompterHtml('Presenter </script>', cues);
assert.ok(presentation.includes('Advance cue'));
assert.ok(!presentation.includes('Presenter </script>'), 'presentation title escaped');

const shell = engine.artifactShell('</title><script>x</script>', '<p>ok</p>');
assert.ok(shell.includes('&lt;/title&gt;'), 'shell escapes title');
assert.ok(shell.includes('<!doctype html>'), 'standalone document');
assert.ok(engine.comicHtml('empty', null).includes('<!doctype html>'), 'comic handles missing panels');
assert.ok(engine.variantTaskHtml('empty', null, null).includes('Variant A'), 'kit replaces missing variants');
assert.ok(engine.bugHtml('empty', null, '').includes('DATA='), 'bug export replaces missing rounds');
assert.ok(engine.releaseNotesHtml('empty', null).includes('<!doctype html>'), 'release notes handle missing evidence');
assert.ok(engine.prompterHtml('empty', null).includes('<!doctype html>'), 'prompter handles missing cues');

console.log('All remix suite tests passed.');

