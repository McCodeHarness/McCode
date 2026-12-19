'use strict';

const assert = require('node:assert/strict');

global.window = {
  McLab: {
    register(suite) { global.registeredScenePatchSuite = suite; }
  }
};

const suite = require('../../web/lab/scenepatch.js');
const engine = suite.engine;

assert.equal(suite.id, 'scenepatch');
assert.equal(suite.tools.length, 5);
assert.deepEqual(suite.tools.map(t => t.id), ['scenepatch-1', 'scenepatch-2', 'scenepatch-3', 'scenepatch-4', 'scenepatch-5']);
assert.equal(global.registeredScenePatchSuite, suite);
assert.ok(suite.tools.every(t => typeof t.mount === 'function' && t.title && t.description));

const safeTake = engine.normalizeTake({ title: '<hostile>', steps: [{ kind: 'bad', x: 4, y: -2, frame: 'not-a-frame', label: 'x'.repeat(900) }] });
assert.equal(safeTake.steps.length, 1);
assert.equal(safeTake.steps[0].kind, 'click');
assert.equal(safeTake.steps[0].x, 1);
assert.equal(safeTake.steps[0].y, 0);
assert.equal(safeTake.steps[0].frame, '');
assert.equal(safeTake.steps[0].label.length, 500);
assert.equal(engine.normalizeTake(null).steps.length, 4);
assert.equal(engine.normalizeTake({ steps: [] }).steps.length, 4);

// 1. Screenshot redlining logic.
const box = engine.normalizeBox({ x: 0.95, y: -0.5, w: 0.2, h: 0.4 });
assert.equal(box.x, 0.95);
assert.equal(box.y, 0);
assert.ok(Math.abs(box.w - 0.05) < 1e-9);
assert.equal(box.h, 0.4);

const annotation = engine.createAnnotation(2, { x: 0.1, y: 0.1, w: 0.2, h: 0.2 }, 'Make save state obvious');
assert.equal(annotation.stepIndex, 2);
assert.equal(annotation.requirement, 'Make save state obvious');
assert.deepEqual(engine.validateAnnotation(annotation), []);
const normalizedAnnotation = engine.normalizeAnnotation({ stepIndex: -3, x: 2, y: 0.2, w: 0.4, h: 0.3, requirement: 42, acceptance: 'bad', evidence: null });
assert.equal(normalizedAnnotation.stepIndex, 0);
assert.equal(normalizedAnnotation.x, 0.995);
assert.equal(normalizedAnnotation.w, 0.005);
assert.deepEqual(normalizedAnnotation.acceptance, []);

annotation.requirement = '  ';
assert.ok(engine.validateAnnotation(annotation).some(e => e.includes('Requirement')));
assert.ok(engine.validateAnnotation(null).length > 0);
assert.ok(engine.validateAnnotation({ requirement: 'x', acceptance: ['y'], stepIndex: 0, x: 0.8, y: 0, w: 0.5, h: 0.2 }).some(e => e.includes('beyond')));
annotation.requirement = 'Restore requirement';
annotation.acceptance = [];
assert.ok(engine.validateAnnotation(annotation).some(e => e.includes('acceptance')));

annotation.acceptance = ['Visible confirmation appears'];
const brief = engine.buildAnnotatedBrief({ title: 'Demo' }, [annotation]);
assert.match(brief, /# Annotated UI change brief/);
assert.match(brief, /Restore requirement/);
assert.match(brief, /Visible confirmation appears/);
assert.match(brief, /step 3/);

// 2. Wireframer logic and safe artifact generation.
assert.deepEqual(engine.validateWireRegion({ type: 'button', text: 'Save', x: 0, y: 0, w: 0.2, h: 0.1 }), []);
assert.ok(engine.validateWireRegion({ type: 'mystery', text: 'Save', x: 0, y: 0, w: 0.2, h: 0.1 }).some(e => e.includes('Unknown')));
assert.ok(engine.validateWireRegion({ type: 'text', text: '', x: 0, y: 0, w: 0.2, h: 0.1 }).some(e => e.includes('empty')));
assert.ok(engine.validateWireRegion({ type: 'block', text: '', x: 0, y: 0, w: 0, h: 0.1 }).some(e => e.includes('no area')));

const hostile = '</script><script>alert(1)</script><img src=x onerror=alert(2)> & "quoted"';
const prototype = engine.generatePrototype('Proto <demo>', [
  { type: 'button', text: hostile, x: 0.1, y: 0.2, w: 0.3, h: 0.1 },
  { type: 'field', text: 'Email <here>', x: 0.1, y: 0.4, w: 0.3, h: 0.1 },
  { type: 'text', text: 'A&B', x: 0.5, y: 0.1, w: 0.2, h: 0.1 }
]);
assert.match(prototype, /&lt;\/script&gt;/);
assert.doesNotMatch(prototype, /<script>alert\(1\)<\/script>/);
assert.match(prototype, /prefers|Generated prototype/);
assert.match(prototype, /placeholder="Email &lt;here&gt;"/);
assert.match(prototype, /A&amp;B/);
assert.equal((prototype.match(/class="layer /g) || []).length, 3);

// 3. Motion contracts.
assert.deepEqual(engine.validateMotionBinding({ selector: '#save', kind: 'enter', duration: 200, delay: 20, easing: 'cubic-bezier(.2,.8,.2,1)' }), []);
assert.ok(engine.validateMotionBinding({ selector: '#x{}body', kind: 'enter', duration: 200, delay: 0 }).some(e => e.includes('unsafe CSS')));
assert.ok(engine.validateMotionBinding({ selector: '#x', kind: 'enter', duration: 200, delay: 0, easing: 'ease-out}*{' }).some(e => e.includes('Easing')));
assert.ok(engine.validateMotionBinding({ selector: '', kind: 'enter', duration: 200, delay: 0 }).some(e => e.includes('Selector')));
assert.ok(engine.validateMotionBinding({ selector: '#x', kind: 'spin', duration: 200, delay: 0 }).some(e => e.includes('Unsupported')));
assert.ok(engine.validateMotionBinding({ selector: '#x', kind: 'fade', duration: -1, delay: 0 }).some(e => e.includes('Duration')));
assert.ok(engine.validateMotionBinding({ selector: '#x', kind: 'fade', duration: 4000, delay: 1500 }).some(e => e.includes('five seconds')));
assert.match(engine.motionKeyframes('enter'), /opacity:0/);
assert.match(engine.motionKeyframes('unknown-kind'), /opacity/);

const motion = engine.generateMotionSpec([
  { selector: '#save', kind: 'enter', duration: 200, delay: 20, easing: 'ease-out' },
  { selector: '', kind: 'enter', duration: 200, delay: 0 }
]);
assert.match(motion.css, /@keyframes mc-motion-1/);
assert.match(motion.css, /#save\{animation:mc-motion-1 200ms ease-out 20ms both\}/);
assert.match(motion.css, /prefers-reduced-motion:reduce/);
assert.equal(motion.reducedMotionIncluded, true);
assert.equal(motion.warnings.length, 1);

// 4. Responsive contradiction detection and CSS fixes.
const constraints = [
  engine.normalizeConstraint({ label: 'navigation', x: 0, y: 0, w: 0.5, h: 0.1, minWidth: 250 }),
  engine.normalizeConstraint({ label: 'headline', x: 0.4, y: 0.02, w: 0.5, h: 0.1, minWidth: 250 }),
  engine.normalizeConstraint({ label: 'fixed rail', x: 0.9, y: 0.3, w: 0.2, h: 0.2, fixed: true })
];
const projected = engine.projectConstraints(constraints, 390);
assert.equal(projected.length, 3);
assert.equal(projected[0].w, 250);
assert.ok(projected[1].x >= 0);
assert.ok(engine.rectsOverlap({ x: 0, y: 0, right: 10, bottom: 10 }, { x: 5, y: 5, right: 12, bottom: 12 }));
assert.equal(engine.rectsOverlap({ x: 0, y: 0, right: 10, bottom: 10 }, { x: 10, y: 0, right: 20, bottom: 10 }), false);

const issues = engine.detectResponsiveIssues(constraints, [390]);
assert.ok(issues.some(i => i.type === 'overlap'));
assert.ok(issues.some(i => i.type === 'offscreen'));
assert.ok(issues.some(i => i.type === 'minimum-width'));
assert.ok(issues.every(i => i.breakpoint === 390 && i.detail));
const priorityIssues = engine.detectResponsiveIssues([
  engine.normalizeConstraint({ label: 'important', priority: 5, x: 0, y: 0, w: 0.8, h: 0.2 }),
  engine.normalizeConstraint({ label: 'secondary', priority: 1, x: 0.2, y: 0, w: 0.8, h: 0.2 })
], [800]);
assert.equal(priorityIssues[0].elements[0], 'secondary');
assert.match(priorityIssues[0].detail, /should yield to important/);

const fixes = engine.generateCssFixes(constraints, issues);
assert.match(fixes, /@media \(max-width: 390px\)/);
assert.match(fixes, /\.navigation/);
assert.match(fixes, /max-width:100%/);
const selectorFixes = engine.generateCssFixes(
  [engine.normalizeConstraint({ label: 'panel', selector: '#checkout-panel', x: 0, y: 0, w: 0.5, h: 0.2 })],
  [{ breakpoint: 390, type: 'offscreen', elements: ['panel'], detail: 'panel outside' }]
);
assert.match(selectorFixes, /#checkout-panel\{max-width:100%/);
const unsafeSelectorFixes = engine.generateCssFixes(
  [engine.normalizeConstraint({ label: 'panel', selector: '#x{}body', x: 0, y: 0, w: 0.5, h: 0.2 })],
  [{ breakpoint: 390, type: 'offscreen', elements: ['panel'], detail: 'panel outside' }]
);
assert.doesNotMatch(unsafeSelectorFixes, /#x\{\}body/);
assert.match(engine.generateCssFixes([], []), /No contradictions/);

const noIssues = engine.detectResponsiveIssues([
  engine.normalizeConstraint({ label: 'a', x: 0.05, y: 0.05, w: 0.2, h: 0.1 }),
  engine.normalizeConstraint({ label: 'b', x: 0.5, y: 0.05, w: 0.2, h: 0.1 })
], [1280]);
assert.deepEqual(noIssues, []);

// 5. Frame comparison, masks, alignment, clustering, and failure cases.
const frames = engine.syntheticFrames(96, 72);
assert.equal(frames.before.width, 96);
assert.equal(frames.before.data.length, 96 * 72 * 4);

const result = engine.compareFrames(frames.before, frames.after, { threshold: 28, dx: 0, dy: 0 });
assert.ok(result.changed > 0);
assert.ok(result.percent > 0);
assert.equal(result.width, 96);
assert.ok(result.clusters.length >= 2);
assert.ok(result.clusters[0].pixels >= result.clusters[result.clusters.length - 1].pixels);

const narrowMask = engine.compareFrames(frames.before, frames.after, {
  threshold: 28,
  masks: [{ x: 0.05, y: 0.05, w: 0.2, h: 0.2 }]
});
assert.ok(narrowMask.compared < result.compared);
assert.ok(narrowMask.changed <= narrowMask.compared);

const highThreshold = engine.compareFrames(frames.before, frames.after, { threshold: 255 });
assert.equal(highThreshold.changed, 0);
assert.equal(highThreshold.percent, 0);
assert.deepEqual(highThreshold.clusters, []);

assert.throws(() => engine.compareFrames(frames.before, engine.makeFrame(10, 10, [0, 0, 0])), /matching dimensions/);
assert.throws(() => engine.compareFrames({ width: 2, height: 2, data: [0] }, { width: 2, height: 2, data: [0] }), /pixel data/);
assert.throws(() => engine.compareFrames({ width: 501, height: 500, data: [] }, { width: 501, height: 500, data: [] }), /too large/);
assert.throws(() => engine.makeFrame(501, 500, [0, 0, 0]), /too large/);

const cropped = engine.cropFrame(frames.before, 12, 12, 10, 8);
assert.equal(cropped.width, 10);
assert.equal(cropped.height, 8);
assert.equal(cropped.data.length, 10 * 8 * 4);
assert.equal(cropped.data[0], 118);
assert.throws(() => engine.cropFrame(null, 0, 0, 1, 1), /pixel data/);

const resized = engine.resizeFrameNearest(frames.before, 48, 36);
assert.equal(resized.width, 48);
assert.equal(resized.height, 36);
assert.equal(resized.data.length, 48 * 36 * 4);
assert.equal(resized.data[3], 255);
assert.throws(() => engine.resizeFrameNearest(frames.before, 501, 500), /oversized/);

const identical = engine.compareFrames(frames.before, frames.before, { threshold: 28 });
assert.equal(identical.changed, 0);
const alignment = engine.estimateAlignment(frames.before, frames.before, 2);
assert.equal(alignment.dx, 0);
assert.equal(alignment.dy, 0);
assert.equal(alignment.score, 0);
assert.equal(alignment.searched, 25);
assert.throws(() => engine.estimateAlignment(frames.before, resized, 2), /matching dimensions/);

const report = engine.comparisonReport(result);
assert.match(report, /# Region comparison report/);
assert.match(report, /Changed pixels/);
assert.match(report, /% of changed pixels/);
assert.match(report, /Action: inspect the largest cluster/);

// Shared utilities and engine shape.
assert.equal(typeof engine.clusterDiffs, 'function');
assert.equal(typeof engine.paintRect, 'function');
assert.equal(typeof engine.generatePrototype, 'function');
assert.equal(typeof engine.generateMotionSpec, 'function');
assert.equal(typeof engine.generateCssFixes, 'function');

console.log('All scenepatch logic tests passed.');

