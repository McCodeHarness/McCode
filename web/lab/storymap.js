(function (host) {
  'use strict';

  var EDGE_SEP = '\u0001';
  var COMBO_SEP = '\u0002';
  var MAX_TAKES = 12;
  var MAX_STEPS = 120;

  function isObject(value) {
    return value !== null && typeof value === 'object';
  }

  function copyJson(value) {
    return JSON.parse(JSON.stringify(value));
  }

  function canonicalPath(value) {
    var text = String(value || '/').trim();
    if (/^https?:\/\//i.test(text)) {
      try {
        text = new URL(text).pathname;
      } catch (error) {
        text = '/';
      }
    }
    text = text.split(/[?#]/)[0] || '/';
    if (text.charAt(0) !== '/') text = '/' + text;
    text = text.replace(/[/]+/g, '/');
    text = text.split('/').map(function (part) {
      return /^\d+$/.test(part) ? ':id' : part;
    }).join('/');
    if (text.length > 1) text = text.replace(/[/]+$/, '');
    return text || '/';
  }

  function cleanText(value) {
    return String(value || '').replace(/\s+/g, ' ').trim();
  }

  function normalizeStep(raw, index) {
    raw = isObject(raw) ? raw : {};
    var kinds = ['click', 'fill', 'select', 'check', 'navigate', 'assert'];
    var kind = kinds.indexOf(raw.kind) >= 0 ? raw.kind : 'click';
    var time = Number(raw.time);
    var step = {
      id: String(raw.id || 'step-' + (index + 1)),
      kind: kind,
      label: cleanText(raw.label || kind),
      selector: String(raw.selector || ''),
      path: canonicalPath(raw.path || '/'),
      value: String(raw.value || ''),
      time: isFinite(time) && time >= 0 ? time : index * 500,
      expected: String(raw.expected || '')
    };
    if (isFinite(Number(raw.x))) step.x = Number(raw.x);
    if (isFinite(Number(raw.y))) step.y = Number(raw.y);
    return step;
  }

  function normalizeTake(raw, index) {
    raw = isObject(raw) ? raw : {};
    var steps = Array.isArray(raw.steps) ? raw.steps.slice(0, MAX_STEPS).map(normalizeStep) : [];
    return {
      id: String(raw.id || 'take-' + (index + 1)),
      title: cleanText(raw.title || 'Demonstration ' + (index + 1)),
      url: String(raw.url || ''),
      steps: steps,
      truncated: Array.isArray(raw.steps) && raw.steps.length > MAX_STEPS
    };
  }

  function normalizeTakeList(input, minimum) {
    var source = Array.isArray(input) ? input : (input ? [input] : []);
    var takes = source.slice(0, MAX_TAKES).map(normalizeTake).filter(function (take) {
      return take.steps.length > 0;
    });
    if (takes.length < (minimum || 1)) {
      throw new Error('At least ' + (minimum || 1) + ' non-empty demonstration take(s) are required.');
    }
    return takes;
  }

  function copyStep(step) {
    var copy = {
      id: String(step.id || ''),
      kind: step.kind,
      label: String(step.label || ''),
      selector: String(step.selector || ''),
      path: canonicalPath(step.path),
      value: String(step.value || ''),
      time: Number(step.time) || 0,
      expected: String(step.expected || '')
    };
    if (isFinite(Number(step.x))) copy.x = Number(step.x);
    if (isFinite(Number(step.y))) copy.y = Number(step.y);
    return copy;
  }

  function stepSignature(step, includeValue) {
    return [
      step.kind,
      canonicalPath(step.path),
      cleanText(step.selector).toLowerCase(),
      cleanText(step.label).toLowerCase(),
      includeValue ? cleanText(step.value).toLowerCase() : ''
    ].join('|');
  }

  function edgeId(from, to) {
    return canonicalPath(from) + EDGE_SEP + canonicalPath(to);
  }

  function splitEdgeId(id) {
    var parts = String(id).split(EDGE_SEP);
    return { from: parts[0] || '/', to: parts[1] || '/' };
  }

  function listEndpoints(input) {
    var takes = normalizeTakeList(input, 1);
    var pairs = [];
    var pairMap = Object.create(null);
    takes.forEach(function (take) {
      var start = take.steps[0].path;
      var end = take.steps[take.steps.length - 1].path;
      var key = start + EDGE_SEP + end;
      if (!pairMap[key]) {
        pairMap[key] = { start: start, end: end, count: 0, titles: [] };
        pairs.push(pairMap[key]);
      }
      pairMap[key].count += 1;
      pairMap[key].titles.push(take.title);
    });
    return {
      starts: uniqueSorted(pairs.map(function (p) { return p.start; })),
      ends: uniqueSorted(pairs.map(function (p) { return p.end; })),
      pairs: pairs
    };
  }

  function uniqueSorted(values) {
    var seen = Object.create(null);
    values.forEach(function (value) { seen[value] = true; });
    return Object.keys(seen).sort();
  }

  function buildRouteAtlas(input) {
    var takes = normalizeTakeList(input, 1);
    var nodeMap = Object.create(null);
    var edgeMap = Object.create(null);
    var sequences = [];
    var truncated = false;

    function rememberNode(path, take) {
      if (!nodeMap[path]) {
        nodeMap[path] = { id: path, path: path, visits: 0, takes: [], inDegree: 0, outDegree: 0 };
      }
      nodeMap[path].visits += 1;
      if (nodeMap[path].takes.indexOf(take.title) < 0) nodeMap[path].takes.push(take.title);
      return nodeMap[path];
    }

    takes.forEach(function (take, takeIndex) {
      truncated = truncated || take.truncated;
      var state = canonicalPath(take.steps[0].path || take.url);
      rememberNode(state, take);
      var buffer = [];
      var edgeIds = [];
      var states = [state];

      take.steps.forEach(function (step, stepIndex) {
        var next = canonicalPath(step.path || state);
        if (next !== state) {
          var id = edgeId(state, next);
          if (!edgeMap[id]) {
            edgeMap[id] = { id: id, from: state, to: next, count: 0, examples: [] };
          }
          var edge = edgeMap[id];
          edge.count += 1;
          if (edge.examples.length < 4) {
            edge.examples.push({
              takeId: take.id,
              takeTitle: take.title,
              stepIndex: stepIndex,
              segment: buffer.concat([step]).slice(-20).map(copyStep)
            });
          }
          edgeIds.push(id);
          rememberNode(next, take);
          states.push(next);
          buffer = [];
          state = next;
        } else {
          buffer.push(step);
        }
      });
      sequences.push({ takeId: take.id, title: take.title, states: states, edgeIds: edgeIds });
    });

    var edges = Object.keys(edgeMap).map(function (key) { return edgeMap[key]; });
    edges.forEach(function (edge) {
      if (nodeMap[edge.from]) nodeMap[edge.from].outDegree += 1;
      if (nodeMap[edge.to]) nodeMap[edge.to].inDegree += 1;
    });
    edges.sort(function (a, b) { return b.count - a.count || a.id.localeCompare(b.id); });
    var nodes = Object.keys(nodeMap).map(function (key) { return nodeMap[key]; });
    nodes.sort(function (a, b) { return b.visits - a.visits || a.path.localeCompare(b.path); });
    var warnings = [];
    if (truncated) warnings.push('Very long demonstrations were capped at ' + MAX_STEPS + ' steps each.');
    if (!edges.length) warnings.push('No route transitions were detected; check that navigate steps carry destination pathnames.');
    return {
      nodes: nodes,
      edges: edges,
      sequences: sequences,
      stats: { takeCount: takes.length, nodeCount: nodes.length, edgeCount: edges.length },
      warnings: warnings
    };
  }

  function inspectEdge(atlas, id) {
    if (!atlas || !Array.isArray(atlas.edges)) throw new Error('A route atlas is required.');
    var edge = atlas.edges.filter(function (item) { return item.id === id; })[0];
    if (!edge) throw new Error('The requested transition is not present in the atlas.');
    return copyJson(edge);
  }

  function findRoute(atlas, start, end) {
    if (!atlas || !Array.isArray(atlas.edges)) throw new Error('A route atlas is required.');
    start = canonicalPath(start);
    end = canonicalPath(end);
    if (start === end) return [];
    var adjacency = Object.create(null);
    atlas.edges.forEach(function (edge) {
      if (!adjacency[edge.from]) adjacency[edge.from] = [];
      adjacency[edge.from].push(edge);
    });
    Object.keys(adjacency).forEach(function (key) {
      adjacency[key].sort(function (a, b) { return b.count - a.count; });
    });
    var queue = [start];
    var seen = Object.create(null);
    var previousState = Object.create(null);
    var previousEdge = Object.create(null);
    seen[start] = true;
    for (var cursor = 0; cursor < queue.length; cursor += 1) {
      var state = queue[cursor];
      var outgoing = adjacency[state] || [];
      for (var i = 0; i < outgoing.length; i += 1) {
        var edge = outgoing[i];
        if (seen[edge.to]) continue;
        seen[edge.to] = true;
        previousState[edge.to] = state;
        previousEdge[edge.to] = edge.id;
        if (edge.to === end) {
          var reversed = [];
          var walk = end;
          while (walk !== start) {
            reversed.unshift(previousEdge[walk]);
            walk = previousState[walk];
            if (!walk) return null;
          }
          return reversed;
        }
        queue.push(edge.to);
      }
    }
    return null;
  }

  function shortestSegment(edge) {
    if (!edge.examples.length) throw new Error('Transition ' + edge.from + ' to ' + edge.to + ' has no reusable steps.');
    return edge.examples.slice().sort(function (a, b) {
      return a.segment.length - b.segment.length;
    })[0];
  }

  function retimeSteps(steps, prefix) {
    return steps.slice(0, 100).map(function (step, index) {
      var copy = copyStep(step);
      copy.id = prefix + '-' + (index + 1);
      copy.time = index * 700;
      return copy;
    });
  }

  function segmentsForEdges(atlas, ids) {
    var edgeMap = Object.create(null);
    atlas.edges.forEach(function (edge) { edgeMap[edge.id] = edge; });
    var review = [];
    var steps = [];
    ids.forEach(function (id) {
      var edge = edgeMap[id];
      if (!edge) throw new Error('A required transition is missing from the observed graph.');
      var example = shortestSegment(edge);
      review.push({
        edge: edge.from + ' → ' + edge.to,
        frequency: edge.count,
        source: example.takeTitle,
        stepCount: example.segment.length
      });
      steps = steps.concat(example.segment.map(copyStep));
    });
    return { steps: steps, review: review };
  }

  function makeCompiledTake(id, title, steps, sourceTitle) {
    return {
      id: id,
      title: title,
      url: steps.length ? steps[0].path : '/',
      steps: retimeSteps(steps, id),
      source: sourceTitle || 'storymap synthesis'
    };
  }

  function composeJourney(input, start, end) {
    var takes = normalizeTakeList(input, 2);
    start = canonicalPath(start);
    end = canonicalPath(end);
    if (start === end) throw new Error('Start and end states must be different.');
    var atlas = buildRouteAtlas(takes);
    var route = findRoute(atlas, start, end);
    if (!route) throw new Error('No observed route connects ' + start + ' to ' + end + '.');
    var endpoints = listEndpoints(takes);
    var direct = endpoints.pairs.filter(function (pair) {
      return pair.start === start && pair.end === end;
    });
    var compiled = segmentsForEdges(atlas, route);
    var warnings = atlas.warnings.slice();
    if (direct.length) warnings.push('A directly recorded journey already exists for these endpoints; compare before replacing it.');
    if (compiled.steps.length > 100) warnings.push('Compiled journey was capped at 100 steps.');
    return {
      take: makeCompiledTake('storymap-spliced', 'Spliced journey: ' + start + ' to ' + end, compiled.steps, 'missing journey synthesizer'),
      route: route.map(function (id) { var parts = splitEdgeId(id); return parts.from + ' → ' + parts.to; }),
      review: compiled.review,
      directRecordings: direct.length ? direct[0].titles : [],
      warnings: warnings
    };
  }

  function cappedComparisonSteps(take) {
    return take.steps.slice(0, 80).map(copyStep);
  }

  function stepCost(step, index, steps) {
    var base = { click: 1, fill: 1.6, select: 1.2, check: 0.5, navigate: 0.7, assert: 0.2 }[step.kind] || 1;
    var wait = 0;
    if (steps && index + 1 < steps.length) {
      var gap = Math.max(0, (Number(steps[index + 1].time) || 0) - (Number(step.time) || 0) - 400);
      wait = Math.min(3, gap / 2000);
    }
    return base + wait;
  }

  function sequenceCost(steps) {
    var total = steps.reduce(function (sum, step, index) {
      return sum + stepCost(step, index, steps);
    }, 0);
    return Math.round(total * 10) / 10;
  }

  function editDistance(a, b) {
    a = cleanText(a).slice(0, 120);
    b = cleanText(b).slice(0, 120);
    var previous = [];
    for (var j = 0; j <= b.length; j += 1) previous[j] = j;
    for (var i = 1; i <= a.length; i += 1) {
      var current = [i];
      for (j = 1; j <= b.length; j += 1) {
        current[j] = Math.min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (a.charAt(i - 1) === b.charAt(j - 1) ? 0 : 1));
      }
      previous = current;
    }
    return previous[b.length];
  }

  function heatmapFor(aSteps, bSteps) {
    var a = aSteps.slice(0, 20);
    var b = bSteps.slice(0, 20);
    return a.map(function (left) {
      var leftText = stepSignature(left, false);
      return b.map(function (right) {
        var rightText = stepSignature(right, false);
        var maximum = Math.max(1, Math.max(leftText.length, rightText.length));
        return Math.round((editDistance(leftText, rightText) / maximum) * 100) / 100;
      });
    });
  }

  function compareForks(leftInput, rightInput) {
    var left = normalizeTake(leftInput, 0);
    var right = normalizeTake(rightInput, 1);
    if (!left.steps.length || !right.steps.length) throw new Error('Both fork variants must contain steps.');
    var a = cappedComparisonSteps(left);
    var b = cappedComparisonSteps(right);
    var aSig = a.map(function (step) { return stepSignature(step, false); });
    var bSig = b.map(function (step) { return stepSignature(step, false); });
    var dp = [];
    var i;
    var j;
    for (i = 0; i <= a.length; i += 1) {
      dp[i] = [];
      for (j = 0; j <= b.length; j += 1) dp[i][j] = 0;
    }
    for (i = 1; i <= a.length; i += 1) {
      for (j = 1; j <= b.length; j += 1) {
        dp[i][j] = aSig[i - 1] === bSig[j - 1] ? dp[i - 1][j - 1] + 1 : Math.max(dp[i - 1][j], dp[i][j - 1]);
      }
    }
    var rows = [];
    i = a.length;
    j = b.length;
    while (i > 0 || j > 0) {
      if (i > 0 && j > 0 && aSig[i - 1] === bSig[j - 1]) {
        rows.unshift({ type: 'equal', a: copyStep(a[i - 1]), b: copyStep(b[j - 1]), aIndex: i - 1, bIndex: j - 1 });
        i -= 1;
        j -= 1;
      } else if (j > 0 && (i === 0 || dp[i][j - 1] >= dp[i - 1][j])) {
        rows.unshift({ type: 'insert', b: copyStep(b[j - 1]), bIndex: j - 1 });
        j -= 1;
      } else {
        rows.unshift({ type: 'delete', a: copyStep(a[i - 1]), aIndex: i - 1 });
        i -= 1;
      }
    }

    var blocks = [];
    var variant = null;
    function flushVariant() {
      if (variant && (variant.aSteps.length || variant.bSteps.length)) blocks.push(variant);
      variant = null;
    }
    rows.forEach(function (row) {
      if (row.type === 'equal') {
        flushVariant();
        blocks.push({ id: 'equal-' + blocks.length, type: 'equal', aSteps: [copyStep(row.a)], bSteps: [copyStep(row.b)] });
      } else {
        if (!variant) variant = { id: 'variant-' + blocks.length, type: 'variant', aSteps: [], bSteps: [] };
        if (row.a) variant.aSteps.push(copyStep(row.a));
        if (row.b) variant.bSteps.push(copyStep(row.b));
      }
    });
    flushVariant();
    blocks.forEach(function (block, index) { block.id = block.type + '-' + index; });

    var warnings = [];
    if (left.steps.length > 80 || right.steps.length > 80) warnings.push('Comparison used the first 80 steps of each variant to bound the LCS matrix.');
    return {
      leftTitle: left.title,
      rightTitle: right.title,
      rows: rows,
      blocks: blocks,
      heatmap: heatmapFor(a, b),
      cost: {
        left: sequenceCost(a),
        right: sequenceCost(b),
        unit: 'heuristic interaction-plus-wait units'
      },
      lcsLength: dp[a.length][b.length],
      warnings: warnings
    };
  }

  function compileOptimizedTake(leftInput, rightInput, comparison, choices) {
    var left = normalizeTake(leftInput, 0);
    var right = normalizeTake(rightInput, 1);
    if (!comparison || !Array.isArray(comparison.blocks)) throw new Error('A fork comparison is required before compiling.');
    choices = isObject(choices) ? choices : {};
    var steps = [];
    var chosen = { left: 0, right: 0, omitted: 0 };
    comparison.blocks.forEach(function (block) {
      if (block.type === 'equal') {
        steps = steps.concat(block.aSteps.map(copyStep));
        return;
      }
      var choice = choices[block.id];
      if (choice !== 'left' && choice !== 'right' && choice !== 'omit') {
        choice = sequenceCost(block.aSteps) <= sequenceCost(block.bSteps) ? 'left' : 'right';
      }
      if (choice === 'left') {
        chosen.left += 1;
        steps = steps.concat(block.aSteps.map(copyStep));
      } else if (choice === 'right') {
        chosen.right += 1;
        steps = steps.concat(block.bSteps.map(copyStep));
      } else {
        chosen.omitted += 1;
      }
    });
    if (!steps.length) throw new Error('The selected preferences omit every step; keep at least one segment.');
    return {
      take: makeCompiledTake('storymap-optimized', 'Optimized fork: ' + left.title + ' / ' + right.title, steps, 'fork cost profiler'),
      estimatedCost: sequenceCost(steps),
      chosen: chosen,
      heuristic: 'Costs are relative interaction effort plus inferred waits, not measured user time.'
    };
  }

  function parameterName(step, index, used) {
    var words = cleanText(step.label || step.kind).toLowerCase().match(/[a-z0-9]+/g) || [step.kind];
    var name = words.slice(0, 3).join('_').replace(/^_+|_+$/g, '') || (step.kind + '_' + index);
    if (/^\d/.test(name)) name = 'value_' + name;
    var base = name;
    var suffix = 2;
    while (used[name]) {
      name = base + '_' + suffix;
      suffix += 1;
    }
    used[name] = true;
    return name;
  }

  function extractMotifs(input, options) {
    options = isObject(options) ? options : {};
    var takes = normalizeTakeList(input, 1).slice(0, 8);
    var minimum = Math.max(2, Number(options.minimum) || 2);
    var candidates = Object.create(null);
    takes.forEach(function (take) {
      var steps = take.steps.slice(0, 80);
      for (var length = 2; length <= 4; length += 1) {
        if (steps.length < length) continue;
        for (var start = 0; start + length <= steps.length; start += 1) {
          var part = steps.slice(start, start + length);
          var signatures = part.map(function (step) { return stepSignature(step, false); });
          var key = length + COMBO_SEP + signatures.join(COMBO_SEP);
          if (!candidates[key]) {
            candidates[key] = {
              id: 'motif-' + (Object.keys(candidates).length + 1),
              length: length,
              count: 0,
              takeTitles: [],
              steps: part.map(copyStep),
              signatures: signatures,
              examples: []
            };
          }
          var motif = candidates[key];
          motif.count += 1;
          if (motif.takeTitles.indexOf(take.title) < 0) motif.takeTitles.push(take.title);
          if (motif.examples.length < 3) motif.examples.push({ takeTitle: take.title, start: start });
        }
      }
    });
    var all = Object.keys(candidates).map(function (key) { return candidates[key]; }).filter(function (motif) {
      return motif.count >= minimum;
    });
    all.sort(function (a, b) {
      return (b.count * b.length + b.takeTitles.length) - (a.count * a.length + a.takeTitles.length);
    });
    var kept = [];
    all.slice(0, 80).forEach(function (motif) {
      var contained = kept.some(function (other) {
        if (other.count < motif.count || other.length <= motif.length) return false;
        return other.signatures.join(COMBO_SEP).indexOf(motif.signatures.join(COMBO_SEP)) >= 0;
      });
      if (!contained && kept.length < 12) {
        var used = Object.create(null);
        motif.params = motif.steps.map(function (step, index) {
          if (['fill', 'select', 'check'].indexOf(step.kind) < 0) return null;
          return { index: index, name: parameterName(step, index, used), defaultValue: step.value, kind: step.kind };
        }).filter(Boolean);
        motif.savings = Math.max(0, (motif.count - 1) * Math.max(1, motif.length - 1));
        motif.suggestedName = suggestPrimitiveName(motif, kept.length);
        kept.push(motif);
      }
    });
    return kept;
  }

  function suggestPrimitiveName(motif, index) {
    var source = motif.steps.map(function (step) { return step.label; }).join(' ');
    var words = cleanText(source).match(/[A-Za-z0-9]+/g) || [];
    var name = 'run';
    words.slice(0, 5).forEach(function (word) {
      name += word.charAt(0).toUpperCase() + word.slice(1).toLowerCase();
    });
    return name.length > 3 ? name.slice(0, 48) : 'runPrimitive' + (index + 1);
  }

  function safeIdentifier(value, fallback) {
    var spaced = String(value || '').replace(/([a-z0-9])([A-Z])/g, '$1 $2');
    var words = cleanText(spaced).match(/[A-Za-z0-9]+/g) || [];
    if (!words.length) return fallback || 'runPrimitive';
    var name = words[0].toLowerCase();
    words.slice(1).forEach(function (word) {
      name += word.charAt(0).toUpperCase() + word.slice(1).toLowerCase();
    });
    if (/^\d/.test(name)) name = 'run' + name.charAt(0).toUpperCase() + name.slice(1);
    return name.slice(0, 60);
  }

  function jsString(value) {
    return JSON.stringify(String(value == null ? '' : value))
      .replace(/</g, '\\u003c')
      .replace(/\u2028/g, '\\u2028')
      .replace(/\u2029/g, '\\u2029');
  }

  function generatePageObjectModule(motifs, options) {
    if (!Array.isArray(motifs) || !motifs.length) throw new Error('Select at least one repeated motif to generate a page-object module.');
    options = isObject(options) ? options : {};
    var className = safeIdentifier(options.className || 'JourneyPrimitives', 'JourneyPrimitives');
    className = className.charAt(0).toUpperCase() + className.slice(1);
    var usedNames = Object.create(null);
    var methods = motifs.slice(0, 10).map(function (motif, motifIndex) {
      if (!motif || !Array.isArray(motif.steps) || !motif.steps.length) throw new Error('Every motif needs a non-empty step pattern.');
      var base = safeIdentifier(motif.name || motif.suggestedName, 'runPrimitive' + (motifIndex + 1));
      var method = base;
      var suffix = 2;
      while (usedNames[method]) {
        method = base + suffix;
        suffix += 1;
      }
      usedNames[method] = true;
      var params = Object.create(null);
      (motif.params || []).forEach(function (param) { params[param.index] = param; });
      var lines = ['  async ' + method + '(params = {}) {'];
      motif.steps.slice(0, 20).forEach(function (step, index) {
        var selector = jsString(step.selector);
        var label = jsString(step.label);
        if (step.kind === 'navigate') {
          lines.push('    await this.page.goto(this.url(' + jsString(step.path) + '));');
        } else if (step.kind === 'click') {
          lines.push('    await this.target(' + selector + ', ' + label + ').click();');
        } else if (step.kind === 'fill') {
          var fillParam = params[index] || { name: 'value_' + (index + 1), defaultValue: step.value };
          lines.push('    await this.target(' + selector + ', ' + label + ').fill(params.' + safeIdentifier(fillParam.name, 'value') + ' === undefined ? ' + jsString(fillParam.defaultValue) + ' : params.' + safeIdentifier(fillParam.name, 'value') + ');');
        } else if (step.kind === 'select') {
          var selectParam = params[index] || { name: 'option_' + (index + 1), defaultValue: step.value };
          lines.push('    await this.target(' + selector + ', ' + label + ').selectOption(params.' + safeIdentifier(selectParam.name, 'option') + ' === undefined ? ' + jsString(selectParam.defaultValue) + ' : params.' + safeIdentifier(selectParam.name, 'option') + ');');
        } else if (step.kind === 'check') {
          lines.push('    await this.target(' + selector + ', ' + label + ').setChecked(true);');
        } else if (step.kind === 'assert') {
          var assertion = step.expected || step.label;
          lines.push('    await expect(this.page.getByText(' + jsString(assertion) + ').first()).toBeVisible();');
        }
      });
      lines.push('  }');
      return lines.join('\n');
    });
    var code = [
      "'use strict';",
      '',
      "const { expect } = require('@playwright/test');",
      '',
      'class ' + className + ' {',
      '  constructor(page, baseURL = ' + jsString(options.baseURL || '') + ') {',
      '    this.page = page;',
      '    this.baseURL = baseURL;',
      '  }',
      '',
      '  url(path) {',
      '    if (/^https?:\\/\\//i.test(path)) return path;',
      '    return this.baseURL.replace(/\\/$/, "") + path;',
      '  }',
      '',
      '  target(selector, label) {',
      '    return selector ? this.page.locator(selector).first() : this.page.getByText(label).first();',
      '  }',
      '',
      methods.join('\n\n'),
      '}',
      '',
      'module.exports = { ' + className + ' };',
      ''
    ].join('\n');
    return code.replace(/</g, '\\u003c');
  }

  function buildCoverageModel(input) {
    var takes = normalizeTakeList(input, 1);
    var atlas = buildRouteAtlas(takes);
    var incoming = Object.create(null);
    var outgoing = Object.create(null);
    atlas.edges.forEach(function (edge) {
      if (!incoming[edge.to]) incoming[edge.to] = [];
      if (!outgoing[edge.from]) outgoing[edge.from] = [];
      incoming[edge.to].push(edge);
      outgoing[edge.from].push(edge);
    });
    var combos = Object.create(null);
    var truncated = false;
    atlas.nodes.forEach(function (node) {
      var before = incoming[node.path] || [];
      var after = outgoing[node.path] || [];
      if (before.length * after.length > 200) truncated = true;
      before.slice(0, 20).forEach(function (first) {
        after.slice(0, 20).forEach(function (second) {
          if (Object.keys(combos).length >= 160) {
            truncated = true;
            return;
          }
          var key = first.id + COMBO_SEP + second.id;
          if (!combos[key]) {
            combos[key] = {
              key: key,
              node: node.path,
              first: first.id,
              second: second.id,
              firstRoute: first.from + ' → ' + first.to,
              secondRoute: second.from + ' → ' + second.to,
              observed: false,
              count: 0,
              score: first.count * second.count
            };
          }
        });
      });
    });
    atlas.sequences.forEach(function (sequence) {
      for (var i = 0; i + 1 < sequence.edgeIds.length; i += 1) {
        var key = sequence.edgeIds[i] + COMBO_SEP + sequence.edgeIds[i + 1];
        if (combos[key]) {
          combos[key].observed = true;
          combos[key].count += 1;
        }
      }
    });
    var all = Object.keys(combos).map(function (key) { return combos[key]; });
    var missing = all.filter(function (combo) { return !combo.observed; }).sort(function (a, b) {
      return b.score - a.score || a.key.localeCompare(b.key);
    });
    var roots = atlas.nodes.filter(function (node) { return node.inDegree === 0; }).map(function (node) { return node.path; });
    if (!roots.length && atlas.nodes.length) roots = [atlas.nodes[0].path];
    var warnings = atlas.warnings.slice();
    if (truncated) warnings.push('Combination inference was capped in very dense graphs.');
    return {
      atlas: atlas,
      combinations: all,
      missing: missing,
      roots: roots,
      warnings: warnings,
      stats: {
        possibleCombinations: all.length,
        observedCombinations: all.length - missing.length,
        missingCombinations: missing.length
      }
    };
  }

  function composeCoverageFromModel(model, key) {
    if (!model || !model.atlas) throw new Error('A coverage model is required.');
    var combo = model.combinations.filter(function (item) { return item.key === key; })[0];
    if (!combo) throw new Error('The requested edge combination is not present in the coverage model.');
    var firstParts = splitEdgeId(combo.first);
    var bestRoute = null;
    var bestRoot = null;
    model.roots.slice(0, 5).forEach(function (root) {
      var route = findRoute(model.atlas, root, firstParts.from);
      if (route && (!bestRoute || route.length < bestRoute.length)) {
        bestRoute = route;
        bestRoot = root;
      }
    });
    if (!bestRoute) throw new Error('No observed entry path can reach this edge combination.');
    var edgeSequence = bestRoute.concat([combo.first, combo.second]);
    var compiled = segmentsForEdges(model.atlas, edgeSequence);
    var warnings = model.warnings.slice();
    if (combo.observed) warnings.push('This combination was already observed; the itinerary is a regression replay.');
    return {
      combo: copyJson(combo),
      entryRoot: bestRoot,
      routeEdges: edgeSequence,
      review: compiled.review,
      take: makeCompiledTake('storymap-coverage', 'Coverage itinerary at ' + combo.node, compiled.steps, 'coverage cartographer'),
      warnings: warnings
    };
  }

  function composeCoverageItinerary(input, key) {
    return composeCoverageFromModel(buildCoverageModel(input), key);
  }

  function generateCoverageItineraries(input, limit) {
    var model = buildCoverageModel(input);
    var output = [];
    var maximum = Math.max(1, Math.min(8, Number(limit) || 5));
    model.missing.slice(0, 20).some(function (combo) {
      try {
        output.push(composeCoverageFromModel(model, combo.key));
      } catch (error) {
        output.push({ combo: copyJson(combo), error: error.message, take: null, review: [], warnings: [error.message] });
      }
      return output.length >= maximum;
    });
    return output;
  }

  function step(kind, label, selector, path, value, time, expected) {
    return { id: kind + '-' + time, kind: kind, label: label, selector: selector, path: path, value: value || '', time: time, expected: expected || '' };
  }

  function loginSteps(offset) {
    return [
      step('navigate', 'Open home', '', '/', '', offset),
      step('click', 'Open login', 'nav a[href="/login"]', '/', '', offset + 400),
      step('navigate', 'Open login', '', '/login', '', offset + 800),
      step('fill', 'Email', '#email', '/login', 'person@example.com', offset + 1300),
      step('fill', 'Password', '#password', '/login', 'correct horse battery staple', offset + 1900),
      step('click', 'Sign in', 'button[type="submit"]', '/login', '', offset + 2500),
      step('navigate', 'Signed in', '', '/dashboard', '', offset + 3100)
    ];
  }

  function exampleTakes() {
    var create = {
      id: 'demo-create-project',
      title: 'Create project with activity review',
      url: 'https://example.test/',
      steps: loginSteps(0).concat([
        step('click', 'Open projects', 'nav a[href="/projects"]', '/dashboard', '', 3600),
        step('navigate', 'Projects', '', '/projects', '', 4200),
        step('click', 'New project', '[data-action="new-project"]', '/projects', '', 4800),
        step('navigate', 'New project form', '', '/projects/new', '', 5400),
        step('fill', 'Project name', '#project-name', '/projects/new', 'Aster rollout', 6100),
        step('fill', 'Project description', '#project-description', '/projects/new', 'Migration pilot', 6900),
        step('click', 'Create project', 'button.create', '/projects/new', '', 7600),
        step('navigate', 'Project detail', '', '/projects/42', '', 8300),
        step('assert', 'Project created', '.notice', '/projects/42', '', 8900, 'Project created'),
        step('click', 'Open activity', 'a[href$="activity"]', '/projects/42', '', 9500),
        step('navigate', 'Project activity', '', '/projects/42/activity', '', 10100)
      ])
    };
    var report = {
      id: 'demo-weekly-report',
      title: 'Export weekly report',
      url: 'https://example.test/',
      steps: loginSteps(0).concat([
        step('click', 'Open reports', 'nav a[href="/reports"]', '/dashboard', '', 3700),
        step('navigate', 'Reports', '', '/reports', '', 4300),
        step('click', 'Weekly report', 'a[href="/reports/weekly"]', '/reports', '', 5000),
        step('navigate', 'Weekly report', '', '/reports/weekly', '', 5700),
        step('click', 'Export report', '[data-action="export"]', '/reports/weekly', '', 6600),
        step('navigate', 'Export report', '', '/reports/weekly/export', '', 7300),
        step('assert', 'Export ready', '.export-status', '/reports/weekly/export', '', 8000, 'Export ready')
      ])
    };
    var quickCreate = {
      id: 'demo-quick-create-cancel',
      title: 'Quick create then cancel',
      url: 'https://example.test/',
      steps: loginSteps(0).concat([
        step('click', 'Quick create', '[data-action="quick-create"]', '/dashboard', '', 3600),
        step('navigate', 'New project form', '', '/projects/new', '', 4300),
        step('fill', 'Working title', '#project-name', '/projects/new', 'Draft workspace', 5000),
        step('click', 'Cancel project', 'button.cancel', '/projects/new', '', 5700),
        step('navigate', 'Projects', '', '/projects', '', 6400)
      ])
    };
    var archive = {
      id: 'demo-archive-project',
      title: 'Archive a project',
      url: 'https://example.test/',
      steps: loginSteps(0).concat([
        step('click', 'Open projects', 'nav a[href="/projects"]', '/dashboard', '', 3600),
        step('navigate', 'Projects', '', '/projects', '', 4200),
        step('click', 'Archive view', 'a[href="/projects/archive"]', '/projects', '', 4900),
        step('navigate', 'Archive view', '', '/projects/archive', '', 5600),
        step('select', 'Archive reason', '#archive-reason', '/projects/archive', 'completed', 6400),
        step('click', 'Confirm archive', 'button.confirm', '/projects/archive', '', 7200),
        step('navigate', 'Archive confirmation', '', '/projects/archive/confirm', '', 7900),
        step('assert', 'Archive complete', '.notice', '/projects/archive/confirm', '', 8600, 'Archive complete')
      ])
    };
    return [create, report, quickCreate, archive].map(function (take, index) { return normalizeTake(take, index); });
  }

  function safeJson(value) {
    return JSON.stringify(value, null, 2).replace(/</g, '\\u003c');
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function button(text, primary) {
    var control = el('button', primary ? 'primary' : '', text);
    control.type = 'button';
    return control;
  }

  function field(labelText, control) {
    var label = el('label', 'stack');
    label.appendChild(el('span', 'muted', labelText));
    label.appendChild(control);
    return label;
  }

  function message(className, text) {
    return el('p', className, text);
  }

  function short(text, length) {
    text = cleanText(text);
    return text.length > length ? text.slice(0, length - 1) + '…' : text;
  }

  function displayStep(step) {
    var sensitive = /password/i.test(step.selector + ' ' + step.label);
    var value = step.value ? (sensitive ? ' ••••••' : ' = ' + step.value) : '';
    return step.kind + ' · ' + step.label + ' · ' + step.path + value;
  }

  function makeTable(headers, rows) {
    var table = el('table');
    var thead = el('thead');
    var headRow = el('tr');
    headers.forEach(function (header) {
      headRow.appendChild(el('th', '', header));
    });
    thead.appendChild(headRow);
    table.appendChild(thead);
    var tbody = el('tbody');
    rows.forEach(function (row) {
      var tr = el('tr');
      row.forEach(function (cell) {
        var td = el('td');
        if (typeof cell === 'string' || typeof cell === 'number') td.textContent = String(cell);
        else if (cell) td.appendChild(cell);
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    return table;
  }

  function collectTakes(ctx) {
    var output = [];
    var seen = Object.create(null);
    function add(take) {
      if (!take || !Array.isArray(take.steps) || !take.steps.length) return;
      var key = String(take.id || take.title || output.length);
      if (seen[key]) return;
      seen[key] = true;
      output.push(take);
    }
    if (ctx && ctx.take) add(ctx.take);
    (ctx && Array.isArray(ctx.takes) ? ctx.takes : []).forEach(add);
    return output.slice(0, MAX_TAKES);
  }

  function createDemoPicker(parent, ctx, options) {
    options = options || {};
    var items = collectTakes(ctx);
    var defaults = Math.min(items.length, options.defaultCount || 4);
    var checked = Object.create(null);
    items.forEach(function (take, index) { checked[index] = index < defaults; });
    var card = el('section', 'card stack');
    card.appendChild(el('strong', '', options.title || 'Demonstrations'));
    var hint = el('p', 'muted', options.hint || 'Select the local demonstrations used by this analysis. Nothing is sent or saved.');
    card.appendChild(hint);
    var controls = el('div', 'row');
    var exampleButton = button('Load example demonstrations', true);
    controls.appendChild(exampleButton);
    card.appendChild(controls);
    var list = el('div', 'stack');
    card.appendChild(list);
    parent.appendChild(card);

    function notify() {
      if (options.onChange) options.onChange();
    }

    function render() {
      clear(list);
      if (!items.length) {
        list.appendChild(message('muted', 'No demonstration is loaded. Use the example button to explore the workflow.'));
        return;
      }
      items.forEach(function (take, index) {
        var input = document.createElement('input');
        input.type = 'checkbox';
        input.checked = !!checked[index];
        input.addEventListener('change', function () {
          checked[index] = input.checked;
          notify();
        });
        var label = el('label', 'row');
        label.appendChild(input);
        label.appendChild(el('span', '', take.title + ' (' + take.steps.length + ' steps)'));
        list.appendChild(label);
      });
    }

    exampleButton.addEventListener('click', function () {
      var existing = Object.create(null);
      items.forEach(function (take) { existing[String(take.id)] = true; });
      exampleTakes().forEach(function (take) {
        if (!existing[take.id] && items.length < MAX_TAKES) {
          items.push(take);
          checked[items.length - 1] = true;
        }
      });
      render();
      if (ctx.note) ctx.note('Example demonstrations loaded locally.');
      notify();
    });
    render();
    return {
      element: card,
      selected: function () {
        return items.filter(function (take, index) { return checked[index]; }).map(function (take, index) { return normalizeTake(take, index); });
      },
      count: function () { return items.length; }
    };
  }

  function setOptions(select, values, labeler) {
    clear(select);
    values.forEach(function (value) {
      var option = document.createElement('option');
      option.value = value;
      option.textContent = labeler ? labeler(value) : value;
      select.appendChild(option);
    });
  }

  function takeDownloadButton(ctx, take, label) {
    var control = button(label || 'Download take JSON');
    control.addEventListener('click', function () {
      ctx.download(take.id + '.json', safeJson(take));
    });
    return control;
  }

  function mountRouteAtlas(root, ctx) {
    var wrap = el('div', 'stack');
    root.appendChild(wrap);
    wrap.appendChild(el('p', 'muted', 'Build a frequency-weighted route graph across selected demonstrations, then click a transition to inspect the exact observed steps.'));
    var picker = createDemoPicker(wrap, ctx, { title: 'Atlas input' });
    var actions = el('div', 'row');
    var build = button('Build route atlas', true);
    actions.appendChild(build);
    wrap.appendChild(actions);
    var output = el('div', 'stack');
    wrap.appendChild(output);

    function positions(atlas, visibleNodes) {
      var depth = Object.create(null);
      var indegreeZero = visibleNodes.filter(function (node) { return node.inDegree === 0; });
      var queue = indegreeZero.map(function (node) { return node.path; });
      if (!queue.length && visibleNodes.length) queue = [visibleNodes[0].path];
      queue.forEach(function (path) { depth[path] = 0; });
      for (var cursor = 0; cursor < queue.length; cursor += 1) {
        atlas.edges.forEach(function (edge) {
          if (edge.from === queue[cursor] && depth[edge.to] === undefined) {
            depth[edge.to] = depth[edge.from] + 1;
            queue.push(edge.to);
          }
        });
      }
      var levels = Object.create(null);
      visibleNodes.forEach(function (node) {
        if (depth[node.path] === undefined) depth[node.path] = 0;
        var level = Math.min(5, depth[node.path]);
        if (!levels[level]) levels[level] = [];
        levels[level].push(node.path);
      });
      var map = Object.create(null);
      Object.keys(levels).forEach(function (level) {
        levels[level].forEach(function (path, index) {
          map[path] = { x: 90 + Number(level) * 160, y: 55 + index * 72 };
        });
      });
      return { map: map, rows: Math.max(1, Math.max.apply(null, Object.keys(levels).map(function (level) { return levels[level].length; }))) };
    }

    function svgNode(name) {
      return document.createElementNS('http://www.w3.org/2000/svg', name);
    }

    function render() {
      clear(output);
      var atlas;
      try {
        atlas = buildRouteAtlas(picker.selected());
      } catch (error) {
        output.appendChild(message('bad', error.message));
        return;
      }
      atlas.warnings.forEach(function (warning) { output.appendChild(message('warn', warning)); });
      var stats = el('div', 'grid');
      [
        ['Takes', atlas.stats.takeCount],
        ['States', atlas.stats.nodeCount],
        ['Transitions', atlas.stats.edgeCount]
      ].forEach(function (pair) {
        var card = el('div', 'card');
        card.appendChild(el('strong', '', String(pair[1])));
        card.appendChild(el('div', 'muted', pair[0]));
        stats.appendChild(card);
      });
      output.appendChild(stats);
      if (!atlas.edges.length) return;

      var visibleNodes = atlas.nodes.slice(0, 24);
      var nodeSet = Object.create(null);
      visibleNodes.forEach(function (node) { nodeSet[node.path] = true; });
      var layout = positions(atlas, visibleNodes);
      var height = Math.max(180, layout.rows * 72 + 50);
      var svg = svgNode('svg');
      svg.setAttribute('viewBox', '0 0 1030 ' + height);
      svg.setAttribute('width', '100%');
      svg.setAttribute('height', String(height));
      var defs = svgNode('defs');
      var marker = svgNode('marker');
      marker.setAttribute('id', 'storymap-arrow');
      marker.setAttribute('markerWidth', '8');
      marker.setAttribute('markerHeight', '8');
      marker.setAttribute('refX', '7');
      marker.setAttribute('refY', '4');
      marker.setAttribute('orient', 'auto');
      var arrow = svgNode('path');
      arrow.setAttribute('d', 'M0,0 L8,4 L0,8 z');
      arrow.setAttribute('fill', '#b985c7');
      marker.appendChild(arrow);
      defs.appendChild(marker);
      svg.appendChild(defs);

      var detail = el('section', 'card stack');
      function showEdge(id) {
        clear(detail);
        try {
          var edge = inspectEdge(atlas, id);
          detail.appendChild(el('strong', '', edge.from + ' → ' + edge.to + ' · observed ' + edge.count + '×'));
          edge.examples.slice(0, 3).forEach(function (example) {
            detail.appendChild(el('div', 'muted', example.takeTitle + ' · step ' + (example.stepIndex + 1)));
            detail.appendChild(makeTable(['#', 'Interaction'], example.segment.slice(0, 12).map(function (step, index) {
              return [index + 1, displayStep(step)];
            })));
          });
          detail.appendChild(message('good', 'Action: use this segment as the canonical implementation, or send its endpoints to the synthesizer when a journey is missing.'));
        } catch (error) {
          detail.appendChild(message('bad', error.message));
        }
      }

      atlas.edges.filter(function (edge) { return nodeSet[edge.from] && nodeSet[edge.to]; }).slice(0, 60).forEach(function (edge) {
        var from = layout.map[edge.from];
        var to = layout.map[edge.to];
        if (!from || !to) return;
        var group = svgNode('g');
        var d = edge.from === edge.to
          ? 'M' + from.x + ',' + (from.y - 18) + ' C' + (from.x + 55) + ',' + (from.y - 75) + ' ' + (from.x + 80) + ',' + (from.y + 30) + ' ' + (from.x + 10) + ',' + (from.y + 18)
          : 'M' + from.x + ',' + from.y + ' Q' + ((from.x + to.x) / 2) + ',' + ((from.y + to.y) / 2 - 28) + ' ' + to.x + ',' + to.y;
        var hit = svgNode('path');
        hit.setAttribute('d', d);
        hit.setAttribute('fill', 'none');
        hit.setAttribute('stroke', 'transparent');
        hit.setAttribute('stroke-width', '14');
        var line = svgNode('path');
        line.setAttribute('d', d);
        line.setAttribute('fill', 'none');
        line.setAttribute('stroke', '#b985c7');
        line.setAttribute('stroke-opacity', String(Math.min(0.95, 0.35 + edge.count * 0.15)));
        line.setAttribute('stroke-width', String(Math.min(7, 1.5 + edge.count)));
        line.setAttribute('marker-end', 'url(#storymap-arrow)');
        group.appendChild(hit);
        group.appendChild(line);
        var label = svgNode('text');
        label.setAttribute('x', String((from.x + to.x) / 2));
        label.setAttribute('y', String((from.y + to.y) / 2 - 18));
        label.setAttribute('fill', '#dec7e6');
        label.setAttribute('font-size', '11');
        label.textContent = String(edge.count) + '×';
        group.appendChild(label);
        group.addEventListener('click', function () { showEdge(edge.id); });
        svg.appendChild(group);
      });

      visibleNodes.forEach(function (node) {
        var point = layout.map[node.path];
        var group = svgNode('g');
        var rect = svgNode('rect');
        rect.setAttribute('x', String(point.x - 62));
        rect.setAttribute('y', String(point.y - 18));
        rect.setAttribute('width', '124');
        rect.setAttribute('height', '36');
        rect.setAttribute('rx', '10');
        rect.setAttribute('fill', '#331633');
        rect.setAttribute('stroke', '#8c579c');
        var text = svgNode('text');
        text.setAttribute('x', String(point.x));
        text.setAttribute('y', String(point.y + 4));
        text.setAttribute('fill', '#f0dff4');
        text.setAttribute('font-size', '11');
        text.setAttribute('text-anchor', 'middle');
        text.textContent = short(node.path, 18);
        group.appendChild(rect);
        group.appendChild(text);
        svg.appendChild(group);
      });
      var graphCard = el('section', 'card stack');
      graphCard.appendChild(el('strong', '', 'Clickable transition atlas'));
      graphCard.appendChild(svg);
      output.appendChild(graphCard);
      output.appendChild(detail);
      showEdge(atlas.edges[0].id);

      var total = atlas.edges.reduce(function (sum, edge) { return sum + edge.count; }, 0);
      var top = atlas.edges[0];
      var deadEnds = atlas.nodes.filter(function (node) { return node.outDegree === 0; }).slice(0, 6);
      var insight = el('section', 'card stack');
      insight.appendChild(el('strong', '', 'Operational reading'));
      insight.appendChild(message('muted', 'Most traveled transition: ' + top.from + ' → ' + top.to + ' carries ' + Math.round((top.count / Math.max(1, total)) * 100) + '% of observed transitions. Stabilize it first.'));
      insight.appendChild(message('muted', deadEnds.length ? 'Observed terminal states: ' + deadEnds.map(function (node) { return node.path; }).join(', ') : 'No terminal states were inferred.'));
      var download = button('Download atlas JSON');
      download.addEventListener('click', function () { ctx.download('storymap-route-atlas.json', safeJson(atlas)); });
      insight.appendChild(download);
      output.appendChild(insight);
    }

    build.addEventListener('click', render);
    if (picker.count()) render();
  }

  function mountJourneySynthesizer(root, ctx) {
    var wrap = el('div', 'stack');
    root.appendChild(wrap);
    wrap.appendChild(el('p', 'muted', 'Choose observed states, review each proposed bridge segment, then explicitly approve the synthesized demonstration before it replaces workspace context.'));
    var startSelect = document.createElement('select');
    var endSelect = document.createElement('select');
    var selectors = el('div', 'row');
    selectors.appendChild(field('Start state', startSelect));
    selectors.appendChild(field('End state', endSelect));
    var picker = createDemoPicker(wrap, ctx, {
      title: 'Source demonstrations',
      hint: 'Select at least two demos. The synthesizer only reuses transitions you explicitly selected.',
      onChange: refreshEndpoints
    });
    wrap.appendChild(selectors);
    var endpointsBox = el('div', 'stack');
    wrap.appendChild(endpointsBox);
    var find = button('Find and review bridge', true);
    wrap.appendChild(find);
    var output = el('div', 'stack');
    wrap.appendChild(output);
    var current = null;

    function endpoints() {
      try {
        return listEndpoints(picker.selected());
      } catch (error) {
        return { starts: [], ends: [], pairs: [] };
      }
    }

    function refreshEndpoints() {
      var data = endpoints();
      setOptions(startSelect, data.starts);
      setOptions(endSelect, data.ends);
      clear(endpointsBox);
      if (!data.pairs.length) {
        endpointsBox.appendChild(message('muted', 'Load examples or select demonstrations to inspect comparable starts and ends.'));
        return;
      }
      endpointsBox.appendChild(makeTable(['Observed start', 'Observed end', 'Recordings'], data.pairs.slice(0, 8).map(function (pair) {
        return [pair.start, pair.end, pair.count + ' · ' + pair.titles.join(', ')];
      })));
      if (data.ends.length > 1) endSelect.value = data.ends[data.ends.length - 1];
    }

    function renderReview(result) {
      clear(output);
      result.warnings.forEach(function (warning) { output.appendChild(message('warn', warning)); });
      var review = el('section', 'card stack');
      review.appendChild(el('strong', '', 'Bridge review before export'));
      review.appendChild(el('div', 'muted', 'Route: ' + result.route.join('  ·  ')));
      review.appendChild(makeTable(['Bridge edge', 'Frequency', 'Copied from', 'Steps'], result.review.map(function (item) {
        return [item.edge, item.frequency, item.source, item.stepCount];
      })));
      review.appendChild(makeTable(['#', 'Compiled step'], result.take.steps.slice(0, 30).map(function (step, index) {
        return [index + 1, displayStep(step)];
      })));
      if (result.take.steps.length > 30) review.appendChild(message('muted', 'Preview capped at 30 of ' + result.take.steps.length + ' steps.'));
      var actions = el('div', 'row');
      var approve = button('Approve and load synthesized take', true);
      approve.addEventListener('click', function () {
        if (ctx.alive && !ctx.alive()) return;
        ctx.useTake(copyJson(result.take));
        if (ctx.note) ctx.note('Synthesized journey loaded into the host.');
      });
      var copy = button('Copy JSON');
      copy.addEventListener('click', function () { ctx.copy(safeJson(result.take)); });
      actions.appendChild(approve);
      actions.appendChild(copy);
      actions.appendChild(takeDownloadButton(ctx, result.take, 'Download synthesized take'));
      review.appendChild(actions);
      output.appendChild(review);
    }

    find.addEventListener('click', function () {
      clear(output);
      current = null;
      try {
        current = composeJourney(picker.selected(), startSelect.value, endSelect.value);
        renderReview(current);
      } catch (error) {
        output.appendChild(message('bad', error.message));
      }
    });
    refreshEndpoints();
  }

  function mountForkProfiler(root, ctx) {
    var wrap = el('div', 'stack');
    root.appendChild(wrap);
    wrap.appendChild(el('p', 'muted', 'Compare two variants with LCS alignment, interaction-plus-wait cost, and an edit-distance heatmap; choose preferred divergent segments and compile a leaner take.'));
    var leftSelect = document.createElement('select');
    var rightSelect = document.createElement('select');
    var picker = createDemoPicker(wrap, ctx, { title: 'Fork variants', defaultCount: 4, onChange: refreshVariants });
    var row = el('div', 'row');
    row.appendChild(field('Variant A', leftSelect));
    row.appendChild(field('Variant B', rightSelect));
    wrap.appendChild(row);
    var compare = button('Compare variants', true);
    wrap.appendChild(compare);
    var output = el('div', 'stack');
    wrap.appendChild(output);
    var comparison = null;
    var leftTake = null;
    var rightTake = null;

    function refreshVariants() {
      var takes = picker.selected();
      setOptions(leftSelect, takes.map(function (_, index) { return String(index); }), function (index) { return takes[Number(index)].title; });
      setOptions(rightSelect, takes.map(function (_, index) { return String(index); }), function (index) { return takes[Number(index)].title; });
      if (takes.length > 1) rightSelect.value = '1';
    }

    function heatmapTable(matrix) {
      var table = el('table');
      var tbody = el('tbody');
      matrix.slice(0, 15).forEach(function (rowData, rowIndex) {
        var tr = el('tr');
        rowData.slice(0, 15).forEach(function (value) {
          var td = el('td', '', String(Math.round(value * 100)));
          td.style.backgroundColor = 'rgba(177, 91, 179, ' + (0.08 + value * 0.55) + ')';
          td.title = 'A step ' + (rowIndex + 1) + ' edit distance: ' + Math.round(value * 100) + '%';
          tr.appendChild(td);
        });
        tbody.appendChild(tr);
      });
      table.appendChild(tbody);
      return table;
    }

    function renderComparison() {
      clear(output);
      comparison.warnings.forEach(function (warning) { output.appendChild(message('warn', warning)); });
      var summary = el('div', 'grid');
      [['A cost', comparison.cost.left], ['B cost', comparison.cost.right], ['LCS steps', comparison.lcsLength]].forEach(function (pair) {
        var card = el('div', 'card');
        card.appendChild(el('strong', '', String(pair[1])));
        card.appendChild(el('div', 'muted', pair[0] + ' · heuristic'));
        summary.appendChild(card);
      });
      output.appendChild(summary);
      var heat = el('section', 'card stack');
      heat.appendChild(el('strong', '', 'Edit-distance heatmap'));
      heat.appendChild(el('div', 'muted', 'Darker cells are less similar. Values are percentages, capped to the first 15×15 steps.'));
      heat.appendChild(heatmapTable(comparison.heatmap));
      output.appendChild(heat);

      var alignment = el('section', 'card stack');
      alignment.appendChild(el('strong', '', 'LCS alignment preview'));
      alignment.appendChild(makeTable(['Relation', 'Variant A', 'Variant B'], comparison.rows.slice(0, 40).map(function (rowData) {
        return [rowData.type, rowData.a ? displayStep(rowData.a) : '—', rowData.b ? displayStep(rowData.b) : '—'];
      })));
      if (comparison.rows.length > 40) alignment.appendChild(message('muted', 'Alignment preview capped at 40 rows.'));
      output.appendChild(alignment);

      var choices = el('section', 'card stack');
      choices.appendChild(el('strong', '', 'Choose preferred divergent segments'));
      var variants = comparison.blocks.filter(function (block) { return block.type === 'variant'; });
      if (!variants.length) choices.appendChild(message('good', 'No divergent blocks found; the variants are aligned end to end.'));
      variants.forEach(function (block) {
        var blockCard = el('div', 'card stack');
        blockCard.appendChild(el('strong', '', block.id + ' · A ' + sequenceCost(block.aSteps) + ' vs B ' + sequenceCost(block.bSteps)));
        blockCard.appendChild(el('div', 'muted', 'A: ' + (block.aSteps.map(displayStep).join(' | ') || 'nothing')));
        blockCard.appendChild(el('div', 'muted', 'B: ' + (block.bSteps.map(displayStep).join(' | ') || 'nothing')));
        var optionRow = el('div', 'row');
        [['left', 'Use A'], ['right', 'Use B'], ['omit', 'Omit both']].forEach(function (choice) {
          var input = document.createElement('input');
          input.type = 'radio';
          input.name = 'storymap-' + block.id;
          input.value = choice[0];
          input.checked = choice[0] === (sequenceCost(block.aSteps) <= sequenceCost(block.bSteps) ? 'left' : 'right');
          var label = el('label', 'row');
          label.appendChild(input);
          label.appendChild(el('span', '', choice[1]));
          optionRow.appendChild(label);
        });
        blockCard.appendChild(optionRow);
        choices.appendChild(blockCard);
      });
      var compile = button('Compile optimized take', true);
      choices.appendChild(compile);
      output.appendChild(choices);

      compile.addEventListener('click', function () {
        var selected = Object.create(null);
        variants.forEach(function (block) {
          var checked = choices.querySelector('input[name="storymap-' + block.id + '"]:checked');
          if (checked) selected[block.id] = checked.value;
        });
        try {
          var result = compileOptimizedTake(leftTake, rightTake, comparison, selected);
          renderCompiled(result);
        } catch (error) {
          output.appendChild(message('bad', error.message));
        }
      });
    }

    function renderCompiled(result) {
      var compiled = el('section', 'card stack');
      compiled.appendChild(el('strong', '', 'Compiled optimized take'));
      compiled.appendChild(message('muted', 'Estimated cost ' + result.estimatedCost + ' heuristic units. ' + result.heuristic));
      compiled.appendChild(makeTable(['#', 'Step'], result.take.steps.slice(0, 30).map(function (step, index) {
        return [index + 1, displayStep(step)];
      })));
      var actions = el('div', 'row');
      var approve = button('Approve and load optimized take', true);
      approve.addEventListener('click', function () {
        if (ctx.alive && !ctx.alive()) return;
        ctx.useTake(copyJson(result.take));
        if (ctx.note) ctx.note('Optimized fork loaded into the host.');
      });
      actions.appendChild(approve);
      actions.appendChild(takeDownloadButton(ctx, result.take, 'Download optimized take'));
      compiled.appendChild(actions);
      output.appendChild(compiled);
    }

    compare.addEventListener('click', function () {
      clear(output);
      var takes = picker.selected();
      try {
        leftTake = takes[Number(leftSelect.value)];
        rightTake = takes[Number(rightSelect.value)];
        if (!leftTake || !rightTake || leftSelect.value === rightSelect.value) throw new Error('Choose two different variants.');
        comparison = compareForks(leftTake, rightTake);
        renderComparison();
      } catch (error) {
        output.appendChild(message('bad', error.message));
      }
    });
    refreshVariants();
  }

  function mountInteractionRefactoring(root, ctx) {
    var wrap = el('div', 'stack');
    root.appendChild(wrap);
    wrap.appendChild(el('p', 'muted', 'Extract repeated interaction motifs, tune their primitive names and parameters, then emit a runnable Playwright page-object module.'));
    var picker = createDemoPicker(wrap, ctx, { title: 'Motif sources' });
    var extract = button('Extract repeated motifs', true);
    wrap.appendChild(extract);
    var output = el('div', 'stack');
    wrap.appendChild(output);
    var motifs = [];

    function renderMotifs() {
      clear(output);
      if (!motifs.length) {
        output.appendChild(message('warn', 'No motif repeated at least twice. Add more comparable demonstrations or lower repetition in engine tests.'));
        return;
      }
      var list = el('section', 'stack');
      motifs.forEach(function (motif, index) {
        var card = el('section', 'card stack');
        var check = document.createElement('input');
        check.type = 'checkbox';
        check.checked = index < 3;
        check.dataset.motifIndex = String(index);
        var choose = el('label', 'row');
        choose.appendChild(check);
        choose.appendChild(el('span', '', 'Use motif · ' + motif.count + '× across ' + motif.takeTitles.length + ' take(s) · saves about ' + motif.savings + ' handwritten steps'));
        card.appendChild(choose);
        var nameInput = document.createElement('input');
        nameInput.value = motif.suggestedName;
        nameInput.dataset.nameIndex = String(index);
        card.appendChild(field('Primitive method name', nameInput));
        var params = motif.params.length ? motif.params.map(function (param) { return param.name + ' (' + param.kind + ')' ; }).join(', ') : 'none inferred';
        card.appendChild(el('div', 'muted', 'Parameters: ' + params));
        card.appendChild(makeTable(['#', 'Pattern step'], motif.steps.map(function (step, stepIndex) {
          return [stepIndex + 1, displayStep(step)];
        })));
        list.appendChild(card);
      });
      output.appendChild(list);
      var generate = button('Generate Playwright page object', true);
      output.appendChild(generate);
      var artifact = el('div', 'stack');
      output.appendChild(artifact);
      generate.addEventListener('click', function () {
        clear(artifact);
        var selected = [];
        Array.prototype.forEach.call(list.querySelectorAll('input[type="checkbox"]'), function (checkbox) {
          if (!checkbox.checked) return;
          var index = Number(checkbox.dataset.motifIndex);
          var copy = copyJson(motifs[index]);
          var nameInput = list.querySelector('input[data-name-index="' + index + '"]');
          copy.name = nameInput && nameInput.value ? nameInput.value : copy.suggestedName;
          selected.push(copy);
        });
        try {
          var code = generatePageObjectModule(selected, { className: 'JourneyPrimitives' });
          var panel = el('section', 'card stack');
          panel.appendChild(el('strong', '', 'Generated module preview'));
          panel.appendChild(message('muted', 'Review selectors and parameter defaults before committing. The module is plain CommonJS for Playwright tests.'));
          var pre = el('pre');
          pre.textContent = code;
          panel.appendChild(pre);
          var actions = el('div', 'row');
          var copy = button('Copy module');
          copy.addEventListener('click', function () { ctx.copy(code); });
          var download = button('Download journey-primitives.js');
          download.addEventListener('click', function () { ctx.download('journey-primitives.js', code); });
          actions.appendChild(copy);
          actions.appendChild(download);
          panel.appendChild(actions);
          artifact.appendChild(panel);
        } catch (error) {
          artifact.appendChild(message('bad', error.message));
        }
      });
    }

    extract.addEventListener('click', function () {
      clear(output);
      try {
        motifs = extractMotifs(picker.selected());
        renderMotifs();
      } catch (error) {
        output.appendChild(message('bad', error.message));
      }
    });
  }

  function mountCoverageCartographer(root, ctx) {
    var wrap = el('div', 'stack');
    root.appendChild(wrap);
    wrap.appendChild(el('p', 'muted', 'Infer which observed incoming/outgoing transition pairs were never exercised together, then approve a shortest evidence-backed itinerary as a new take.'));
    var picker = createDemoPicker(wrap, ctx, { title: 'Coverage evidence' });
    var analyze = button('Map coverage gaps', true);
    wrap.appendChild(analyze);
    var output = el('div', 'stack');
    wrap.appendChild(output);
    var itineraries = [];
    var selectedKey = '';

    function render() {
      clear(output);
      var model;
      try {
        model = buildCoverageModel(picker.selected());
        itineraries = generateCoverageItineraries(picker.selected(), 6);
      } catch (error) {
        output.appendChild(message('bad', error.message));
        return;
      }
      model.warnings.forEach(function (warning) { output.appendChild(message('warn', warning)); });
      var stats = el('div', 'grid');
      [['Possible pairs', model.stats.possibleCombinations], ['Exercised', model.stats.observedCombinations], ['Never exercised', model.stats.missingCombinations]].forEach(function (pair) {
        var card = el('div', 'card');
        card.appendChild(el('strong', '', String(pair[1])));
        card.appendChild(el('div', 'muted', pair[0]));
        stats.appendChild(card);
      });
      output.appendChild(stats);
      if (!model.missing.length) {
        output.appendChild(message('good', 'Every inferred incoming/outgoing edge pair was exercised at least once. Add more branches or variants to expand coverage.'));
        return;
      }
      var gaps = el('section', 'card stack');
      gaps.appendChild(el('strong', '', 'Never-exercised edge combinations'));
      gaps.appendChild(makeTable(['At state', 'Incoming edge', 'Outgoing edge', 'Priority score'], model.missing.slice(0, 12).map(function (combo) {
        return [combo.node, combo.firstRoute, combo.secondRoute, combo.score];
      })));
      gaps.appendChild(message('muted', 'Priority score is the product of the two edge frequencies: a heuristic for risk, not a measured probability.'));
      output.appendChild(gaps);

      var list = el('section', 'stack');
      itineraries.forEach(function (item, index) {
        var card = el('section', 'card stack');
        var input = document.createElement('input');
        input.type = 'radio';
        input.name = 'storymap-coverage-choice';
        input.value = item.combo.key;
        input.checked = index === 0;
        if (index === 0) selectedKey = item.combo.key;
        input.addEventListener('change', function () {
          selectedKey = input.value;
          previewSelected();
        });
        var label = el('label', 'row');
        label.appendChild(input);
        label.appendChild(el('span', '', item.combo.node + ': ' + item.combo.firstRoute + ' then ' + item.combo.secondRoute));
        card.appendChild(label);
        if (item.error) {
          card.appendChild(message('bad', item.error));
        } else {
          card.appendChild(message('muted', 'Shortest compiled itinerary: ' + item.take.steps.length + ' steps from ' + item.entryRoot + '. Review before approval.'));
        }
        list.appendChild(card);
      });
      output.appendChild(list);
      var preview = el('div', 'stack');
      output.appendChild(preview);

      function selectedItinerary() {
        return itineraries.filter(function (item) { return item.combo.key === selectedKey; })[0];
      }

      function previewSelected() {
        clear(preview);
        var item = selectedItinerary();
        if (!item || !item.take) return;
        var panel = el('section', 'card stack');
        panel.appendChild(el('strong', '', 'Itinerary preview requiring approval'));
        panel.appendChild(makeTable(['#', 'Step'], item.take.steps.slice(0, 35).map(function (step, index) {
          return [index + 1, displayStep(step)];
        })));
        item.warnings.forEach(function (warning) { panel.appendChild(message('warn', warning)); });
        var actions = el('div', 'row');
        var approve = button('Approve and load coverage take', true);
        approve.addEventListener('click', function () {
          if (ctx.alive && !ctx.alive()) return;
          ctx.useTake(copyJson(item.take));
          if (ctx.note) ctx.note('Coverage itinerary loaded into the host.');
        });
        actions.appendChild(approve);
        actions.appendChild(takeDownloadButton(ctx, item.take, 'Download itinerary'));
        panel.appendChild(actions);
        preview.appendChild(panel);
      }
      previewSelected();
    }

    analyze.addEventListener('click', render);
  }

  var engine = {
    canonicalPath: canonicalPath,
    normalizeTake: normalizeTake,
    exampleTakes: exampleTakes,
    listEndpoints: listEndpoints,
    buildRouteAtlas: buildRouteAtlas,
    inspectEdge: inspectEdge,
    findRoute: findRoute,
    composeJourney: composeJourney,
    stepCost: stepCost,
    sequenceCost: sequenceCost,
    compareForks: compareForks,
    compileOptimizedTake: compileOptimizedTake,
    extractMotifs: extractMotifs,
    generatePageObjectModule: generatePageObjectModule,
    buildCoverageModel: buildCoverageModel,
    composeCoverageItinerary: composeCoverageItinerary,
    generateCoverageItineraries: generateCoverageItineraries
  };

  var suite = {
    id: 'storymap',
    title: 'Demonstration flow engineering',
    tools: [
      {
        id: 'storymap-1',
        title: 'Route atlas',
        description: 'Deduces a multi-take state graph with transition frequencies and clickable path inspection.',
        mount: mountRouteAtlas
      },
      {
        id: 'storymap-2',
        title: 'Journey synthesizer',
        description: 'Splices missing journeys from observed starts, ends, and explicitly reviewed bridge segments.',
        mount: mountJourneySynthesizer
      },
      {
        id: 'storymap-3',
        title: 'Fork cost profiler',
        description: 'Compares variant demonstrations with LCS, cost, heatmaps, and compilable segment preferences.',
        mount: mountForkProfiler
      },
      {
        id: 'storymap-4',
        title: 'Interaction refactoring',
        description: 'Extracts repeated motifs into parametric Playwright page-object primitives.',
        mount: mountInteractionRefactoring
      },
      {
        id: 'storymap-5',
        title: 'Coverage cartographer',
        description: 'Finds unexercised state-transition combinations and exports shortest actionable itineraries.',
        mount: mountCoverageCartographer
      }
    ],
    engine: engine
  };

  if (host && host.McLab && typeof host.McLab.register === 'function') host.McLab.register(suite);
  if (typeof module !== 'undefined' && module.exports) module.exports = engine;
}(typeof window !== 'undefined' ? window : globalThis));
