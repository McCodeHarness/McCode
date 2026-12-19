'use strict';

const assert = require('node:assert/strict');

global.window = {
  McLab: {
    register(suite) {
      global.registeredSuite = suite;
    }
  }
};

const engine = require('../../web/lab/proofcode.js');
const suite = global.registeredSuite;

assert.equal(suite.id, 'proofcode');
assert.equal(suite.tools.length, 5);
assert.deepEqual(suite.tools.map(tool => tool.id), [
  'proofcode-1',
  'proofcode-2',
  'proofcode-3',
  'proofcode-4',
  'proofcode-5'
]);
assert.equal(typeof suite.engine.compilePlaywright, 'function');
assert.equal(engine, suite.engine);

function demoTake() {
  return engine.normalizeTake({
    id: 'demo',
    title: 'Order flow </script><script>alert(1)</script>',
    url: 'http://localhost:4321/app',
    steps: [
      { id: 'a', kind: 'navigate', label: 'Open', path: '/app' },
      { id: 'b', kind: 'fill', label: 'Email address', selector: 'input[name="email"]', value: 'me@example.test' },
      { id: 'c', kind: 'check', label: 'Terms', selector: '#terms', value: 'true' },
      { id: 'd', kind: 'click', label: 'Submit', selector: 'button.submit' },
      { id: 'e', kind: 'assert', label: 'Done', selector: 'h1', expected: 'Done' }
    ]
  });
}

{
  const take = demoTake();
  const code = engine.compilePlaywright(take, { baseURL: 'http://127.0.0.1:5000', testName: take.title });
  assert.match(code, /import \{ test, expect \} from '@playwright\/test'/);
  assert.match(code, /const baseURL = process\.env\.PROOFCODE_BASE_URL \|\| "http:\/\/127\.0\.0\.1:5000"/);
  assert.match(code, /namedFixtures/);
  assert.match(code, /fill_email_address_2/);
  assert.match(code, /assertions/);
  assert.match(code, /await page\.goto\(new URL\("\/app", baseURL\)\.toString\(\)\)/);
  assert.match(code, /input\[name=\\"email\\"\]/);
  assert.match(code, /\.check\(\)/);
  assert.match(code, /\.toContainText\(namedFixtures\.assertions/);
  assert.equal(engine.sturdyCssFallback('main form:nth-child(2) > input:nth-of-type(3)'), 'main form>input');
  assert.equal(engine.sturdyCssFallback('[data-x=":nth-child(1)"] button:nth-child(2)'), '[data-x=":nth-child(1)"] button');
  assert.equal(engine.sturdyCssFallback('input[name="email"]'), null);
  assert.equal(engine.cleanBaseUrl('not a url', 'http://localhost:3000'), 'http://localhost:3000');
  assert.equal(engine.cleanBaseUrl('http://localhost:4321/path?q=1'), 'http://localhost:4321');
  assert.ok(!code.includes('</script><script>alert'), 'test title must not interpolate raw script markup');
  const hostileComment = engine.compilePlaywright({ title: 'Comment safety', url: 'http://localhost:3000/', steps: [{ kind: 'click', label: 'bad\nwhile(false){}\u2028more', selector: 'button' }] });
  assert.ok(!/\/\/ bad\n/.test(hostileComment), 'step labels must not break out of generated comments');
  assert.ok(!hostileComment.includes('\u2028more'));
  assert.ok(code.length <= 50080);
  const large = engine.compilePlaywright({
    title: 'Large',
    url: 'http://localhost:3000/',
    steps: Array.from({ length: 260 }, (_, index) => ({ kind: 'click', label: 'Step ' + index, selector: '#s' + index + ' .' + 'x'.repeat(300) }))
  });
  assert.ok(large.length <= 50080);
  assert.ok(large.includes('Step 50'));
  assert.ok(!large.includes('Step 259'));
  assert.match(large, /Recording was too large for one generated spec/);

  const missingSelector = engine.compilePlaywright({ title: 'Missing selector', url: 'http://localhost:3000/', steps: [{ kind: 'click', label: 'Save' }] });
  assert.match(missingSelector, /throw new Error\("Recorded step \\"Save\\" has no CSS selector/);

  const noNavigation = engine.compilePlaywright({
    title: 'No navigation',
    url: 'http://localhost:3000/',
    steps: [{ kind: 'click', label: 'Save', selector: 'button' }]
  });
  const declaration = noNavigation.indexOf('test("No navigation"');
  const goto = noNavigation.indexOf('await page.goto(new URL("/", baseURL).toString());');
  assert.ok(declaration !== -1 && goto > declaration, 'fallback navigation must be inside the test body');
}

{
  const take = demoTake();
  const fields = engine.fieldsFromTake(take);
  assert.equal(fields.length, 2);
  assert.equal(fields[0].stepIndex, 1);
  assert.equal(fields[1].stepIndex, 2);
  assert.ok(fields[0].values.includes('not-an-email'));
  assert.ok(fields[0].values.includes('$empty'));
  assert.ok(fields[0].values.includes('me@example.test'));
  assert.deepEqual(fields[1].values, ['true', 'false']);

  const matrix = engine.buildVariantMatrix(fields, { maxCases: 3 });
  assert.equal(matrix.cases.length, 3);
  assert.equal(matrix.capped, true);
  assert.ok(matrix.totalPossible >= 8);
  assert.match(matrix.warnings[0], /capped/);
  const again = engine.buildVariantMatrix(fields, { maxCases: 3 });
  assert.deepEqual(matrix.cases, again.cases, 'cap sampling should be deterministic');

  const pack = engine.compileVariantPack(take, matrix, { baseURL: 'http://localhost:9999' });
  assert.match(pack, /const replaySteps: any\[\]/);
  assert.match(pack, /for \(const testCase of matrix\.cases\)/);
  assert.match(pack, /target\.fill\(value\)/);
  assert.match(pack, /target\.uncheck\(\)/);
  assert.match(pack, /button\.submit/);
  assert.match(pack, /pageErrors/);
  assert.match(pack, /serverErrors/);
  assert.match(pack, /5xx responses during variant replay/);

  const empty = engine.buildVariantMatrix([{ key: 'x', values: [] }]);
  assert.equal(empty.fields.length, 0);
  assert.deepEqual(empty.cases, []);
  assert.match(engine.compileVariantPack(take, empty), /intentionally contains no generated cases/);
  const duplicateKeys = engine.buildVariantMatrix([
    { key: 'same', values: ['a'] },
    { key: 'same', values: ['b'] }
  ]);
  assert.deepEqual(duplicateKeys.fields.map(field => field.key), ['same', 'same_2']);
}

{
  const code = engine.compileDifferentialReplay(demoTake(), {
    baseA: 'http://localhost:3100',
    baseB: 'http://localhost:3101'
  });
  assert.match(code, /baseline: "http:\/\/localhost:3100"/);
  assert.match(code, /candidate: "http:\/\/localhost:3101"/);
  assert.match(code, /headings/);
  assert.match(code, /visibleText/);
  assert.match(code, /formState/);
  assert.match(code, /checked/);
  assert.match(code, /differential-report\.json/);
  assert.match(code, /differences\.push/);
  assert.match(code, /actionError/);
  assert.ok(!/value: n\.value/.test(code), 'form snapshot must not compare secret input values');
  assert.ok(code.includes('me@example.test'), 'recorded replay still needs values to execute');
}

{
  const items = [1, 2, 3, 4, 5, 6];
  assert.deepEqual(engine.splitChunks([1, 2, 3, 4, 5], 4).map(chunk => chunk.items), [[1, 2], [3], [4], [5]]);
  const interesting = list => list.includes(3) && list.includes(6);
  const result = engine.ddmin(items, interesting);
  assert.deepEqual(result.result.sort((a, b) => a - b), [3, 6]);
  assert.ok(result.tests > 1);

  const notReproducible = engine.ddmin(items, () => false);
  assert.equal(notReproducible.initialNotReproducible, true);
  assert.deepEqual(notReproducible.result, []);

  const empty = engine.ddmin([], () => true);
  assert.deepEqual(empty.result, []);

  const minimized = engine.makeMinimizedTake(demoTake(), ['b', 'e']);
  assert.deepEqual(minimized.steps.map(step => step.id), ['b', 'e']);
  assert.match(minimized.title, /^Minimized reproduction:/);
  const serialized = JSON.stringify(minimized);
  assert.doesNotThrow(() => JSON.parse(serialized));
}

{
  const twin = engine.compileAccessibilityTwin(demoTake(), { maxTabs: 12, baseURL: 'http://localhost:7777' });
  assert.equal(twin.plan.maxTabs, 12);
  assert.equal(twin.plan.unreachable.length, 0);
  assert.match(twin.code, /focusByKeyboard/);
  assert.match(twin.code, /for \(let i = 0; i < maxTabs; i \+= 1\)/);
  assert.match(twin.code, /keyboard\.press\('Tab'\)/);
  assert.match(twin.code, /keyboard\.press\(action\.activation\)/);
  assert.match(twin.code, /expect\(unreachable/);
  assert.match(twin.code, /http:\/\/localhost:7777/);

  const bad = engine.accessibilityPlan({
    title: 'Bad target',
    url: 'http://localhost:3000/',
    steps: [{ kind: 'click', label: 'Nowhere', selector: 'body' }]
  });
  assert.equal(bad.unreachable.length, 1);
  assert.match(bad.unreachable[0].reason, /No specific focusable target/);
}

{
  assert.equal(engine.escapeHtml("<b class=\"x\">&'"), '&lt;b class=&quot;x&quot;&gt;&amp;&#39;');
  const html = engine.renderTakeHtml(demoTake());
  assert.ok(!html.includes('</script><script>alert(1)</script>'), 'HTML artifact must escape markup');
  assert.match(html, /&lt;\/script&gt;/);
  assert.match(html, /dark plum|#211326/);

  const safe = engine.safeScriptJson({ text: '</script>\u2028<&' });
  assert.ok(!safe.includes('</script>'));
  assert.match(safe, /\\u003c/);
  const bounded = engine.boundObjectsForSerialization([
    { text: 'x'.repeat(700) },
    { text: 'ok' },
    { text: 'ok' }
  ], 3, 520);
  assert.equal(bounded.items.length, 1);
  assert.equal(bounded.capped, true);
  assert.equal(bounded.truncated, true);
  assert.equal(bounded.items[0].text.length, 500);

  const parsed = engine.parsePastedTake(JSON.stringify(demoTake()));
  assert.equal(parsed.take.steps.length, 5);
  assert.match(engine.parsePastedTake('{bad json').error, /Invalid JSON/);
  assert.match(engine.parsePastedTake('{"steps":null}').error, /steps array/);
  assert.match(engine.parsePastedTake('x'.repeat(1000001)).error, /1 MB safety limit/);
}

console.log('proofcode: all engine tests passed');
