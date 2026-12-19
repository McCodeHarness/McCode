(function () {
  'use strict';

  var MAX_ITEMS = 150;
  var MAX_SIMULATION_WORK = 1000000;

  function isNum(value) {
    return typeof value === 'number' && isFinite(value);
  }

  function num(value, fallback) {
    var n = typeof value === 'number' ? value : parseFloat(value);
    return isFinite(n) ? n : fallback;
  }

  function intNum(value, fallback) {
    var n = typeof value === 'number' ? value : parseInt(value, 10);
    return isFinite(n) ? Math.round(n) : fallback;
  }

  function clamp(value, low, high) {
    return Math.max(low, Math.min(high, value));
  }

  function round(value, digits) {
    var scale = Math.pow(10, digits == null ? 1 : digits);
    return Math.round((value + Number.EPSILON) * scale) / scale;
  }

  function cleanText(value, fallback) {
    var text = value == null ? '' : String(value);
    text = text.trim();
    return text || (fallback || '');
  }

  function splitList(value) {
    if (Array.isArray(value)) {
      return value.map(function (x) { return cleanText(x); }).filter(Boolean);
    }
    return cleanText(value).split(/[,;\n]/).map(function (x) { return x.trim(); }).filter(Boolean);
  }

  function unique(values) {
    var seen = {};
    var out = [];
    values.forEach(function (value) {
      var key = String(value).toLowerCase();
      if (!seen[key]) {
        seen[key] = true;
        out.push(value);
      }
    });
    return out;
  }

  function clone(value) {
    return JSON.parse(JSON.stringify(value));
  }

  function percentile(sorted, p) {
    if (!sorted.length) return 0;
    if (sorted.length === 1) return sorted[0];
    var pos = (sorted.length - 1) * p;
    var base = Math.floor(pos);
    var rest = pos - base;
    if (base + 1 < sorted.length) {
      return sorted[base] + rest * (sorted[base + 1] - sorted[base]);
    }
    return sorted[base];
  }

  function parseDate(text) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(cleanText(text))) return null;
    var d = new Date(cleanText(text) + 'T00:00:00Z');
    return isNaN(d.getTime()) ? null : d;
  }

  function formatDate(date) {
    return date.toISOString().slice(0, 10);
  }

  function addDays(date, days) {
    var d = new Date(date.getTime());
    d.setUTCDate(d.getUTCDate() + days);
    return d;
  }

  function isWeekend(date) {
    var day = date.getUTCDay();
    return day === 0 || day === 6;
  }

  function nextWorkday(date) {
    var d = new Date(date.getTime());
    while (isWeekend(d)) d = addDays(d, 1);
    return d;
  }

  function addWorkdays(start, duration) {
    var d = nextWorkday(start);
    var wholeDays = Math.max(0, Math.ceil(duration) - 1);
    for (var i = 0; i < wholeDays; i += 1) {
      d = addDays(d, 1);
      while (isWeekend(d)) d = addDays(d, 1);
    }
    return d;
  }

  function workdayDates(start, count) {
    var dates = [];
    var d = nextWorkday(start);
    while (dates.length < count) {
      dates.push(formatDate(d));
      d = addDays(d, 1);
      while (isWeekend(d)) d = addDays(d, 1);
    }
    return dates;
  }

  function mulberry32(seed) {
    var t = seed >>> 0;
    return function () {
      t += 0x6D2B79F5;
      var r = Math.imul(t ^ (t >>> 15), 1 | t);
      r ^= r + Math.imul(r ^ (r >>> 7), 61 | r);
      return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
    };
  }

  function triangular(random, low, mode, high) {
    if (high <= low) return low;
    var cut = (mode - low) / (high - low);
    var u = random();
    if (u <= cut) return low + Math.sqrt(u * (high - low) * (mode - low));
    return high - Math.sqrt((1 - u) * (high - low) * (high - mode));
  }

  function prepareGraph(input, durationMode) {
    var errors = [];
    var rawTasks = Array.isArray(input) ? input : (input && Array.isArray(input.tasks) ? input.tasks : []);
    if (rawTasks.length > MAX_ITEMS) {
      errors.push('Task count exceeds the ' + MAX_ITEMS + '-item safety cap.');
      rawTasks = rawTasks.slice(0, MAX_ITEMS);
    }
    var tasks = [];
    var byId = {};
    rawTasks.forEach(function (raw, index) {
      raw = raw || {};
      var id = cleanText(raw.id, 'task-' + (index + 1));
      if (byId[id]) {
        errors.push('Duplicate task id "' + id + '".');
        return;
      }
      var task = {
        id: id,
        title: cleanText(raw.title, id),
        deps: unique(splitList(raw.deps))
      };
      if (durationMode === 'threePoint') {
        task.optimistic = num(raw.optimistic, NaN);
        task.mostLikely = num(raw.mostLikely, NaN);
        task.pessimistic = num(raw.pessimistic, NaN);
        if (!isNum(task.optimistic) || !isNum(task.mostLikely) || !isNum(task.pessimistic) || task.optimistic < 0 || task.mostLikely < 0 || task.pessimistic < 0) {
          errors.push('Task "' + id + '" needs non-negative numeric optimistic, most likely, and pessimistic estimates.');
        } else if (!(task.optimistic <= task.mostLikely && task.mostLikely <= task.pessimistic)) {
          errors.push('Task "' + id + '" estimates must satisfy optimistic <= most likely <= pessimistic.');
        }
      } else {
        task.duration = num(raw.duration, NaN);
        if (!isNum(task.duration) || task.duration < 0) errors.push('Task "' + id + '" needs a non-negative numeric duration.');
      }
      tasks.push(task);
      byId[id] = task;
    });
    tasks.forEach(function (task) {
      task.deps.forEach(function (dep) {
        if (!byId[dep]) errors.push('Task "' + task.id + '" depends on missing task "' + dep + '".');
      });
    });
    return { tasks: tasks, byId: byId, errors: unique(errors) };
  }

  function buildEdges(tasks, byId) {
    var successors = {};
    var indegree = {};
    tasks.forEach(function (task) {
      successors[task.id] = [];
      indegree[task.id] = 0;
    });
    tasks.forEach(function (task) {
      task.deps.forEach(function (dep) {
        if (byId[dep]) {
          successors[dep].push(task.id);
          indegree[task.id] += 1;
        }
      });
    });
    return { successors: successors, indegree: indegree };
  }

  function topoSort(tasks, byId) {
    var edges = buildEdges(tasks, byId);
    var queue = tasks.filter(function (task) { return edges.indegree[task.id] === 0; }).map(function (task) { return task.id; });
    var order = [];
    var indegree = clone(edges.indegree);
    for (var qi = 0; qi < queue.length; qi += 1) {
      var id = queue[qi];
      order.push(id);
      edges.successors[id].forEach(function (next) {
        indegree[next] -= 1;
        if (indegree[next] === 0) queue.push(next);
      });
    }
    return { order: order, complete: order.length === tasks.length, successors: edges.successors, indegree: edges.indegree };
  }

  function findCycle(tasks) {
    var deps = {};
    tasks.forEach(function (task) { deps[task.id] = task.deps; });
    var state = {};
    var stack = [];
    var found = null;
    function visit(id) {
      if (found) return;
      state[id] = 1;
      stack.push(id);
      var list = deps[id] || [];
      for (var i = 0; i < list.length; i += 1) {
        var dep = list[i];
        if (!deps[dep]) continue;
        if (state[dep] === 1) {
          var start = stack.indexOf(dep);
          found = stack.slice(start).concat([dep]);
          return;
        }
        if (!state[dep]) visit(dep);
        if (found) return;
      }
      stack.pop();
      state[id] = 2;
    }
    tasks.forEach(function (task) {
      if (!state[task.id] && !found) visit(task.id);
    });
    return found;
  }

  function graphMetrics(tasks, byId, durations) {
    var topo = topoSort(tasks, byId);
    if (!topo.complete) {
      return { ok: false, cycle: findCycle(tasks), order: topo.order, successors: topo.successors };
    }
    var earliestStart = {};
    var earliestFinish = {};
    topo.order.forEach(function (id) {
      var task = byId[id];
      var start = 0;
      task.deps.forEach(function (dep) {
        if (byId[dep]) start = Math.max(start, earliestFinish[dep]);
      });
      earliestStart[id] = start;
      earliestFinish[id] = start + durations[id];
    });
    var duration = 0;
    tasks.forEach(function (task) { duration = Math.max(duration, earliestFinish[task.id]); });
    var latestStart = {};
    var latestFinish = {};
    for (var i = topo.order.length - 1; i >= 0; i -= 1) {
      var id2 = topo.order[i];
      var succ = topo.successors[id2];
      var lf = duration;
      succ.forEach(function (next) { lf = Math.min(lf, latestStart[next]); });
      latestFinish[id2] = lf;
      latestStart[id2] = lf - durations[id2];
    }
    return {
      ok: true,
      order: topo.order,
      successors: topo.successors,
      earliestStart: earliestStart,
      earliestFinish: earliestFinish,
      latestStart: latestStart,
      latestFinish: latestFinish,
      duration: duration
    };
  }

  function criticalPathFor(metrics, byId, durations) {
    if (!metrics.ok || !metrics.order.length) return [];
    var end = metrics.order[0];
    metrics.order.forEach(function (id) {
      if (metrics.earliestFinish[id] > metrics.earliestFinish[end]) end = id;
    });
    var path = [end];
    var current = end;
    var guard = 0;
    while (guard <= metrics.order.length) {
      guard += 1;
      var deps = byId[current].deps.filter(function (dep) { return byId[dep]; });
      if (!deps.length) break;
      var best = deps[0];
      deps.forEach(function (dep) {
        if (metrics.earliestFinish[dep] > metrics.earliestFinish[best]) best = dep;
      });
      if (Math.abs(metrics.earliestFinish[best] - metrics.earliestStart[current]) > 0.000001 && metrics.earliestStart[current] > 0) {
        break;
      }
      path.unshift(best);
      current = best;
    }
    return path;
  }

  function planDag(input) {
    var prep = prepareGraph(input, 'fixed');
    if (!prep.tasks.length) return { ok: false, errors: ['Add at least one task.'], tasks: [] };
    if (prep.errors.length) return { ok: false, errors: prep.errors, tasks: [] };
    var durations = {};
    prep.tasks.forEach(function (task) { durations[task.id] = task.duration; });
    var metrics = graphMetrics(prep.tasks, prep.byId, durations);
    if (!metrics.ok) {
      return {
        ok: false,
        errors: ['Dependency cycle detected: ' + (metrics.cycle || []).join(' -> ') + '.'],
        cycle: metrics.cycle || [],
        tasks: []
      };
    }
    var path = criticalPathFor(metrics, prep.byId, durations);
    var criticalSet = {};
    path.forEach(function (id) { criticalSet[id] = true; });
    var rows = prep.tasks.map(function (task) {
      var dependents = metrics.successors[task.id];
      var criticalDependents = dependents.filter(function (id) { return criticalSet[id]; }).length;
      var slack = metrics.latestStart[task.id] - metrics.earliestStart[task.id];
      return {
        id: task.id,
        title: task.title,
        duration: round(task.duration, 2),
        deps: task.deps.slice(),
        earliestStart: round(metrics.earliestStart[task.id], 2),
        earliestFinish: round(metrics.earliestFinish[task.id], 2),
        latestStart: round(metrics.latestStart[task.id], 2),
        latestFinish: round(metrics.latestFinish[task.id], 2),
        slack: round(Math.max(0, slack), 2),
        critical: Math.abs(slack) < 0.000001,
        directDependents: dependents.length,
        criticalDependents: criticalDependents,
        blockerScore: dependents.length + criticalDependents
      };
    }).sort(function (a, b) {
      if (a.critical !== b.critical) return a.critical ? -1 : 1;
      return a.slack - b.slack || b.blockerScore - a.blockerScore || a.id.localeCompare(b.id);
    });
    var blockers = rows.filter(function (row) { return row.blockerScore > 0; }).slice(0, 10);
    return {
      ok: true,
      errors: [],
      duration: round(metrics.duration, 2),
      criticalPath: path,
      tasks: rows,
      blockers: blockers,
      order: metrics.order.slice()
    };
  }

  function simulateSchedule(input, options) {
    options = options || {};
    var prep = prepareGraph(input, 'threePoint');
    if (!prep.tasks.length) return { ok: false, errors: ['Add at least one task.'] };
    if (prep.errors.length) return { ok: false, errors: prep.errors };
    var baseDurations = {};
    prep.tasks.forEach(function (task) { baseDurations[task.id] = task.mostLikely; });
    var shape = graphMetrics(prep.tasks, prep.byId, baseDurations);
    if (!shape.ok) {
      return { ok: false, errors: ['Dependency cycle detected: ' + (shape.cycle || []).join(' -> ') + '.'], cycle: shape.cycle || [] };
    }
    var requested = clamp(intNum(options.iterations, 1000), 100, 10000);
    var edgeCount = prep.tasks.reduce(function (sum, task) { return sum + task.deps.length; }, 0);
    var workPerIteration = Math.max(1, prep.tasks.length + edgeCount);
    var iterations = Math.min(requested, Math.max(100, Math.floor((options.maxWork || MAX_SIMULATION_WORK) / workPerIteration)));
    var warnings = [];
    if (iterations < requested) {
      warnings.push('Iterations capped at ' + iterations + ' to keep this large graph responsive.');
    }
    var random = isNum(num(options.seed, NaN)) ? mulberry32(intNum(options.seed, 1)) : Math.random;
    var durations = [];
    var criticalCounts = {};
    prep.tasks.forEach(function (task) { criticalCounts[task.id] = 0; });
    for (var iteration = 0; iteration < iterations; iteration += 1) {
      var sampled = {};
      prep.tasks.forEach(function (task) {
        sampled[task.id] = triangular(random, task.optimistic, task.mostLikely, task.pessimistic);
      });
      var metrics = graphMetrics(prep.tasks, prep.byId, sampled);
      durations.push(metrics.duration);
      var path = criticalPathFor(metrics, prep.byId, sampled);
      path.forEach(function (id) { criticalCounts[id] += 1; });
    }
    durations.sort(function (a, b) { return a - b; });
    var start = parseDate(options.startDate) || parseDate('2026-01-05');
    function dateAt(p) {
      return formatDate(addWorkdays(start, percentile(durations, p)));
    }
    var criticality = prep.tasks.map(function (task) {
      return {
        id: task.id,
        title: task.title,
        frequency: round(criticalCounts[task.id] / iterations, 3),
        optimistic: task.optimistic,
        mostLikely: task.mostLikely,
        pessimistic: task.pessimistic
      };
    }).sort(function (a, b) { return b.frequency - a.frequency || b.pessimistic - a.pessimistic; });
    return {
      ok: true,
      errors: [],
      warnings: warnings,
      iterations: iterations,
      startDate: formatDate(start),
      duration: {
        p10: round(percentile(durations, 0.1), 1),
        p50: round(percentile(durations, 0.5), 1),
        p80: round(percentile(durations, 0.8), 1),
        p90: round(percentile(durations, 0.9), 1),
        mean: round(durations.reduce(function (a, b) { return a + b; }, 0) / iterations, 1),
        min: round(durations[0], 1),
        max: round(durations[durations.length - 1], 1)
      },
      dates: {
        p10: dateAt(0.1),
        p50: dateAt(0.5),
        p80: dateAt(0.8),
        p90: dateAt(0.9)
      },
      criticality: criticality,
      heuristic: 'Triangular three-point sampling; weekends are non-working days; holidays and resource contention are not modeled.'
    };
  }

  function normalizeSkills(value) {
    return unique(splitList(value).map(function (skill) { return skill.toLowerCase(); }));
  }

  function planSprint(input) {
    input = input || {};
    var errors = [];
    var peopleRaw = Array.isArray(input.people) ? input.people : [];
    var tasksRaw = Array.isArray(input.tasks) ? input.tasks : [];
    if (!peopleRaw.length) errors.push('Add at least one person.');
    if (!tasksRaw.length) errors.push('Add at least one task.');
    if (peopleRaw.length > MAX_ITEMS || tasksRaw.length > MAX_ITEMS) errors.push('People and tasks are capped at ' + MAX_ITEMS + ' rows each.');
    peopleRaw = peopleRaw.slice(0, MAX_ITEMS);
    tasksRaw = tasksRaw.slice(0, MAX_ITEMS);
    var start = parseDate(input.startDate) || parseDate('2026-01-05');
    var sprintDays = clamp(intNum(input.sprintDays, 10), 1, 30);
    var dates = workdayDates(start, sprintDays);
    var dateSet = {};
    dates.forEach(function (date) { dateSet[date] = true; });
    var people = [];
    var personIds = {};
    peopleRaw.forEach(function (raw, index) {
      raw = raw || {};
      var id = cleanText(raw.id, 'person-' + (index + 1));
      if (personIds[id]) {
        errors.push('Duplicate person id "' + id + '".');
        return;
      }
      personIds[id] = true;
      var hoursPerDay = num(raw.hoursPerDay, NaN);
      var availability = clamp(num(raw.availability, 100), 0, 100);
      if (!isNum(hoursPerDay) || hoursPerDay < 0 || hoursPerDay > 24) {
        errors.push('Person "' + id + '" needs hours per day between 0 and 24.');
        hoursPerDay = 0;
      }
      var vacations = unique(splitList(raw.vacations)).filter(function (date) { return parseDate(date); });
      var vacationWorkdays = vacations.filter(function (date) { return dateSet[date]; }).length;
      var capacity = hoursPerDay * (sprintDays - vacationWorkdays) * availability / 100;
      people.push({
        id: id,
        name: cleanText(raw.name, id),
        skills: normalizeSkills(raw.skills),
        hoursPerDay: hoursPerDay,
        availability: availability,
        vacations: vacations,
        vacationWorkdays: vacationWorkdays,
        capacity: round(Math.max(0, capacity), 1),
        load: 0,
        assignments: []
      });
    });
    var tasks = [];
    var taskIds = {};
    tasksRaw.forEach(function (raw, index) {
      raw = raw || {};
      var id = cleanText(raw.id, 'task-' + (index + 1));
      if (taskIds[id]) {
        errors.push('Duplicate task id "' + id + '".');
        return;
      }
      taskIds[id] = true;
      var estimate = num(raw.estimate, NaN);
      if (!isNum(estimate) || estimate < 0) {
        errors.push('Task "' + id + '" needs a non-negative estimate in hours.');
        estimate = 0;
      }
      tasks.push({
        id: id,
        title: cleanText(raw.title, id),
        estimate: estimate,
        skills: normalizeSkills(raw.skills),
        priority: clamp(num(raw.priority, 3), 1, 5)
      });
    });
    if (errors.length) return { ok: false, errors: unique(errors) };
    var teamSkills = {};
    people.forEach(function (person) {
      person.skills.forEach(function (skill) { teamSkills[skill] = true; });
    });
    var ordered = tasks.slice().sort(function (a, b) {
      return b.priority - a.priority || b.estimate - a.estimate || a.id.localeCompare(b.id);
    });
    var assignments = [];
    var unassigned = [];
    var conflicts = [];
    ordered.forEach(function (task) {
      var missingSkills = task.skills.filter(function (skill) { return !teamSkills[skill]; });
      var eligible = people.filter(function (person) {
        return task.skills.every(function (skill) { return person.skills.indexOf(skill) !== -1; });
      });
      if (!eligible.length) {
        unassigned.push({ task: task.id, title: task.title, reason: missingSkills.length ? 'No team skill coverage for: ' + missingSkills.join(', ') : 'No eligible person.' });
        return;
      }
      var available = eligible.filter(function (person) { return person.capacity - person.load > 0; });
      if (!available.length) {
        unassigned.push({ task: task.id, title: task.title, reason: 'Eligible people have no remaining capacity.' });
        return;
      }
      available.sort(function (a, b) {
        var ar = a.load / Math.max(1, a.capacity);
        var br = b.load / Math.max(1, b.capacity);
        return ar - br || a.skills.length - b.skills.length || a.id.localeCompare(b.id);
      });
      var person = available[0];
      person.load += task.estimate;
      person.assignments.push(task.id);
      var record = {
        task: task.id,
        title: task.title,
        assignee: person.id,
        assigneeName: person.name,
        estimate: round(task.estimate, 1),
        priority: task.priority,
        requiredSkills: task.skills.slice()
      };
      assignments.push(record);
      if (person.load > person.capacity + 0.000001) {
        conflicts.push({
          type: 'over-capacity',
          person: person.id,
          task: task.id,
          message: person.name + ' is over capacity by ' + round(person.load - person.capacity, 1) + ' hours after receiving ' + task.id + '.'
        });
      }
    });
    var utilization = people.map(function (person) {
      var percent = person.capacity ? round(person.load / person.capacity * 100, 1) : (person.load ? Infinity : 0);
      return {
        id: person.id,
        name: person.name,
        capacity: person.capacity,
        load: round(person.load, 1),
        remaining: round(Math.max(0, person.capacity - person.load), 1),
        utilization: percent,
        vacationWorkdays: person.vacationWorkdays,
        assignments: person.assignments.slice(),
        overCapacity: person.load > person.capacity + 0.000001
      };
    });
    var totalEstimate = round(tasks.reduce(function (sum, task) { return sum + task.estimate; }, 0), 1);
    var assignedEstimate = round(assignments.reduce(function (sum, row) { return sum + row.estimate; }, 0), 1);
    return {
      ok: true,
      errors: [],
      startDate: formatDate(start),
      endDate: dates[dates.length - 1],
      sprintDays: sprintDays,
      assignments: assignments,
      unassigned: unassigned,
      conflicts: conflicts,
      people: utilization,
      totals: {
        capacity: round(people.reduce(function (sum, p) { return sum + p.capacity; }, 0), 1),
        estimated: totalEstimate,
        assigned: assignedEstimate,
        unassignedCount: unassigned.length
      }
    };
  }

  var PRIORITY_CRITERIA = ['value', 'confidence', 'strategic', 'risk', 'effort'];

  function normalizeWeights(weights) {
    weights = weights || {};
    var raw = {};
    var total = 0;
    PRIORITY_CRITERIA.forEach(function (key) {
      raw[key] = Math.max(0, num(weights[key], key === 'effort' ? 20 : 20));
      total += raw[key];
    });
    if (total <= 0) return null;
    var out = {};
    PRIORITY_CRITERIA.forEach(function (key) { out[key] = raw[key] / total; });
    return out;
  }

  function normalizeFeatureInput(input) {
    var errors = [];
    var rawFeatures = Array.isArray(input) ? input : (input && Array.isArray(input.features) ? input.features : []);
    if (!rawFeatures.length) errors.push('Add at least one feature.');
    if (rawFeatures.length > MAX_ITEMS) {
      errors.push('Feature count exceeds the ' + MAX_ITEMS + '-item safety cap.');
      rawFeatures = rawFeatures.slice(0, MAX_ITEMS);
    }
    var features = [];
    var ids = {};
    rawFeatures.forEach(function (raw, index) {
      raw = raw || {};
      var id = cleanText(raw.id, 'feature-' + (index + 1));
      if (ids[id]) {
        errors.push('Duplicate feature id "' + id + '".');
        return;
      }
      ids[id] = true;
      var feature = {
        id: id,
        name: cleanText(raw.name, id),
        value: num(raw.value, NaN),
        confidence: num(raw.confidence, NaN),
        strategic: num(raw.strategic, NaN),
        risk: num(raw.risk, NaN),
        effort: num(raw.effort, NaN)
      };
      ['value', 'confidence', 'strategic', 'risk'].forEach(function (key) {
        if (!isNum(feature[key]) || feature[key] < 0 || feature[key] > 10) {
          errors.push('Feature "' + id + '" needs ' + key + ' between 0 and 10.');
        }
      });
      if (!isNum(feature.effort) || feature.effort <= 0) errors.push('Feature "' + id + '" needs effort greater than zero.');
      features.push(feature);
    });
    return { features: features, errors: unique(errors) };
  }

  function minMax(values) {
    var min = Math.min.apply(null, values);
    var max = Math.max.apply(null, values);
    return function (value) {
      if (max === min) return 0.5;
      return (value - min) / (max - min);
    };
  }

  function rankFeatures(features, weights) {
    var scales = {};
    ['value', 'confidence', 'strategic', 'risk', 'effort'].forEach(function (key) {
      scales[key] = minMax(features.map(function (feature) { return feature[key]; }));
    });
    var rows = features.map(function (feature) {
      var benefitKeys = ['value', 'confidence', 'strategic', 'risk'];
      var benefitWeightTotal = benefitKeys.reduce(function (sum, key) { return sum + weights[key]; }, 0);
      var benefit = benefitKeys.reduce(function (sum, key) {
        return sum + weights[key] * scales[key](feature[key]);
      }, 0) / Math.max(0.000001, benefitWeightTotal);
      var lowCost = 1 - scales.effort(feature.effort);
      var score = 100 * (
        weights.value * scales.value(feature.value) +
        weights.confidence * scales.confidence(feature.confidence) +
        weights.strategic * scales.strategic(feature.strategic) +
        weights.risk * scales.risk(feature.risk) +
        weights.effort * lowCost
      );
      return {
        id: feature.id,
        name: feature.name,
        value: feature.value,
        confidence: feature.confidence,
        strategic: feature.strategic,
        risk: feature.risk,
        effort: feature.effort,
        benefit: round(benefit * 100, 1),
        score: round(score, 1)
      };
    });
    rows.sort(function (a, b) { return b.score - a.score || b.benefit - a.benefit || a.id.localeCompare(b.id); });
    rows.forEach(function (row, index) { row.rank = index + 1; });
    return rows;
  }

  function prioritizeFeatures(input) {
    input = input || {};
    var prep = normalizeFeatureInput(input.features || input);
    if (prep.errors.length) return { ok: false, errors: prep.errors };
    var weights = normalizeWeights(input.weights);
    if (!weights) return { ok: false, errors: ['At least one prioritization weight must be greater than zero.'] };
    var rows = rankFeatures(prep.features, weights);
    rows.forEach(function (row) {
      row.pareto = !rows.some(function (other) {
        return other.id !== row.id && other.benefit >= row.benefit && other.effort <= row.effort && (other.benefit > row.benefit || other.effort < row.effort);
      });
    });
    var scenarios = [{ name: 'base', weights: weights }];
    PRIORITY_CRITERIA.forEach(function (key) {
      [0.7, 1.3].forEach(function (factor) {
        var shifted = {};
        PRIORITY_CRITERIA.forEach(function (other) { shifted[other] = weights[other]; });
        shifted[key] *= factor;
        var normalized = normalizeWeights(shifted);
        scenarios.push({ name: key + (factor < 1 ? ' lower' : ' higher'), criterion: key, weights: normalized });
      });
    });
    var sensitivity = {};
    rows.forEach(function (row) {
      sensitivity[row.id] = { id: row.id, name: row.name, ranks: [], bestRank: 0, worstRank: 0, rankRange: 0, top3Count: 0 };
    });
    scenarios.forEach(function (scenario) {
      var ranked = rankFeatures(prep.features, scenario.weights);
      ranked.forEach(function (row) {
        sensitivity[row.id].ranks.push(row.rank);
      });
    });
    var sensitivityRows = rows.map(function (row) {
      var item = sensitivity[row.id];
      item.bestRank = Math.min.apply(null, item.ranks);
      item.worstRank = Math.max.apply(null, item.ranks);
      item.rankRange = item.worstRank - item.bestRank;
      item.top3Count = item.ranks.filter(function (rank) { return rank <= 3; }).length;
      delete item.ranks;
      return item;
    }).sort(function (a, b) { return a.bestRank - b.bestRank || a.rankRange - b.rankRange; });
    return {
      ok: true,
      errors: [],
      weights: weights,
      features: rows,
      pareto: rows.filter(function (row) { return row.pareto; }).map(function (row) { return row.id; }),
      sensitivity: sensitivityRows,
      heuristic: 'Scores use min-max normalized criteria. Effort is treated as a low-cost benefit; Pareto uses weighted benefit versus raw effort.'
    };
  }

  function riskLevel(score) {
    if (score >= 20) return 'critical';
    if (score >= 13) return 'high';
    if (score >= 6) return 'medium';
    return 'low';
  }

  function analyzeRisks(input) {
    input = input || {};
    var errors = [];
    var rawRisks = Array.isArray(input) ? input : (Array.isArray(input.risks) ? input.risks : []);
    if (!rawRisks.length) errors.push('Add at least one risk.');
    if (rawRisks.length > MAX_ITEMS) {
      errors.push('Risk count exceeds the ' + MAX_ITEMS + '-item safety cap.');
      rawRisks = rawRisks.slice(0, MAX_ITEMS);
    }
    var asOf = parseDate(input.asOf) || parseDate(formatDate(new Date()));
    var risks = [];
    var ids = {};
    rawRisks.forEach(function (raw, index) {
      raw = raw || {};
      var id = cleanText(raw.id, 'risk-' + (index + 1));
      if (ids[id]) {
        errors.push('Duplicate risk id "' + id + '".');
        return;
      }
      ids[id] = true;
      function scoreField(key, fallback) {
        var missing = raw[key] == null || raw[key] === '';
        var value = missing ? fallback : intNum(raw[key], NaN);
        if (!isNum(value) || value < 1 || value > 5) {
          errors.push('Risk "' + id + '" needs ' + key + ' as an integer from 1 to 5.');
          return fallback;
        }
        return value;
      }
      var probability = scoreField('probability', 3);
      var impact = scoreField('impact', 3);
      var residualProbability = scoreField('residualProbability', probability);
      var residualImpact = scoreField('residualImpact', impact);
      var status = cleanText(raw.status, 'open').toLowerCase();
      if (['open', 'mitigating', 'accepted', 'closed'].indexOf(status) === -1) status = 'open';
      var due = parseDate(raw.due);
      var risk = {
        id: id,
        title: cleanText(raw.title, id),
        category: cleanText(raw.category, 'delivery'),
        owner: cleanText(raw.owner),
        mitigation: cleanText(raw.mitigation),
        status: status,
        due: due ? formatDate(due) : '',
        probability: probability,
        impact: impact,
        residualProbability: residualProbability,
        residualImpact: residualImpact
      };
      risk.inherent = probability * impact;
      risk.residual = status === 'closed' ? 0 : residualProbability * residualImpact;
      risk.inherentLevel = riskLevel(risk.inherent);
      risk.residualLevel = riskLevel(risk.residual);
      risk.reduction = risk.inherent - risk.residual;
      risks.push(risk);
    });
    if (errors.length) return { ok: false, errors: unique(errors) };
    function emptyMatrix() {
      var matrix = [];
      for (var impact = 1; impact <= 5; impact += 1) {
        var row = [];
        for (var probability = 1; probability <= 5; probability += 1) row.push({ probability: probability, impact: impact, count: 0, ids: [] });
        matrix.push(row);
      }
      return matrix;
    }
    var inherentMatrix = emptyMatrix();
    var residualMatrix = emptyMatrix();
    risks.forEach(function (risk) {
      var ir = inherentMatrix[risk.impact - 1][risk.probability - 1];
      ir.count += 1;
      if (ir.ids.length < 8) ir.ids.push(risk.id);
      if (risk.status !== 'closed') {
        var rr = residualMatrix[risk.residualImpact - 1][risk.residualProbability - 1];
        rr.count += 1;
        if (rr.ids.length < 8) rr.ids.push(risk.id);
      }
    });
    var alerts = [];
    risks.forEach(function (risk) {
      if (!risk.owner) alerts.push({ risk: risk.id, severity: 'warn', message: 'No owner assigned.' });
      if (!risk.mitigation && risk.status !== 'closed' && risk.inherent >= 6) alerts.push({ risk: risk.id, severity: 'bad', message: 'Material risk has no mitigation.' });
      if (risk.due && parseDate(risk.due) < asOf && risk.status !== 'closed') alerts.push({ risk: risk.id, severity: 'bad', message: 'Mitigation due date has passed.' });
      if (risk.residual >= 13 && risk.status !== 'closed') alerts.push({ risk: risk.id, severity: 'bad', message: 'Residual exposure remains high or critical.' });
    });
    risks.sort(function (a, b) { return b.residual - a.residual || b.inherent - a.inherent || a.id.localeCompare(b.id); });
    return {
      ok: true,
      errors: [],
      asOf: formatDate(asOf),
      risks: risks,
      inherentMatrix: inherentMatrix,
      residualMatrix: residualMatrix,
      alerts: alerts.slice(0, 100),
      totals: {
        count: risks.length,
        openCount: risks.filter(function (risk) { return risk.status !== 'closed'; }).length,
        inherentExposure: risks.reduce(function (sum, risk) { return sum + risk.inherent; }, 0),
        residualExposure: risks.reduce(function (sum, risk) { return sum + risk.residual; }, 0),
        highResidual: risks.filter(function (risk) { return risk.residual >= 13; }).length
      }
    };
  }

  var engine = {
    planDag: planDag,
    simulateSchedule: simulateSchedule,
    planSprint: planSprint,
    prioritizeFeatures: prioritizeFeatures,
    analyzeRisks: analyzeRisks,
    addWorkdays: function (dateText, duration) {
      var d = parseDate(dateText);
      return d ? formatDate(addWorkdays(d, Math.max(0, num(duration, 0)))) : '';
    },
    mulberry32: mulberry32,
    triangular: triangular,
    _private: {
      parseDate: parseDate,
      formatDate: formatDate,
      workdayDates: workdayDates,
      percentile: percentile,
      normalizeWeights: normalizeWeights
    }
  };

  function h(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function append(parent) {
    for (var i = 1; i < arguments.length; i += 1) {
      if (arguments[i]) parent.appendChild(arguments[i]);
    }
    return parent;
  }

  function btn(label, className, onClick) {
    var button = h('button', className || '', label);
    button.type = 'button';
    if (onClick) button.addEventListener('click', onClick);
    return button;
  }

  function inputControl(labelText, value, type, ariaLabel) {
    var label = h('label', 'stack');
    append(label, h('span', 'muted', labelText));
    var input = document.createElement(type === 'textarea' ? 'textarea' : 'input');
    if (type !== 'textarea') input.type = type || 'text';
    input.value = value == null ? '' : String(value);
    input.setAttribute('aria-label', ariaLabel || labelText);
    append(label, input);
    return { label: label, input: input };
  }

  function tableOutput(headers, rows, maxRows) {
    var table = document.createElement('table');
    var thead = document.createElement('thead');
    var tr = document.createElement('tr');
    headers.forEach(function (header) { append(tr, h('th', '', header)); });
    append(thead, tr);
    var tbody = document.createElement('tbody');
    rows.slice(0, maxRows || 100).forEach(function (row) {
      var bodyRow = document.createElement('tr');
      row.forEach(function (cell) { append(bodyRow, h('td', '', cell == null ? '' : String(cell))); });
      append(tbody, bodyRow);
    });
    append(table, thead, tbody);
    return table;
  }

  function cards(entries) {
    var grid = h('div', 'grid');
    entries.forEach(function (entry) {
      var card = h('div', 'card stack');
      append(card, h('strong', '', String(entry.value)), h('span', 'muted', entry.label));
      append(grid, card);
    });
    return grid;
  }

  function messages(parent, items, className) {
    items.slice(0, 20).forEach(function (message) {
      append(parent, h('p', className || 'warn', typeof message === 'string' ? message : message.message));
    });
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function safeJson(value) {
    var text = JSON.stringify(value, null, 2);
    return text.length > 200000 ? text.slice(0, 200000) + '\n...truncated...' : text;
  }

  function confirmReplace(count) {
    return !count || window.confirm('Replace the current rows with the sample data?');
  }

  function note(ctx, text) {
    if (ctx && typeof ctx.note === 'function') ctx.note(text);
  }

  function createListEditor(items, columns, emptyLabel) {
    var container = h('div', 'stack');
    function render() {
      clear(container);
      if (!items.length) append(container, h('p', 'muted', emptyLabel || 'No rows yet.'));
      if (items.length) {
        var table = document.createElement('table');
        var thead = document.createElement('thead');
        var headRow = document.createElement('tr');
        columns.forEach(function (column) { append(headRow, h('th', '', column.label)); });
        append(headRow, h('th', '', 'Actions'));
        append(thead, headRow);
        var tbody = document.createElement('tbody');
        items.slice(0, MAX_ITEMS).forEach(function (item, index) {
          var row = document.createElement('tr');
          columns.forEach(function (column) {
            var cell = document.createElement('td');
            var input = document.createElement('input');
            input.type = column.type || 'text';
            input.value = item[column.key] == null ? '' : String(item[column.key]);
            input.setAttribute('aria-label', column.label + ' row ' + (index + 1));
            if (column.placeholder) input.placeholder = column.placeholder;
            input.addEventListener('input', function () {
              if (column.type === 'number') item[column.key] = num(input.value, 0);
              else item[column.key] = input.value;
            });
            append(cell, input);
            append(row, cell);
          });
          var actionCell = document.createElement('td');
          append(actionCell, btn('Delete', '', function () {
            items.splice(index, 1);
            render();
          }));
          append(row, actionCell);
          append(tbody, row);
        });
        append(table, thead, tbody);
        append(container, table);
      }
    }
    render();
    return { element: container, render: render };
  }

  function createIo(ctx, state, filename, validateAndReplace) {
    var card = h('details', 'card stack');
    append(card, h('summary', '', 'Import / export project data'));
    var exportControl = inputControl('Export JSON', '', 'textarea', 'Export JSON');
    exportControl.input.readOnly = true;
    exportControl.input.rows = 6;
    exportControl.input.value = safeJson(state);
    var importControl = inputControl('Import JSON', '', 'textarea', 'Import JSON');
    importControl.input.rows = 6;
    importControl.input.placeholder = 'Paste exported JSON here';
    var row = h('div', 'row');
    append(row,
      btn('Download JSON', '', function () { ctx.download(filename, safeJson(state)); }),
      btn('Copy JSON', '', function () { ctx.copy(safeJson(state)); note(ctx, 'JSON copied.'); }),
      btn('Apply import', 'primary', function () {
        try {
          var parsed = JSON.parse(importControl.input.value);
          var result = validateAndReplace(parsed);
          exportControl.input.value = safeJson(state);
          note(ctx, result || 'Import applied. Review it, then save.');
        } catch (err) {
          note(ctx, 'Import failed: invalid JSON.');
        }
      })
    );
    append(card, exportControl.label, row, importControl.label);
    return {
      element: card,
      refresh: function () { exportControl.input.value = safeJson(state); }
    };
  }

  function saveButton(ctx, key, state, extra) {
    return btn('Save', '', function () {
      ctx.save(key, state);
      note(ctx, extra || 'Saved locally for this project.');
    });
  }

  function reportActions(ctx, output, getReport, downloadName) {
    var row = h('div', 'row');
    append(row,
      btn('Put action summary in composer', 'primary', function () {
        if (output.result) ctx.put(getReport(output.result));
        note(ctx, 'Summary added to the composer for review.');
      }),
      btn('Copy report', '', function () {
        if (output.result) ctx.copy(getReport(output.result));
        note(ctx, 'Report copied.');
      }),
      btn('Download report', '', function () {
        if (output.result) ctx.download(downloadName, getReport(output.result));
      })
    );
    return row;
  }

  function normalizeLoadedState(value, fallback) {
    if (!value || typeof value !== 'object') return clone(fallback);
    return value;
  }

  function arrayField(value) {
    return Array.isArray(value) ? value : [];
  }

  function dagImportTask(raw) {
    raw = raw || {};
    return {
      id: cleanText(raw.id),
      title: cleanText(raw.title),
      duration: num(raw.duration, num(raw.mostLikely, 1)),
      deps: Array.isArray(raw.deps) ? raw.deps.join(', ') : cleanText(raw.deps)
    };
  }

  function estimateImportTask(raw) {
    raw = raw || {};
    var likely = num(raw.mostLikely, num(raw.duration, 1));
    return {
      id: cleanText(raw.id),
      title: cleanText(raw.title),
      optimistic: num(raw.optimistic, round(likely * 0.8, 1)),
      mostLikely: likely,
      pessimistic: num(raw.pessimistic, round(Math.max(likely * 1.5, likely), 1)),
      deps: Array.isArray(raw.deps) ? raw.deps.join(', ') : cleanText(raw.deps)
    };
  }

  function sampleDagTasks() {
    return [
      { id: 'discovery', title: 'Discovery and scope', duration: 3, deps: '' },
      { id: 'architecture', title: 'Architecture decision', duration: 2, deps: 'discovery' },
      { id: 'api', title: 'API implementation', duration: 5, deps: 'architecture' },
      { id: 'ui', title: 'Interface implementation', duration: 4, deps: 'architecture' },
      { id: 'integration', title: 'Integration and test', duration: 3, deps: 'api, ui' },
      { id: 'release', title: 'Release preparation', duration: 1, deps: 'integration' }
    ];
  }

  function sampleEstimateTasks() {
    return [
      { id: 'discovery', title: 'Discovery and scope', optimistic: 2, mostLikely: 3, pessimistic: 5, deps: '' },
      { id: 'architecture', title: 'Architecture decision', optimistic: 1, mostLikely: 2, pessimistic: 4, deps: 'discovery' },
      { id: 'api', title: 'API implementation', optimistic: 3, mostLikely: 5, pessimistic: 9, deps: 'architecture' },
      { id: 'ui', title: 'Interface implementation', optimistic: 2, mostLikely: 4, pessimistic: 8, deps: 'architecture' },
      { id: 'integration', title: 'Integration and test', optimistic: 2, mostLikely: 3, pessimistic: 7, deps: 'api, ui' },
      { id: 'release', title: 'Release preparation', optimistic: 0.5, mostLikely: 1, pessimistic: 2, deps: 'integration' }
    ];
  }

  function mountDag(root, ctx) {
    var state = normalizeLoadedState(ctx.load('dag-state', null), { tasks: [] });
    state.tasks = arrayField(state.tasks);
    append(root, h('p', 'muted', 'Build a dependency DAG, identify the critical path, expose slack, and diagnose cycles before committing dates.'));
    var output = { result: null };
    var columns = [
      { key: 'id', label: 'ID' },
      { key: 'title', label: 'Task' },
      { key: 'duration', label: 'Days', type: 'number' },
      { key: 'deps', label: 'Depends on', placeholder: 'comma-separated ids' }
    ];
    var editor = createListEditor(state.tasks, columns, 'No tasks yet. Add rows or load the sample.');
    var resultBox = h('div', 'stack');
    var io = createIo(ctx, state, 'delivery-dag.json', function (parsed) {
      if (!parsed || !Array.isArray(parsed.tasks)) return 'Import needs a JSON object with a tasks array.';
      state.tasks = parsed.tasks.slice(0, MAX_ITEMS).map(dagImportTask);
      editor = createListEditor(state.tasks, columns, 'No tasks yet. Add rows or load the sample.');
      clear(editorHost);
      append(editorHost, editor.element);
      output.result = null;
      clear(resultBox);
      return 'Task import applied.';
    });
    function report(result) {
      var lines = [
        'Dependency plan: ' + result.duration + ' working-time units on the critical path.',
        'Critical path: ' + result.criticalPath.join(' -> ') + '.',
        'Critical tasks have zero slack; protect them first.'
      ];
      result.blockers.slice(0, 5).forEach(function (row) {
        lines.push(row.id + ' blocks ' + row.directDependents + ' direct dependent(s); keep its owner and handoff explicit.');
      });
      var slackRows = result.tasks.filter(function (row) { return !row.critical && row.slack <= 1; });
      if (slackRows.length) lines.push('Low-slack non-critical work: ' + slackRows.map(function (row) { return row.id; }).join(', ') + '.');
      lines.push('Action: review critical-path owners, then import these tasks into the Monte Carlo planner for date uncertainty.');
      return lines.join('\n');
    }
    function calculate() {
      if (!ctx.alive()) return;
      output.result = planDag(state.tasks);
      clear(resultBox);
      var result = output.result;
      if (!result.ok) {
        messages(resultBox, result.errors, 'bad');
        if (result.cycle && result.cycle.length) append(resultBox, h('p', 'bad', 'Cycle: ' + result.cycle.join(' -> ')));
        return;
      }
      append(resultBox, cards([
        { label: 'Critical-path duration', value: result.duration + ' days' },
        { label: 'Tasks', value: result.tasks.length },
        { label: 'Critical tasks', value: result.tasks.filter(function (row) { return row.critical; }).length },
        { label: 'Blocking tasks', value: result.blockers.length }
      ]));
      append(resultBox, h('p', 'good', 'Critical path: ' + result.criticalPath.join(' -> ')));
      append(resultBox, tableOutput(['ID', 'Task', 'Days', 'ES', 'EF', 'LS', 'LF', 'Slack', 'Critical', 'Dependents'], result.tasks.map(function (row) {
        return [row.id, row.title, row.duration, row.earliestStart, row.earliestFinish, row.latestStart, row.latestFinish, row.slack, row.critical ? 'yes' : '', row.directDependents];
      }), 100));
      append(resultBox, h('p', 'muted', 'Slack is schedule slack under the fixed point estimates, not probability of slipping. Use blockers to prioritize handoffs and staffing.'));
      append(resultBox, reportActions(ctx, output, report, 'delivery-dag-report.txt'));
    }
    var toolbar = h('div', 'row');
    append(toolbar,
      btn('Add task', '', function () {
        if (state.tasks.length >= MAX_ITEMS) return note(ctx, 'Row cap reached.');
        state.tasks.push({ id: 'task-' + (state.tasks.length + 1), title: '', duration: 1, deps: '' });
        editor.render();
      }),
      btn('Sample', '', function () {
        if (!confirmReplace(state.tasks.length)) return;
        state.tasks = sampleDagTasks();
        editor = createListEditor(state.tasks, columns, 'No tasks yet. Add rows or load the sample.');
        clear(editorHost);
        append(editorHost, editor.element);
        note(ctx, 'Sample loaded. Calculate or save it if useful.');
      }),
      btn('Calculate', 'primary', calculate),
      saveButton(ctx, 'dag-state', state)
    );
    var editorHost = h('div', 'card stack');
    append(editorHost, editor.element);
    append(root, toolbar, editorHost, io.element, h('h3', '', 'Plan'), resultBox);
    if (state.tasks.length) calculate();
  }

  function nextMonday() {
    var d = new Date();
    d.setUTCDate(d.getUTCDate() + ((8 - d.getUTCDay()) % 7 || 7));
    return formatDate(d);
  }

  function monteCarloReport(result) {
    return [
      'Monte Carlo completion forecast (' + result.iterations + ' iterations):',
      'P50: ' + result.dates.p50 + ' (' + result.duration.p50 + ' workdays)',
      'P80: ' + result.dates.p80 + ' (' + result.duration.p80 + ' workdays)',
      'P90: ' + result.dates.p90 + ' (' + result.duration.p90 + ' workdays)',
      'Most frequent critical tasks: ' + result.criticality.slice(0, 5).map(function (row) { return row.id + ' ' + Math.round(row.frequency * 100) + '%'; }).join(', '),
      'Action: communicate a range, not one date. Use P50 for internal planning and P80/P90 for externally visible commitments.',
      'Limits: ' + result.heuristic
    ].join('\n');
  }

  function mountMonteCarlo(root, ctx) {
    var state = normalizeLoadedState(ctx.load('forecast-state', null), { startDate: nextMonday(), iterations: 1000, seed: '42', tasks: [] });
    state.tasks = arrayField(state.tasks);
    append(root, h('p', 'muted', 'Forecast completion ranges from three-point estimates and editable dependencies. Results are probabilistic, not guarantees.'));
    var output = { result: null };
    var columns = [
      { key: 'id', label: 'ID' },
      { key: 'title', label: 'Task' },
      { key: 'optimistic', label: 'Best', type: 'number' },
      { key: 'mostLikely', label: 'Likely', type: 'number' },
      { key: 'pessimistic', label: 'Worst', type: 'number' },
      { key: 'deps', label: 'Depends on', placeholder: 'comma-separated ids' }
    ];
    var editor = createListEditor(state.tasks, columns, 'No estimated tasks yet.');
    var startCtl = inputControl('Start date', state.startDate || nextMonday(), 'date');
    var iterCtl = inputControl('Iterations', state.iterations || 1000, 'number');
    var seedCtl = inputControl('Seed (blank = random)', state.seed == null ? '42' : state.seed, 'text');
    startCtl.input.addEventListener('input', function () { state.startDate = startCtl.input.value; });
    iterCtl.input.addEventListener('input', function () { state.iterations = intNum(iterCtl.input.value, 1000); });
    seedCtl.input.addEventListener('input', function () { state.seed = seedCtl.input.value; });
    var resultBox = h('div', 'stack');
    function calculate() {
      if (!ctx.alive()) return;
      output.result = simulateSchedule({ tasks: state.tasks }, {
        startDate: state.startDate,
        iterations: state.iterations,
        seed: cleanText(state.seed) === '' ? NaN : intNum(state.seed, 42)
      });
      clear(resultBox);
      var result = output.result;
      if (!result.ok) {
        messages(resultBox, result.errors, 'bad');
        return;
      }
      if (result.warnings.length) messages(resultBox, result.warnings, 'warn');
      append(resultBox, cards([
        { label: 'P50 completion', value: result.dates.p50 },
        { label: 'P80 completion', value: result.dates.p80 },
        { label: 'P90 completion', value: result.dates.p90 },
        { label: 'P50-P90 spread', value: round(result.duration.p90 - result.duration.p50, 1) + ' days' }
      ]));
      append(resultBox, tableOutput(['Percentile', 'Workdays', 'Completion date'], [
        ['P10', result.duration.p10, result.dates.p10],
        ['P50', result.duration.p50, result.dates.p50],
        ['P80', result.duration.p80, result.dates.p80],
        ['P90', result.duration.p90, result.dates.p90],
        ['Mean', result.duration.mean, ''],
        ['Range', result.duration.min + '–' + result.duration.max, '']
      ], 10));
      append(resultBox, h('h4', '', 'Criticality'));
      append(resultBox, tableOutput(['ID', 'Task', 'Critical frequency', 'Best', 'Likely', 'Worst'], result.criticality.slice(0, 15).map(function (row) {
        return [row.id, row.title, Math.round(row.frequency * 100) + '%', row.optimistic, row.mostLikely, row.pessimistic];
      }), 15));
      append(resultBox, h('p', 'muted', result.heuristic));
      append(resultBox, reportActions(ctx, output, monteCarloReport, 'delivery-forecast-report.txt'));
    }
    var editorHost = h('div', 'card stack');
    append(editorHost, editor.element);
    function replaceTasks(tasks) {
      state.tasks = tasks;
      editor = createListEditor(state.tasks, columns, 'No estimated tasks yet.');
      clear(editorHost);
      append(editorHost, editor.element);
    }
    var io = createIo(ctx, state, 'delivery-forecast.json', function (parsed) {
      if (!parsed || !Array.isArray(parsed.tasks)) return 'Import needs a JSON object with a tasks array.';
      replaceTasks(parsed.tasks.slice(0, MAX_ITEMS).map(estimateImportTask));
      state.startDate = cleanText(parsed.startDate, state.startDate);
      state.iterations = intNum(parsed.iterations, state.iterations);
      state.seed = parsed.seed == null ? state.seed : parsed.seed;
      startCtl.input.value = state.startDate || '';
      iterCtl.input.value = state.iterations || 1000;
      seedCtl.input.value = state.seed == null ? '' : String(state.seed);
      return 'Forecast import applied.';
    });
    var settings = h('div', 'row');
    append(settings, startCtl.label, iterCtl.label, seedCtl.label);
    var toolbar = h('div', 'row');
    append(toolbar,
      btn('Add task', '', function () {
        if (state.tasks.length >= MAX_ITEMS) return note(ctx, 'Row cap reached.');
        state.tasks.push({ id: 'task-' + (state.tasks.length + 1), title: '', optimistic: 1, mostLikely: 2, pessimistic: 4, deps: '' });
        editor.render();
      }),
      btn('Sample', '', function () {
        if (!confirmReplace(state.tasks.length)) return;
        replaceTasks(sampleEstimateTasks());
      }),
      btn('Run simulation', 'primary', calculate),
      saveButton(ctx, 'forecast-state', state)
    );
    append(root, toolbar, settings, editorHost, io.element, h('h3', '', 'Forecast'), resultBox);
    if (state.tasks.length) calculate();
  }

  function sampleSprint() {
    return {
      startDate: nextMonday(),
      sprintDays: 10,
      people: [
        { id: 'ana', name: 'Ana', skills: 'backend, api, database', hoursPerDay: 6, availability: 100, vacations: '' },
        { id: 'ben', name: 'Ben', skills: 'frontend, ux', hoursPerDay: 6, availability: 80, vacations: '' },
        { id: 'cato', name: 'Cato', skills: 'backend, qa, devops', hoursPerDay: 5, availability: 100, vacations: nextMonday() }
      ],
      tasks: [
        { id: 'api-auth', title: 'Authentication API', estimate: 18, skills: 'backend, api', priority: 5 },
        { id: 'login-ui', title: 'Login interface', estimate: 14, skills: 'frontend, ux', priority: 5 },
        { id: 'schema', title: 'Database schema migration', estimate: 10, skills: 'database', priority: 4 },
        { id: 'test-release', title: 'Release test automation', estimate: 12, skills: 'qa, devops', priority: 3 },
        { id: 'empty-state', title: 'Empty state polish', estimate: 6, skills: 'frontend', priority: 2 }
      ]
    };
  }

  function sprintReport(result) {
    var lines = [
      'Sprint capacity plan ' + result.startDate + ' to ' + result.endDate + ':',
      result.totals.assigned + ' of ' + result.totals.estimated + ' estimated hours assigned against ' + result.totals.capacity + ' capacity hours.'
    ];
    result.people.forEach(function (person) {
      lines.push(person.name + ': ' + person.load + '/' + person.capacity + ' h (' + (person.utilization === Infinity ? 'no capacity' : person.utilization + '%') + ') - ' + (person.assignments.join(', ') || 'no assignments'));
    });
    if (result.conflicts.length) lines.push('Conflicts: ' + result.conflicts.map(function (c) { return c.message; }).join(' '));
    if (result.unassigned.length) lines.push('Unassigned: ' + result.unassigned.map(function (u) { return u.task + ' (' + u.reason + ')'; }).join('; '));
    lines.push('Action: resolve over-capacity and skill-gap items before sprint commitment; consider reducing scope or moving vacation-affected work.');
    return lines.join('\n');
  }

  function mountSprint(root, ctx) {
    var sample = sampleSprint();
    var state = normalizeLoadedState(ctx.load('sprint-state', null), { startDate: sample.startDate, sprintDays: 10, people: [], tasks: [] });
    state.people = arrayField(state.people);
    state.tasks = arrayField(state.tasks);
    append(root, h('p', 'muted', 'Assign sprint work by skills, availability, and vacation-adjusted capacity. The heuristic keeps tasks indivisible.'));
    var output = { result: null };
    var peopleColumns = [
      { key: 'id', label: 'ID' },
      { key: 'name', label: 'Name' },
      { key: 'skills', label: 'Skills', placeholder: 'comma-separated' },
      { key: 'hoursPerDay', label: 'Hours/day', type: 'number' },
      { key: 'availability', label: 'Availability %', type: 'number' },
      { key: 'vacations', label: 'Vacation dates', placeholder: 'YYYY-MM-DD, ...' }
    ];
    var taskColumns = [
      { key: 'id', label: 'ID' },
      { key: 'title', label: 'Task' },
      { key: 'estimate', label: 'Hours', type: 'number' },
      { key: 'skills', label: 'Required skills', placeholder: 'comma-separated' },
      { key: 'priority', label: 'Priority 1-5', type: 'number' }
    ];
    var peopleEditor = createListEditor(state.people, peopleColumns, 'No people yet.');
    var tasksEditor = createListEditor(state.tasks, taskColumns, 'No sprint tasks yet.');
    var startCtl = inputControl('Sprint start', state.startDate || nextMonday(), 'date');
    var daysCtl = inputControl('Working days', state.sprintDays || 10, 'number');
    startCtl.input.addEventListener('input', function () { state.startDate = startCtl.input.value; });
    daysCtl.input.addEventListener('input', function () { state.sprintDays = intNum(daysCtl.input.value, 10); });
    var resultBox = h('div', 'stack');
    function calculate() {
      if (!ctx.alive()) return;
      output.result = planSprint(state);
      clear(resultBox);
      var result = output.result;
      if (!result.ok) {
        messages(resultBox, result.errors, 'bad');
        return;
      }
      append(resultBox, cards([
        { label: 'Team capacity', value: result.totals.capacity + ' h' },
        { label: 'Assigned work', value: result.totals.assigned + ' h' },
        { label: 'Unassigned tasks', value: result.totals.unassignedCount },
        { label: 'Sprint end', value: result.endDate }
      ]));
      if (result.conflicts.length) messages(resultBox, result.conflicts, 'bad');
      if (result.unassigned.length) {
        append(resultBox, h('h4', '', 'Unassigned work'));
        append(resultBox, tableOutput(['Task', 'Reason'], result.unassigned.map(function (row) { return [row.task, row.reason]; }), 50));
      }
      append(resultBox, h('h4', '', 'People'));
      append(resultBox, tableOutput(['Person', 'Capacity', 'Load', 'Remaining', 'Utilization', 'Vacation days', 'Assignments'], result.people.map(function (person) {
        return [person.name, person.capacity, person.load, person.remaining, person.utilization === Infinity ? 'n/a' : person.utilization + '%', person.vacationWorkdays, person.assignments.join(', ')];
      }), 100));
      append(resultBox, h('h4', '', 'Assignments'));
      append(resultBox, tableOutput(['Task', 'Assignee', 'Hours', 'Priority', 'Skills'], result.assignments.map(function (row) {
        return [row.task, row.assigneeName, row.estimate, row.priority, row.requiredSkills.join(', ')];
      }), 100));
      append(resultBox, reportActions(ctx, output, sprintReport, 'delivery-sprint-report.txt'));
    }
    var peopleHost = h('div', 'card stack');
    append(peopleHost, h('h3', '', 'People'), peopleEditor.element);
    var tasksHost = h('div', 'card stack');
    append(tasksHost, h('h3', '', 'Tasks'), tasksEditor.element);
    function replaceAll(next) {
      state.startDate = cleanText(next.startDate, state.startDate);
      state.sprintDays = intNum(next.sprintDays, state.sprintDays);
      state.people = arrayField(next.people).slice(0, MAX_ITEMS);
      state.tasks = arrayField(next.tasks).slice(0, MAX_ITEMS);
      peopleEditor = createListEditor(state.people, peopleColumns, 'No people yet.');
      tasksEditor = createListEditor(state.tasks, taskColumns, 'No sprint tasks yet.');
      clear(peopleHost); append(peopleHost, h('h3', '', 'People'), peopleEditor.element);
      clear(tasksHost); append(tasksHost, h('h3', '', 'Tasks'), tasksEditor.element);
      startCtl.input.value = state.startDate || '';
      daysCtl.input.value = state.sprintDays || 10;
    }
    var io = createIo(ctx, state, 'delivery-sprint.json', function (parsed) {
      if (!parsed || !Array.isArray(parsed.people) || !Array.isArray(parsed.tasks)) return 'Import needs people and tasks arrays.';
      replaceAll(parsed);
      return 'Sprint import applied.';
    });
    var toolbar = h('div', 'row');
    append(toolbar,
      btn('Add person', '', function () {
        state.people.push({ id: 'person-' + (state.people.length + 1), name: '', skills: '', hoursPerDay: 6, availability: 100, vacations: '' });
        peopleEditor.render();
      }),
      btn('Add task', '', function () {
        state.tasks.push({ id: 'task-' + (state.tasks.length + 1), title: '', estimate: 4, skills: '', priority: 3 });
        tasksEditor.render();
      }),
      btn('Sample', '', function () {
        if (!confirmReplace(state.people.length + state.tasks.length)) return;
        replaceAll(sampleSprint());
      }),
      btn('Assign sprint', 'primary', calculate),
      saveButton(ctx, 'sprint-state', state)
    );
    var settings = h('div', 'row');
    append(settings, startCtl.label, daysCtl.label);
    append(root, toolbar, settings, peopleHost, tasksHost, io.element, h('h3', '', 'Capacity plan'), resultBox);
    if (state.people.length && state.tasks.length) calculate();
  }

  function sampleFeatures() {
    return [
      { id: 'import-export', name: 'Portable project import/export', value: 8, confidence: 9, strategic: 8, risk: 7, effort: 3 },
      { id: 'forecast', name: 'Probabilistic delivery forecast', value: 9, confidence: 7, strategic: 9, risk: 8, effort: 8 },
      { id: 'templates', name: 'Project templates', value: 5, confidence: 8, strategic: 5, risk: 3, effort: 2 },
      { id: 'permissions', name: 'Granular workspace permissions', value: 7, confidence: 6, strategic: 9, risk: 9, effort: 9 },
      { id: 'offline', name: 'Offline resilience', value: 6, confidence: 5, strategic: 7, risk: 8, effort: 7 }
    ];
  }

  function priorityReport(result) {
    var top = result.features.slice(0, 3).map(function (row) { return row.rank + '. ' + row.id + ' (' + row.score + ')'; }).join('; ');
    var volatileRows = result.sensitivity.filter(function (row) { return row.rankRange >= 3; }).slice(0, 5);
    return [
      'Weighted priority ranking: ' + top + '.',
      'Pareto-efficient options: ' + (result.pareto.join(', ') || 'none') + '.',
      volatileRows.length ? 'Weight-sensitive items: ' + volatileRows.map(function (row) { return row.id + ' ranks ' + row.bestRank + '-' + row.worstRank; }).join(', ') + '.' : 'Ranking is relatively stable under +/-30% single-weight changes.',
      'Action: select from Pareto-efficient items first; treat high-volatility items as decision points needing better evidence, not automatic rejection.',
      'Limits: ' + result.heuristic
    ].join('\n');
  }

  function mountPriority(root, ctx) {
    var state = normalizeLoadedState(ctx.load('priority-state', null), {
      weights: { value: 30, confidence: 15, strategic: 20, risk: 15, effort: 20 },
      features: []
    });
    state.features = arrayField(state.features);
    if (!state.weights || typeof state.weights !== 'object') state.weights = { value: 30, confidence: 15, strategic: 20, risk: 15, effort: 20 };
    append(root, h('p', 'muted', 'Score features with adjustable weights, test rank sensitivity, and inspect the benefit-versus-effort Pareto front.'));
    var output = { result: null };
    var columns = [
      { key: 'id', label: 'ID' },
      { key: 'name', label: 'Feature' },
      { key: 'value', label: 'Value 0-10', type: 'number' },
      { key: 'confidence', label: 'Confidence', type: 'number' },
      { key: 'strategic', label: 'Strategic', type: 'number' },
      { key: 'risk', label: 'Risk reduction', type: 'number' },
      { key: 'effort', label: 'Effort', type: 'number' }
    ];
    var editor = createListEditor(state.features, columns, 'No features yet.');
    var weightControls = {};
    var weightsRow = h('div', 'row');
    PRIORITY_CRITERIA.forEach(function (key) {
      var label = key === 'effort' ? 'Effort weight' : key.charAt(0).toUpperCase() + key.slice(1) + ' weight';
      var ctl = inputControl(label, state.weights[key], 'number');
      ctl.input.addEventListener('input', function () { state.weights[key] = num(ctl.input.value, 0); });
      weightControls[key] = ctl;
      append(weightsRow, ctl.label);
    });
    var resultBox = h('div', 'stack');
    function calculate() {
      if (!ctx.alive()) return;
      output.result = prioritizeFeatures(state);
      clear(resultBox);
      var result = output.result;
      if (!result.ok) {
        messages(resultBox, result.errors, 'bad');
        return;
      }
      var top = result.features[0];
      append(resultBox, cards([
        { label: 'Top feature', value: top ? top.id : 'none' },
        { label: 'Pareto-efficient', value: result.pareto.length },
        { label: 'Features', value: result.features.length },
        { label: 'Most volatile rank range', value: result.sensitivity.length ? Math.max.apply(null, result.sensitivity.map(function (row) { return row.rankRange; })) : 0 }
      ]));
      append(resultBox, h('h4', '', 'Ranking'));
      append(resultBox, tableOutput(['Rank', 'ID', 'Feature', 'Score', 'Benefit', 'Effort', 'Pareto'], result.features.map(function (row) {
        return [row.rank, row.id, row.name, row.score, row.benefit, row.effort, row.pareto ? 'yes' : ''];
      }), 100));
      append(resultBox, h('h4', '', 'Sensitivity to +/-30% single-weight changes'));
      append(resultBox, tableOutput(['ID', 'Feature', 'Best rank', 'Worst rank', 'Range', 'Times in top 3'], result.sensitivity.map(function (row) {
        return [row.id, row.name, row.bestRank, row.worstRank, row.rankRange, row.top3Count + '/11'];
      }), 100));
      append(resultBox, h('p', 'muted', result.heuristic));
      append(resultBox, reportActions(ctx, output, priorityReport, 'delivery-priority-report.txt'));
    }
    var editorHost = h('div', 'card stack');
    append(editorHost, editor.element);
    function replaceFeatures(features) {
      state.features = features;
      editor = createListEditor(state.features, columns, 'No features yet.');
      clear(editorHost);
      append(editorHost, editor.element);
    }
    var io = createIo(ctx, state, 'delivery-priority.json', function (parsed) {
      if (!parsed || !Array.isArray(parsed.features)) return 'Import needs a features array.';
      replaceFeatures(parsed.features.slice(0, MAX_ITEMS));
      if (parsed.weights && typeof parsed.weights === 'object') {
        state.weights = parsed.weights;
        PRIORITY_CRITERIA.forEach(function (key) { weightControls[key].input.value = state.weights[key] == null ? '' : String(state.weights[key]); });
      }
      return 'Priority import applied.';
    });
    var toolbar = h('div', 'row');
    append(toolbar,
      btn('Add feature', '', function () {
        state.features.push({ id: 'feature-' + (state.features.length + 1), name: '', value: 5, confidence: 5, strategic: 5, risk: 5, effort: 3 });
        editor.render();
      }),
      btn('Sample', '', function () {
        if (!confirmReplace(state.features.length)) return;
        replaceFeatures(sampleFeatures());
      }),
      btn('Prioritize', 'primary', calculate),
      saveButton(ctx, 'priority-state', state)
    );
    append(root, toolbar, weightsRow, editorHost, io.element, h('h3', '', 'Priority results'), resultBox);
    if (state.features.length) calculate();
  }

  function sampleRisks() {
    return [
      { id: 'api-delay', title: 'External API behavior changes during integration', category: 'dependency', probability: 4, impact: 4, residualProbability: 2, residualImpact: 3, owner: 'Ana', mitigation: 'Contract tests plus a mock fallback before integration week.', status: 'mitigating', due: nextMonday() },
      { id: 'scope', title: 'Scope expands after stakeholder review', category: 'product', probability: 3, impact: 4, residualProbability: 2, residualImpact: 3, owner: 'Ben', mitigation: 'Written change threshold and weekly scope review.', status: 'open', due: '' },
      { id: 'vacation', title: 'Vacation overlap removes QA coverage', category: 'capacity', probability: 3, impact: 3, residualProbability: 1, residualImpact: 2, owner: 'Cato', mitigation: 'Cross-training and early test handoff.', status: 'mitigating', due: '' },
      { id: 'data-loss', title: 'Import accepts malformed project data', category: 'quality', probability: 2, impact: 5, residualProbability: 1, residualImpact: 4, owner: '', mitigation: '', status: 'open', due: '' }
    ];
  }

  function riskReport(result) {
    var top = result.risks.slice(0, 5).map(function (risk) {
      return risk.id + ': residual ' + risk.residual + ' (' + risk.residualLevel + '), owner ' + (risk.owner || 'unassigned');
    }).join('; ');
    return [
      'Risk register exposure: inherent ' + result.totals.inherentExposure + ', residual ' + result.totals.residualExposure + ', open ' + result.totals.openCount + '.',
      'Highest residual risks: ' + top + '.',
      result.alerts.length ? 'Alerts: ' + result.alerts.slice(0, 8).map(function (alert) { return alert.risk + ' - ' + alert.message; }).join(' ') : 'No blocking register hygiene alerts.',
      'Action: assign every material risk an owner and mitigation, review high residual cells weekly, and close only when evidence supports it.'
    ].join('\n');
  }

  function matrixTable(matrix, title) {
    var wrapper = h('div', 'stack');
    append(wrapper, h('h4', '', title));
    var rows = [];
    for (var impact = 5; impact >= 1; impact -= 1) {
      var matrixRow = matrix[impact - 1];
      rows.push(['Impact ' + impact].concat(matrixRow.map(function (cell) {
        return cell.count ? cell.count + ' (' + cell.ids.join(', ') + ')' : '';
      })));
    }
    append(wrapper, tableOutput(['Impact \\ Probability', 'P1', 'P2', 'P3', 'P4', 'P5'], rows, 5));
    return wrapper;
  }

  function mountRisks(root, ctx) {
    var state = normalizeLoadedState(ctx.load('risk-state', null), { asOf: formatDate(new Date()), risks: [] });
    state.risks = arrayField(state.risks);
    append(root, h('p', 'muted', 'Track inherent and residual risk explicitly. Residual scores are user judgments after mitigation; the tool does not infer false precision.'));
    var output = { result: null };
    var columns = [
      { key: 'id', label: 'ID' },
      { key: 'title', label: 'Risk' },
      { key: 'category', label: 'Category' },
      { key: 'probability', label: 'P', type: 'number' },
      { key: 'impact', label: 'I', type: 'number' },
      { key: 'residualProbability', label: 'Resid. P', type: 'number' },
      { key: 'residualImpact', label: 'Resid. I', type: 'number' },
      { key: 'owner', label: 'Owner' },
      { key: 'mitigation', label: 'Mitigation' },
      { key: 'status', label: 'Status', placeholder: 'open/mitigating/accepted/closed' },
      { key: 'due', label: 'Due', placeholder: 'YYYY-MM-DD' }
    ];
    var editor = createListEditor(state.risks, columns, 'No risks yet.');
    var asOfCtl = inputControl('Review date', state.asOf || formatDate(new Date()), 'date');
    asOfCtl.input.addEventListener('input', function () { state.asOf = asOfCtl.input.value; });
    var resultBox = h('div', 'stack');
    function calculate() {
      if (!ctx.alive()) return;
      output.result = analyzeRisks(state);
      clear(resultBox);
      var result = output.result;
      if (!result.ok) {
        messages(resultBox, result.errors, 'bad');
        return;
      }
      append(resultBox, cards([
        { label: 'Open risks', value: result.totals.openCount },
        { label: 'Inherent exposure', value: result.totals.inherentExposure },
        { label: 'Residual exposure', value: result.totals.residualExposure },
        { label: 'High residual', value: result.totals.highResidual }
      ]));
      if (result.alerts.length) {
        append(resultBox, h('h4', '', 'Alerts'));
        append(resultBox, tableOutput(['Risk', 'Severity', 'Action needed'], result.alerts.map(function (alert) { return [alert.risk, alert.severity, alert.message]; }), 50));
      }
      append(resultBox, h('h4', '', 'Register'));
      append(resultBox, tableOutput(['ID', 'Risk', 'Owner', 'Status', 'Inherent', 'Residual', 'Reduction', 'Mitigation'], result.risks.map(function (risk) {
        return [risk.id, risk.title, risk.owner || 'unassigned', risk.status, risk.inherent + ' ' + risk.inherentLevel, risk.residual + ' ' + risk.residualLevel, risk.reduction, risk.mitigation || 'missing'];
      }), 100));
      var grids = h('div', 'grid');
      append(grids, matrixTable(result.inherentMatrix, 'Inherent exposure matrix'), matrixTable(result.residualMatrix, 'Residual exposure matrix'));
      append(resultBox, grids);
      append(resultBox, reportActions(ctx, output, riskReport, 'delivery-risk-report.txt'));
    }
    var editorHost = h('div', 'card stack');
    append(editorHost, editor.element);
    function replaceRisks(risks) {
      state.risks = risks;
      editor = createListEditor(state.risks, columns, 'No risks yet.');
      clear(editorHost);
      append(editorHost, editor.element);
    }
    var io = createIo(ctx, state, 'delivery-risks.json', function (parsed) {
      if (!parsed || !Array.isArray(parsed.risks)) return 'Import needs a risks array.';
      replaceRisks(parsed.risks.slice(0, MAX_ITEMS));
      state.asOf = cleanText(parsed.asOf, state.asOf);
      asOfCtl.input.value = state.asOf || '';
      return 'Risk import applied.';
    });
    var toolbar = h('div', 'row');
    append(toolbar,
      btn('Add risk', '', function () {
        state.risks.push({ id: 'risk-' + (state.risks.length + 1), title: '', category: 'delivery', probability: 3, impact: 3, residualProbability: 2, residualImpact: 2, owner: '', mitigation: '', status: 'open', due: '' });
        editor.render();
      }),
      btn('Sample', '', function () {
        if (!confirmReplace(state.risks.length)) return;
        replaceRisks(sampleRisks());
      }),
      btn('Analyze risks', 'primary', calculate),
      saveButton(ctx, 'risk-state', state)
    );
    var settings = h('div', 'row');
    append(settings, asOfCtl.label);
    append(root, toolbar, settings, editorHost, io.element, h('h3', '', 'Risk analysis'), resultBox);
    if (state.risks.length) calculate();
  }

  var suite = {
    id: 'delivery',
    title: 'Delivery project planning',
    tools: [
      {
        id: 'delivery-1',
        title: 'Dependency DAG planner',
        description: 'Plan dependencies with critical path, slack, blockers, and cycle diagnostics.',
        mount: mountDag
      },
      {
        id: 'delivery-2',
        title: 'Monte Carlo forecaster',
        description: 'Forecast completion-date ranges from three-point estimates, dependencies, and workdays.',
        mount: mountMonteCarlo
      },
      {
        id: 'delivery-3',
        title: 'Sprint capacity assigner',
        description: 'Assign sprint work by skills, availability, vacations, and capacity conflicts.',
        mount: mountSprint
      },
      {
        id: 'delivery-4',
        title: 'Weighted feature priorities',
        description: 'Rank features with editable weights, sensitivity analysis, and a Pareto front.',
        mount: mountPriority
      },
      {
        id: 'delivery-5',
        title: 'Residual risk register',
        description: 'Manage risks, mitigations, owners, residual exposure, and probability-impact matrices.',
        mount: mountRisks
      }
    ],
    engine: engine
  };

  window.McLab.register(suite);

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = engine;
  }
}());
