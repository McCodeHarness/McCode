'use strict';

const assert = require('node:assert/strict');

global.window = {
  McLab: {
    register(suite) {
      global.s = suite;
    }
  }
};

const suite = require('../../web/lab/playable.js');
const engine = suite.engine;

assert.equal(global.s, suite, 'suite registers with window.McLab');
assert.equal(suite.id, 'playable');
assert.deepEqual(suite.tools.map((tool) => tool.id), [
  'playable-1',
  'playable-2',
  'playable-3',
  'playable-4',
  'playable-5'
]);
assert.equal(new Set(suite.tools.map((tool) => tool.title)).size, 5);
suite.tools.forEach((tool) => {
  assert.equal(typeof tool.mount, 'function');
  assert.equal(typeof tool.description, 'string');
});

function sampleStep(overrides) {
  return Object.assign({
    id: 'a',
    kind: 'click',
    label: 'Save',
    selector: '#save',
    path: '/edit',
    value: '',
    time: 10,
    x: 0.5,
    y: 0.5,
    frame: '',
    expected: ''
  }, overrides || {});
}

// Shared take normalization and safe serialization.
{
  const malicious = '</script><img src=x onerror=alert(1)>';
  const take = engine.normalizeTake({
    id: 't',
    title: malicious,
    url: 'https://example.test',
    steps: [sampleStep({ kind: 'unknown', x: 2, y: -1, label: malicious, frame: 'javascript:alert(1)' })]
  });
  assert.equal(take.steps[0].kind, 'click');
  assert.equal(take.steps[0].x, 1);
  assert.equal(take.steps[0].y, 0);
  assert.equal(take.steps[0].frame, '');
  assert.throws(() => engine.normalizeTake(null), TypeError);
  assert.throws(() => engine.normalizeTake({ steps: [null] }), TypeError);
  assert.equal(engine.cleanFrame('data:image/svg+xml;base64,AAAA'), '');
  assert.equal(engine.cleanFrame('data:image/png;base64,AAAA'), 'data:image/png;base64,AAAA');
  assert.equal(engine.scriptJson({ x: malicious }).includes('</script>'), false);
  assert.equal(engine.escapeHtml('<a "b" & \'c\'>'), '&lt;a &quot;b&quot; &amp; &#39;c&#39;&gt;');
}

// Feature 1: hotspot tour logic and export.
{
  const moved = engine.moveHotspot(sampleStep(), 1.4, -0.2);
  assert.equal(moved.x, 1);
  assert.equal(moved.y, 0);
  assert.throws(() => engine.moveHotspot(null, 0, 0), TypeError);
  const take = engine.makeSampleTake();
  const captions = take.steps.map((step, index) => 'Caption ' + (index + 1) + ' </script>');
  const html = engine.buildTourHtml(take, captions);
  assert.match(html, /^<!doctype html>/);
  assert.equal((html.match(/<\/script>/g) || []).length, 1, 'untrusted captions cannot create script tags');
  assert.ok(html.includes('Interactive screenshot tour'));
}

// Feature 2: practice grading, scoring, retries inputs, and heat aggregation.
{
  const step = sampleStep({ x: 0.5, y: 0.5 });
  const hit = engine.gradeAttempt(step, 0.53, 0.5, { radius: 0.06 });
  const miss = engine.gradeAttempt(step, 0.8, 0.5, { radius: 0.06 });
  assert.equal(hit.hit, true);
  assert.ok(hit.points > 0);
  assert.equal(miss.hit, false);
  assert.equal(miss.points, 0);
  assert.throws(() => engine.gradeAttempt(null, 0, 0), TypeError);

  const perfect = engine.scoreCourse({ targets: 4, hits: 4, hintsUsed: 0, misses: 0 });
  assert.equal(perfect.score, 100);
  assert.equal(perfect.grade, 'A');
  const penalized = engine.scoreCourse({ targets: 4, hits: 4, hintsUsed: 2, misses: 5 });
  assert.equal(penalized.score, 80);
  assert.throws(() => engine.scoreCourse({ targets: 0, hits: 0 }), /At least one target/);
  assert.throws(() => engine.scoreCourse({ targets: 2, hits: 3 }), /Hits cannot exceed/);

  const heat = engine.heatBins([
    { x: 0, y: 0 }, { x: 0.01, y: 0.01 }, { x: 0.99, y: 0.99 }
  ], 10, 10);
  assert.equal(heat.cells[0][0], 2);
  assert.equal(heat.cells[9][9], 1);
  assert.equal(heat.max, 2);
  const practiceHtml = engine.buildPracticeHtml(engine.makeSampleTake(), { radius: 0.06, hintBudget: 3 });
  assert.ok(practiceHtml.includes('Practice simulator'));
}

// Feature 3: shared-prefix graph construction, validation, and branch export.
{
  const takes = engine.makeSampleBranchTakes();
  assert.equal(takes.length, 3);
  assert.ok(engine.sharedPrefixLength(takes) >= 3);
  const graph = engine.graphFromTakes(takes);
  const valid = engine.validateBranchGraph(graph);
  assert.equal(valid.ok, true, valid.errors.join('; '));
  assert.equal(valid.unreachable.length, 0);
  assert.ok(graph.edges.length >= 3);
  assert.throws(() => engine.graphFromTakes([takes[0]]), /At least two takes/);

  const broken = JSON.parse(JSON.stringify(graph));
  broken.edges = broken.edges.filter((edge) => edge.to !== 'branch-2');
  const invalid = engine.validateBranchGraph(broken);
  assert.equal(invalid.ok, false);
  assert.ok(invalid.errors.some((message) => message.includes('not reachable')));

  const missing = JSON.parse(JSON.stringify(graph));
  missing.edges.push({ from: 'shared', to: 'missing', label: 'Missing' });
  assert.ok(engine.validateBranchGraph(missing).errors.some((message) => message.includes('missing node')));
  assert.throws(() => engine.addBranchEdge(graph, 'shared', 'branch-1', 'Duplicate'), /already exists/);
  const withEdge = engine.addBranchEdge(graph, 'branch-1', 'branch-2', 'Compare paths');
  assert.ok(withEdge.edges.some((edge) => edge.label === 'Compare paths'));
  const html = engine.buildBranchHtml(graph);
  assert.ok(html.includes('Choose-your-path web demo'));
  assert.throws(() => engine.buildBranchHtml(broken), /invalid branch graph/);
}

// Feature 4: timeline scaling, variable holds, formatting, and stage export.
{
  const take = engine.makeSampleTake();
  const timeline = engine.buildTimeline(take, { speed: 2, holds: [1000, 500] });
  assert.equal(timeline.items.length, take.steps.length);
  assert.equal(timeline.items[0].duration, 475);
  assert.equal(timeline.items[0].hold, 500);
  assert.equal(timeline.items[0].end, 975);
  for (let i = 1; i < timeline.items.length; i += 1) {
    assert.equal(timeline.items[i].start, timeline.items[i - 1].end);
    assert.ok(timeline.items[i].end > timeline.items[i].start);
  }
  assert.equal(timeline.total, timeline.items[timeline.items.length - 1].end);
  assert.equal(engine.formatClock(65000), '1:05');
  assert.throws(() => engine.buildTimeline(take, { speed: 0 }), /positive number/);
  const html = engine.buildStageHtml(take, { speed: 1.5, holds: [1200] });
  assert.ok(html.includes('Timed product stage show'));
}

// Feature 5: crop geometry, editable manual entries, and printable export.
{
  const cropTopLeft = engine.computeCrop({ x: 0, y: 0 }, 1000, 600, 0.34);
  assert.equal(cropTopLeft.x, 0);
  assert.equal(cropTopLeft.y, 0);
  assert.equal(cropTopLeft.width, 340);
  const cropBottomRight = engine.computeCrop({ x: 1, y: 1 }, 1000, 600, 0.34);
  assert.equal(cropBottomRight.x + cropBottomRight.width, 1000);
  assert.equal(cropBottomRight.y + cropBottomRight.height, 600);
  assert.ok(cropBottomRight.markerX <= cropBottomRight.width);
  assert.throws(() => engine.computeCrop({ x: 0.5, y: 0.5 }, 0, 100), /dimensions/);

  const take = engine.makeSampleTake();
  const entries = engine.manualEntries(take, [
    { title: 'Custom first step', detail: 'Check the dashboard first.' }
  ]);
  assert.equal(entries[0].title, 'Custom first step');
  assert.equal(entries[0].detail, 'Check the dashboard first.');
  assert.equal(entries[1].number, 2);
  const image = 'data:image/png;base64,AAAA';
  const html = engine.buildManualHtml([
    { title: 'Do the thing </script>', detail: 'Inspect before and after.', before: image, after: image }
  ], 'Manual </script>');
  assert.ok(html.includes('Visual field manual'));
  assert.equal((html.match(/<\/script>/g) || []).length, 1);
  assert.throws(() => engine.buildManualHtml([], 'Empty'), /At least one/);
}

console.log('All playable suite tests passed.');
