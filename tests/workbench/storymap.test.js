'use strict';

const assert = require('node:assert/strict');

global.window = {
  McLab: {
    register(suite) {
      global.s = suite;
    }
  }
};

const engine = require('../../web/lab/storymap.js');
const suite = global.s;

assert.equal(suite.id, 'storymap');
assert.equal(suite.title, 'Demonstration flow engineering');
assert.deepEqual(suite.tools.map((tool) => tool.id), [
  'storymap-1',
  'storymap-2',
  'storymap-3',
  'storymap-4',
  'storymap-5'
]);
assert.equal(suite.tools.length, 5);
assert.equal(suite.engine, engine);
suite.tools.forEach((tool) => {
  assert.equal(typeof tool.mount, 'function');
  assert.equal(typeof tool.description, 'string');
});

const takes = engine.exampleTakes();
assert.equal(takes.length, 4);
assert.ok(takes.every((take) => take.steps.length > 8));

{
  const atlas = engine.buildRouteAtlas(takes);
  assert.equal(atlas.stats.takeCount, 4);
  assert.ok(atlas.nodes.some((node) => node.path === '/projects/new'));
  const loginEdge = atlas.edges.find((edge) => edge.from === '/login' && edge.to === '/dashboard');
  assert.ok(loginEdge, 'expected repeated login-to-dashboard edge');
  assert.equal(loginEdge.count, 4);
  const inspected = engine.inspectEdge(atlas, loginEdge.id);
  assert.equal(inspected.count, 4);
  assert.ok(inspected.examples.length >= 3);
  assert.ok(inspected.examples[0].segment.some((step) => step.kind === 'click'));
  assert.equal(engine.canonicalPath('/projects/42/activity?x=1'), '/projects/:id/activity');
  assert.throws(() => engine.buildRouteAtlas([]), /non-empty demonstration/);
  assert.throws(() => engine.inspectEdge(atlas, '/missing\u0001/edge'), /not present/);
}

{
  const endpoints = engine.listEndpoints(takes);
  assert.deepEqual(endpoints.starts, ['/']);
  assert.equal(endpoints.ends.length, 4);
  const result = engine.composeJourney(takes, '/dashboard', '/projects/:id/activity');
  assert.ok(result.take.steps.length > 5);
  assert.ok(result.route.some((edge) => edge.includes('/projects/new')));
  assert.ok(result.review.every((item) => item.frequency >= 1 && item.stepCount >= 1));
  assert.deepEqual(result.take.steps.map((step) => step.time), result.take.steps.map((_, index) => index * 700));
  assert.ok(result.take.steps.every((step) => !Object.prototype.hasOwnProperty.call(step, 'frame')));
  assert.throws(() => engine.composeJourney(takes, '/dashboard', '/dashboard'), /must be different/);
  assert.throws(() => engine.composeJourney(takes, '/dashboard', '/never-observed'), /No observed route/);
  assert.throws(() => engine.composeJourney([takes[0]], '/dashboard', '/projects'), /At least 2/);
}

{
  const comparison = engine.compareForks(takes[0], takes[2]);
  assert.ok(comparison.lcsLength >= 4);
  assert.ok(comparison.cost.left > 0);
  assert.ok(comparison.cost.right > 0);
  assert.ok(comparison.rows.length > 10);
  assert.ok(comparison.blocks.some((block) => block.type === 'variant'));
  assert.equal(comparison.heatmap.length, Math.min(20, takes[0].steps.length));
  assert.ok(comparison.heatmap[0].length > 0);
  assert.ok(comparison.heatmap.every((row) => row.every((value) => value >= 0 && value <= 1)));

  const firstVariant = comparison.blocks.find((block) => block.type === 'variant');
  const choices = {};
  choices[firstVariant.id] = 'omit';
  const optimized = engine.compileOptimizedTake(takes[0], takes[2], comparison, choices);
  assert.ok(optimized.take.steps.length > 0);
  assert.ok(Number.isFinite(optimized.estimatedCost));
  assert.ok(optimized.chosen.omitted >= 1);
  assert.match(optimized.heuristic, /not measured user time/);

  assert.throws(() => engine.compareForks({ steps: [] }, takes[1]), /must contain steps/);
  assert.throws(() => engine.compileOptimizedTake(takes[0], takes[2], {}, {}), /comparison is required/);
}

{
  const motifs = engine.extractMotifs(takes);
  assert.ok(motifs.length > 0);
  assert.ok(motifs.some((motif) => motif.count >= 4 && motif.length >= 3));
  assert.ok(motifs[0].suggestedName.length > 3);
  assert.ok(motifs.some((motif) => motif.params.length > 0));
  const code = engine.generatePageObjectModule(motifs.slice(0, 2), { className: 'JourneyPrimitives' });
  assert.match(code, /class JourneyPrimitives/);
  assert.match(code, /require\('@playwright\/test'\)/);
  assert.match(code, /module\.exports = \{ JourneyPrimitives \};/);
  assert.match(code, /async run/);

  const malicious = JSON.parse(JSON.stringify(motifs[0]));
  malicious.steps.forEach((step) => {
    step.selector = 'x</script><script>alert(1)</script>';
    step.label = 'bad</script>';
    step.expected = 'bad</script>';
  });
  const escaped = engine.generatePageObjectModule([malicious]);
  assert.equal(escaped.includes('</script>'), false);
  assert.throws(() => engine.generatePageObjectModule([]), /Select at least one/);
  assert.throws(() => engine.extractMotifs([]), /non-empty demonstration/);
}

{
  const model = engine.buildCoverageModel(takes);
  assert.ok(model.stats.possibleCombinations > model.stats.observedCombinations);
  assert.ok(model.missing.length > 0);
  assert.ok(model.missing.some((combo) => combo.node === '/projects/new'));
  assert.ok(model.combinations.every((combo) => combo.firstRoute.includes('→') && combo.secondRoute.includes('→')));

  const itineraries = engine.generateCoverageItineraries(takes, 4);
  assert.ok(itineraries.length > 0);
  const usable = itineraries.find((item) => item.take);
  assert.ok(usable, 'expected at least one reachable coverage itinerary');
  assert.ok(usable.take.steps.length > 4);
  assert.ok(usable.review.length >= 2);
  const recomposed = engine.composeCoverageItinerary(takes, usable.combo.key);
  assert.equal(recomposed.take.steps.length, usable.take.steps.length);
  assert.throws(() => engine.composeCoverageItinerary(takes, 'not-a-real-combination'), /not present/);
}

console.log('storymap tests passed');
