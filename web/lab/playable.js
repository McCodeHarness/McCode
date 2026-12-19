(function (global) {
  'use strict';

  var STEP_KINDS = ['click', 'fill', 'select', 'check', 'navigate', 'assert'];
  var MAX_STEPS = 80;
  var EXPORT_STEPS = 30;

  function clamp(value, min, max) {
    value = Number(value);
    if (!Number.isFinite(value)) return min;
    return Math.min(max, Math.max(min, value));
  }

  function text(value, fallback, maxLength) {
    if (typeof value !== 'string') value = fallback || '';
    value = value.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, '');
    return value.slice(0, maxLength || 500);
  }

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function scriptJson(value) {
    return JSON.stringify(value === undefined ? null : value)
      .replace(/</g, '\\u003c')
      .replace(/>/g, '\\u003e')
      .replace(/&/g, '\\u0026')
      .replace(/\u2028/g, '\\u2028')
      .replace(/\u2029/g, '\\u2029');
  }

  function cleanFrame(value) {
    if (typeof value !== 'string' || value.length > 1500000) return '';
    if (!/^data:image\/(?:png|jpe?g|webp|gif);base64,[A-Za-z0-9+/=\r\n]+$/.test(value)) return '';
    return value;
  }

  function fraction(value) {
    var number = Number(value);
    return Number.isFinite(number) ? clamp(number, 0, 1) : 0.5;
  }

  function normalizeStep(raw, index) {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
      throw new TypeError('Each step must be an object.');
    }
    var kind = STEP_KINDS.indexOf(raw.kind) >= 0 ? raw.kind : 'click';
    return {
      id: text(raw.id, 'step-' + (index + 1), 80),
      kind: kind,
      label: text(raw.label, kind + ' ' + (index + 1), 180),
      selector: text(raw.selector, '', 300),
      path: text(raw.path, '', 500),
      value: text(raw.value, '', 500),
      time: clamp(raw.time, 0, 3600000),
      x: fraction(raw.x),
      y: fraction(raw.y),
      frame: cleanFrame(raw.frame),
      expected: text(raw.expected, '', 500)
    };
  }

  function normalizeTake(raw, options) {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
      throw new TypeError('A take must be an object.');
    }
    var maxSteps = options && options.maxSteps ? clamp(options.maxSteps, 1, MAX_STEPS) : MAX_STEPS;
    var inputSteps = Array.isArray(raw.steps) ? raw.steps : [];
    var steps = [];
    for (var i = 0; i < Math.min(inputSteps.length, maxSteps); i += 1) {
      steps.push(normalizeStep(inputSteps[i], i));
    }
    return {
      id: text(raw.id, 'take', 100),
      title: text(raw.title, 'Untitled demonstration', 160),
      url: text(raw.url, '', 500),
      steps: steps
    };
  }

  function cloneTake(take) {
    var clean = normalizeTake(take);
    clean.steps = clean.steps.map(function (step) {
      var copy = {};
      Object.keys(step).forEach(function (key) { copy[key] = step[key]; });
      return copy;
    });
    return clean;
  }

  function isTargetStep(step) {
    return step && ['click', 'fill', 'select', 'check'].indexOf(step.kind) >= 0;
  }

  function captionFor(step, index) {
    if (!step) return 'Step ' + (index + 1);
    var label = step.label || step.kind;
    if (step.kind === 'navigate') return 'Open ' + (step.path || label);
    if (step.kind === 'fill') return 'Enter information in ' + label;
    if (step.kind === 'select') return 'Choose an option in ' + label;
    if (step.kind === 'check') return 'Confirm ' + label;
    if (step.kind === 'assert') return 'Verify ' + (step.expected || label);
    return 'Click ' + label;
  }

  function moveHotspot(step, x, y) {
    if (!step || typeof step !== 'object') throw new TypeError('A step is required.');
    var copy = {};
    Object.keys(step).forEach(function (key) { copy[key] = step[key]; });
    copy.x = clamp(x, 0, 1);
    copy.y = clamp(y, 0, 1);
    return copy;
  }

  function gradeAttempt(step, x, y, options) {
    if (!step || typeof step !== 'object') throw new TypeError('A target step is required.');
    var radius = options && Number.isFinite(Number(options.radius)) ? clamp(options.radius, 0.005, 0.5) : 0.06;
    var px = clamp(x, 0, 1);
    var py = clamp(y, 0, 1);
    var dx = px - clamp(step.x, 0, 1);
    var dy = py - clamp(step.y, 0, 1);
    var distance = Math.sqrt(dx * dx + dy * dy);
    var hit = distance <= radius;
    return {
      hit: hit,
      x: px,
      y: py,
      distance: distance,
      radius: radius,
      points: hit ? Math.max(20, Math.round(100 - (distance / radius) * 55)) : 0
    };
  }

  function scoreCourse(input) {
    if (!input || typeof input !== 'object') throw new TypeError('Course totals are required.');
    var targets = Math.round(clamp(input.targets, 0, 1000));
    var hits = Math.round(clamp(input.hits, 0, 1000));
    if (targets < 1) throw new Error('At least one target is required.');
    if (hits > targets) throw new Error('Hits cannot exceed targets.');
    var hints = Math.max(0, Math.round(Number(input.hintsUsed) || 0));
    var misses = Math.max(0, Math.round(Number(input.misses) || 0));
    var hitRate = hits / targets;
    var score = clamp(Math.round(100 * hitRate - hints * 5 - misses * 2), 0, 100);
    var grade = score >= 90 ? 'A' : score >= 75 ? 'B' : score >= 60 ? 'C' : 'Needs practice';
    return { score: score, grade: grade, hitRate: hitRate, hits: hits, targets: targets, hintsUsed: hints, misses: misses };
  }

  function heatBins(points, cols, rows) {
    cols = Math.round(clamp(cols || 12, 2, 40));
    rows = Math.round(clamp(rows || 8, 2, 40));
    var cells = [];
    var r;
    var c;
    for (r = 0; r < rows; r += 1) {
      cells.push([]);
      for (c = 0; c < cols; c += 1) cells[r].push(0);
    }
    var max = 0;
    var list = Array.isArray(points) ? points.slice(0, 1000) : [];
    list.forEach(function (point) {
      if (!point) return;
      var x = clamp(point.x, 0, 0.999999);
      var y = clamp(point.y, 0, 0.999999);
      var cc = Math.floor(x * cols);
      var rr = Math.floor(y * rows);
      cells[rr][cc] += 1;
      if (cells[rr][cc] > max) max = cells[rr][cc];
    });
    return { cols: cols, rows: rows, cells: cells, max: max };
  }

  function stepSignature(step) {
    return [step.kind, step.selector, step.path].join('\u0001');
  }

  function sharedPrefixLength(takes) {
    if (!Array.isArray(takes) || takes.length < 2) return 0;
    var clean = takes.map(function (take) { return normalizeTake(take); });
    var max = Math.min.apply(null, clean.map(function (take) { return take.steps.length; }).concat([20]));
    var count = 0;
    for (var i = 0; i < max; i += 1) {
      var sig = stepSignature(clean[0].steps[i]);
      var same = true;
      for (var t = 1; t < clean.length; t += 1) {
        if (stepSignature(clean[t].steps[i]) !== sig) { same = false; break; }
      }
      if (!same) break;
      count += 1;
    }
    return count;
  }

  function sliceTake(take, start, title) {
    var clean = cloneTake(take);
    clean.title = title || clean.title;
    clean.steps = clean.steps.slice(start || 0);
    return clean;
  }

  function graphFromTakes(takes) {
    if (!Array.isArray(takes) || takes.length < 2) {
      throw new Error('At least two takes are required to build branches.');
    }
    var clean = takes.slice(0, 6).map(function (take) { return normalizeTake(take); });
    var prefix = sharedPrefixLength(clean);
    var baseTitle = clean[0].title || 'Shared start';
    var nodes = [{
      id: 'shared',
      title: 'Shared start',
      ending: false,
      take: sliceTake(clean[0], 0, 'Shared start').steps.slice(0, prefix),
      sharedPrefix: prefix
    }];
    nodes[0].take = {
      id: 'shared-start',
      title: 'Shared start',
      url: clean[0].url,
      steps: clean[0].steps.slice(0, prefix)
    };
    var edges = [];
    clean.forEach(function (take, index) {
      var id = 'branch-' + (index + 1);
      var rest = take.steps.slice(prefix);
      nodes.push({
        id: id,
        title: take.title || ('Path ' + (index + 1)),
        ending: true,
        take: { id: take.id, title: take.title, url: take.url, steps: rest },
        sharedPrefix: prefix
      });
      var first = rest[0];
      edges.push({
        from: 'shared',
        to: id,
        label: first ? (first.label || first.kind) : ('Use ' + (take.title || baseTitle))
      });
    });
    return normalizeBranchGraph({ start: 'shared', nodes: nodes, edges: edges, heuristic: 'prefix' });
  }

  function normalizeBranchGraph(input) {
    if (!input || typeof input !== 'object' || Array.isArray(input)) {
      throw new TypeError('A branch graph object is required.');
    }
    var rawNodes = Array.isArray(input.nodes) ? input.nodes.slice(0, 12) : [];
    var nodes = rawNodes.map(function (node, index) {
      if (!node || typeof node !== 'object') throw new TypeError('Every branch node must be an object.');
      var rawTake = node.take && typeof node.take === 'object' && !Array.isArray(node.take.steps)
        ? { id: node.id, title: node.title, url: '', steps: node.take }
        : node.take;
      var take = rawTake && Array.isArray(rawTake.steps)
        ? normalizeTake(rawTake)
        : { id: 'empty-' + index, title: text(node.title, 'Node', 120), url: '', steps: [] };
      return {
        id: text(node.id, 'node-' + (index + 1), 80),
        title: text(node.title, 'Path ' + (index + 1), 140),
        ending: Boolean(node.ending),
        take: take,
        sharedPrefix: Math.max(0, Math.round(Number(node.sharedPrefix) || 0))
      };
    });
    var edges = (Array.isArray(input.edges) ? input.edges.slice(0, 48) : []).map(function (edge) {
      if (!edge || typeof edge !== 'object') throw new TypeError('Every branch edge must be an object.');
      return {
        from: text(edge.from, '', 80),
        to: text(edge.to, '', 80),
        label: text(edge.label, 'Continue', 120)
      };
    });
    return { start: text(input.start, nodes[0] ? nodes[0].id : '', 80), nodes: nodes, edges: edges, heuristic: text(input.heuristic, '', 60) };
  }

  function validateBranchGraph(input) {
    var graph;
    try {
      graph = normalizeBranchGraph(input);
    } catch (error) {
      return { ok: false, errors: [error.message], warnings: [], reachable: [], unreachable: [] };
    }
    var errors = [];
    var warnings = [];
    var byId = {};
    graph.nodes.forEach(function (node) {
      if (!node.id) errors.push('A node has an empty id.');
      if (byId[node.id]) errors.push('Duplicate node id "' + node.id + '".');
      byId[node.id] = node;
    });
    if (!graph.nodes.length) errors.push('Add at least one node.');
    if (!byId[graph.start]) errors.push('Choose a valid start node.');
    var adjacency = {};
    graph.nodes.forEach(function (node) { adjacency[node.id] = []; });
    var seenEdge = {};
    graph.edges.forEach(function (edge) {
      if (!byId[edge.from]) errors.push('Branch "' + edge.label + '" starts at a missing node.');
      if (!byId[edge.to]) errors.push('Branch "' + edge.label + '" points to a missing node.');
      if (byId[edge.from] && byId[edge.to]) {
        var key = edge.from + '\u0001' + edge.to;
        if (seenEdge[key]) warnings.push('Duplicate branch from "' + byId[edge.from].title + '" to "' + byId[edge.to].title + '".');
        seenEdge[key] = true;
        adjacency[edge.from].push(edge.to);
        if (edge.from === edge.to) warnings.push('A branch loops to itself; this can be useful, but check the wording.');
        if (byId[edge.from].ending) warnings.push('Ending "' + byId[edge.from].title + '" has an outgoing branch.');
      }
    });
    var reachable = [];
    if (byId[graph.start]) {
      var stack = [graph.start];
      var seen = {};
      while (stack.length) {
        var id = stack.pop();
        if (seen[id]) continue;
        seen[id] = true;
        reachable.push(id);
        adjacency[id].forEach(function (next) { if (!seen[next]) stack.push(next); });
      }
    }
    var unreachable = graph.nodes.map(function (node) { return node.id; }).filter(function (id) {
      return reachable.indexOf(id) < 0;
    });
    unreachable.forEach(function (id) {
      errors.push('Node "' + byId[id].title + '" is not reachable from the start.');
    });
    var endings = reachable.filter(function (id) { return byId[id] && byId[id].ending; });
    if (graph.nodes.length && !endings.length) errors.push('At least one reachable node must be marked as an ending.');
    graph.nodes.forEach(function (node) {
      if (!adjacency[node.id].length && !node.ending) {
        warnings.push('Node "' + node.title + '" has no outgoing branches and is not marked as an ending.');
      }
      if (!node.take.steps.length && !node.ending && node.id !== graph.start) {
        warnings.push('Node "' + node.title + '" has no captured steps; viewers will reach its choices immediately.');
      }
    });
    return { ok: errors.length === 0, errors: errors, warnings: warnings, reachable: reachable, unreachable: unreachable };
  }

  function addBranchEdge(input, from, to, label) {
    var graph = normalizeBranchGraph(input);
    if (!graph.nodes.some(function (node) { return node.id === from; })) throw new Error('The source node does not exist.');
    if (!graph.nodes.some(function (node) { return node.id === to; })) throw new Error('The target node does not exist.');
    if (graph.edges.some(function (edge) { return edge.from === from && edge.to === to; })) throw new Error('That branch already exists.');
    graph.edges.push({ from: from, to: to, label: text(label, 'Continue', 120) || 'Continue' });
    return graph;
  }

  function zoomFor(step) {
    if (!step) return 1;
    if (step.kind === 'click') return 1.28;
    if (step.kind === 'fill' || step.kind === 'select') return 1.2;
    if (step.kind === 'assert') return 1.12;
    return 1.05;
  }

  function buildTimeline(take, options) {
    var clean = normalizeTake(take);
    options = options || {};
    var speed = Number(options.speed == null ? 1 : options.speed);
    if (!Number.isFinite(speed) || speed <= 0) throw new Error('Speed must be a positive number.');
    speed = clamp(speed, 0.25, 4);
    var stepMs = clamp(options.stepMs == null ? 950 : options.stepMs, 250, 6000);
    var defaultHold = clamp(options.holdMs == null ? 1500 : options.holdMs, 0, 10000);
    var holds = Array.isArray(options.holds) ? options.holds : [];
    var position = 0;
    var items = clean.steps.map(function (step, index) {
      var hold = holds[index] == null ? defaultHold : clamp(holds[index], 0, 10000);
      var duration = stepMs / speed;
      var scaledHold = hold / speed;
      var item = {
        index: index,
        start: position,
        duration: duration,
        hold: scaledHold,
        end: position + duration + scaledHold,
        caption: captionFor(step, index),
        zoom: zoomFor(step),
        x: step.x,
        y: step.y,
        kind: step.kind
      };
      position = item.end;
      return item;
    });
    return { speed: speed, stepMs: stepMs, items: items, total: position };
  }

  function formatClock(ms) {
    ms = Math.max(0, Math.round(Number(ms) || 0));
    var seconds = Math.floor(ms / 1000);
    var minutes = Math.floor(seconds / 60);
    return minutes + ':' + String(seconds % 60).padStart(2, '0');
  }

  function computeCrop(step, width, height, size) {
    width = Math.round(Number(width));
    height = Math.round(Number(height));
    if (!Number.isFinite(width) || !Number.isFinite(height) || width < 2 || height < 2) {
      throw new Error('Positive image dimensions are required.');
    }
    var scale = clamp(size == null ? 0.34 : size, 0.15, 0.75);
    var cropWidth = Math.min(width, Math.max(24, Math.round(width * scale)));
    var cropHeight = Math.min(height, Math.max(18, Math.round(height * scale * 0.72)));
    var cx = clamp(step && step.x, 0, 1) * width;
    var cy = clamp(step && step.y, 0, 1) * height;
    var x = clamp(cx - cropWidth / 2, 0, Math.max(0, width - cropWidth));
    var y = clamp(cy - cropHeight / 2, 0, Math.max(0, height - cropHeight));
    return {
      x: Math.round(x),
      y: Math.round(y),
      width: cropWidth,
      height: cropHeight,
      markerX: clamp(cx - x, 0, cropWidth),
      markerY: clamp(cy - y, 0, cropHeight)
    };
  }

  function detailFor(step) {
    if (!step) return 'No action details are available.';
    if (step.kind === 'navigate') return 'Navigate to ' + (step.path || step.label) + '.';
    if (step.kind === 'fill') return 'Fill ' + step.label + (step.value ? ' using the captured input.' : '.');
    if (step.kind === 'select') return 'Open ' + step.label + ' and choose the intended option.';
    if (step.kind === 'check') return 'Check or confirm ' + step.label + '.';
    if (step.kind === 'assert') return 'Confirm that ' + (step.expected || step.label) + ' is visible.';
    return 'Activate ' + step.label + (step.selector ? ' (' + step.selector + ').' : '.');
  }

  function manualEntries(take, edits) {
    var clean = normalizeTake(take);
    var userEdits = Array.isArray(edits) ? edits : [];
    return clean.steps.slice(0, 30).map(function (step, index) {
      var edit = userEdits[index] || {};
      return {
        number: index + 1,
        kind: step.kind,
        title: text(edit.title, captionFor(step, index), 160) || captionFor(step, index),
        detail: text(edit.detail, detailFor(step), 700) || detailFor(step),
        x: step.x,
        y: step.y,
        before: '',
        after: '',
        afterRepeated: false
      };
    });
  }

  function withSampleFrames(steps, frameForStep) {
    return steps.map(function (step, index) {
      var copy = {};
      Object.keys(step).forEach(function (key) { copy[key] = step[key]; });
      if (typeof frameForStep === 'function') copy.frame = cleanFrame(frameForStep(copy, index));
      return copy;
    });
  }

  function makeSampleTake(frameForStep) {
    var raw = {
      id: 'sample-launch-demo',
      title: 'Sample project launch demo',
      url: 'https://example.test/app',
      steps: [
        { id: 's1', kind: 'navigate', label: 'Open dashboard', selector: '', path: '/dashboard', value: '', time: 0, x: 0.5, y: 0.5, expected: 'Dashboard' },
        { id: 's2', kind: 'click', label: 'Open projects', selector: 'nav a[href="/projects"]', path: '/dashboard', value: '', time: 700, x: 0.16, y: 0.29 },
        { id: 's3', kind: 'click', label: 'New project', selector: 'button[data-action="new-project"]', path: '/projects', value: '', time: 1500, x: 0.78, y: 0.2 },
        { id: 's4', kind: 'fill', label: 'Project name', selector: '#project-name', path: '/projects/new', value: 'Aurora launch', time: 2400, x: 0.48, y: 0.43 },
        { id: 's5', kind: 'select', label: 'Template', selector: '#template', path: '/projects/new', value: 'Marketing launch', time: 3200, x: 0.48, y: 0.57 },
        { id: 's6', kind: 'click', label: 'Create project', selector: 'button[type="submit"]', path: '/projects/new', value: '', time: 4100, x: 0.67, y: 0.76 },
        { id: 's7', kind: 'assert', label: 'Project created', selector: '.project-heading', path: '/projects/aurora', value: '', time: 5000, x: 0.44, y: 0.24, expected: 'Aurora launch' }
      ]
    };
    var clean = normalizeTake(raw);
    clean.steps = withSampleFrames(clean.steps, frameForStep);
    return clean;
  }

  function remakeTake(id, title, steps, frameForStep) {
    var take = normalizeTake({ id: id, title: title, url: 'https://example.test/app', steps: steps });
    take.steps = withSampleFrames(take.steps, frameForStep);
    return take;
  }

  function makeSampleBranchTakes(frameForStep) {
    var base = makeSampleTake(null).steps;
    var shared = base.slice(0, 3).map(function (step) {
      var copy = {};
      Object.keys(step).forEach(function (key) { copy[key] = step[key]; });
      copy.frame = '';
      return copy;
    });
    function extra(list) {
      return shared.concat(list);
    }
    var marketing = extra([
      { id: 'm4', kind: 'fill', label: 'Project name', selector: '#project-name', path: '/projects/new', value: 'Aurora launch', time: 2400, x: 0.48, y: 0.43 },
      { id: 'm5', kind: 'select', label: 'Template', selector: '#template', path: '/projects/new', value: 'Marketing launch', time: 3200, x: 0.48, y: 0.57 },
      { id: 'm6', kind: 'click', label: 'Create project', selector: 'button[type="submit"]', path: '/projects/new', time: 4100, x: 0.67, y: 0.76 },
      { id: 'm7', kind: 'assert', label: 'Campaign board', selector: '.campaign-board', path: '/projects/aurora', time: 5000, x: 0.42, y: 0.28, expected: 'Campaign board' }
    ]);
    var trial = extra([
      { id: 't4', kind: 'fill', label: 'Project name', selector: '#project-name', path: '/projects/new', value: 'Aurora trial', time: 2400, x: 0.48, y: 0.43 },
      { id: 't5', kind: 'check', label: 'Start as trial', selector: '#trial-mode', path: '/projects/new', time: 3100, x: 0.3, y: 0.64 },
      { id: 't6', kind: 'click', label: 'Create project', selector: 'button[type="submit"]', path: '/projects/new', time: 3900, x: 0.67, y: 0.76 },
      { id: 't7', kind: 'assert', label: 'Trial banner', selector: '.trial-banner', path: '/projects/aurora-trial', time: 4800, x: 0.5, y: 0.18, expected: 'Trial workspace' }
    ]);
    var draft = extra([
      { id: 'd4', kind: 'fill', label: 'Project name', selector: '#project-name', path: '/projects/new', value: 'Aurora draft', time: 2400, x: 0.48, y: 0.43 },
      { id: 'd5', kind: 'click', label: 'Save draft', selector: 'button[data-action="save-draft"]', path: '/projects/new', time: 3300, x: 0.52, y: 0.76 },
      { id: 'd6', kind: 'assert', label: 'Draft saved', selector: '.draft-status', path: '/projects/drafts', time: 4300, x: 0.44, y: 0.22, expected: 'Draft saved' }
    ]);
    return [
      remakeTake('sample-marketing', 'Marketing launch path', marketing, frameForStep),
      remakeTake('sample-trial', 'Trial workspace path', trial, frameForStep),
      remakeTake('sample-draft', 'Draft fallback path', draft, frameForStep)
    ];
  }

  function publicStep(step, index, caption) {
    return {
      id: step.id,
      number: index + 1,
      kind: step.kind,
      label: step.label,
      selector: step.selector,
      path: step.path,
      value: step.value,
      expected: step.expected,
      time: step.time,
      x: step.x,
      y: step.y,
      frame: cleanFrame(step.frame),
      caption: caption || captionFor(step, index)
    };
  }

  function exportSteps(take, captions, max) {
    var clean = normalizeTake(take);
    var limit = Math.min(max || EXPORT_STEPS, clean.steps.length);
    var steps = [];
    for (var i = 0; i < limit; i += 1) {
      steps.push(publicStep(clean.steps[i], i, Array.isArray(captions) ? text(captions[i], '', 700) : ''));
    }
    return { title: clean.title, url: clean.url, steps: steps, truncated: clean.steps.length > limit, totalSteps: clean.steps.length };
  }

  var artifactCss = 'body{margin:0;background:#170d1d;color:#f7eff9;font-family:Inter,Segoe UI,Arial,sans-serif}main{max-width:1180px;margin:0 auto;padding:28px}h1{font-size:30px;margin:0 0 8px}h2{margin:0 0 12px;font-size:19px}.muted{color:#c9aec9}.card{background:linear-gradient(180deg,#2b1732,#211127);border:1px solid #553064;border-radius:18px;padding:18px;margin:14px 0;box-shadow:0 16px 42px rgba(0,0,0,.28)}.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}button{border:0;border-radius:999px;padding:9px 15px;background:#3d2345;color:#f7eff9;font-weight:700;cursor:pointer}button.primary{background:linear-gradient(135deg,#c44bd8,#7b4dff)}button:disabled{opacity:.45;cursor:default}.scene{position:relative;overflow:hidden;border-radius:16px;background:#120916;border:1px solid #5a3467;min-height:280px}.scene img{display:block;width:100%}.hotspot{position:absolute;width:34px;height:34px;margin:-17px 0 0 -17px;border-radius:50%;padding:0;background:#ffcf5a;color:#281224;box-shadow:0 0 0 7px rgba(255,207,90,.22),0 8px 22px rgba(0,0,0,.4)}.caption{position:absolute;left:14px;right:14px;bottom:14px;background:rgba(28,13,34,.88);border:1px solid rgba(255,255,255,.13);border-radius:13px;padding:12px}.step.active{background:#ffcf5a;color:#2a1229}.good{color:#8fe7ad}.warn{color:#ffd166}.bad{color:#ff8fa3}input,select,textarea{border-radius:10px;border:1px solid #694174;background:#160b1b;color:#f7eff9;padding:8px}';

  function artifactShell(title, data, runtime, extraCss) {
    return '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' +
      escapeHtml(title || 'McCode² playable demo') + '</title><style>' + artifactCss + (extraCss || '') +
      '</style></head><body><main id="app"></main><script>var DATA=' + scriptJson(data) + ';(' + String(runtime) + ')(DATA);</script></body></html>';
  }

  function tourRuntime(data) {
    var app = document.getElementById('app');
    var index = 0;
    function el(tag, cls, value) { var node = document.createElement(tag); if (cls) node.className = cls; if (value != null) node.textContent = value; return node; }
    function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }
    function render() {
      clear(app);
      var step = data.steps[index];
      app.appendChild(el('h1', '', data.title || 'Interactive screenshot tour'));
      var sub = el('p', 'muted', 'Step ' + (index + 1) + ' of ' + data.steps.length + (data.truncated ? ' — export truncated from ' + data.totalSteps + ' steps.' : ''));
      app.appendChild(sub);
      var layout = el('section', 'grid');
      var sceneCard = el('div', 'card');
      var scene = el('div', 'scene');
      if (step.frame) { var img = el('img'); img.alt = 'Captured application frame'; img.src = step.frame; scene.appendChild(img); }
      var hot = el('button', 'hotspot', String(index + 1));
      hot.type = 'button'; hot.style.left = (step.x * 100) + '%'; hot.style.top = (step.y * 100) + '%';
      hot.addEventListener('click', function () { if (index < data.steps.length - 1) { index += 1; render(); } });
      scene.appendChild(hot);
      var cap = el('div', 'caption');
      cap.appendChild(el('strong', '', step.caption));
      cap.appendChild(el('div', 'muted', step.kind + (step.path ? ' · ' + step.path : '')));
      scene.appendChild(cap);
      sceneCard.appendChild(scene);
      layout.appendChild(sceneCard);
      var side = el('div', 'card');
      side.appendChild(el('h2', '', 'Steps'));
      var list = el('div', 'row');
      data.steps.forEach(function (item, n) {
        var b = el('button', 'step' + (n === index ? ' active' : ''), String(n + 1));
        b.type = 'button'; b.title = item.label;
        b.addEventListener('click', function () { index = n; render(); });
        list.appendChild(b);
      });
      side.appendChild(list);
      side.appendChild(el('p', 'muted', step.selector ? 'Target: ' + step.selector : 'No selector was captured for this step.'));
      if (step.expected) side.appendChild(el('p', 'good', 'Expected visible result: ' + step.expected));
      var controls = el('div', 'row');
      var prev = el('button', '', 'Previous'); prev.type = 'button'; prev.disabled = index === 0;
      var next = el('button', 'primary', index === data.steps.length - 1 ? 'Finish' : 'Next'); next.type = 'button';
      prev.addEventListener('click', function () { index = Math.max(0, index - 1); render(); });
      next.addEventListener('click', function () { index = Math.min(data.steps.length - 1, index + 1); render(); });
      controls.appendChild(prev); controls.appendChild(next); side.appendChild(controls);
      layout.appendChild(side); app.appendChild(layout);
    }
    if (!data.steps.length) app.appendChild(el('p', 'bad', 'This tour has no steps.')); else render();
  }

  function buildTourHtml(take, captions) {
    return artifactShell('Interactive screenshot tour', exportSteps(take, captions, EXPORT_STEPS), tourRuntime, '');
  }

  function practiceRuntime(data) {
    var app = document.getElementById('app');
    var targets = data.steps.filter(function (s) { return ['click', 'fill', 'select', 'check'].indexOf(s.kind) >= 0; });
    var current = 0;
    var hintsLeft = data.hintBudget;
    var hintsUsed = 0;
    var misses = 0;
    var hits = 0;
    var attempts = [];
    var showTarget = false;
    function el(tag, cls, value) { var node = document.createElement(tag); if (cls) node.className = cls; if (value != null) node.textContent = value; return node; }
    function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }
    function result() {
      var score = Math.max(0, Math.round(100 * hits / targets.length - hintsUsed * 5 - misses * 2));
      var panel = el('div', 'card');
      panel.appendChild(el('h2', '', 'Course complete'));
      panel.appendChild(el('p', 'good', 'Score ' + score + ' · ' + hits + '/' + targets.length + ' targets · ' + misses + ' misses · ' + hintsUsed + ' hints'));
      panel.appendChild(el('p', 'muted', 'Review red marks outside the target clusters, then repeat the course with fewer hints.'));
      app.appendChild(panel);
    }
    function render() {
      clear(app);
      app.appendChild(el('h1', '', data.title || 'Practice simulator'));
      app.appendChild(el('p', 'muted', 'Aim and click the control described. Hints left: ' + hintsLeft));
      if (!targets.length) { app.appendChild(el('p', 'bad', 'This recording has no clickable training targets.')); return; }
      if (current >= targets.length) { result(); return; }
      var step = targets[current];
      var card = el('div', 'card');
      var scene = el('div', 'scene');
      if (step.frame) { var img = el('img'); img.alt = 'Practice frame'; img.src = step.frame; scene.appendChild(img); }
      attempts.forEach(function (a) {
        var mark = el('span'); mark.style.position = 'absolute'; mark.style.width = '10px'; mark.style.height = '10px'; mark.style.margin = '-5px 0 0 -5px'; mark.style.borderRadius = '50%'; mark.style.left = (a.x * 100) + '%'; mark.style.top = (a.y * 100) + '%'; mark.style.background = a.hit ? '#8fe7ad' : '#ff5f7e'; scene.appendChild(mark);
      });
      if (showTarget) {
        var ring = el('span'); ring.style.position = 'absolute'; ring.style.width = (data.radius * 200) + '%'; ring.style.aspectRatio = '1'; ring.style.border = '3px solid #ffcf5a'; ring.style.borderRadius = '50%'; ring.style.left = (step.x * 100) + '%'; ring.style.top = (step.y * 100) + '%'; ring.style.transform = 'translate(-50%,-50%)'; scene.appendChild(ring);
      }
      var cap = el('div', 'caption', 'Find and click: ' + step.label); scene.appendChild(cap);
      scene.addEventListener('click', function (event) {
        var rect = scene.getBoundingClientRect();
        var x = (event.clientX - rect.left) / rect.width;
        var y = (event.clientY - rect.top) / rect.height;
        var dx = x - step.x;
        var dy = y - step.y;
        var hit = Math.sqrt(dx * dx + dy * dy) <= data.radius;
        attempts.push({ x: x, y: y, hit: hit });
        if (hit) { hits += 1; current += 1; showTarget = false; } else misses += 1;
        render();
      });
      card.appendChild(scene);
      var row = el('div', 'row');
      var hint = el('button', 'primary', 'Use hint'); hint.type = 'button'; hint.disabled = hintsLeft < 1;
      hint.addEventListener('click', function () { hintsLeft -= 1; hintsUsed += 1; showTarget = true; render(); });
      row.appendChild(hint);
      row.appendChild(el('span', 'muted', 'Target ' + (current + 1) + ' of ' + targets.length + ' · misses ' + misses));
      card.appendChild(row); app.appendChild(card);
    }
    render();
  }

  function buildPracticeHtml(take, options) {
    var data = exportSteps(take, null, EXPORT_STEPS);
    options = options || {};
    data.radius = clamp(options.radius == null ? 0.06 : options.radius, 0.005, 0.5);
    data.hintBudget = Math.round(clamp(options.hintBudget == null ? 5 : options.hintBudget, 0, 20));
    return artifactShell('Practice simulator', data, practiceRuntime, '');
  }

  function branchRuntime(data) {
    var app = document.getElementById('app');
    var nodeId = data.start;
    var stepIndex = 0;
    function el(tag, cls, value) { var node = document.createElement(tag); if (cls) node.className = cls; if (value != null) node.textContent = value; return node; }
    function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }
    function nodeBy(id) { return data.nodes.filter(function (n) { return n.id === id; })[0]; }
    function edgesFrom(id) { return data.edges.filter(function (e) { return e.from === id; }); }
    function render() {
      clear(app);
      var node = nodeBy(nodeId);
      app.appendChild(el('h1', '', data.title || 'Choose-your-path demo'));
      if (!node) { app.appendChild(el('p', 'bad', 'This branch is missing.')); return; }
      var steps = node.take.steps;
      var atEnd = stepIndex >= steps.length;
      var card = el('div', 'card');
      card.appendChild(el('h2', '', node.title));
      if (!atEnd) {
        var step = steps[stepIndex];
        var scene = el('div', 'scene');
        if (step.frame) { var img = el('img'); img.alt = 'Branch frame'; img.src = step.frame; scene.appendChild(img); }
        var hot = el('button', 'hotspot', String(stepIndex + 1)); hot.type = 'button'; hot.style.left = (step.x * 100) + '%'; hot.style.top = (step.y * 100) + '%';
        hot.addEventListener('click', function () { stepIndex += 1; render(); });
        scene.appendChild(hot);
        var cap = el('div', 'caption', step.caption); scene.appendChild(cap);
        card.appendChild(scene);
        var next = el('button', 'primary', 'Continue'); next.type = 'button'; next.addEventListener('click', function () { stepIndex += 1; render(); });
        card.appendChild(next);
      } else {
        if (node.ending) card.appendChild(el('p', 'good', 'Ending reached: ' + node.title));
        var choices = edgesFrom(node.id);
        if (!choices.length && !node.ending) card.appendChild(el('p', 'warn', 'This path stops here.'));
        var row = el('div', 'row');
        choices.forEach(function (edge) {
          var b = el('button', 'primary', edge.label || 'Continue'); b.type = 'button';
          b.addEventListener('click', function () { nodeId = edge.to; stepIndex = 0; render(); });
          row.appendChild(b);
        });
        card.appendChild(row);
      }
      app.appendChild(card);
      var restart = el('button', '', 'Restart'); restart.type = 'button'; restart.addEventListener('click', function () { nodeId = data.start; stepIndex = 0; render(); });
      app.appendChild(restart);
    }
    render();
  }

  function buildBranchHtml(input) {
    var graph = normalizeBranchGraph(input);
    var validation = validateBranchGraph(graph);
    if (!validation.ok) throw new Error('Cannot export an invalid branch graph: ' + validation.errors[0]);
    var data = {
      title: 'Choose-your-path web demo',
      start: graph.start,
      edges: graph.edges,
      nodes: graph.nodes.map(function (node) {
        return { id: node.id, title: node.title, ending: node.ending, take: exportSteps(node.take, null, EXPORT_STEPS) };
      })
    };
    return artifactShell('Choose-your-path web demo', data, branchRuntime, '');
  }

  function stageRuntime(data) {
    var app = document.getElementById('app');
    var position = 0;
    var playing = true;
    var started = Date.now();
    function el(tag, cls, value) { var node = document.createElement(tag); if (cls) node.className = cls; if (value != null) node.textContent = value; return node; }
    app.appendChild(el('h1', '', data.title || 'Product stage show'));
    var card = el('div', 'card'); app.appendChild(card);
    var scene = el('div', 'scene'); card.appendChild(scene);
    var img = el('img'); img.alt = 'Stage frame'; scene.appendChild(img);
    var ring = el('span'); ring.style.position = 'absolute'; ring.style.width = '72px'; ring.style.height = '72px'; ring.style.margin = '-36px 0 0 -36px'; ring.style.border = '3px solid #ffcf5a'; ring.style.borderRadius = '18px'; ring.style.boxShadow = '0 0 0 9999px rgba(12,4,15,.28)'; ring.style.transition = 'left .5s ease,top .5s ease'; scene.appendChild(ring);
    var cap = el('div', 'caption'); scene.appendChild(cap);
    var row = el('div', 'row'); card.appendChild(row);
    var play = el('button', 'primary', 'Pause'); play.type = 'button'; row.appendChild(play);
    var seek = document.createElement('input'); seek.type = 'range'; seek.min = '0'; seek.max = String(Math.ceil(data.timeline.total)); seek.value = '0'; seek.style.flex = '1'; row.appendChild(seek);
    var time = el('span', 'muted'); row.appendChild(time);
    function itemAt(pos) {
      for (var i = 0; i < data.timeline.items.length; i += 1) if (pos < data.timeline.items[i].end) return data.timeline.items[i];
      return data.timeline.items[data.timeline.items.length - 1];
    }
    function paint() {
      var item = itemAt(position);
      if (!item) { time.textContent = '0:00'; return; }
      var step = data.steps[item.index];
      if (step.frame && img.src !== step.frame) img.src = step.frame;
      img.style.transition = 'transform .7s ease'; img.style.transform = 'scale(' + item.zoom + ')'; img.style.transformOrigin = (item.x * 100) + '% ' + (item.y * 100) + '%';
      ring.style.left = (item.x * 100) + '%'; ring.style.top = (item.y * 100) + '%';
      cap.textContent = item.caption;
      time.textContent = Math.floor(position / 1000) + 's / ' + Math.ceil(data.timeline.total / 1000) + 's';
      seek.value = String(Math.floor(position));
    }
    play.addEventListener('click', function () {
      if (playing) { playing = false; play.textContent = 'Play'; }
      else { playing = true; play.textContent = 'Pause'; started = Date.now() - position; }
    });
    seek.addEventListener('input', function () { position = Number(seek.value) || 0; started = Date.now() - position; paint(); });
    var timer = setInterval(function () {
      if (playing) {
        position = Date.now() - started;
        if (position >= data.timeline.total) { position = data.timeline.total; playing = false; play.textContent = 'Play again'; }
        paint();
      }
    }, 80);
    play.addEventListener('click', function () {
      if (position >= data.timeline.total) { position = 0; started = Date.now(); playing = true; play.textContent = 'Pause'; }
    });
    paint();
  }

  function buildStageHtml(take, options) {
    var exported = exportSteps(take, null, EXPORT_STEPS);
    var timeline = buildTimeline(take, options || {});
    timeline.items = timeline.items.slice(0, exported.steps.length);
    timeline.total = timeline.items.length ? timeline.items[timeline.items.length - 1].end : 0;
    exported.timeline = timeline;
    return artifactShell('Timed product stage show', exported, stageRuntime, '');
  }

  function manualRuntime(data) {
    var app = document.getElementById('app');
    function el(tag, cls, value) { var node = document.createElement(tag); if (cls) node.className = cls; if (value != null) node.textContent = value; return node; }
    app.appendChild(el('h1', '', data.title || 'Visual field manual'));
    app.appendChild(el('p', 'muted', 'Illustrated before and after details for each recorded action.'));
    data.entries.forEach(function (entry) {
      var card = el('section', 'card manual-step');
      var head = el('div', 'row');
      var n = el('strong', '', String(entry.number) + '. '); head.appendChild(n);
      var title = el('h2', '', entry.title); title.style.margin = '0'; head.appendChild(title);
      card.appendChild(head);
      var grid = el('div', 'grid');
      [['Before', entry.before], ['After', entry.after]].forEach(function (pair) {
        var box = el('figure'); box.style.margin = '0';
        if (pair[1]) { var img = el('img'); img.alt = pair[0] + ' crop for step ' + entry.number; img.src = pair[1]; img.style.width = '100%'; img.style.borderRadius = '12px'; box.appendChild(img); }
        var cap = el('figcaption', 'muted', pair[0] + (pair[0] === 'After' && entry.afterRepeated ? ' (same frame; no later capture)' : '')); box.appendChild(cap);
        grid.appendChild(box);
      });
      card.appendChild(grid);
      card.appendChild(el('p', '', entry.detail));
      app.appendChild(card);
    });
  }

  function buildManualHtml(entries, title) {
    if (!Array.isArray(entries) || !entries.length) throw new Error('At least one manual entry is required.');
    var clean = entries.slice(0, 30).map(function (entry, index) {
      if (!entry || typeof entry !== 'object') throw new TypeError('Every manual entry must be an object.');
      return {
        number: index + 1,
        title: text(entry.title, 'Step ' + (index + 1), 160),
        detail: text(entry.detail, '', 700),
        before: cleanFrame(entry.before),
        after: cleanFrame(entry.after),
        afterRepeated: Boolean(entry.afterRepeated)
      };
    });
    return artifactShell(title || 'Visual field manual', { title: title || 'Visual field manual', entries: clean }, manualRuntime,
      '@media print{body{background:white;color:#171018}main{max-width:none;padding:0}.card{break-inside:avoid;box-shadow:none;border-color:#bbb;background:white;color:#171018}.muted{color:#555}button{display:none}}');
  }

  function el(tag, cls, value) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (value != null) node.textContent = value;
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function makeButton(label, primary, onClick) {
    var b = el('button', primary ? 'primary' : '', label);
    b.type = 'button';
    if (onClick) b.addEventListener('click', onClick);
    return b;
  }

  function labeled(labelText, control) {
    var label = el('label', 'stack');
    label.appendChild(el('span', 'muted', labelText));
    label.appendChild(control);
    return label;
  }

  function numberInput(value, min, max, step) {
    var input = document.createElement('input');
    input.type = 'number';
    input.value = String(value);
    if (min != null) input.min = String(min);
    if (max != null) input.max = String(max);
    if (step != null) input.step = String(step);
    return input;
  }

  function hostTake(ctx) {
    if (!ctx || !ctx.take) return null;
    try { return normalizeTake(ctx.take); } catch (error) { return null; }
  }

  function makeFrame(step, index) {
    var canvas = document.createElement('canvas');
    canvas.width = 720;
    canvas.height = 450;
    var g = canvas.getContext('2d');
    var grad = g.createLinearGradient(0, 0, 720, 450);
    grad.addColorStop(0, '#2c1635');
    grad.addColorStop(1, '#160a1d');
    g.fillStyle = grad;
    g.fillRect(0, 0, 720, 450);
    g.fillStyle = '#201027';
    g.fillRect(0, 0, 720, 52);
    g.fillStyle = '#3d2148';
    g.fillRect(0, 52, 150, 398);
    g.fillStyle = '#f4e9f7';
    g.font = '700 18px Segoe UI, Arial';
    g.fillText('Aurora', 22, 33);
    g.font = '13px Segoe UI, Arial';
    ['Dashboard', 'Projects', 'Reports', 'Settings'].forEach(function (name, n) {
      g.fillStyle = n === Math.min(3, index) ? '#714080' : '#2b1735';
      g.fillRect(14, 78 + n * 48, 118, 34);
      g.fillStyle = '#e8d7ec';
      g.fillText(name, 28, 100 + n * 48);
    });
    for (var i = 0; i < 4; i += 1) {
      g.fillStyle = i === index % 4 ? '#4b2a58' : '#321d3c';
      g.fillRect(190 + (i % 2) * 235, 96 + Math.floor(i / 2) * 128, 205, 96);
      g.fillStyle = '#d9c1df';
      g.fillText(['Launch', 'Audience', 'Assets', 'Approvals'][i], 210 + (i % 2) * 235, 128 + Math.floor(i / 2) * 128);
    }
    g.fillStyle = '#c44bd8';
    g.fillRect(540, 70, 116, 36);
    g.fillStyle = '#fff';
    g.fillText('Create', 574, 93);
    var x = clamp(step.x, 0, 1) * 720;
    var y = clamp(step.y, 0, 1) * 450;
    g.strokeStyle = '#ffcf5a';
    g.lineWidth = 5;
    g.beginPath();
    g.arc(x, y, 24, 0, Math.PI * 2);
    g.stroke();
    g.fillStyle = '#ffcf5a';
    g.font = '700 13px Segoe UI, Arial';
    g.fillText(String(index + 1), x - 4, y + 5);
    g.fillStyle = '#c9aec9';
    g.font = '14px Segoe UI, Arial';
    g.fillText(step.label || step.kind, 190, 410);
    return canvas.toDataURL('image/jpeg', 0.76);
  }

  function makeMissingFrame(step) {
    var canvas = document.createElement('canvas');
    canvas.width = 720;
    canvas.height = 450;
    var g = canvas.getContext('2d');
    g.fillStyle = '#201027';
    g.fillRect(0, 0, 720, 450);
    g.strokeStyle = '#5b3566';
    for (var x = -450; x < 720; x += 44) {
      g.beginPath(); g.moveTo(x, 450); g.lineTo(x + 450, 0); g.stroke();
    }
    g.fillStyle = '#c9aec9';
    g.font = '700 25px Segoe UI, Arial';
    g.fillText('No captured frame', 245, 210);
    g.font = '15px Segoe UI, Arial';
    g.fillText((step && step.label) || 'Recorded action', 285, 244);
    return canvas.toDataURL('image/jpeg', 0.76);
  }

  function browserSample() {
    return makeSampleTake(makeFrame);
  }

  function browserBranchSamples() {
    return makeSampleBranchTakes(makeFrame);
  }

  function note(ctx, message) {
    if (ctx && typeof ctx.note === 'function') ctx.note(message);
  }

  function sourceRow(ctx, hasExample, onSelected, onExample) {
    var row = el('div', 'row');
    if (ctx && ctx.take) row.appendChild(makeButton('Replace with selected take', false, onSelected));
    if (hasExample) row.appendChild(makeButton('Load example', false, onExample));
    return row;
  }

  function frameFor(step) {
    return step && step.frame ? step.frame : makeMissingFrame(step || { label: 'No recorded step' });
  }

  function mountTour(root, ctx) {
    var take = hostTake(ctx);
    var captions = [];
    var selected = 0;
    var armed = false;
    var captionInput;
    var captionView;
    var labelInput;
    var hotspot;
    var stepButtons = [];
    var armButton;

    function resetCaptions() {
      captions = take ? take.steps.map(function (step, i) { return captionFor(step, i); }) : [];
      var saved = ctx && typeof ctx.load === 'function' ? ctx.load('tour-captions', null) : null;
      if (saved && Array.isArray(saved.captions) && saved.captions.length === captions.length) {
        captions = saved.captions.map(function (v, i) { return text(v, captions[i], 700); });
      }
    }

    function load(nextTake, message) {
      take = normalizeTake(nextTake);
      selected = 0;
      armed = false;
      resetCaptions();
      render();
      note(ctx, message || 'Take loaded.');
    }

    function updateStepView() {
      if (!take || !take.steps.length) return;
      var step = take.steps[selected];
      if (hotspot) {
        hotspot.style.left = (step.x * 100) + '%';
        hotspot.style.top = (step.y * 100) + '%';
        hotspot.textContent = String(selected + 1);
      }
      if (captionView) {
        clear(captionView);
        captionView.appendChild(el('strong', '', captions[selected] || captionFor(step, selected)));
        captionView.appendChild(el('div', 'muted', step.kind + (step.path ? ' · ' + step.path : '')));
      }
      if (captionInput && captionInput.value !== captions[selected]) captionInput.value = captions[selected] || '';
      if (labelInput && labelInput.value !== step.label) labelInput.value = step.label;
      stepButtons.forEach(function (button, index) {
        button.className = index === selected ? 'primary' : '';
      });
      var meta = root.querySelector('[data-tour-meta]');
      if (meta) meta.textContent = 'Kind ' + step.kind + ' · selector ' + (step.selector || 'not captured') + ' · coordinates ' + step.x.toFixed(3) + ', ' + step.y.toFixed(3);
    }

    function render() {
      clear(root);
      var stack = el('div', 'stack');
      root.appendChild(stack);
      stack.appendChild(el('p', 'muted', 'Turn a recording into a clickable screenshot tour. Retarget hotspots, edit captions, then export a standalone tour.'));
      stack.appendChild(sourceRow(ctx, true, function () {
        var next = hostTake(ctx);
        if (next) load(next, 'Selected take reloaded.');
      }, function () { load(browserSample(), 'Example take loaded.'); }));
      if (!take) {
        var empty = el('div', 'card');
        empty.appendChild(el('p', 'muted', 'No demonstration is loaded. Use the selected take or load the generated example.'));
        stack.appendChild(empty);
        return;
      }
      if (!take.steps.length) {
        var noSteps = el('div', 'card');
        noSteps.appendChild(el('p', 'warn', 'This take has no steps to tour.'));
        stack.appendChild(noSteps);
        return;
      }
      var actions = el('div', 'row');
      actions.appendChild(makeButton('Export standalone HTML', true, function () {
        try {
          ctx.download('playable-tour.html', buildTourHtml(take, captions));
          note(ctx, 'Tour exported.');
        } catch (error) { note(ctx, error.message); }
      }));
      actions.appendChild(makeButton('Use edited copy in host', false, function () {
        if (typeof ctx.useTake === 'function') {
          ctx.useTake(cloneTake(take));
          note(ctx, 'Edited copy sent to host for other tools.');
        }
      }));
      actions.appendChild(makeButton('Save captions', false, function () {
        ctx.save('tour-captions', { captions: captions });
        note(ctx, 'Captions saved for this project.');
      }));
      actions.appendChild(makeButton('Copy captions JSON', false, function () {
        ctx.copy(JSON.stringify(captions, null, 2));
        note(ctx, 'Captions copied.');
      }));
      stack.appendChild(actions);
      var grid = el('div', 'grid');
      stack.appendChild(grid);
      var sceneCard = el('div', 'card');
      grid.appendChild(sceneCard);
      var scene = el('div');
      scene.style.position = 'relative';
      scene.style.overflow = 'hidden';
      scene.style.borderRadius = '14px';
      scene.style.background = '#160b1b';
      var step = take.steps[selected];
      var img = el('img');
      img.alt = 'Selected demonstration frame';
      img.src = frameFor(step);
      img.style.width = '100%';
      img.style.display = 'block';
      scene.appendChild(img);
      hotspot = makeButton(String(selected + 1), true, function (event) {
        event.stopPropagation();
      });
      hotspot.style.position = 'absolute';
      hotspot.style.width = '34px';
      hotspot.style.height = '34px';
      hotspot.style.margin = '-17px 0 0 -17px';
      hotspot.style.borderRadius = '50%';
      hotspot.style.padding = '0';
      scene.appendChild(hotspot);
      captionView = el('div', 'card');
      captionView.style.position = 'absolute';
      captionView.style.left = '12px';
      captionView.style.right = '12px';
      captionView.style.bottom = '12px';
      captionView.style.margin = '0';
      captionView.style.padding = '10px';
      scene.appendChild(captionView);
      scene.addEventListener('click', function (event) {
        if (!armed) return;
        var rect = scene.getBoundingClientRect();
        var x = clamp((event.clientX - rect.left) / rect.width, 0, 1);
        var y = clamp((event.clientY - rect.top) / rect.height, 0, 1);
        take.steps[selected] = moveHotspot(take.steps[selected], x, y);
        armed = false;
        if (armButton) armButton.textContent = 'Retarget selected hotspot';
        updateStepView();
        note(ctx, 'Hotspot retargeted.');
      });
      sceneCard.appendChild(scene);
      var editor = el('div', 'card stack');
      grid.appendChild(editor);
      editor.appendChild(el('h3', '', 'Step editor'));
      var stepsRow = el('div', 'row');
      stepButtons = take.steps.map(function (_, index) {
        var b = makeButton(String(index + 1), index === selected, function () {
          selected = index;
          armed = false;
          updateStepView();
          img.src = frameFor(take.steps[selected]);
        });
        stepsRow.appendChild(b);
        return b;
      });
      editor.appendChild(stepsRow);
      var nav = el('div', 'row');
      nav.appendChild(makeButton('Previous', false, function () {
        selected = Math.max(0, selected - 1);
        img.src = frameFor(take.steps[selected]);
        updateStepView();
      }));
      nav.appendChild(makeButton('Next', false, function () {
        selected = Math.min(take.steps.length - 1, selected + 1);
        img.src = frameFor(take.steps[selected]);
        updateStepView();
      }));
      armButton = makeButton('Retarget selected hotspot', false, function () {
        armed = !armed;
        armButton.textContent = armed ? 'Click the screenshot to place hotspot' : 'Retarget selected hotspot';
      });
      nav.appendChild(armButton);
      editor.appendChild(nav);
      captionInput = document.createElement('textarea');
      captionInput.rows = 4;
      captionInput.value = captions[selected] || '';
      captionInput.addEventListener('input', function () {
        captions[selected] = captionInput.value.slice(0, 700);
        updateStepView();
      });
      editor.appendChild(labeled('Caption shown to viewers', captionInput));
      labelInput = document.createElement('input');
      labelInput.type = 'text';
      labelInput.value = step.label;
      labelInput.addEventListener('input', function () {
        take.steps[selected].label = labelInput.value.slice(0, 180);
        updateStepView();
      });
      editor.appendChild(labeled('Action label', labelInput));
      var meta = el('p', 'muted');
      meta.setAttribute('data-tour-meta', 'true');
      editor.appendChild(meta);
      var putButton = makeButton('Put tour summary in composer', false, function () {
        ctx.put('Interactive tour draft: ' + take.title + ' — ' + take.steps.length + ' steps. Review exported hotspots and captions before sharing.');
        note(ctx, 'Summary added to composer.');
      });
      editor.appendChild(putButton);
      updateStepView();
    }

    if (take) resetCaptions();
    render();
  }

  function drawHeat(canvas, attempts) {
    var g = canvas.getContext('2d');
    var heat = heatBins(attempts, 12, 8);
    g.fillStyle = '#1b0e21';
    g.fillRect(0, 0, canvas.width, canvas.height);
    var cw = canvas.width / heat.cols;
    var ch = canvas.height / heat.rows;
    for (var r = 0; r < heat.rows; r += 1) {
      for (var c = 0; c < heat.cols; c += 1) {
        var count = heat.cells[r][c];
        if (!count) continue;
        var alpha = heat.max ? count / heat.max : 0;
        g.fillStyle = 'rgba(226,78,184,' + (0.18 + alpha * 0.72) + ')';
        g.fillRect(c * cw + 1, r * ch + 1, cw - 2, ch - 2);
      }
    }
  }

  function mountPractice(root, ctx) {
    var take = hostTake(ctx);
    var savedSettings = ctx && typeof ctx.load === 'function' ? ctx.load('practice-settings', {}) : {};
    var settings = {
      radius: clamp(savedSettings.radius == null ? 0.06 : savedSettings.radius, 0.01, 0.2),
      hintBudget: Math.round(clamp(savedSettings.hintBudget == null ? 5 : savedSettings.hintBudget, 0, 20))
    };
    var course = [];
    var current = 0;
    var attempts = [];
    var misses = 0;
    var hintsLeft = settings.hintBudget;
    var hintsUsed = 0;
    var hitTargets = {};
    var showTarget = false;
    var scene;
    var markerLayer;
    var targetRing;
    var status;
    var heatCanvas;
    var radiusInput;
    var hintInput;

    function resetCourse(useMissed) {
      if (!take) return;
      var source = take.steps.map(function (step, index) { return { step: step, index: index }; }).filter(function (item) {
        if (!isTargetStep(item.step)) return false;
        return !useMissed || !hitTargets[item.index];
      });
      if (useMissed && !source.length) {
        source = take.steps.map(function (step, index) { return { step: step, index: index }; }).filter(function (item) { return isTargetStep(item.step); });
      }
      course = source;
      current = 0;
      attempts = [];
      misses = 0;
      hintsLeft = settings.hintBudget;
      hintsUsed = 0;
      hitTargets = {};
      showTarget = false;
    }

    function totals() {
      var hits = Object.keys(hitTargets).length;
      return scoreCourse({ targets: course.length || 1, hits: hits, hintsUsed: hintsUsed, misses: misses });
    }

    function repaintScene() {
      if (!scene || !take || !course.length) return;
      clear(markerLayer);
      attempts.slice(-250).forEach(function (attempt) {
        var dot = el('span');
        dot.style.position = 'absolute';
        dot.style.width = '10px';
        dot.style.height = '10px';
        dot.style.margin = '-5px 0 0 -5px';
        dot.style.borderRadius = '50%';
        dot.style.left = (attempt.x * 100) + '%';
        dot.style.top = (attempt.y * 100) + '%';
        dot.style.background = attempt.hit ? '#8fe7ad' : '#ff5f7e';
        dot.style.opacity = '0.86';
        markerLayer.appendChild(dot);
      });
      if (targetRing) targetRing.style.display = showTarget && current < course.length ? 'block' : 'none';
      if (targetRing && current < course.length) {
        var step = course[current].step;
        targetRing.style.left = (step.x * 100) + '%';
        targetRing.style.top = (step.y * 100) + '%';
      }
    }

    function updateStatus() {
      if (!status) return;
      clear(status);
      if (!take) return;
      if (!course.length) {
        status.appendChild(el('p', 'warn', 'No click, fill, select, or check actions are available for practice.'));
        return;
      }
      var done = current >= course.length;
      var result = totals();
      var summary = 'Target ' + Math.min(current + 1, course.length) + ' of ' + course.length + ' · hits ' + result.hits + ' · misses ' + misses + ' · hints used ' + hintsUsed;
      status.appendChild(el('p', done ? 'good' : 'muted', done ? 'Course complete: score ' + result.score + ' (' + result.grade + '). ' + summary : summary));
      if (done) status.appendChild(el('p', 'muted', 'Actionable next step: retry missed targets, then compare the heat map with green hit positions.'));
      if (heatCanvas) drawHeat(heatCanvas, attempts);
    }

    function render() {
      clear(root);
      var stack = el('div', 'stack');
      root.appendChild(stack);
      stack.appendChild(el('p', 'muted', 'Practice aim-and-click accuracy against the recording. Radius and scoring are simple viewport-distance heuristics, not visual recognition.'));
      stack.appendChild(sourceRow(ctx, true, function () {
        var next = hostTake(ctx);
        if (next) { take = next; resetCourse(false); render(); note(ctx, 'Selected take loaded for practice.'); }
      }, function () {
        take = browserSample();
        resetCourse(false);
        render();
        note(ctx, 'Example practice course loaded.');
      }));
      if (!take) {
        var empty = el('div', 'card');
        empty.appendChild(el('p', 'muted', 'No demonstration is loaded. Load the selected take or generated example.'));
        stack.appendChild(empty);
        return;
      }
      if (!course.length) resetCourse(false);
      var settingsRow = el('div', 'row card');
      radiusInput = numberInput(Math.round(settings.radius * 100), 1, 20, 1);
      hintInput = numberInput(settings.hintBudget, 0, 20, 1);
      var apply = makeButton('Apply settings', false, function () {
        settings.radius = clamp(Number(radiusInput.value) / 100, 0.01, 0.2);
        settings.hintBudget = Math.round(clamp(Number(hintInput.value), 0, 20));
        ctx.save('practice-settings', settings);
        resetCourse(false);
        render();
        note(ctx, 'Practice settings applied and saved.');
      });
      settingsRow.appendChild(labeled('Target radius (% viewport)', radiusInput));
      settingsRow.appendChild(labeled('Hint budget', hintInput));
      settingsRow.appendChild(apply);
      stack.appendChild(settingsRow);
      var actions = el('div', 'row');
      actions.appendChild(makeButton('Reset course', false, function () { resetCourse(false); render(); }));
      actions.appendChild(makeButton('Retry missed targets', false, function () { resetCourse(true); render(); }));
      actions.appendChild(makeButton('Export standalone HTML', true, function () {
        try {
          ctx.download('playable-practice.html', buildPracticeHtml(take, settings));
          note(ctx, 'Practice simulator exported.');
        } catch (error) { note(ctx, error.message); }
      }));
      actions.appendChild(makeButton('Copy results', false, function () {
        ctx.copy(JSON.stringify(totals(), null, 2));
        note(ctx, 'Practice results copied.');
      }));
      actions.appendChild(makeButton('Put results in composer', false, function () {
        var r = totals();
        ctx.put('Practice result: score ' + r.score + ' (' + r.grade + '), ' + r.hits + '/' + r.targets + ' targets hit, ' + r.misses + ' misses, ' + r.hintsUsed + ' hints used. Retry low-accuracy regions before presenting.');
      }));
      stack.appendChild(actions);
      var grid = el('div', 'grid');
      stack.appendChild(grid);
      var sceneCard = el('div', 'card');
      grid.appendChild(sceneCard);
      scene = el('div');
      scene.style.position = 'relative';
      scene.style.overflow = 'hidden';
      scene.style.borderRadius = '14px';
      scene.style.background = '#160b1b';
      var activeStep = course[current] ? course[current].step : (course[course.length - 1] ? course[course.length - 1].step : take.steps[0]);
      var img = el('img');
      img.alt = 'Practice target frame';
      img.src = frameFor(activeStep);
      img.style.width = '100%';
      img.style.display = 'block';
      scene.appendChild(img);
      markerLayer = el('div');
      markerLayer.style.position = 'absolute';
      markerLayer.style.left = '0';
      markerLayer.style.top = '0';
      markerLayer.style.right = '0';
      markerLayer.style.bottom = '0';
      scene.appendChild(markerLayer);
      targetRing = el('span');
      targetRing.style.position = 'absolute';
      targetRing.style.width = '70px';
      targetRing.style.height = '70px';
      targetRing.style.transform = 'translate(-50%,-50%)';
      targetRing.style.border = '3px solid #ffcf5a';
      targetRing.style.borderRadius = '50%';
      targetRing.style.pointerEvents = 'none';
      targetRing.style.display = 'none';
      scene.appendChild(targetRing);
      var prompt = el('div', 'card');
      prompt.style.position = 'absolute';
      prompt.style.left = '12px';
      prompt.style.right = '12px';
      prompt.style.bottom = '12px';
      prompt.style.margin = '0';
      prompt.style.padding = '10px';
      scene.appendChild(prompt);
      function promptText() {
        clear(prompt);
        if (current < course.length) prompt.appendChild(el('strong', '', 'Find and click: ' + course[current].step.label));
        else prompt.appendChild(el('strong', '', 'Course complete'));
      }
      promptText();
      scene.addEventListener('click', function (event) {
        if (current >= course.length) return;
        var rect = scene.getBoundingClientRect();
        var item = course[current];
        var grade = gradeAttempt(item.step, (event.clientX - rect.left) / rect.width, (event.clientY - rect.top) / rect.height, settings);
        attempts.push({ x: grade.x, y: grade.y, hit: grade.hit, target: item.index });
        if (attempts.length > 1000) attempts.shift();
        if (grade.hit) {
          hitTargets[item.index] = true;
          current += 1;
          showTarget = false;
          note(ctx, 'Hit. ' + Math.max(0, course.length - current) + ' target(s) remain.');
          if (current < course.length) img.src = frameFor(course[current].step);
        } else {
          misses += 1;
          note(ctx, 'Miss by ' + Math.round(grade.distance * 100) + '% of viewport distance. Adjust aim and retry.');
        }
        promptText();
        repaintScene();
        updateStatus();
      });
      sceneCard.appendChild(scene);
      var side = el('div', 'card stack');
      grid.appendChild(side);
      side.appendChild(el('h3', '', 'Progress and click heat'));
      status = el('div');
      side.appendChild(status);
      var hint = makeButton('Use hint', true, function () {
        if (hintsLeft < 1) { note(ctx, 'No hints remain.'); return; }
        hintsLeft -= 1;
        hintsUsed += 1;
        showTarget = true;
        repaintScene();
        updateStatus();
      });
      side.appendChild(hint);
      heatCanvas = document.createElement('canvas');
      heatCanvas.width = 360;
      heatCanvas.height = 220;
      heatCanvas.style.width = '100%';
      heatCanvas.style.borderRadius = '12px';
      side.appendChild(heatCanvas);
      side.appendChild(el('p', 'muted', 'Heat aggregates all attempts. Clusters away from the target reveal systematic aiming errors.'));
      repaintScene();
      updateStatus();
    }

    render();
  }

  function collectTakes(ctx) {
    var result = [];
    var seen = {};
    function add(raw) {
      if (!raw) return;
      try {
        var take = normalizeTake(raw);
        var key = take.id + '|' + take.title;
        if (!seen[key]) {
          seen[key] = true;
          result.push(take);
        }
      } catch (error) {}
    }
    if (ctx && ctx.take) add(ctx.take);
    if (ctx && Array.isArray(ctx.takes)) ctx.takes.forEach(add);
    return result;
  }

  function mountBranches(root, ctx) {
    var takes = collectTakes(ctx);
    var graph = null;
    var validation = null;
    var previewNode = '';
    var previewStep = 0;
    var edgeFrom;
    var edgeTo;
    var edgeLabel;
    var validationBox;

    function validateAndPaint() {
      if (!validationBox) return;
      clear(validationBox);
      if (!graph) return;
      validation = validateBranchGraph(graph);
      validationBox.appendChild(el('p', validation.ok ? 'good' : 'bad', validation.ok ? 'Graph is reachable and exportable.' : 'Graph needs attention.'));
      validation.errors.slice(0, 6).forEach(function (message) { validationBox.appendChild(el('p', 'bad', message)); });
      validation.warnings.slice(0, 6).forEach(function (message) { validationBox.appendChild(el('p', 'warn', message)); });
      validationBox.appendChild(el('p', 'muted', 'Heuristic: shared state is inferred by matching kind, selector, and path prefixes. Visually equivalent states can be missed.'));
    }

    function buildFrom(chosen) {
      if (!Array.isArray(chosen) || chosen.length < 2) {
        note(ctx, 'Select at least two takes that diverge from a shared state.');
        return;
      }
      try {
        graph = graphFromTakes(chosen);
        previewNode = graph.start;
        previewStep = 0;
        render();
        note(ctx, 'Branch graph created from shared prefix.');
      } catch (error) { note(ctx, error.message); }
    }

    function loadExamples() {
      takes = browserBranchSamples();
      graph = graphFromTakes(takes);
      previewNode = graph.start;
      previewStep = 0;
      render();
      note(ctx, 'Example branching paths loaded.');
    }

    function nodeBy(id) {
      return graph.nodes.filter(function (node) { return node.id === id; })[0];
    }

    function renderPreview(container) {
      clear(container);
      if (!graph) return;
      var node = nodeBy(previewNode) || nodeBy(graph.start);
      if (!node) return;
      previewNode = node.id;
      container.appendChild(el('h3', '', 'Preview: ' + node.title));
      var steps = node.take.steps;
      if (previewStep < steps.length) {
        var step = steps[previewStep];
        var scene = el('div');
        scene.style.position = 'relative';
        scene.style.overflow = 'hidden';
        scene.style.borderRadius = '12px';
        var img = el('img');
        img.alt = 'Branch preview frame';
        img.src = frameFor(step);
        img.style.width = '100%';
        img.style.display = 'block';
        scene.appendChild(img);
        var hot = el('span');
        hot.style.position = 'absolute';
        hot.style.width = '28px';
        hot.style.height = '28px';
        hot.style.margin = '-14px 0 0 -14px';
        hot.style.borderRadius = '50%';
        hot.style.background = '#ffcf5a';
        hot.style.left = (step.x * 100) + '%';
        hot.style.top = (step.y * 100) + '%';
        scene.appendChild(hot);
        container.appendChild(scene);
        container.appendChild(el('p', '', captionFor(step, previewStep)));
        container.appendChild(makeButton('Continue preview', true, function () {
          previewStep += 1;
          render();
        }));
      } else {
        if (node.ending) container.appendChild(el('p', 'good', 'Ending reached.'));
        var row = el('div', 'row');
        graph.edges.filter(function (edge) { return edge.from === node.id; }).forEach(function (edge) {
          row.appendChild(makeButton(edge.label || 'Continue', true, function () {
            previewNode = edge.to;
            previewStep = 0;
            render();
          }));
        });
        if (!row.children.length) row.appendChild(el('span', 'muted', 'No branches leave this node.'));
        container.appendChild(row);
      }
      container.appendChild(makeButton('Restart preview', false, function () {
        previewNode = graph.start;
        previewStep = 0;
        render();
      }));
    }

    function render() {
      clear(root);
      var stack = el('div', 'stack');
      root.appendChild(stack);
      stack.appendChild(el('p', 'muted', 'Combine recordings that diverge from the same product state into a branching demo. Edit choices and validate reachability before export.'));
      var source = el('div', 'card stack');
      stack.appendChild(source);
      source.appendChild(el('h3', '', 'Source takes'));
      var checks = [];
      if (!takes.length) source.appendChild(el('p', 'muted', 'No recorded takes are available.'));
      takes.forEach(function (take) {
        var box = document.createElement('input');
        box.type = 'checkbox';
        box.checked = true;
        var label = labeled(take.title + ' (' + take.steps.length + ' steps)', box);
        label.style.flexDirection = 'row-reverse';
        checks.push({ take: take, box: box });
        source.appendChild(label);
      });
      var sourceButtons = el('div', 'row');
      sourceButtons.appendChild(makeButton('Build graph from checked takes', true, function () {
        buildFrom(checks.filter(function (item) { return item.box.checked; }).map(function (item) { return item.take; }));
      }));
      sourceButtons.appendChild(makeButton('Load example branches', false, loadExamples));
      source.appendChild(sourceButtons);
      if (!graph) return;
      validationBox = el('div', 'card');
      stack.appendChild(validationBox);
      var actions = el('div', 'row');
      actions.appendChild(makeButton('Export branching HTML', true, function () {
        try {
          ctx.download('playable-branches.html', buildBranchHtml(graph));
          note(ctx, 'Branching experience exported.');
        } catch (error) { note(ctx, error.message); }
      }));
      actions.appendChild(makeButton('Copy graph JSON', false, function () {
        ctx.copy(JSON.stringify(graph, null, 2));
        note(ctx, 'Graph copied.');
      }));
      actions.appendChild(makeButton('Put validation in composer', false, function () {
        var v = validateBranchGraph(graph);
        ctx.put('Branch demo validation: ' + (v.ok ? 'passing' : 'failing') + '. Errors: ' + (v.errors.join('; ') || 'none') + '. Warnings: ' + (v.warnings.join('; ') || 'none'));
      }));
      stack.appendChild(actions);
      var nodesGrid = el('div', 'grid');
      stack.appendChild(nodesGrid);
      graph.nodes.forEach(function (node) {
        var card = el('div', 'card stack');
        nodesGrid.appendChild(card);
        var title = document.createElement('input');
        title.type = 'text';
        title.value = node.title;
        title.addEventListener('input', function () {
          node.title = title.value.slice(0, 140);
          validateAndPaint();
        });
        card.appendChild(labeled('Node title', title));
        card.appendChild(el('p', 'muted', node.id + ' · ' + node.take.steps.length + ' captured steps' + (node.id === graph.start ? ' · start' : '')));
        var ending = document.createElement('input');
        ending.type = 'checkbox';
        ending.checked = node.ending;
        ending.addEventListener('change', function () {
          node.ending = ending.checked;
          validateAndPaint();
        });
        var endLabel = labeled('Terminal ending', ending);
        endLabel.style.flexDirection = 'row-reverse';
        card.appendChild(endLabel);
        card.appendChild(makeButton('Set as start', node.id === graph.start, function () {
          graph.start = node.id;
          previewNode = node.id;
          previewStep = 0;
          render();
        }));
      });
      var edgeCard = el('div', 'card stack');
      stack.appendChild(edgeCard);
      edgeCard.appendChild(el('h3', '', 'Branches'));
      edgeFrom = document.createElement('select');
      edgeTo = document.createElement('select');
      graph.nodes.forEach(function (node) {
        [edgeFrom, edgeTo].forEach(function (select) {
          var option = document.createElement('option');
          option.value = node.id;
          option.textContent = node.title;
          select.appendChild(option);
        });
      });
      if (graph.nodes[1]) edgeTo.value = graph.nodes[1].id;
      edgeLabel = document.createElement('input');
      edgeLabel.type = 'text';
      edgeLabel.value = 'Try this path';
      var edgeRow = el('div', 'row');
      edgeRow.appendChild(labeled('From', edgeFrom));
      edgeRow.appendChild(labeled('To', edgeTo));
      edgeRow.appendChild(labeled('Choice label', edgeLabel));
      edgeRow.appendChild(makeButton('Add branch', true, function () {
        try {
          graph = addBranchEdge(graph, edgeFrom.value, edgeTo.value, edgeLabel.value);
          render();
          note(ctx, 'Branch added.');
        } catch (error) { note(ctx, error.message); }
      }));
      edgeCard.appendChild(edgeRow);
      graph.edges.forEach(function (edge, index) {
        var row = el('div', 'row');
        row.style.alignItems = 'center';
        var input = document.createElement('input');
        input.type = 'text';
        input.value = edge.label;
        input.addEventListener('input', function () {
          edge.label = input.value.slice(0, 120);
        });
        row.appendChild(el('span', 'muted', (nodeBy(edge.from) || {}).title + ' → ' + (nodeBy(edge.to) || {}).title));
        row.appendChild(input);
        row.appendChild(makeButton('Remove', false, function () {
          graph.edges.splice(index, 1);
          render();
        }));
        edgeCard.appendChild(row);
      });
      var preview = el('div', 'card stack');
      stack.appendChild(preview);
      renderPreview(preview);
      validateAndPaint();
    }

    render();
  }

  function mountStage(root, ctx) {
    var take = hostTake(ctx);
    var speed = 1;
    var holds = [];
    var timeline = null;
    var position = 0;
    var playing = false;
    var timer = null;
    var startedAt = 0;
    var sceneImg;
    var ring;
    var captionBox;
    var seek;
    var timeBox;
    var playButton;

    function stopTimer() {
      if (timer) clearInterval(timer);
      timer = null;
      playing = false;
    }

    function rebuild() {
      if (!take) return;
      timeline = buildTimeline(take, { speed: speed, holds: holds });
      position = Math.min(position, timeline.total);
    }

    function itemAt(pos) {
      if (!timeline) return null;
      for (var i = 0; i < timeline.items.length; i += 1) {
        if (pos < timeline.items[i].end) return timeline.items[i];
      }
      return timeline.items[timeline.items.length - 1] || null;
    }

    function paint() {
      if (!timeline || !sceneImg) return;
      var item = itemAt(position);
      if (!item) return;
      var step = take.steps[item.index];
      var src = frameFor(step);
      if (sceneImg.getAttribute('src') !== src) sceneImg.src = src;
      sceneImg.style.transition = 'transform 620ms ease';
      sceneImg.style.transform = 'scale(' + item.zoom + ')';
      sceneImg.style.transformOrigin = (item.x * 100) + '% ' + (item.y * 100) + '%';
      ring.style.left = (item.x * 100) + '%';
      ring.style.top = (item.y * 100) + '%';
      captionBox.textContent = item.caption;
      if (seek) {
        seek.max = String(Math.ceil(timeline.total));
        seek.value = String(Math.floor(position));
      }
      if (timeBox) timeBox.textContent = formatClock(position) + ' / ' + formatClock(timeline.total);
    }

    function tick() {
      if (!ctx.alive()) {
        stopTimer();
        return;
      }
      position = Date.now() - startedAt;
      if (position >= timeline.total) {
        position = timeline.total;
        stopTimer();
        if (playButton) playButton.textContent = 'Play again';
      }
      paint();
    }

    function play() {
      if (!timeline || !timeline.total) return;
      if (position >= timeline.total) position = 0;
      playing = true;
      startedAt = Date.now() - position;
      if (timer) clearInterval(timer);
      timer = setInterval(tick, 80);
    }

    function load(nextTake, message) {
      stopTimer();
      take = normalizeTake(nextTake);
      holds = take.steps.map(function () { return 1500; });
      position = 0;
      rebuild();
      render();
      note(ctx, message || 'Stage show loaded.');
    }

    function render() {
      stopTimer();
      clear(root);
      var stack = el('div', 'stack');
      root.appendChild(stack);
      stack.appendChild(el('p', 'muted', 'Create a timed stage show with zoomed highlights, captions, variable holds, seek, and a self-playing export.'));
      stack.appendChild(sourceRow(ctx, true, function () {
        var next = hostTake(ctx);
        if (next) load(next, 'Selected take loaded on stage.');
      }, function () { load(browserSample(), 'Example stage show loaded.'); }));
      if (!take) {
        var empty = el('div', 'card');
        empty.appendChild(el('p', 'muted', 'No demonstration is loaded. Load a take or the generated example.'));
        stack.appendChild(empty);
        return;
      }
      rebuild();
      var controls = el('div', 'row card');
      playButton = makeButton('Play', true, function () {
        if (playing) {
          stopTimer();
          playButton.textContent = 'Play';
        } else {
          play();
          playButton.textContent = 'Pause';
        }
      });
      controls.appendChild(playButton);
      seek = document.createElement('input');
      seek.type = 'range';
      seek.min = '0';
      seek.max = String(Math.ceil(timeline.total));
      seek.step = '100';
      seek.value = '0';
      seek.style.flex = '1';
      seek.addEventListener('input', function () {
        position = clamp(Number(seek.value), 0, timeline.total);
        if (playing) startedAt = Date.now() - position;
        paint();
      });
      controls.appendChild(seek);
      timeBox = el('span', 'muted');
      controls.appendChild(timeBox);
      var speedInput = numberInput(speed, 0.25, 4, 0.25);
      speedInput.addEventListener('change', function () {
        speed = clamp(Number(speedInput.value) || 1, 0.25, 4);
        rebuild();
        paint();
      });
      controls.appendChild(labeled('Speed ×', speedInput));
      controls.appendChild(makeButton('Export self-playing HTML', true, function () {
        try {
          ctx.download('playable-stage-show.html', buildStageHtml(take, { speed: speed, holds: holds }));
          note(ctx, 'Stage show exported.');
        } catch (error) { note(ctx, error.message); }
      }));
      controls.appendChild(makeButton('Copy timeline summary', false, function () {
        ctx.copy(timeline.items.map(function (item) {
          return formatClock(item.start) + '–' + formatClock(item.end) + ' ' + item.caption;
        }).join('\n'));
        note(ctx, 'Timeline copied.');
      }));
      stack.appendChild(controls);
      var grid = el('div', 'grid');
      stack.appendChild(grid);
      var sceneCard = el('div', 'card');
      grid.appendChild(sceneCard);
      var scene = el('div');
      scene.style.position = 'relative';
      scene.style.overflow = 'hidden';
      scene.style.borderRadius = '14px';
      scene.style.background = '#160b1b';
      sceneImg = el('img');
      sceneImg.alt = 'Stage playback frame';
      sceneImg.style.width = '100%';
      sceneImg.style.display = 'block';
      scene.appendChild(sceneImg);
      ring = el('span');
      ring.style.position = 'absolute';
      ring.style.width = '74px';
      ring.style.height = '74px';
      ring.style.margin = '-37px 0 0 -37px';
      ring.style.border = '3px solid #ffcf5a';
      ring.style.borderRadius = '18px';
      ring.style.boxShadow = '0 0 0 9999px rgba(12,4,15,.26)';
      ring.style.transition = 'left 500ms ease, top 500ms ease';
      scene.appendChild(ring);
      captionBox = el('div', 'card');
      captionBox.style.position = 'absolute';
      captionBox.style.left = '12px';
      captionBox.style.right = '12px';
      captionBox.style.bottom = '12px';
      captionBox.style.margin = '0';
      captionBox.style.padding = '10px';
      scene.appendChild(captionBox);
      sceneCard.appendChild(scene);
      var holdCard = el('div', 'card stack');
      grid.appendChild(holdCard);
      holdCard.appendChild(el('h3', '', 'Variable holds'));
      var applyAll = document.createElement('input');
      applyAll.type = 'number';
      applyAll.min = '0';
      applyAll.max = '10000';
      applyAll.step = '100';
      applyAll.value = '1500';
      var applyRow = el('div', 'row');
      applyRow.appendChild(labeled('Hold all steps (ms)', applyAll));
      applyRow.appendChild(makeButton('Apply to all', false, function () {
        var value = clamp(Number(applyAll.value), 0, 10000);
        holds = holds.map(function () { return value; });
        rebuild();
        render();
      }));
      holdCard.appendChild(applyRow);
      take.steps.slice(0, 30).forEach(function (step, index) {
        var row = el('div', 'row');
        var input = numberInput(holds[index] == null ? 1500 : holds[index], 0, 10000, 100);
        input.addEventListener('input', function () {
          holds[index] = clamp(Number(input.value), 0, 10000);
          rebuild();
          paint();
        });
        row.appendChild(el('span', 'muted', String(index + 1) + '. ' + step.label));
        row.appendChild(input);
        holdCard.appendChild(row);
      });
      if (take.steps.length > 30) holdCard.appendChild(el('p', 'warn', 'Only the first 30 steps are editable in this panel to keep large recordings responsive.'));
      paint();
    }

    if (take) {
      holds = take.steps.map(function () { return 1500; });
      rebuild();
    }
    render();
  }

  function loadImage(src) {
    return new Promise(function (resolve, reject) {
      var img = document.createElement('img');
      img.onload = function () { resolve(img); };
      img.onerror = function () { reject(new Error('A frame image could not be decoded.')); };
      img.src = src;
    });
  }

  function paintCrop(canvas, image, step, size, number, after) {
    var g = canvas.getContext('2d');
    canvas.width = 520;
    canvas.height = 320;
    var crop = computeCrop(step, image.naturalWidth || image.width, image.naturalHeight || image.height, size);
    g.imageSmoothingEnabled = true;
    g.drawImage(image, crop.x, crop.y, crop.width, crop.height, 0, 0, canvas.width, canvas.height);
    var sx = canvas.width / crop.width;
    var sy = canvas.height / crop.height;
    var x = crop.markerX * sx;
    var y = crop.markerY * sy;
    g.lineWidth = 4;
    g.strokeStyle = after ? '#9be7ff' : '#ffcf5a';
    g.beginPath();
    g.arc(x, y, 24, 0, Math.PI * 2);
    g.stroke();
    g.fillStyle = after ? '#17384a' : '#4a2b12';
    g.beginPath();
    g.arc(x, y, 15, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = '#fff8dc';
    g.font = '700 14px Segoe UI, Arial';
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.fillText(String(number), x, y);
    g.fillStyle = 'rgba(22,9,28,.78)';
    g.fillRect(0, 0, 104, 30);
    g.fillStyle = '#f7eff9';
    g.font = '700 13px Segoe UI, Arial';
    g.textAlign = 'left';
    g.fillText(after ? 'AFTER' : 'BEFORE', 10, 16);
  }

  function paintMissingCrop(canvas, number, after) {
    var g = canvas.getContext('2d');
    canvas.width = 520;
    canvas.height = 320;
    g.fillStyle = '#211127';
    g.fillRect(0, 0, canvas.width, canvas.height);
    g.fillStyle = '#c9aec9';
    g.font = '700 20px Segoe UI, Arial';
    g.fillText('Frame unavailable', 165, 145);
    g.fillStyle = after ? '#9be7ff' : '#ffcf5a';
    g.font = '700 15px Segoe UI, Arial';
    g.fillText((after ? 'After' : 'Before') + ' · step ' + number, 185, 178);
  }

  function cropDataUrl(source, step, size, number, after) {
    return loadImage(source).then(function (image) {
      var canvas = document.createElement('canvas');
      paintCrop(canvas, image, step, size, number, after);
      return canvas.toDataURL('image/jpeg', 0.78);
    }).catch(function () {
      var canvas = document.createElement('canvas');
      paintMissingCrop(canvas, number, after);
      return canvas.toDataURL('image/jpeg', 0.78);
    });
  }

  function mountManual(root, ctx) {
    var take = hostTake(ctx);
    var edits = [];
    var cropSize = 0.34;
    var canvases = [];

    function resetEdits() {
      edits = take ? take.steps.map(function (step, index) {
        return { title: captionFor(step, index), detail: detailFor(step) };
      }) : [];
    }

    function paintAll() {
      if (!take) return;
      canvases.forEach(function (item) {
        var step = take.steps[item.index];
        var sourceStep = item.after && take.steps[item.index + 1] ? take.steps[item.index + 1] : step;
        var src = sourceStep.frame || makeMissingFrame(sourceStep);
        loadImage(src).then(function (image) {
          if (!ctx.alive()) return;
          paintCrop(item.canvas, image, step, cropSize, item.index + 1, item.after);
        }).catch(function () {
          if (!ctx.alive()) return;
          paintMissingCrop(item.canvas, item.index + 1, item.after);
        });
      });
    }

    function load(nextTake, message) {
      take = normalizeTake(nextTake);
      resetEdits();
      render();
      note(ctx, message || 'Manual source loaded.');
    }

    function render() {
      clear(root);
      canvases = [];
      var stack = el('div', 'stack');
      root.appendChild(stack);
      stack.appendChild(el('p', 'muted', 'Create an illustrated field manual with editable numbered instructions and cropped before/after detail views.'));
      stack.appendChild(sourceRow(ctx, true, function () {
        var next = hostTake(ctx);
        if (next) load(next, 'Selected take loaded for manual.');
      }, function () { load(browserSample(), 'Example manual loaded.'); }));
      if (!take) {
        var empty = el('div', 'card');
        empty.appendChild(el('p', 'muted', 'No demonstration is loaded. Load the selected take or generated example.'));
        stack.appendChild(empty);
        return;
      }
      var controls = el('div', 'row card');
      var cropInput = document.createElement('input');
      cropInput.type = 'range';
      cropInput.min = '0.18';
      cropInput.max = '0.65';
      cropInput.step = '0.02';
      cropInput.value = String(cropSize);
      cropInput.addEventListener('input', function () {
        cropSize = clamp(Number(cropInput.value), 0.18, 0.65);
        paintAll();
      });
      controls.appendChild(labeled('Crop tightness', cropInput));
      controls.appendChild(makeButton('Export printable HTML', true, function () {
        var button = this;
        button.disabled = true;
        var entries = manualEntries(take, edits).slice(0, 20);
        var jobs = entries.map(function (entry, index) {
          var step = take.steps[index];
          var beforeStep = step;
          var afterStep = take.steps[index + 1] || step;
          var repeated = !take.steps[index + 1] || !afterStep.frame;
          var beforeSrc = beforeStep.frame || makeMissingFrame(beforeStep);
          var afterSrc = afterStep.frame || beforeSrc;
          return Promise.all([
            cropDataUrl(beforeSrc, step, cropSize, index + 1, false),
            cropDataUrl(afterSrc, step, cropSize, index + 1, true)
          ]).then(function (images) {
            entry.before = images[0];
            entry.after = images[1];
            entry.afterRepeated = repeated;
            return entry;
          });
        });
        Promise.all(jobs).then(function (ready) {
          ctx.download('playable-field-manual.html', buildManualHtml(ready, take.title + ' field manual'));
          note(ctx, 'Printable field manual exported.');
        }).catch(function (error) {
          note(ctx, error.message);
        }).finally(function () {
          button.disabled = false;
        });
      }));
      controls.appendChild(makeButton('Copy step outline', false, function () {
        ctx.copy(manualEntries(take, edits).map(function (entry) {
          return entry.number + '. ' + entry.title + ' — ' + entry.detail;
        }).join('\n'));
        note(ctx, 'Manual outline copied.');
      }));
      stack.appendChild(controls);
      var shown = Math.min(take.steps.length, 20);
      for (var i = 0; i < shown; i += 1) (function (index) {
        var step = take.steps[index];
        var card = el('div', 'card stack');
        stack.appendChild(card);
        var head = el('div', 'row');
        head.appendChild(el('strong', '', 'Step ' + (index + 1)));
        head.appendChild(el('span', 'muted', step.kind + (step.path ? ' · ' + step.path : '')));
        card.appendChild(head);
        var title = document.createElement('input');
        title.type = 'text';
        title.value = edits[index] ? edits[index].title : captionFor(step, index);
        title.addEventListener('input', function () {
          edits[index].title = title.value.slice(0, 160);
        });
        card.appendChild(labeled('Instruction title', title));
        var detail = document.createElement('textarea');
        detail.rows = 3;
        detail.value = edits[index] ? edits[index].detail : detailFor(step);
        detail.addEventListener('input', function () {
          edits[index].detail = detail.value.slice(0, 700);
        });
        card.appendChild(labeled('What to check and do', detail));
        var pair = el('div', 'grid');
        card.appendChild(pair);
        ['before', 'after'].forEach(function (kind) {
          var box = el('div', 'stack');
          box.appendChild(el('span', 'muted', kind === 'before' ? 'Before action' : 'After action'));
          var canvas = document.createElement('canvas');
          canvas.width = 520;
          canvas.height = 320;
          canvas.style.width = '100%';
          canvas.style.borderRadius = '12px';
          box.appendChild(canvas);
          pair.appendChild(box);
          canvases.push({ canvas: canvas, index: index, after: kind === 'after' });
        });
      })(i);
      if (take.steps.length > shown) {
        var capNote = el('div', 'card');
        capNote.appendChild(el('p', 'warn', 'Showing the first 20 steps to keep editing and export size manageable.'));
        stack.appendChild(capNote);
      }
      paintAll();
    }

    if (take) resetEdits();
    render();
  }

  var engine = {
    normalizeTake: normalizeTake,
    normalizeStep: normalizeStep,
    makeSampleTake: makeSampleTake,
    makeSampleBranchTakes: makeSampleBranchTakes,
    cloneTake: cloneTake,
    isTargetStep: isTargetStep,
    captionFor: captionFor,
    detailFor: detailFor,
    moveHotspot: moveHotspot,
    gradeAttempt: gradeAttempt,
    scoreCourse: scoreCourse,
    heatBins: heatBins,
    sharedPrefixLength: sharedPrefixLength,
    graphFromTakes: graphFromTakes,
    normalizeBranchGraph: normalizeBranchGraph,
    validateBranchGraph: validateBranchGraph,
    addBranchEdge: addBranchEdge,
    buildTimeline: buildTimeline,
    formatClock: formatClock,
    computeCrop: computeCrop,
    manualEntries: manualEntries,
    escapeHtml: escapeHtml,
    scriptJson: scriptJson,
    cleanFrame: cleanFrame,
    buildTourHtml: buildTourHtml,
    buildPracticeHtml: buildPracticeHtml,
    buildBranchHtml: buildBranchHtml,
    buildStageHtml: buildStageHtml,
    buildManualHtml: buildManualHtml
  };

  var suite = {
    id: 'playable',
    title: 'Playable launch demos',
    tools: [
      { id: 'playable-1', title: 'Screenshot tour', description: 'Build an editable interactive hotspot tour and standalone launch artifact.', mount: mountTour },
      { id: 'playable-2', title: 'Practice simulator', description: 'Turn recorded actions into a scored aim-and-click training course.', mount: mountPractice },
      { id: 'playable-3', title: 'Path branching demo', description: 'Combine diverging takes into a validated choose-your-path web experience.', mount: mountBranches },
      { id: 'playable-4', title: 'Timed stage show', description: 'Present screenshots as a timed motion sequence with highlights, captions, and seek.', mount: mountStage },
      { id: 'playable-5', title: 'Visual field manual', description: 'Crop annotated before-and-after details into a printable illustrated guide.', mount: mountManual }
    ],
    engine: engine
  };

  var hostWindow = typeof window !== 'undefined' ? window : (global && global.window);
  if (hostWindow && hostWindow.McLab && typeof hostWindow.McLab.register === 'function') {
    hostWindow.McLab.register(suite);
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = suite;
})(typeof globalThis !== 'undefined' ? globalThis : this);
