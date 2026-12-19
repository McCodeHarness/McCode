(function () {
  'use strict';

  var BOX_COLORS = ['#ff6b8a', '#f7b955', '#62d2a2', '#7aa7ff', '#c792ea'];

  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function finite(v, fallback) { return Number.isFinite(Number(v)) ? Number(v) : fallback; }
  function pct(v) { return Math.round(v * 1000) / 10; }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (ch) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
    });
  }
  function clipText(s, max) { var text = String(s == null ? '' : s); return text.length > max ? text.slice(0, max - 1) + '…' : text; }
  function isCapturedFrame(frame) { return typeof frame === 'string' && frame.indexOf('data:image/jpeg;base64,') === 0; }
  function uid(prefix) { return prefix + '-' + Math.random().toString(36).slice(2, 9); }
  function stepLabel(step, index) { return (index + 1) + '. ' + (step.label || step.kind || 'step'); }

  function normalizeBox(box) {
    var x = clamp(finite(box && box.x, 0), 0, 1);
    var y = clamp(finite(box && box.y, 0), 0, 1);
    var w = clamp(finite(box && box.w, 0.1), 0.005, 1);
    var h = clamp(finite(box && box.h, 0.1), 0.005, 1);
    if (x + w > 1) w = 1 - x;
    if (y + h > 1) h = 1 - y;
    if (w < 0.005) { w = 0.005; x = 1 - w; }
    if (h < 0.005) { h = 0.005; y = 1 - h; }
    return { x: x, y: y, w: w, h: h };
  }

  function createAnnotation(stepIndex, box, requirement) {
    var b = normalizeBox(box || {});
    return {
      id: uid('note'), stepIndex: Math.max(0, stepIndex | 0), x: b.x, y: b.y, w: b.w, h: b.h,
      requirement: String(requirement || 'Describe the required visible change'),
      acceptance: ['The changed element is visible at this location'],
      evidence: ''
    };
  }

  function normalizeAnnotation(annotation) {
    var a = annotation && typeof annotation === 'object' ? annotation : {};
    var b = normalizeBox(a);
    return {
      id: typeof a.id === 'string' && a.id ? a.id.slice(0, 80) : uid('note'),
      stepIndex: Math.max(0, Math.floor(finite(a.stepIndex, 0))), x: b.x, y: b.y, w: b.w, h: b.h,
      requirement: clipText(a.requirement || '', 2000),
      acceptance: (Array.isArray(a.acceptance) ? a.acceptance : []).map(function (c) { return clipText(c, 500); }).filter(Boolean).slice(0, 10),
      evidence: clipText(a.evidence || '', 800)
    };
  }

  function validateAnnotation(annotation) {
    var errors = [];
    if (!annotation || typeof annotation !== 'object') return ['Annotation is missing'];
    if (!String(annotation.requirement || '').trim()) errors.push('Requirement is empty');
    if (!Array.isArray(annotation.acceptance) || !annotation.acceptance.length) errors.push('At least one acceptance criterion is required');
    if (annotation.stepIndex < 0) errors.push('Step index cannot be negative');
    ['x', 'y', 'w', 'h'].forEach(function (k) {
      if (!Number.isFinite(Number(annotation[k]))) errors.push(k + ' must be numeric');
    });
    if (Number(annotation.w) <= 0 || Number(annotation.h) <= 0) errors.push('Box must have positive size');
    ['x', 'y', 'w', 'h'].forEach(function (k) {
      if (Number.isFinite(Number(annotation[k])) && (Number(annotation[k]) < 0 || Number(annotation[k]) > 1)) errors.push(k + ' must be normalized between 0 and 1');
    });
    if (Number(annotation.x) + Number(annotation.w) > 1.001 || Number(annotation.y) + Number(annotation.h) > 1.001) errors.push('Box extends beyond the screenshot');
    return errors;
  }

  function buildAnnotatedBrief(take, annotations) {
    var lines = ['# Annotated UI change brief', '', 'Source: ' + ((take && take.title) || 'manual example'), ''];
    (annotations || []).filter(function (a) { return a && typeof a === 'object'; }).slice(0, 100).forEach(function (a, i) {
      var errs = validateAnnotation(a);
      lines.push('## R' + (i + 1) + ' — step ' + (a.stepIndex + 1));
      lines.push('Requirement: ' + clipText(a.requirement, 2000));
      lines.push('Evidence: ' + clipText(a.evidence || 'No evidence note supplied', 800));
      lines.push('Region: x ' + pct(a.x) + '%, y ' + pct(a.y) + '%, width ' + pct(a.w) + '%, height ' + pct(a.h) + '%');
      lines.push('Acceptance criteria:');
      (Array.isArray(a.acceptance) ? a.acceptance : []).slice(0, 20).forEach(function (c) { lines.push('- ' + clipText(c, 500)); });
      if (errs.length) lines.push('Blocking issues: ' + errs.join('; '));
      lines.push('');
    });
    return lines.join('\n');
  }

  function validateWireRegion(region) {
    var errors = [];
    if (!region) return ['Region missing'];
    if (!/^(button|text|field|block)$/.test(region.type)) errors.push('Unknown layer type');
    if (!String(region.text || '').trim() && region.type !== 'block') errors.push('Layer text/content is empty');
    if (!Number.isFinite(Number(region.w)) || !Number.isFinite(Number(region.h)) || Number(region.w) <= 0 || Number(region.h) <= 0) errors.push('Region has no area');
    return errors;
  }

  function generatePrototype(title, regions) {
    var items = [];
    (regions || []).slice(0, 200).forEach(function (r, i) {
      var b = normalizeBox(r);
      var style = 'left:' + pct(b.x) + '%;top:' + pct(b.y) + '%;width:' + pct(b.w) + '%;height:' + pct(b.h) + '%;';
      var cls = 'layer layer-' + esc(r.type || 'block');
      var content = clipText(r.text || (r.type === 'button' ? 'Button' : r.type === 'field' ? 'Input' : ''), 500);
      if (r.type === 'button') {
        items.push('<button class="' + cls + '" style="' + style + '">' + esc(content) + '</button>');
      } else if (r.type === 'field') {
        items.push('<input class="' + cls + '" style="' + style + '" placeholder="' + esc(content) + '" aria-label="' + esc(content) + '">');
      } else {
        items.push('<div class="' + cls + '" style="' + style + '">' + esc(content) + '</div>');
      }
    });
    return '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' +
      esc(title || 'Prototype') + '</title><style>body{margin:0;background:#170f1d;color:#f4edf7;font-family:Inter,Segoe UI,sans-serif}.stage{position:relative;width:100vw;height:100vh;overflow:hidden;background:linear-gradient(145deg,#211429,#120b18)}.layer{position:absolute;box-sizing:border-box;border:1px solid #8e5aa8;border-radius:8px;padding:.45em;background:rgba(90,45,110,.45);color:#fff;overflow:hidden}.layer-button{background:#8f3f78;font:inherit;cursor:pointer}.layer-field{background:#24162e;color:#fff}.layer-text{border-color:transparent;background:transparent}.layer:focus{outline:3px solid #f3b5ff}</style></head><body><main class="stage" aria-label="Generated prototype">' +
      items.join('\n') + '</main><script>document.querySelectorAll("button").forEach(function(b){b.addEventListener("click",function(){var label=b.textContent;b.textContent="Clicked";setTimeout(function(){b.textContent=label},700)})});<\/script></body></html>';
  }

  function validateMotionBinding(binding) {
    var errors = [];
    if (!binding) return ['Binding missing'];
    if (!String(binding.selector || '').trim()) errors.push('Selector is required');
    if (String(binding.selector || '').length > 200) errors.push('Selector is too long');
    if (/[{};<>]/.test(String(binding.selector || ''))) errors.push('Selector contains unsafe CSS punctuation');
    if (binding.easing != null && String(binding.easing).length > 100) errors.push('Easing is too long');
    if (binding.easing != null && !/^[a-zA-Z0-9(),.\s-]+$/.test(String(binding.easing))) errors.push('Easing contains unsafe characters');
    if (!/^(enter|exit|emphasize|move|fade|slide)$/.test(binding.kind)) errors.push('Unsupported transition kind');
    if (!Number.isFinite(Number(binding.duration)) || Number(binding.duration) < 0) errors.push('Duration must be a non-negative number');
    if (!Number.isFinite(Number(binding.delay)) || Number(binding.delay) < 0) errors.push('Delay must be a non-negative number');
    if (Number(binding.duration) + Number(binding.delay) > 5000) errors.push('Combined delay and duration exceeds five seconds');
    return errors;
  }

  function motionKeyframes(kind) {
    var frames = {
      enter: 'from{opacity:0;transform:translateY(12px) scale(.97)}to{opacity:1;transform:none}',
      exit: 'from{opacity:1;transform:none}to{opacity:0;transform:translateY(10px) scale(.98)}',
      emphasize: '0%{transform:scale(1)}45%{transform:scale(1.045)}100%{transform:scale(1)}',
      move: 'from{transform:translateX(-16px)}to{transform:none}',
      fade: 'from{opacity:0}to{opacity:1}',
      slide: 'from{transform:translateX(-100%)}to{transform:none}'
    };
    return frames[kind] || frames.fade;
  }

  function generateMotionSpec(bindings) {
    var css = [], warnings = [];
    (bindings || []).slice(0, 100).forEach(function (b, i) {
      var errs = validateMotionBinding(b);
      if (errs.length) { warnings.push('Binding ' + (i + 1) + ': ' + errs.join('; ')); return; }
      var name = 'mc-motion-' + (i + 1);
      css.push('@keyframes ' + name + '{' + motionKeyframes(b.kind) + '}');
      css.push((b.selector || '.missing') + '{animation:' + name + ' ' + b.duration + 'ms ' + (b.easing || 'ease-out') + ' ' + b.delay + 'ms both}');
    });
    css.push('@media (prefers-reduced-motion:reduce){*{animation-duration:.01ms!important;animation-delay:0ms!important;transition-duration:.01ms!important}}');
    return { css: css.join('\n'), warnings: warnings, reducedMotionIncluded: true };
  }

  function normalizeConstraint(c) {
    c = c || {};
    return {
      id: c.id || uid('constraint'), label: String(c.label || 'element'), selector: String(c.selector || ''), x: clamp(finite(c.x, 0), 0, 1), y: clamp(finite(c.y, 0), 0, 1),
      w: clamp(finite(c.w, 0.1), 0.001, 1), h: clamp(finite(c.h, 0.1), 0.001, 1),
      minWidth: Math.max(0, finite(c.minWidth, 0)), priority: clamp(finite(c.priority, 1), 1, 5), fixed: Boolean(c.fixed)
    };
  }

  function projectConstraints(constraints, breakpoint) {
    var width = Math.max(1, finite(breakpoint, 1280));
    return (constraints || []).slice(0, 100).map(function (item) {
      var c = normalizeConstraint(item);
      var px = { x: c.x * width, y: c.y * 800, w: c.w * width, h: c.h * 800 };
      if (c.minWidth && px.w < c.minWidth) px.w = c.minWidth;
      if (px.x + px.w > width && !c.fixed) px.x = Math.max(0, width - px.w);
      return { source: c, x: px.x, y: px.y, w: px.w, h: px.h, right: px.x + px.w, bottom: px.y + px.h, breakpoint: width };
    });
  }

  function rectsOverlap(a, b) {
    return a.x < b.right && a.right > b.x && a.y < b.bottom && a.bottom > b.y;
  }

  function detectResponsiveIssues(constraints, breakpoints) {
    var bps = (breakpoints && breakpoints.length ? breakpoints : [1280, 768, 390]).slice(0, 8);
    var report = [];
    bps.forEach(function (rawBp) {
      var bp = Math.max(1, finite(rawBp, 1280));
      var projected = projectConstraints(constraints, bp);
      projected.forEach(function (p) {
        if (p.right > bp + 0.5 || p.x < -0.5) report.push({ breakpoint: bp, type: 'offscreen', elements: [p.source.label], detail: p.source.label + ' extends horizontally outside viewport' });
        if (p.source.minWidth && p.source.w * bp < p.source.minWidth) report.push({ breakpoint: bp, type: 'minimum-width', elements: [p.source.label], detail: p.source.label + ' falls below its minimum width' });
      });
      for (var i = 0; i < projected.length; i++) for (var j = i + 1; j < projected.length; j++) {
        var a = projected[i], b = projected[j];
        if (rectsOverlap(a, b)) {
          var area = Math.max(0, Math.min(a.right, b.right) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.y, b.y));
          var lower = a.source.priority <= b.source.priority ? a.source : b.source;
          var higher = lower === a.source ? b.source : a.source;
          report.push({ breakpoint: bp, type: 'overlap', elements: [lower.label, higher.label], area: Math.round(area), detail: lower.label + ' should yield to ' + higher.label + '; overlap is approximately ' + Math.round(area) + ' px²' });
        }
      }
    });
    return report;
  }

  function generateCssFixes(constraints, issues) {
    var lines = ['/* Heuristic responsive fixes: verify selectors and visually validate before shipping. */'];
    var grouped = {};
    var byLabel = {};
    (constraints || []).slice(0, 100).forEach(function (c) { if (c && c.label) byLabel[String(c.label)] = c; });
    function selectorFor(name) {
      var slug = String(name).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'element';
      var explicit = byLabel[String(name)] && String(byLabel[String(name)].selector || '').trim();
      if (explicit && !/[{};<>]/.test(explicit) && explicit.length < 160) return explicit;
      return '.' + slug;
    }
    (issues || []).slice(0, 100).forEach(function (issue) {
      var bp = Math.round(finite(issue.breakpoint, 0));
      if (!bp) return;
      if (!grouped[bp]) grouped[bp] = {};
      var elements = Array.isArray(issue.elements) ? issue.elements : [];
      (issue.type === 'overlap' ? elements.slice(0, 1) : elements).forEach(function (name) {
        var selector = selectorFor(name);
        var rule;
        if (issue.type === 'overlap') rule = '  ' + selector + '{position:static;width:100%;margin-block-end:12px}';
        else if (issue.type === 'offscreen') rule = '  ' + selector + '{max-width:100%;inset-inline-start:0;box-sizing:border-box}';
        else rule = '  ' + selector + '{min-inline-size:0;flex-wrap:wrap}';
        grouped[bp][rule] = true;
      });
    });
    Object.keys(grouped).sort(function (a, b) { return Number(b) - Number(a); }).forEach(function (bp) {
      lines.push('@media (max-width: ' + bp + 'px){');
      Object.keys(grouped[bp]).forEach(function (rule) { lines.push(rule); });
      lines.push('}');
    });
    if (!issues || !issues.length) lines.push('/* No contradictions detected in tested breakpoints. */');
    return lines.join('\n');
  }

  function makeFrame(width, height, fill) {
    width = Math.round(finite(width, NaN)); height = Math.round(finite(height, NaN)); fill = fill || [0, 0, 0, 255];
    if (!Number.isInteger(width) || !Number.isInteger(height) || width < 1 || height < 1 || width * height > 250000) throw new Error('Frame dimensions are invalid or too large');
    var data = new Array(width * height * 4);
    for (var i = 0; i < width * height; i++) {
      data[i * 4] = fill[0]; data[i * 4 + 1] = fill[1]; data[i * 4 + 2] = fill[2]; data[i * 4 + 3] = fill.length > 3 ? fill[3] : 255;
    }
    return { width: width, height: height, data: data };
  }

  function paintRect(frame, x, y, w, h, color) {
    for (var yy = Math.max(0, y); yy < Math.min(frame.height, y + h); yy++) {
      for (var xx = Math.max(0, x); xx < Math.min(frame.width, x + w); xx++) {
        var p = (yy * frame.width + xx) * 4;
        frame.data[p] = color[0]; frame.data[p + 1] = color[1]; frame.data[p + 2] = color[2]; frame.data[p + 3] = color.length > 3 ? color[3] : 255;
      }
    }
    return frame;
  }

  function syntheticFrames(width, height) {
    width = width || 96; height = height || 72;
    var before = makeFrame(width, height, [31, 18, 40, 255]);
    var after = makeFrame(width, height, [31, 18, 40, 255]);
    paintRect(before, 12, 12, 30, 16, [118, 68, 145]); paintRect(after, 12, 12, 30, 16, [118, 68, 145]);
    paintRect(before, 54, 15, 28, 20, [72, 42, 92]); paintRect(after, 58, 15, 28, 20, [214, 100, 130]);
    paintRect(before, 15, 45, 68, 10, [96, 75, 112]); paintRect(after, 15, 47, 68, 10, [96, 75, 112]);
    return { before: before, after: after };
  }

  function maskContains(x, y, width, height, masks) {
    if (!masks || !masks.length) return true;
    return masks.some(function (m) {
      var b = normalizeBox(m);
      return x >= b.x * width && x < (b.x + b.w) * width && y >= b.y * height && y < (b.y + b.h) * height;
    });
  }

  function compareFrames(before, after, options) {
    options = options || {};
    if (!before || !after || before.width !== after.width || before.height !== after.height) throw new Error('Frames must have matching dimensions');
    var width = before.width, height = before.height;
    var totalPixels = width * height;
    if (!Number.isInteger(width) || !Number.isInteger(height) || width < 1 || height < 1) throw new Error('Frame dimensions must be positive integers');
    if (totalPixels > 250000) throw new Error('Frames are too large for this lightweight comparison; crop or downscale first');
    if (!before.data || !after.data || before.data.length !== totalPixels * 4 || after.data.length !== totalPixels * 4) throw new Error('Frame pixel data does not match dimensions');
    var threshold = clamp(finite(options.threshold, 28), 1, 255);
    var dx = clamp(Math.round(finite(options.dx, 0)), -30, 30);
    var dy = clamp(Math.round(finite(options.dy, 0)), -30, 30);
    var diff = new Array(totalPixels);
    var changed = 0, compared = 0;
    var masks = Array.isArray(options.masks) ? options.masks.slice(0, 20) : [];
    for (var y = 0; y < height; y++) for (var x = 0; x < width; x++) {
      var i = y * width + x;
      if (!maskContains(x, y, width, height, masks)) { diff[i] = 0; continue; }
      var sx = clamp(x + dx, 0, width - 1), sy = clamp(y + dy, 0, height - 1);
      var ai = (sy * width + sx) * 4, bi = i * 4;
      var delta = Math.max(Math.abs(before.data[bi] - after.data[ai]), Math.abs(before.data[bi + 1] - after.data[ai + 1]), Math.abs(before.data[bi + 2] - after.data[ai + 2]));
      compared++;
      if (delta >= threshold) { diff[i] = delta; changed++; } else diff[i] = 0;
    }
    var clusters = clusterDiffs(diff, width, height, Math.max(4, Math.floor(totalPixels / 500)));
    return { width: width, height: height, diff: diff, changed: changed, compared: compared, percent: compared ? changed / compared * 100 : 0, clusters: clusters, threshold: threshold, dx: dx, dy: dy };
  }

  function cropFrame(frame, x, y, width, height) {
    if (!frame || !frame.data) throw new Error('Frame pixel data is missing');
    x = clamp(Math.round(finite(x, 0)), 0, frame.width - 1); y = clamp(Math.round(finite(y, 0)), 0, frame.height - 1);
    width = clamp(Math.round(finite(width, frame.width)), 1, frame.width - x); height = clamp(Math.round(finite(height, frame.height)), 1, frame.height - y);
    var data = new Array(width * height * 4);
    for (var yy = 0; yy < height; yy++) for (var xx = 0; xx < width; xx++) {
      var from = ((y + yy) * frame.width + x + xx) * 4, to = (yy * width + xx) * 4;
      data[to] = frame.data[from]; data[to + 1] = frame.data[from + 1]; data[to + 2] = frame.data[from + 2]; data[to + 3] = frame.data[from + 3];
    }
    return { width: width, height: height, data: data };
  }

  function resizeFrameNearest(frame, width, height) {
    width = Math.round(finite(width, NaN)); height = Math.round(finite(height, NaN));
    if (!frame || !frame.data || !Number.isInteger(frame.width) || !Number.isInteger(frame.height) || frame.width < 1 || frame.height < 1 || frame.data.length !== frame.width * frame.height * 4 || !Number.isInteger(width) || !Number.isInteger(height) || width < 1 || height < 1 || width * height > 250000) throw new Error('Invalid or oversized frame resize request');
    var data = new Array(width * height * 4);
    for (var y = 0; y < height; y++) for (var x = 0; x < width; x++) {
      var sx = Math.min(frame.width - 1, Math.floor(x * frame.width / width));
      var sy = Math.min(frame.height - 1, Math.floor(y * frame.height / height));
      var from = (sy * frame.width + sx) * 4, to = (y * width + x) * 4;
      data[to] = frame.data[from]; data[to + 1] = frame.data[from + 1]; data[to + 2] = frame.data[from + 2]; data[to + 3] = frame.data[from + 3];
    }
    return { width: width, height: height, data: data };
  }

  function estimateAlignment(before, after, radius) {
    if (!before || !after || before.width !== after.width || before.height !== after.height) throw new Error('Frames must have matching dimensions');
    var width = before.width, height = before.height, total = width * height;
    if (!Number.isInteger(width) || !Number.isInteger(height) || width < 1 || height < 1) throw new Error('Frame dimensions must be positive integers');
    if (total > 250000) throw new Error('Frames are too large for lightweight alignment');
    if (!before.data || !after.data || before.data.length !== total * 4 || after.data.length !== total * 4) throw new Error('Frame pixel data does not match dimensions');
    radius = clamp(Math.round(finite(radius, 5)), 1, 10);
    var stride = Math.max(1, Math.floor(Math.sqrt(total / 8000)));
    var best = { dx: 0, dy: 0, score: Infinity, searched: 0 };
    var searched = 0;
    for (var dy = -radius; dy <= radius; dy++) for (var dx = -radius; dx <= radius; dx++) {
      var sum = 0, count = 0;
      for (var y = 0; y < height; y += stride) for (var x = 0; x < width; x += stride) {
        var sx = clamp(x + dx, 0, width - 1), sy = clamp(y + dy, 0, height - 1);
        var a = (y * width + x) * 4, b = (sy * width + sx) * 4;
        sum += Math.abs(before.data[a] - after.data[b]) + Math.abs(before.data[a + 1] - after.data[b + 1]) + Math.abs(before.data[a + 2] - after.data[b + 2]);
        count++;
      }
      var score = count ? sum / count : Infinity;
      searched++;
      if (score < best.score) best = { dx: dx, dy: dy, score: score, searched: searched };
    }
    best.searched = searched;
    return best;
  }

  function clusterDiffs(diff, width, height, minSize) {
    var seen = new Array(diff.length).fill(false), out = [];
    function key(x, y) { return y * width + x; }
    for (var y = 0; y < height; y++) for (var x = 0; x < width; x++) {
      var start = key(x, y);
      if (!diff[start] || seen[start]) continue;
      var q = [[x, y]], count = 0, minX = x, maxX = x, minY = y, maxY = y;
      seen[start] = true;
      while (q.length) {
        var pnt = q.pop(), px = pnt[0], py = pnt[1];
        count++; minX = Math.min(minX, px); maxX = Math.max(maxX, px); minY = Math.min(minY, py); maxY = Math.max(maxY, py);
        [[1, 0], [-1, 0], [0, 1], [0, -1]].forEach(function (d) {
          var nx = px + d[0], ny = py + d[1];
          if (nx < 0 || ny < 0 || nx >= width || ny >= height) return;
          var k = key(nx, ny);
          if (diff[k] && !seen[k]) { seen[k] = true; q.push([nx, ny]); }
        });
      }
      if (count >= minSize) out.push({ x: minX, y: minY, w: maxX - minX + 1, h: maxY - minY + 1, pixels: count });
    }
    return out.sort(function (a, b) { return b.pixels - a.pixels; }).slice(0, 25);
  }

  function comparisonReport(result) {
    var lines = ['# Region comparison report', '', 'Changed pixels: ' + result.changed + ' of ' + result.compared + ' compared (' + result.percent.toFixed(2) + '%)', 'Threshold: ' + result.threshold + ', alignment offset: ' + result.dx + ',' + result.dy, '', '## Changed clusters'];
    if (!result.clusters.length) lines.push('No meaningful clusters detected. Lower the threshold or verify masks/alignment.');
    result.clusters.forEach(function (c, i) {
      var share = result.changed ? c.pixels / result.changed * 100 : 0;
      lines.push((i + 1) + '. ' + c.pixels + ' pixels (' + share.toFixed(1) + '% of changed pixels) at x ' + c.x + ', y ' + c.y + ', size ' + c.w + '×' + c.h);
    });
    lines.push('', 'Action: inspect the largest cluster first, then adjust alignment if edges dominate the result.');
    return lines.join('\n');
  }

  function h(tag, cls, text) {
    var el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    return el;
  }
  function btn(text, cls, fn) {
    var b = h('button', cls || '', text); b.type = 'button';
    b.addEventListener('click', fn); return b;
  }
  function field(labelText, input) {
    var label = h('label', 'stack');
    label.append(h('span', 'muted', labelText), input);
    return label;
  }
  function input(value, type) {
    var i = document.createElement('input'); if (type) i.type = type; i.maxLength = 2000; i.value = value == null ? '' : value; return i;
  }
  function textarea(value) { var t = document.createElement('textarea'); t.rows = 4; t.maxLength = 5000; t.value = value || ''; return t; }
  function note(ctx, msg) { if (ctx && ctx.note) ctx.note(msg); }
  function sampleTake() {
    return {
      id: 'example-demo', title: 'Example checkout settings walkthrough', url: 'https://example.test/settings',
      steps: [
        { id: 's1', kind: 'navigate', label: 'Open settings', selector: 'body', path: '/settings', value: '', time: 0, x: 0.5, y: 0.5, expected: 'Settings' },
        { id: 's2', kind: 'click', label: 'Open billing panel', selector: '#billing-tab', path: '/settings', value: '', time: 900, x: 0.24, y: 0.18, expected: 'Billing' },
        { id: 's3', kind: 'fill', label: 'Enter invoice email', selector: '#invoice-email', path: '/settings', value: 'person@example.com', time: 1800, x: 0.48, y: 0.42, expected: 'Save' },
        { id: 's4', kind: 'click', label: 'Save preferences', selector: '#save', path: '/settings', value: '', time: 2600, x: 0.76, y: 0.77, expected: 'Saved' }
      ]
    };
  }
  function normalizeTake(take) {
    var fallback = sampleTake();
    var source = take && typeof take === 'object' ? take : fallback;
    var rawSteps = Array.isArray(source.steps) && source.steps.length ? source.steps : fallback.steps;
    return {
      id: clipText(source.id || fallback.id, 80),
      title: clipText(source.title || fallback.title, 200),
      url: clipText(source.url || '', 500),
      steps: rawSteps.slice(0, 100).map(function (raw, index) {
        var s = raw && typeof raw === 'object' ? raw : {};
        return {
          id: clipText(s.id || 'step-' + (index + 1), 80),
          kind: /^(click|fill|select|check|navigate|assert)$/.test(s.kind) ? s.kind : 'click',
          label: clipText(s.label || s.kind || 'Step ' + (index + 1), 500),
          selector: clipText(s.selector || '', 300),
          path: clipText(s.path || '', 500),
          value: clipText(s.value || '', 1000),
          time: Math.max(0, finite(s.time, 0)),
          x: clamp(finite(s.x, 0.5), 0, 1),
          y: clamp(finite(s.y, 0.5), 0, 1),
          frame: isCapturedFrame(s.frame) && s.frame.length < 2000000 ? s.frame : '',
          expected: clipText(s.expected || '', 500)
        };
      })
    };
  }
  function getTake(ctx) { return normalizeTake(ctx && ctx.take); }
  function downloadJson(ctx, filename, value) { ctx.download(filename, JSON.stringify(value, null, 2)); }

  function mountRedline(root, ctx) {
    var take = getTake(ctx);
    var storedAnnotations = ctx.load('redline-annotations', null);
    var annotations = Array.isArray(storedAnnotations) ? storedAnnotations.filter(function (a) { return a && typeof a === 'object'; }).slice(0, 100).map(normalizeAnnotation) : [];
    var selectedStep = 0, draftBox = null;
    root.className = 'stack';
    var bar = h('div', 'row');
    var select = document.createElement('select');
    take.steps.forEach(function (s, i) { var o = document.createElement('option'); o.value = String(i); o.textContent = stepLabel(s, i); select.append(o); });
    var exportBtn = btn('Export bot-ready brief', 'primary', function () {
      if (!annotations.length) { note(ctx, 'Draw or load at least one requirement before exporting'); return; }
      var bad = annotations.reduce(function (n, a) { return n + validateAnnotation(a).length; }, 0);
      if (bad) note(ctx, bad + ' validation issue(s); export includes them as blocking notes');
      ctx.download('scenepatch-annotated-brief.md', buildAnnotatedBrief(take, annotations));
      downloadJson(ctx, 'scenepatch-annotations.json', { source: { id: take.id, title: take.title, url: take.url }, annotations: annotations });
    });
    var example = btn('Load example marks', '', function () {
      annotations = [createAnnotation(1, { x: .16, y: .11, w: .2, h: .1 }, 'Billing tab must remain visibly selected after opening'), createAnnotation(3, { x: .67, y: .69, w: .2, h: .13 }, 'Save button needs a clearer loading and success state')];
      annotations[0].acceptance = ['Selected state has at least 3:1 contrast', 'Focus is visible when activated by keyboard']; annotations[0].evidence = 'Demonstrated click at normalized position 0.24, 0.18';
      annotations[1].acceptance = ['Button disables while saving', 'Success text appears within one second']; annotations[1].evidence = 'Demonstrated click at normalized position 0.76, 0.77';
      draw(); renderList();
    });
    var clear = btn('Clear marks', '', function () { annotations = []; draftBox = null; draw(); renderList(); });
    bar.append(select, example, clear, exportBtn);
    var canvas = document.createElement('canvas'); canvas.width = 900; canvas.height = 560; canvas.style.maxWidth = '100%';
    canvas.style.border = '1px solid #6e447d'; canvas.style.borderRadius = '10px'; canvas.style.cursor = 'crosshair';
    var list = h('div', 'stack');
    root.append(bar, canvas, h('p', 'muted', 'Drag on the storyboard to create a requirement region. Coordinates are normalized so implementation is independent of screenshot scale.'), list);

    var frameCache = {};
    function frameImage(step) {
      if (!isCapturedFrame(step.frame) || typeof Image === 'undefined') return null;
      if (!frameCache[step.id]) {
        var img = new Image();
        frameCache[step.id] = { image: img, ready: false };
        img.onload = function () { frameCache[step.id].ready = true; if (!ctx.alive || ctx.alive()) draw(); };
        img.src = step.frame;
      }
      return frameCache[step.id];
    }

    function drawScene(step) {
      var c = canvas.getContext('2d');
      var grad = c.createLinearGradient(0, 0, 900, 560); grad.addColorStop(0, '#24142e'); grad.addColorStop(1, '#120a18'); c.fillStyle = grad; c.fillRect(0, 0, 900, 560);
      var captured = frameImage(step);
      if (captured && captured.ready) {
        c.drawImage(captured.image, 0, 0, 900, 560);
        c.fillStyle = 'rgba(18,10,24,.22)'; c.fillRect(0, 0, 900, 560);
      }
      if (!(captured && captured.ready)) {
        c.fillStyle = '#3a2348'; c.fillRect(45, 55, 810, 70); c.fillStyle = '#66407a'; c.fillRect(75, 78, 180, 24);
        c.fillStyle = '#2d1a38'; c.fillRect(70, 165, 460, 280); c.fillStyle = '#422852'; c.fillRect(560, 165, 270, 280);
        c.fillStyle = '#9d67b5'; c.fillRect(100, 195, 210, 28); c.fillStyle = '#513263'; c.fillRect(100, 250, 360, 34); c.fillRect(100, 305, 360, 34);
        c.fillStyle = '#a64f83'; c.fillRect(620, 355, 150, 48); c.fillStyle = '#d9c7e2'; c.font = '16px sans-serif'; c.fillText(step.expected || 'Captured UI evidence', 610, 485);
      }
      c.fillStyle = '#cdb6d8'; c.font = '18px sans-serif'; c.fillText(step.label || 'Storyboard', 55, 34);
    }
    function drawBox(b, color, label, dashed) {
      var c = canvas.getContext('2d'); c.save(); c.strokeStyle = color; c.lineWidth = 3; if (dashed) c.setLineDash([6, 5]);
      c.strokeRect(b.x * 900, b.y * 560, b.w * 900, b.h * 560); c.fillStyle = color; c.font = 'bold 13px sans-serif'; c.fillText(label, b.x * 900 + 4, Math.max(14, b.y * 560 - 5)); c.restore();
    }
    function draw() {
      var step = take.steps[selectedStep] || take.steps[0] || {};
      drawScene(step);
      annotations.forEach(function (a, i) { if (a.stepIndex === selectedStep) drawBox(a, BOX_COLORS[i % BOX_COLORS.length], 'R' + (i + 1), false); });
      if (draftBox) drawBox(draftBox, '#ffffff', 'new', true);
    }
    function point(ev) { var r = canvas.getBoundingClientRect(); return { x: clamp((ev.clientX - r.left) / r.width, 0, 1), y: clamp((ev.clientY - r.top) / r.height, 0, 1) }; }
    canvas.addEventListener('pointerdown', function (ev) { var p = point(ev); draftBox = { x: p.x, y: p.y, w: 0.01, h: 0.01, ax: p.x, ay: p.y }; canvas.setPointerCapture(ev.pointerId); });
    canvas.addEventListener('pointermove', function (ev) {
      if (!draftBox) return; var p = point(ev);
      draftBox.x = Math.min(draftBox.ax, p.x); draftBox.y = Math.min(draftBox.ay, p.y);
      draftBox.w = Math.max(.005, Math.abs(p.x - draftBox.ax)); draftBox.h = Math.max(.005, Math.abs(p.y - draftBox.ay)); draw();
    });
    canvas.addEventListener('pointerup', function () {
      if (!draftBox) return;
      var b = normalizeBox(draftBox);
      if (b.w > .015 && b.h > .015) {
        if (annotations.length >= 100) { note(ctx, 'Redlining is capped at 100 requirements'); draftBox = null; draw(); return; }
        var created = createAnnotation(selectedStep, b, '');
        var step = take.steps[selectedStep] || {};
        created.evidence = (step.kind || 'step') + ' at normalized position ' + pct(finite(step.x, 0)) + '%, ' + pct(finite(step.y, 0)) + '%' + (step.selector ? ' on ' + step.selector : '');
        annotations.push(created); renderList();
      }
      draftBox = null; draw();
    });
    select.addEventListener('change', function () { selectedStep = Number(select.value); draw(); renderList(true); });
    function persistAnnotations() { ctx.save('redline-annotations', annotations.slice(0, 100)); }
    function renderList(skipSave) {
      list.textContent = '';
      var relevant = annotations.map(function (a, i) { return { a: a, i: i }; }).filter(function (x) { return x.a.stepIndex === selectedStep; });
      if (!relevant.length) list.append(h('p', 'muted', 'No requirements on this step yet. Drag a box above.'));
      relevant.forEach(function (x) {
        var a = x.a, card = h('div', 'card stack');
        card.append(h('strong', '', 'R' + (x.i + 1) + ' requirement'));
        var req = textarea(a.requirement); req.addEventListener('input', function () { a.requirement = req.value; persistAnnotations(); });
        var crit = textarea((a.acceptance || []).join('\n')); crit.addEventListener('input', function () { a.acceptance = crit.value.split('\n').map(function (s) { return s.trim(); }).filter(Boolean).slice(0, 10); persistAnnotations(); });
        var evi = input(a.evidence); evi.placeholder = 'Evidence from demonstration'; evi.addEventListener('input', function () { a.evidence = evi.value; persistAnnotations(); });
        var status = h('p', 'muted', '');
        function refreshValidation() {
          var currentErrors = validateAnnotation(a);
          status.className = currentErrors.length ? 'bad' : 'good';
          status.textContent = currentErrors.length ? currentErrors.join('; ') : 'Ready for implementation handoff';
        }
        card.addEventListener('input', refreshValidation);
        refreshValidation();
        var row = h('div', 'row');
        row.append(btn('Send to composer', '', function () { ctx.put('Implement this demonstrated UI requirement:\n\n' + buildAnnotatedBrief(take, [a])); }), btn('Delete', '', function () { annotations.splice(annotations.indexOf(a), 1); draw(); renderList(); }));
        card.append(field('Requirement', req), field('Acceptance criteria, one per line', crit), field('Evidence', evi), status, row);
        list.append(card);
      });
      if (!skipSave) persistAnnotations();
    }
    draw(); renderList(true);
  }

  function mountWireframer(root, ctx) {
    var take = getTake(ctx);
    var regions = [];
    var mode = 'button';
    var editorInputs = {};
    root.className = 'stack';
    var toolbar = h('div', 'row');
    var type = document.createElement('select'); ['button', 'text', 'field', 'block'].forEach(function (t) { var o = document.createElement('option'); o.value = t; o.textContent = t; type.append(o); });
    var frameSteps = (take.steps || []).filter(function (s) { return isCapturedFrame(s.frame); });
    var frameSelect = document.createElement('select');
    frameSteps.forEach(function (s, i) { var o = document.createElement('option'); o.value = String(i); o.textContent = stepLabel(s, (take.steps || []).indexOf(s)); frameSelect.append(o); });
    if (!frameSteps.length) frameSelect.disabled = true;
    var sample = btn('Load example regions', '', function () {
      regions = [
        { id: uid('layer'), type: 'text', text: 'Account settings', x: .07, y: .07, w: .3, h: .07 },
        { id: uid('layer'), type: 'field', text: 'Invoice email', x: .1, y: .35, w: .42, h: .07 },
        { id: uid('layer'), type: 'button', text: 'Save preferences', x: .66, y: .72, w: .22, h: .09 },
        { id: uid('layer'), type: 'block', text: 'Plan summary', x: .62, y: .25, w: .27, h: .27 }
      ]; render();
    });
    var copy = btn('Send layers to composer', '', function () { ctx.put('Implement this responsive prototype faithfully. Layers are normalized percentages:\n' + regions.map(describeLayer).join('\n')); });
    var exp = btn('Export standalone prototype', 'primary', function () {
      if (!regions.length) { note(ctx, 'Add or load at least one layer before exporting'); return; }
      var invalid = regions.reduce(function (n, r) { return n + validateWireRegion(r).length; }, 0);
      if (invalid) note(ctx, invalid + ' layer validation issue(s); export uses the current content anyway');
      ctx.download('scenepatch-prototype.html', generatePrototype(take.title || 'McCode prototype', regions));
    });
    toolbar.append(field('Lasso creates', type), field('Evidence frame', frameSelect), sample, copy, exp);
    var stage = h('div', 'card'); stage.style.position = 'relative'; stage.style.height = '430px'; stage.style.overflow = 'hidden'; stage.style.cursor = 'crosshair'; stage.style.touchAction = 'none';
    var editor = h('div', 'stack');
    root.append(toolbar, h('p', 'muted', 'Drag to lasso a region, then edit content and type below. Export produces a responsive, offline HTML approximation rather than a pixel-perfect design.'), stage, editor);
    type.addEventListener('change', function () { mode = type.value; });
    frameSelect.addEventListener('change', render);
    function describeLayer(r) { return '- ' + r.type + ' "' + r.text + '" at ' + pct(r.x) + '%,' + pct(r.y) + '% size ' + pct(r.w) + '%×' + pct(r.h) + '%'; }
    function createLayerElement(r, idx) {
      var el = h('div', 'card');
      el.style.position = 'absolute'; el.style.left = pct(r.x) + '%'; el.style.top = pct(r.y) + '%'; el.style.width = pct(r.w) + '%'; el.style.height = pct(r.h) + '%'; el.style.padding = '.25em'; el.style.overflow = 'hidden'; el.style.borderColor = BOX_COLORS[idx % BOX_COLORS.length];
      el.title = r.type + ' layer — edit text in place';
      var edit = document.createElement('textarea');
      edit.rows = 1; edit.maxLength = 500; edit.value = r.text; edit.setAttribute('aria-label', r.type + ' layer text');
      edit.style.width = '100%'; edit.style.height = '100%'; edit.style.boxSizing = 'border-box'; edit.style.resize = 'none'; edit.style.background = 'transparent'; edit.style.color = 'inherit'; edit.style.border = '0'; edit.style.padding = '0'; edit.style.font = 'inherit';
      edit.addEventListener('pointerdown', function (ev) { ev.stopPropagation(); });
      edit.addEventListener('input', function () {
        r.text = edit.value;
        if (editorInputs[r.id]) editorInputs[r.id].value = r.text;
      });
      el.append(edit);
      return el;
    }
    function render() {
      stage.textContent = ''; editor.textContent = ''; editorInputs = {};
      var selectedFrame = frameSteps[Number(frameSelect.value) || 0];
      var bg;
      if (selectedFrame && typeof Image !== 'undefined') {
        bg = new Image(); bg.alt = 'Captured UI evidence'; bg.draggable = false; bg.src = selectedFrame.frame;
        bg.style.objectFit = 'cover'; bg.style.opacity = '.48';
      } else {
        bg = h('div', ''); bg.style.background = 'linear-gradient(135deg,#261630,#120a18)';
      }
      bg.style.position = 'absolute'; bg.style.inset = '0'; bg.style.width = '100%'; bg.style.height = '100%'; stage.append(bg);
      if (!regions.length) { var empty = h('p', 'muted', 'Lasso regions or load the example.'); empty.style.position = 'relative'; empty.style.padding = '1em'; stage.append(empty); }
      regions.forEach(function (r, idx) {
        stage.append(createLayerElement(r, idx));
        var card = h('div', 'card stack');
        var label = input(r.text); editorInputs[r.id] = label; label.addEventListener('input', function () { r.text = label.value; renderStageOnly(); });
        var sel = document.createElement('select'); ['button', 'text', 'field', 'block'].forEach(function (t) { var o = document.createElement('option'); o.value = t; o.textContent = t; if (r.type === t) o.selected = true; sel.append(o); });
        sel.addEventListener('change', function () { r.type = sel.value; render(); });
        var nums = h('div', 'row');
        [['x', 'x'], ['y', 'y'], ['width', 'w'], ['height', 'h']].forEach(function (pair) {
          var n = input(Math.round(r[pair[1]] * 100), 'number'); n.min = 0; n.max = 100; n.addEventListener('input', function () { r[pair[1]] = clamp(Number(n.value) / 100 || 0, 0, 1); renderStageOnly(); });
          nums.append(field(pair[0] + ' %', n));
        });
        var status = h('p', 'muted', '');
        function refreshValidation() {
          var currentErrors = validateWireRegion(r);
          status.className = currentErrors.length ? 'bad' : 'good';
          status.textContent = currentErrors.length ? currentErrors.join('; ') : 'Valid layer';
        }
        card.addEventListener('input', refreshValidation);
        refreshValidation();
        var row = h('div', 'row'); row.append(btn('Delete layer', '', function () { regions.splice(regions.indexOf(r), 1); render(); }));
        card.append(h('strong', '', 'Layer ' + (idx + 1)), field('Visible text / placeholder', label), field('Interactive type', sel), nums, status, row);
        editor.append(card);
      });
    }
    function renderStageOnly() {
      var children = Array.prototype.slice.call(stage.children);
      children.slice(1).forEach(function (ch) { if (ch.style.position === 'absolute') ch.remove(); });
      regions.forEach(function (r, idx) {
        stage.append(createLayerElement(r, idx));
      });
    }
    var start = null, ghost = null;
    function pos(ev) { var r = stage.getBoundingClientRect(); return { x: clamp((ev.clientX - r.left) / r.width, 0, 1), y: clamp((ev.clientY - r.top) / r.height, 0, 1) }; }
    stage.addEventListener('pointerdown', function (ev) { if (ev.target !== stage && ev.target !== stage.firstChild) return; start = pos(ev); ghost = h('div', ''); ghost.style.position = 'absolute'; ghost.style.border = '2px dashed #fff'; ghost.style.pointerEvents = 'none'; stage.append(ghost); stage.setPointerCapture(ev.pointerId); });
    stage.addEventListener('pointermove', function (ev) {
      if (!start || !ghost) return; var p = pos(ev); var x = Math.min(start.x, p.x), y = Math.min(start.y, p.y), w = Math.abs(p.x - start.x), hh = Math.abs(p.y - start.y);
      ghost.style.left = pct(x) + '%'; ghost.style.top = pct(y) + '%'; ghost.style.width = pct(w) + '%'; ghost.style.height = pct(hh) + '%';
    });
    stage.addEventListener('pointerup', function (ev) {
      if (!start) return; var p = pos(ev); var b = normalizeBox({ x: Math.min(start.x, p.x), y: Math.min(start.y, p.y), w: Math.abs(p.x - start.x), h: Math.abs(p.y - start.y) });
      if (b.w > .02 && b.h > .02) {
        if (regions.length >= 80) note(ctx, 'Wireframer is capped at 80 layers');
        else regions.push({ id: uid('layer'), type: mode, text: mode === 'button' ? 'Action' : mode === 'field' ? 'Enter value' : mode === 'text' ? 'Editable text' : 'Content block', x: b.x, y: b.y, w: b.w, h: b.h });
      }
      start = null; if (ghost) ghost.remove(); ghost = null; render();
    });
    render();
  }

  function mountMotion(root, ctx) {
    var take = getTake(ctx);
    var bindings = [];
    root.className = 'stack';
    var row = h('div', 'row');
    var stepSelect = document.createElement('select');
    (take.steps || []).forEach(function (s, i) {
      if (!s.selector) return;
      var o = document.createElement('option'); o.value = String(i); o.textContent = stepLabel(s, i); stepSelect.append(o);
    });
    function canAddBinding() {
      if (bindings.length < 50) return true;
      note(ctx, 'Motion editor is capped at 50 bindings');
      return false;
    }
    var addStep = btn('Add demonstrated element', '', function () {
      var s = (take.steps || [])[Number(stepSelect.value) || 0];
      if (!s || !s.selector) { note(ctx, 'No demonstrated selector is available'); return; }
      if (!canAddBinding()) return;
      bindings.push({ selector: s.selector, kind: s.kind === 'fill' ? 'enter' : 'emphasize', duration: 260, delay: 0, easing: 'ease-out', element: s.label || s.selector });
      renderBindings(); renderPreview();
    });
    var sample = btn('Load example bindings', '', function () {
      bindings = [
        { selector: '#billing-tab', kind: 'emphasize', duration: 260, delay: 0, easing: 'ease-out', element: 'Billing tab' },
        { selector: '#invoice-email', kind: 'enter', duration: 320, delay: 90, easing: 'cubic-bezier(.2,.8,.2,1)', element: 'Invoice email' },
        { selector: '#save', kind: 'slide', duration: 240, delay: 0, easing: 'ease-out', element: 'Save button' }
      ]; renderBindings(); renderPreview();
    });
    var add = btn('Add binding', '', function () { if (!canAddBinding()) return; bindings.push({ selector: '#new-element', kind: 'fade', duration: 250, delay: 0, easing: 'ease-out', element: 'New element' }); renderBindings(); renderPreview(); });
    var exp = btn('Export CSS spec', 'primary', function () {
      if (!bindings.length) { note(ctx, 'Add or load at least one motion binding before exporting'); return; }
      var spec = generateMotionSpec(bindings); ctx.download('scenepatch-motion.css', spec.css);
      if (spec.warnings.length) note(ctx, spec.warnings.join(' '));
    });
    row.append(field('Demonstrated step', stepSelect), addStep, sample, add, exp);
    var layout = h('div', 'grid');
    var controls = h('div', 'stack');
    var previewCard = h('div', 'card stack');
    var preview = h('div', ''); preview.style.position = 'relative'; preview.style.height = '360px'; preview.style.background = '#140c1a'; preview.style.overflow = 'hidden'; preview.style.borderRadius = '8px';
    var specOut = textarea(''); specOut.rows = 9; specOut.readOnly = true;
    previewCard.append(h('strong', '', 'Simulated DOM preview'), preview, h('p', 'muted', 'Shapes approximate demonstrated elements; use this to evaluate order and feel, not exact layout.'), specOut);
    layout.append(controls, previewCard);
    root.append(row, h('p', 'muted', 'Bind transition contracts to selectors demonstrated in the recording. Durations are capped and reduced-motion output is always included.'), layout);
    function renderBindings() {
      controls.textContent = '';
      if (!bindings.length) controls.append(h('p', 'muted', 'No motion bindings yet.'));
      bindings.forEach(function (b, i) {
        var card = h('div', 'card stack');
        var name = input(b.element); name.addEventListener('input', function () { b.element = name.value; renderPreview(); });
        var sel = input(b.selector); sel.addEventListener('input', function () { b.selector = sel.value; renderPreview(); });
        var kind = document.createElement('select'); ['enter', 'exit', 'emphasize', 'move', 'fade', 'slide'].forEach(function (k) { var o = document.createElement('option'); o.value = k; o.textContent = k; if (b.kind === k) o.selected = true; kind.append(o); }); kind.addEventListener('change', function () { b.kind = kind.value; renderPreview(); });
        var ease = input(b.easing || 'ease-out'); ease.placeholder = 'ease-out or cubic-bezier(...)'; ease.addEventListener('input', function () { b.easing = ease.value || 'ease-out'; renderPreview(); });
        var nums = h('div', 'row');
        var dur = input(b.duration, 'number'); dur.min = 0; dur.max = 5000; dur.addEventListener('input', function () { b.duration = Math.max(0, Number(dur.value) || 0); renderPreview(); });
        var del = input(b.delay, 'number'); del.min = 0; del.max = 5000; del.addEventListener('input', function () { b.delay = Math.max(0, Number(del.value) || 0); renderPreview(); });
        nums.append(field('duration ms', dur), field('delay ms', del));
        var status = h('p', 'muted', '');
        function refreshValidation() {
          var currentErrors = validateMotionBinding(b);
          status.className = currentErrors.length ? 'bad' : 'good';
          status.textContent = currentErrors.length ? currentErrors.join('; ') : 'Valid motion contract';
        }
        card.addEventListener('input', refreshValidation);
        card.addEventListener('change', refreshValidation);
        refreshValidation();
        var rr = h('div', 'row'); rr.append(btn('Replay preview', '', renderPreview), btn('Delete', '', function () { bindings.splice(bindings.indexOf(b), 1); renderBindings(); renderPreview(); }));
        card.append(h('strong', '', 'Binding ' + (i + 1)), field('Element label', name), field('CSS selector', sel), field('Transition kind', kind), field('CSS easing', ease), nums, status, rr);
        controls.append(card);
      });
    }
    function renderPreview() {
      preview.textContent = '';
      bindings.slice(0, 30).forEach(function (b, i) {
        var shape = h('div', ''); shape.textContent = b.element || b.selector;
        shape.style.position = 'absolute'; shape.style.left = (10 + i * 22) + '%'; shape.style.top = (15 + (i % 3) * 24) + '%'; shape.style.padding = '1em'; shape.style.borderRadius = '10px'; shape.style.background = BOX_COLORS[i % BOX_COLORS.length]; shape.style.color = '#160d1b'; shape.style.fontWeight = '700';
        var frameMap = {
          enter: [{ opacity: 0, transform: 'translateY(14px) scale(.97)' }, { opacity: 1, transform: 'none' }],
          exit: [{ opacity: 1, transform: 'none' }, { opacity: .25, transform: 'translateY(12px) scale(.98)' }],
          emphasize: [{ transform: 'scale(1)' }, { transform: 'scale(1.06)', offset: .45 }, { transform: 'scale(1)' }],
          move: [{ transform: 'translateX(-18px)' }, { transform: 'none' }],
          fade: [{ opacity: 0 }, { opacity: 1 }],
          slide: [{ transform: 'translateX(-70%)' }, { transform: 'none' }]
        };
        if (typeof shape.animate === 'function') {
          var previewDuration = clamp(finite(b.duration, 0), 1, 5000), previewDelay = clamp(finite(b.delay, 0), 0, 5000);
          if (previewDuration + previewDelay <= 5000) {
            try {
              shape.animate(frameMap[b.kind] || frameMap.fade, { duration: previewDuration, delay: previewDelay, easing: b.easing || 'ease-out', fill: 'both' });
            } catch (err) {
              shape.animate(frameMap.fade, { duration: previewDuration, delay: previewDelay, easing: 'ease-out', fill: 'both' });
            }
          }
        }
        preview.append(shape);
      });
      var spec = generateMotionSpec(bindings); specOut.value = spec.css;
    }
    renderBindings(); renderPreview();
  }

  function mountResponsive(root, ctx) {
    var take = getTake(ctx);
    var constraints = [
      normalizeConstraint({ label: 'sidebar', selector: '.sidebar', x: .05, y: .1, w: .24, h: .72, minWidth: 190, priority: 3 }),
      normalizeConstraint({ label: 'main panel', selector: '.main-panel', x: .31, y: .1, w: .42, h: .72, minWidth: 320, priority: 5 }),
      normalizeConstraint({ label: 'save action', selector: '#save', x: .76, y: .68, w: .18, h: .1, minWidth: 130, priority: 4 })
    ];
    var breakpoints = [1280, 768, 390];
    root.className = 'stack';
    var bar = h('div', 'row');
    var add = btn('Add constraint', '', function () { if (constraints.length >= 40) { note(ctx, 'Constraint explorer is capped at 40 elements'); return; } constraints.push(normalizeConstraint({ label: 'element ' + (constraints.length + 1), x: .1, y: .1, w: .2, h: .15, minWidth: 100 })); render(); });
    var sample = btn('Load contradiction example', '', function () { constraints = [normalizeConstraint({ label: 'navigation', selector: '.nav', x: 0, y: 0, w: .34, h: .12, minWidth: 220 }), normalizeConstraint({ label: 'headline', selector: '.headline', x: .3, y: .02, w: .52, h: .1, minWidth: 300 }), normalizeConstraint({ label: 'checkout button', selector: '#checkout', x: .72, y: .03, w: .25, h: .1, minWidth: 150 })]; render(); });
    var analyze = btn('Analyze breakpoints', 'primary', renderReport);
    var exportBtn = btn('Export CSS fixes', '', function () { var issues = detectResponsiveIssues(constraints, breakpoints); ctx.download('scenepatch-responsive-fixes.css', generateCssFixes(constraints, issues)); });
    bar.append(add, sample, analyze, exportBtn);
    var scene = h('div', 'card');
    scene.style.position = 'relative'; scene.style.height = '310px'; scene.style.overflow = 'hidden'; scene.style.touchAction = 'none';
    var cards = h('div', 'grid');
    var report = h('div', 'stack');
    root.append(bar, h('p', 'muted', 'Drag constraint boxes over the evidence view, then project normalized geometry into breakpoint widths using an 800px reference viewport. Results are geometric heuristics, not browser rendering truth.'), scene, cards, report);

    function renderScene() {
      scene.textContent = '';
      var firstFrame = ((take.steps || []).filter(function (s) { return isCapturedFrame(s.frame); })[0] || {}).frame;
      if (firstFrame) {
        var img = new Image(); img.alt = 'Captured UI evidence'; img.src = firstFrame;
        img.style.position = 'absolute'; img.style.inset = '0'; img.style.width = '100%'; img.style.height = '100%'; img.style.objectFit = 'cover'; img.style.opacity = '.48';
        scene.append(img);
      } else {
        var bg = h('div', ''); bg.style.position = 'absolute'; bg.style.inset = '0'; bg.style.background = 'linear-gradient(135deg,#261630,#120a18)'; scene.append(bg);
      }
      var issuesNow = detectResponsiveIssues(constraints, breakpoints);
      constraints.forEach(function (c, idx) {
        var layer = h('div', 'card');
        var involved = issuesNow.some(function (issue) { return issue.elements.indexOf(c.label) !== -1; });
        layer.style.position = 'absolute'; layer.style.left = pct(c.x) + '%'; layer.style.top = pct(c.y) + '%'; layer.style.width = pct(c.w) + '%'; layer.style.height = pct(c.h) + '%'; layer.style.padding = '.35em'; layer.style.overflow = 'hidden'; layer.style.cursor = 'move'; layer.style.borderColor = involved ? '#ff6b8a' : BOX_COLORS[idx % BOX_COLORS.length];
        layer.textContent = c.label;
        layer.addEventListener('pointerdown', function (ev) {
          ev.stopPropagation(); layer.setPointerCapture(ev.pointerId);
          var rect = scene.getBoundingClientRect();
          var offsetX = (ev.clientX - rect.left) / rect.width - c.x;
          var offsetY = (ev.clientY - rect.top) / rect.height - c.y;
          function move(moveEv) {
            c.x = clamp((moveEv.clientX - rect.left) / rect.width - offsetX, 0, Math.max(0, 1 - c.w));
            c.y = clamp((moveEv.clientY - rect.top) / rect.height - offsetY, 0, Math.max(0, 1 - c.h));
            layer.style.left = pct(c.x) + '%'; layer.style.top = pct(c.y) + '%';
          }
          function up() {
            layer.removeEventListener('pointermove', move); layer.removeEventListener('pointerup', up); render();
          }
          layer.addEventListener('pointermove', move); layer.addEventListener('pointerup', up);
        });
        scene.append(layer);
      });
      var caption = h('span', 'muted', firstFrame ? 'Captured first frame under constraints' : 'Synthetic evidence backdrop (no captured frame available)');
      caption.style.position = 'absolute'; caption.style.right = '.7em'; caption.style.bottom = '.5em'; caption.style.background = 'rgba(18,10,24,.8)'; caption.style.padding = '.2em .45em'; caption.style.borderRadius = '6px';
      scene.append(caption);
    }
    function render() {
      cards.textContent = '';
      constraints.forEach(function (c, idx) {
        var card = h('div', 'card stack'); card.append(h('strong', '', c.label));
        var label = input(c.label); label.addEventListener('input', function () { c.label = label.value || 'element'; renderScene(); });
        var selectorInput = input(c.selector || ''); selectorInput.placeholder = '.optional-css-selector'; selectorInput.addEventListener('input', function () { c.selector = selectorInput.value.trim(); renderReport(); });
        card.append(field('Name', label), field('CSS selector for fixes', selectorInput));
        var row1 = h('div', 'row'), row2 = h('div', 'row');
        [['x', 'x', 100], ['y', 'y', 100], ['w %', 'w', 100], ['h %', 'h', 100]].forEach(function (cfg) {
          var n = input(Math.round(c[cfg[1]] * 100), 'number'); n.min = 0; n.max = 100;
          n.addEventListener('input', function () { c[cfg[1]] = clamp((Number(n.value) || 0) / 100, 0, 1); renderScene(); renderReport(); });
          row1.append(field(cfg[0], n));
        });
        var mw = input(c.minWidth, 'number'); mw.min = 0; mw.addEventListener('input', function () { c.minWidth = Math.max(0, Number(mw.value) || 0); renderScene(); renderReport(); });
        var fixed = document.createElement('input'); fixed.type = 'checkbox'; fixed.checked = c.fixed; fixed.addEventListener('change', function () { c.fixed = fixed.checked; renderScene(); renderReport(); });
        var priority = input(c.priority, 'number'); priority.min = 1; priority.max = 5; priority.addEventListener('input', function () { c.priority = clamp(Math.round(Number(priority.value) || 1), 1, 5); renderReport(); });
        row2.append(field('min width px', mw), field('priority: 1 low, 5 high', priority), field('fixed position', fixed));
        var rr = h('div', 'row'); rr.append(btn('Delete', '', function () { constraints.splice(idx, 1); render(); }));
        card.append(row1, row2, rr); cards.append(card);
      });
      var bpCard = h('div', 'card stack'); bpCard.append(h('strong', '', 'Breakpoints'));
      var bpInput = input(breakpoints.join(', ')); bpInput.addEventListener('input', function () { var parsed = bpInput.value.split(',').map(function (x) { return Math.round(Number(x.trim())); }).filter(function (x) { return x >= 240 && x <= 4000; }).slice(0, 8); breakpoints = parsed.length ? parsed : [1280, 768, 390]; });
      bpCard.append(field('Comma-separated widths', bpInput), btn('Apply and analyze', 'primary', function () { renderScene(); renderReport(); })); cards.append(bpCard);
      renderScene(); renderReport();
    }
    function renderReport() {
      report.textContent = '';
      var issues = detectResponsiveIssues(constraints, breakpoints);
      var summary = h('div', issues.length ? 'card stack warn' : 'card stack good');
      summary.append(h('strong', '', issues.length ? issues.length + ' contradiction(s) detected' : 'No contradictions detected'));
      summary.append(h('span', 'muted', 'Tested widths: ' + breakpoints.join(', ') + '. Fix priorities: overlap first, then offscreen, then minimum width.'));
      report.append(summary);
      issues.slice(0, 80).forEach(function (issue) {
        var cls = issue.type === 'overlap' ? 'bad' : issue.type === 'offscreen' ? 'warn' : 'muted';
        var item = h('div', 'card stack');
        item.append(h('strong', cls, issue.type + ' at ' + issue.breakpoint + 'px'), h('span', '', issue.detail));
        var action = issue.type === 'overlap' ? 'Action: stack these elements or lower-priority content should move below.' : issue.type === 'offscreen' ? 'Action: constrain width and remove fixed horizontal positioning.' : 'Action: allow wrapping, reduce min-width, or move to its own row.';
        item.append(h('span', 'muted', action)); report.append(item);
      });
      var css = textarea(generateCssFixes(constraints, issues)); css.rows = 10; css.readOnly = true;
      var rr = h('div', 'row'); rr.append(btn('Send analysis to composer', '', function () { ctx.put('Resolve these responsive contradictions:\n' + issues.map(function (i) { return '- ' + i.breakpoint + 'px ' + i.type + ': ' + i.detail; }).join('\n') + '\n\nSuggested CSS:\n' + css.value); }));
      report.append(css, rr);
    }
    render();
  }

  function mountCompare(root, ctx) {
    var take = getTake(ctx);
    var frames = syntheticFrames(96, 72);
    var result = null;
    var masks = [];
    var maskDraft = null;
    var frameSteps = (take.steps || []).filter(function (s) { return isCapturedFrame(s.frame); });
    root.className = 'stack';
    var controls = h('div', 'row');
    var threshold = input(28, 'number'); threshold.min = 1; threshold.max = 255;
    var dx = input(0, 'number'); dx.min = -30; dx.max = 30;
    var dy = input(0, 'number'); dy.min = -30; dy.max = 30;
    var beforeSelect = document.createElement('select');
    var afterSelect = document.createElement('select');
    frameSteps.forEach(function (s, i) {
      var a = document.createElement('option'), b = document.createElement('option');
      a.value = String(i); b.value = String(i); a.textContent = stepLabel(s, (take.steps || []).indexOf(s)); b.textContent = a.textContent;
      beforeSelect.append(a); afterSelect.append(b);
    });
    if (frameSteps.length > 1) afterSelect.value = '1';
    var analyze = btn('Compare regions', 'primary', run);
    var sample = btn('Load synthetic example', '', function () { frames = syntheticFrames(96, 72); masks = []; maskDraft = null; result = null; dx.value = 0; dy.value = 0; drawAll(); renderReport(); note(ctx, 'Synthetic before/after frames loaded'); });
    var loadCaptured = btn('Load selected captured pair', '', loadCapturedPair);
    var clearMasks = btn('Clear masks', '', function () { masks = []; maskDraft = null; drawAll(); note(ctx, 'Comparison now includes the full frame'); });
    var auto = btn('Estimate alignment', '', function () {
      try {
        var est = estimateAlignment(frames.before, frames.after, 5);
        dx.value = est.dx; dy.value = est.dy;
        note(ctx, 'Best sampled offset ' + est.dx + ',' + est.dy + ' (heuristic; inspect edges)');
        run();
      } catch (err) { note(ctx, err.message); }
    });
    controls.append(field('before step', beforeSelect), field('after step', afterSelect), field('threshold', threshold), field('align x', dx), field('align y', dy), loadCaptured, sample, auto, analyze, clearMasks);
    var wrap = h('div', 'grid');
    var beforeC = document.createElement('canvas'), afterC = document.createElement('canvas'), heatC = document.createElement('canvas');
    [beforeC, afterC, heatC].forEach(function (c) { c.width = 480; c.height = 360; c.style.maxWidth = '100%'; c.style.borderRadius = '8px'; c.style.border = '1px solid #6e447d'; });
    beforeC.style.cursor = 'crosshair'; beforeC.style.touchAction = 'none';
    wrap.append(cardCanvas('Before — drag to add an inclusion mask', beforeC), cardCanvas('After', afterC), cardCanvas('Difference heatmap', heatC));
    var report = h('div', 'stack');
    root.append(controls, h('p', 'muted', 'Compares same-sized RGBA frames after optional integer alignment. Captured screenshots are downscaled locally to at most 320×240. Masks are unioned inclusion regions; clustering is approximate and suppresses noise.'), wrap, report);
    if (!frameSteps.length) {
      beforeSelect.disabled = true; afterSelect.disabled = true; loadCaptured.disabled = true;
      var noFrames = h('p', 'warn', 'No captured frame data exists in this demonstration, so the synthetic example is active.');
      root.insertBefore(noFrames, wrap);
    }
    function cardCanvas(title, canvas) { var d = h('div', 'card stack'); d.append(h('strong', '', title), canvas); return d; }
    function decodeCapturedFrame(dataUrl) {
      return new Promise(function (resolve, reject) {
        if (typeof Image === 'undefined') { reject(new Error('Image decoding is unavailable')); return; }
        var img = new Image();
        img.onload = function () {
          var nw = img.naturalWidth || img.width, nh = img.naturalHeight || img.height;
          if (!nw || !nh) { reject(new Error('Captured frame has no dimensions')); return; }
          var scale = Math.min(1, 320 / nw, 240 / nh);
          var w = Math.max(1, Math.round(nw * scale)), hh = Math.max(1, Math.round(nh * scale));
          var cnv = document.createElement('canvas'); cnv.width = w; cnv.height = hh;
          var cc = cnv.getContext('2d'); cc.drawImage(img, 0, 0, w, hh);
          var pixels = cc.getImageData(0, 0, w, hh).data;
          resolve({ width: w, height: hh, data: Array.prototype.slice.call(pixels) });
        };
        img.onerror = function () { reject(new Error('Could not decode captured frame')); };
        img.src = dataUrl;
      });
    }
    function loadCapturedPair() {
      if (frameSteps.length < 2) { note(ctx, 'At least two captured frames are required'); return; }
      var first = frameSteps[Number(beforeSelect.value) || 0];
      var second = frameSteps[Number(afterSelect.value) || 0];
      if (first === second) { note(ctx, 'Choose two different captured steps'); return; }
      note(ctx, 'Decoding captured frames locally…');
      Promise.all([decodeCapturedFrame(first.frame), decodeCapturedFrame(second.frame)]).then(function (pair) {
        if (ctx.alive && !ctx.alive()) return;
        var w = Math.min(pair[0].width, pair[1].width), hh = Math.min(pair[0].height, pair[1].height);
        frames = {
          before: cropFrame(pair[0], Math.floor((pair[0].width - w) / 2), Math.floor((pair[0].height - hh) / 2), w, hh),
          after: cropFrame(pair[1], Math.floor((pair[1].width - w) / 2), Math.floor((pair[1].height - hh) / 2), w, hh)
        };
        result = null; masks = []; maskDraft = null; dx.value = 0; dy.value = 0;
        drawAll(); renderReport(); note(ctx, 'Captured pair loaded at ' + w + '×' + hh);
      }).catch(function (err) { note(ctx, err.message); });
    }
    function drawFrame(frame, canvas) {
      var c = canvas.getContext('2d'), img = c.createImageData(frame.width, frame.height);
      for (var i = 0; i < frame.data.length; i++) img.data[i] = frame.data[i];
      var tmp = document.createElement('canvas'); tmp.width = frame.width; tmp.height = frame.height; tmp.getContext('2d').putImageData(img, 0, 0);
      c.imageSmoothingEnabled = false; c.fillStyle = '#120a18'; c.fillRect(0, 0, canvas.width, canvas.height); c.drawImage(tmp, 0, 0, canvas.width, canvas.height);
      drawMasks(c);
    }
    function drawMasks(c) {
      c.save();
      masks.concat(maskDraft ? [maskDraft] : []).forEach(function (m, i) {
        var b = normalizeBox(m), draft = maskDraft && i === masks.length;
        c.fillStyle = draft ? 'rgba(255,255,255,.12)' : 'rgba(98,210,162,.13)'; c.fillRect(b.x * 480, b.y * 360, b.w * 480, b.h * 360);
        c.strokeStyle = draft ? '#fff' : '#62d2a2'; c.setLineDash(draft ? [5, 4] : []); c.lineWidth = 2; c.strokeRect(b.x * 480, b.y * 360, b.w * 480, b.h * 360);
      });
      c.restore();
    }
    function drawHeat() {
      var c = heatC.getContext('2d'); c.fillStyle = '#120a18'; c.fillRect(0, 0, 480, 360);
      if (!result) { c.fillStyle = '#cdb6d8'; c.font = '15px sans-serif'; c.fillText('Run comparison to render heatmap', 110, 180); return; }
      var sx = 480 / result.width, sy = 360 / result.height;
      for (var y = 0; y < result.height; y++) for (var x = 0; x < result.width; x++) {
        var v = result.diff[y * result.width + x];
        if (!v) continue;
        c.fillStyle = 'rgba(' + Math.min(255, 100 + v) + ',' + Math.max(20, 150 - v / 2) + ',90,.9)'; c.fillRect(x * sx, y * sy, Math.ceil(sx), Math.ceil(sy));
      }
      c.strokeStyle = '#fff'; c.lineWidth = 2;
      result.clusters.slice(0, 10).forEach(function (cl) { c.strokeRect(cl.x * sx, cl.y * sy, cl.w * sx, cl.h * sy); });
    }
    function drawAll() { drawFrame(frames.before, beforeC); drawFrame(frames.after, afterC); drawHeat(); }
    function pointOnBefore(ev) {
      var r = beforeC.getBoundingClientRect();
      return { x: clamp((ev.clientX - r.left) / r.width, 0, 1), y: clamp((ev.clientY - r.top) / r.height, 0, 1) };
    }
    beforeC.addEventListener('pointerdown', function (ev) {
      var p = pointOnBefore(ev); maskDraft = { x: p.x, y: p.y, w: 0.01, h: 0.01, ax: p.x, ay: p.y }; beforeC.setPointerCapture(ev.pointerId); drawAll();
    });
    beforeC.addEventListener('pointermove', function (ev) {
      if (!maskDraft) return;
      var p = pointOnBefore(ev);
      maskDraft.x = Math.min(maskDraft.ax, p.x); maskDraft.y = Math.min(maskDraft.ay, p.y);
      maskDraft.w = Math.max(.005, Math.abs(p.x - maskDraft.ax)); maskDraft.h = Math.max(.005, Math.abs(p.y - maskDraft.ay)); drawAll();
    });
    beforeC.addEventListener('pointerup', function () {
      if (!maskDraft) return;
      var b = normalizeBox(maskDraft);
      if (b.w > .015 && b.h > .015) {
        if (masks.length >= 12) note(ctx, 'Region comparison is capped at 12 inclusion masks');
        else { masks.push(b); note(ctx, masks.length + ' inclusion mask(s); comparison uses their union'); }
      }
      maskDraft = null; drawAll();
    });
    function run() {
      try {
        result = compareFrames(frames.before, frames.after, { threshold: Number(threshold.value), dx: Number(dx.value), dy: Number(dy.value), masks: masks });
      } catch (err) { note(ctx, err.message); result = null; }
      drawHeat(); renderReport();
    }
    function renderReport() {
      report.textContent = '';
      var maskSummary = h('p', 'muted', masks.length ? masks.length + ' inclusion mask(s) active. Drag on Before to add another, or clear masks to compare everything.' : 'No masks active: the full frame is compared. Drag on Before to restrict analysis.');
      report.append(maskSummary);
      if (!result) { report.append(h('p', 'muted', 'No comparison result yet.')); return; }
      var pctText = result.percent.toFixed(2) + '%';
      var cls = result.percent > 15 ? 'bad' : result.percent > 3 ? 'warn' : 'good';
      var summary = h('div', 'card stack');
      summary.append(h('strong', cls, pctText + ' of compared pixels changed'), h('span', '', result.changed + ' changed pixels out of ' + result.compared + ' compared pixels'), h('span', 'muted', 'Threshold and alignment materially affect this heuristic.'));
      report.append(summary);
      result.clusters.slice(0, 10).forEach(function (cl, i) {
        var item = h('div', 'card');
        item.textContent = 'Cluster ' + (i + 1) + ': ' + cl.pixels + ' pixels (' + (cl.pixels / result.changed * 100).toFixed(1) + '% of change), bounds ' + cl.x + ',' + cl.y + ' size ' + cl.w + '×' + cl.h;
        report.append(item);
      });
      var rr = h('div', 'row');
      rr.append(btn('Download report', 'primary', function () { ctx.download('scenepatch-region-report.md', comparisonReport(result)); }), btn('Send findings to composer', '', function () { ctx.put(comparisonReport(result)); }));
      report.append(rr);
    }
    drawAll(); renderReport();
  }

  var engine = {
    normalizeBox: normalizeBox,
    normalizeTake: normalizeTake,
    createAnnotation: createAnnotation,
    normalizeAnnotation: normalizeAnnotation,
    validateAnnotation: validateAnnotation,
    buildAnnotatedBrief: buildAnnotatedBrief,
    validateWireRegion: validateWireRegion,
    generatePrototype: generatePrototype,
    validateMotionBinding: validateMotionBinding,
    motionKeyframes: motionKeyframes,
    generateMotionSpec: generateMotionSpec,
    normalizeConstraint: normalizeConstraint,
    projectConstraints: projectConstraints,
    rectsOverlap: rectsOverlap,
    detectResponsiveIssues: detectResponsiveIssues,
    generateCssFixes: generateCssFixes,
    makeFrame: makeFrame,
    paintRect: paintRect,
    syntheticFrames: syntheticFrames,
    compareFrames: compareFrames,
    cropFrame: cropFrame,
    resizeFrameNearest: resizeFrameNearest,
    estimateAlignment: estimateAlignment,
    clusterDiffs: clusterDiffs,
    comparisonReport: comparisonReport
  };

  var suite = {
    id: 'scenepatch',
    title: 'ScenePatch evidence-to-UI suite',
    tools: [
      { id: 'scenepatch-1', title: 'Screenshot redlining brief', description: 'Draw normalized evidence regions over demonstrated steps and export an implementation-ready annotated brief.', mount: mountRedline },
      { id: 'scenepatch-2', title: 'Screenshot wireframer', description: 'Turn lassoed screenshot regions into editable responsive layers and export a standalone interactive prototype.', mount: mountWireframer },
      { id: 'scenepatch-3', title: 'Motion contract editor', description: 'Bind validated timing and transition contracts to demonstrated elements, preview them, and export reduced-motion-aware CSS.', mount: mountMotion },
      { id: 'scenepatch-4', title: 'Responsive contradiction explorer', description: 'Project normalized element constraints across breakpoints, detect geometric conflicts, and generate concrete CSS fixes.', mount: mountResponsive },
      { id: 'scenepatch-5', title: 'Region frame compare', description: 'Compare aligned same-size frames within masks using thresholds, heatmaps, clusters, and actionable reports.', mount: mountCompare }
    ],
    engine: engine
  };

  if (typeof module !== 'undefined' && module.exports) module.exports = suite;
  if (typeof window !== 'undefined' && window.McLab && typeof window.McLab.register === 'function') window.McLab.register(suite);
}());

