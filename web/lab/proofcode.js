(function () {
  'use strict';

  var MAX_OUTPUT = 50000;
  var MAX_CASES = 48;
  var MAX_TEXT = 240;

  function clampText(value, max) {
    var text = value == null ? '' : String(value);
    max = max || MAX_TEXT;
    return text.length > max ? text.slice(0, max - 1) + '…' : text;
  }

  function capOutput(text) {
    text = String(text || '');
    return text.length > MAX_OUTPUT ? text.slice(0, MAX_OUTPUT) + '\n/* Output truncated for safety. */\n' : text;
  }

  function boundObjectsForSerialization(items, maxCount, budget) {
    var output = [];
    var used = 2;
    var capped = false;
    var truncated = (items || []).length > maxCount;
    var stopped = false;
    (items || []).slice(0, maxCount).forEach(function (item) {
      if (stopped) return;
      var copy = {};
      Object.keys(item || {}).forEach(function (key) {
        var value = item[key];
        if (typeof value === 'string' && value.length > 500) {
          value = value.slice(0, 500);
          capped = true;
        }
        copy[key] = value;
      });
      var size = JSON.stringify(copy).length + 1;
      if (output.length && used + size > budget) {
        truncated = true;
        stopped = true;
        return;
      }
      if (size <= budget) {
        output.push(copy);
        used += size;
      } else {
        truncated = true;
        capped = true;
        stopped = true;
      }
    });
    return { items: output, capped: capped, truncated: truncated };
  }

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function safeSerializedText(text) {
    return String(text).replace(/</g, '\\u003c').replace(/>/g, '\\u003e').replace(/&/g, '\\u0026').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
  }

  function safeScriptJson(value) {
    return safeSerializedText(JSON.stringify(value));
  }

  function ts(value) {
    return safeSerializedText(JSON.stringify(value == null ? '' : String(value)));
  }

  function commentText(value) {
    return clampText(value, 100).replace(/[\x00-\x1F\u2028\u2029]+/g, ' ').replace(/\*\//g, '* /');
  }

  function slugName(value, fallback) {
    var base = String(value || fallback || 'item').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
    if (!base || /^[0-9]/.test(base)) base = 'item_' + base;
    return base || 'item';
  }

  function cloneTake(take) {
    return JSON.parse(JSON.stringify(take || { title: 'Untitled demonstration', url: 'http://localhost:3000/', steps: [] }));
  }

  function normalizeTake(take) {
    var copy = cloneTake(take);
    copy.title = copy.title || 'Untitled demonstration';
    copy.url = copy.url || 'http://localhost:3000/';
    copy.steps = Array.isArray(copy.steps) ? copy.steps.map(function (step, index) {
      step = step || {};
      return {
        id: String(step.id || 'step-' + (index + 1)),
        kind: step.kind || 'click',
        label: String(step.label || step.kind || 'step'),
        selector: step.selector == null ? '' : String(step.selector),
        path: step.path == null ? '' : String(step.path),
        value: step.value == null ? '' : String(step.value),
        time: Number(step.time || 0),
        x: Number(step.x || 0),
        y: Number(step.y || 0),
        expected: step.expected == null ? '' : String(step.expected)
      };
    }) : [];
    return copy;
  }

  function sampleTake() {
    return normalizeTake({
      id: 'sample-checkout',
      title: 'Sample checkout demonstration',
      url: 'http://localhost:4173/checkout',
      steps: [
        { id: 's1', kind: 'navigate', label: 'Open checkout', path: '/checkout', time: 0 },
        { id: 's2', kind: 'fill', label: 'Email address', selector: 'input[name="email"]', value: 'customer@example.test', time: 900 },
        { id: 's3', kind: 'select', label: 'Shipping method', selector: 'select[name="shipping"]', value: 'express', time: 1500 },
        { id: 's4', kind: 'check', label: 'Accept terms', selector: 'input[name="terms"]', value: 'true', time: 2100 },
        { id: 's5', kind: 'click', label: 'Place order', selector: 'button[type="submit"]', time: 2600 },
        { id: 's6', kind: 'assert', label: 'Confirmation visible', selector: 'h1', expected: 'Thank you for your order', time: 3300 }
      ]
    });
  }

  function takeOrigin(take) {
    try { return new URL(take.url || 'http://localhost:3000/').origin; } catch (err) { return 'http://localhost:3000'; }
  }

  function cleanBaseUrl(value, fallback) {
    try {
      var url = new URL(String(value || '').trim());
      if ((url.protocol === 'http:' || url.protocol === 'https:') && url.origin.length <= 300) return url.origin;
    } catch (err) {}
    return fallback || 'http://localhost:3000';
  }

  function pathFor(step, take) {
    if (step && step.path) return step.path;
    try { return new URL((take && take.url) || '/').pathname || '/'; } catch (err) { return '/'; }
  }

  function stripPositionalPseudos(selector) {
    var output = '';
    var bracketDepth = 0;
    var quote = '';
    var escaped = false;
    for (var index = 0; index < selector.length; index += 1) {
      var ch = selector.charAt(index);
      if (escaped) {
        output += ch;
        escaped = false;
        continue;
      }
      if (ch === '\\') {
        output += ch;
        escaped = true;
        continue;
      }
      if (quote) {
        output += ch;
        if (ch === quote) quote = '';
        continue;
      }
      if (ch === '"' || ch === "'") {
        output += ch;
        quote = ch;
        continue;
      }
      if (ch === '[') bracketDepth += 1;
      if (ch === ']') bracketDepth = Math.max(0, bracketDepth - 1);
      var rest = selector.slice(index);
      var match = bracketDepth === 0 && rest.match(/^:nth-(?:first-|last-)?(?:child|of-type)\(/);
      if (match) {
        var depth = 1;
        var cursor = index + match[0].length;
        var innerQuote = '';
        var innerEscaped = false;
        while (cursor < selector.length && depth) {
          var pc = selector.charAt(cursor);
          if (innerEscaped) innerEscaped = false;
          else if (pc === '\\') innerEscaped = true;
          else if (innerQuote) { if (pc === innerQuote) innerQuote = ''; }
          else if (pc === '"' || pc === "'") innerQuote = pc;
          else if (pc === '(') depth += 1;
          else if (pc === ')') depth -= 1;
          cursor += 1;
        }
        index = cursor - 1;
        continue;
      }
      output += ch;
    }
    return output;
  }

  function sturdyCssFallback(selector) {
    var clean = String(selector || 'body').replace(/\s+/g, ' ').trim() || 'body';
    var stripped = stripPositionalPseudos(clean)
      .replace(/\s+([>+~])\s+/g, '$1')
      .replace(/\s*,\s*/g, ', ')
      .trim();
    if (!stripped || stripped === clean) return null;
    if (/^\s*[>+~]/.test(stripped) || /[>+~]\s*(?:,|$)/.test(stripped) || stripped.split(',').some(function (part) { return !part.trim(); })) return null;
    return stripped;
  }

  function locatorExpression(selector) {
    var clean = String(selector || 'body').replace(/\s+/g, ' ').trim() || 'body';
    var fallback = sturdyCssFallback(clean);
    var primary = 'page.locator(' + ts(clean) + ')';
    if (fallback) primary += '.or(page.locator(' + ts(fallback) + '))';
    return primary + '.first()';
  }

  function actionName(step, index) {
    return slugName((step.kind || 'step') + '_' + (step.label || '') + '_' + (index + 1), 'step_' + (index + 1));
  }

  function compilePlaywright(takeInput, options) {
    var take = normalizeTake(takeInput);
    options = options || {};
    var baseURL = cleanBaseUrl(options.baseURL, takeOrigin(take));
    var testName = clampText(options.testName || take.title || 'recorded demonstration', 90);
    var fixture = { fills: {}, assertions: {}, selects: {} };
    var valuesCapped = false;
    function fixtureText(value) {
      var text = value == null ? '' : String(value);
      if (text.length > 120) valuesCapped = true;
      return text.slice(0, 120);
    }
    take.steps.slice(0, 200).forEach(function (step, index) {
      var name = actionName(step, index);
      if (step.kind === 'fill') fixture.fills[name] = fixtureText(step.value);
      if (step.kind === 'select') fixture.selects[name] = fixtureText(step.value);
      if (step.kind === 'assert') fixture.assertions[name] = fixtureText(step.expected || step.value || step.label);
    });

    var lines = [];
    lines.push("import { test, expect } from '@playwright/test';");
    lines.push('');
    lines.push('// Generated from a McCode² demonstration. Review selectors and fixture values before committing.');
    if (valuesCapped) lines.push('// Fixture values longer than 120 characters were truncated to keep this artifact bounded; extend them deliberately if your workflow needs more.');
    lines.push('const baseURL = process.env.PROOFCODE_BASE_URL || ' + ts(baseURL) + ';');
    lines.push('const namedFixtures: any = ' + safeSerializedText(JSON.stringify(fixture, null, 2)) + ';');
    lines.push('');
    var testLineIndex = lines.length;
    lines.push('test(' + ts(testName) + ', async ({ page }) => {');
    var sawNavigation = false;
    var outputLength = lines.join('\n').length;
    var truncated = false;
    for (var stepIndex = 0; stepIndex < Math.min(take.steps.length, 200); stepIndex += 1) {
      var step = take.steps[stepIndex];
      var name = actionName(step, stepIndex);
      var hadNavigation = sawNavigation;
      var stepLines = ['  // ' + commentText(step.label)];
      if (step.kind === 'navigate') {
        sawNavigation = true;
        stepLines.push('  await page.goto(new URL(' + ts(pathFor(step, take)) + ', baseURL).toString());');
      } else if (!step.selector && step.kind !== 'assert') {
        stepLines.push('  throw new Error(' + ts('Recorded step "' + step.label + '" has no CSS selector; repair the demonstration before replay.') + ');');
      } else if (step.kind === 'fill') {
        stepLines.push('  await ' + locatorExpression(step.selector) + '.fill(namedFixtures.fills[' + ts(name) + ']);');
      } else if (step.kind === 'select') {
        stepLines.push('  await ' + locatorExpression(step.selector) + '.selectOption(namedFixtures.selects[' + ts(name) + ']);');
      } else if (step.kind === 'check') {
        stepLines.push('  await ' + locatorExpression(step.selector) + '.check();');
      } else if (step.kind === 'assert') {
        stepLines.push('  await expect(' + locatorExpression(step.selector) + ').toContainText(namedFixtures.assertions[' + ts(name) + ']);');
      } else {
        stepLines.push('  await ' + locatorExpression(step.selector) + '.click();');
      }
      var addition = stepLines.join('\n').length + 1;
      if (outputLength + addition > 45000) {
        sawNavigation = hadNavigation;
        truncated = true;
        break;
      }
      lines.push.apply(lines, stepLines);
      outputLength += addition;
    }
    if (truncated || take.steps.length > 200) {
      lines.push('  throw new Error(' + ts('Recording was too large for one generated spec; split it or reduce huge selectors/values before replaying the remainder.') + ');');
    }
    if (!sawNavigation) lines.splice(testLineIndex + 1, 0, '  await page.goto(new URL(' + ts(pathFor(take.steps[0], take)) + ', baseURL).toString());');
    lines.push('});');
    lines.push('');
    return capOutput(lines.join('\n'));
  }

  function inferValues(field) {
    var label = String(field.label || '').toLowerCase();
    var current = field.value == null ? '' : String(field.value);
    if (field.kind === 'select') return unique([current, '$first-option', '$last-option']);
    if (field.kind === 'check') return unique([current === 'false' ? 'false' : 'true', current === 'false' ? 'true' : 'false']);
    if (/email/.test(label)) return unique([current || 'user@example.test', '$empty', 'not-an-email', 'a'.repeat(65) + '@example.test']);
    if (/phone/.test(label)) return unique([current || '5550100', '$empty', 'abc', '+1 555 010 9999']);
    if (/zip|postal/.test(label)) return unique([current || '10001', '$empty', '123', '99999-9999']);
    if (/quantity|count|number|age/.test(label)) return unique([current || '1', '0', '-1', '999999']);
    if (/password/.test(label)) return unique([current || 'CorrectHorse1!', '$empty', 'short', 'x'.repeat(80)]);
    return unique([current, '$empty', 'x', 'long input ' + 'x'.repeat(70)]);
  }

  function unique(items) {
    var seen = {};
    return items.filter(function (item) {
      var key = String(item);
      if (seen[key]) return false;
      seen[key] = true;
      return true;
    }).slice(0, 8);
  }

  function fieldsFromTake(takeInput) {
    var fields = [];
    normalizeTake(takeInput).steps.forEach(function (step, stepIndex) {
      if ((step.kind === 'fill' || step.kind === 'select' || step.kind === 'check') && fields.length < 12) {
        fields.push({
          key: actionName(step, fields.length),
          kind: step.kind,
          label: step.label,
          selector: step.selector,
          value: step.value,
          stepIndex: stepIndex,
          values: inferValues(step)
        });
      }
    });
    return fields;
  }

  function exhaustiveProduct(fields) {
    var rows = [{}];
    fields.forEach(function (field) {
      var next = [];
      rows.forEach(function (row) {
        field.values.forEach(function (value) {
          var copy = {};
          Object.keys(row).forEach(function (key) { copy[key] = row[key]; });
          copy[field.key] = value;
          next.push(copy);
        });
      });
      rows = next;
    });
    return rows;
  }

  function constrainedProduct(fields, maxCases) {
    var rows = [];
    var seen = {};
    var maxValueCount = fields.reduce(function (count, field) { return Math.max(count, field.values.length); }, 0);

    function keyFor(values) {
      return JSON.stringify(fields.map(function (field) { return values[field.key]; }));
    }

    function add(values) {
      if (rows.length >= maxCases) return;
      var key = keyFor(values);
      if (seen[key]) return;
      seen[key] = true;
      rows.push(values);
    }

    var baseline = {};
    fields.forEach(function (field) { baseline[field.key] = field.values[0]; });
    add(baseline);

    for (var valueIndex = 0; valueIndex < maxValueCount && rows.length < maxCases; valueIndex += 1) {
      fields.forEach(function (field) {
        if (valueIndex >= field.values.length || rows.length >= maxCases) return;
        var values = {};
        fields.forEach(function (other, otherIndex) {
          values[other.key] = other === field ? field.values[valueIndex] : other.values[(valueIndex + otherIndex) % other.values.length];
        });
        add(values);
      });
    }

    for (var round = 0; rows.length < maxCases && round < maxCases * 32; round += 1) {
      var generated = {};
      fields.forEach(function (field, fieldIndex) {
        generated[field.key] = field.values[(round * (fieldIndex + 1) + fieldIndex) % field.values.length];
      });
      add(generated);
    }

    var totalValues = 0;
    var coveredValues = 0;
    fields.forEach(function (field) {
      var covered = {};
      rows.forEach(function (row) { covered[row[field.key]] = true; });
      totalValues += field.values.length;
      coveredValues += field.values.filter(function (value) { return covered[value]; }).length;
    });
    return { rows: rows, coveredValues: coveredValues, totalValues: totalValues };
  }

  function buildVariantMatrix(fieldsInput, options) {
    options = options || {};
    var usedKeys = {};
    var fields = (fieldsInput || []).slice(0, 12).map(function (field, index) {
      var values = Array.isArray(field.values) ? field.values : inferValues(field);
      var key = slugName(field.key || field.label || 'field_' + index, 'field_' + index);
      var baseKey = key;
      var keySuffix = 2;
      while (usedKeys[key]) { key = baseKey + '_' + keySuffix; keySuffix += 1; }
      usedKeys[key] = true;
      return {
        key: key,
        kind: field.kind || 'fill',
        label: String(field.label || 'field'),
        selector: String(field.selector || 'body'),
        value: field.value == null ? '' : String(field.value),
        stepIndex: typeof field.stepIndex === 'number' ? field.stepIndex : -1,
        values: unique(values.map(function (v) { return String(v).slice(0, 160); })).slice(0, 8)
      };
    }).filter(function (field) { return field.values.length; });
    var total = fields.reduce(function (count, field) { return count * Math.max(1, field.values.length); }, fields.length ? 1 : 0);
    var maxCases = Math.max(1, Math.min(Number(options.maxCases) || MAX_CASES, MAX_CASES));
    var selection = { rows: [], coveredValues: 0, totalValues: 0 };
    if (fields.length) {
      selection = total <= maxCases ? { rows: exhaustiveProduct(fields), coveredValues: fields.reduce(function (count, field) { return count + field.values.length; }, 0), totalValues: fields.reduce(function (count, field) { return count + field.values.length; }, 0) } : constrainedProduct(fields, maxCases);
    }
    var cases = [];
    var serializedEstimate = 0;
    var sizeLimited = false;
    selection.rows.forEach(function (values, index) {
      var estimate = fields.reduce(function (count, field) {
        return count + field.key.length + String(values[field.key] == null ? '' : values[field.key]).length + 12;
      }, 20);
      if (cases.length && serializedEstimate + estimate > 24000) {
        sizeLimited = true;
        return;
      }
      serializedEstimate += estimate;
      cases.push({ id: 'case-' + (index + 1), values: values });
    });
    var coveredValues = 0;
    var totalValues = 0;
    fields.forEach(function (field) {
      var covered = {};
      cases.forEach(function (testCase) { covered[testCase.values[field.key]] = true; });
      totalValues += field.values.length;
      coveredValues += field.values.filter(function (value) { return covered[value]; }).length;
    });
    var warnings = total > cases.length ? [
      'Cross-product capped and constrained deterministically to ' + cases.length + ' of ' + total + ' combinations.',
      'Value coverage is ' + coveredValues + ' of ' + totalValues + '; this is a heuristic regression sample, not exhaustive proof.'
    ] : [];
    if (sizeLimited) warnings.push('Additional cases were omitted to keep the generated artifact bounded and runnable.');
    return {
      fields: fields,
      cases: cases,
      totalPossible: total,
      capped: total > cases.length,
      coveredValues: coveredValues,
      totalValues: totalValues,
      warnings: warnings
    };
  }

  function compileVariantPack(takeInput, matrix, options) {
    var take = normalizeTake(takeInput);
    options = options || {};
    matrix = matrix || buildVariantMatrix(fieldsFromTake(take), options);
    var baseURL = cleanBaseUrl(options.baseURL, takeOrigin(take));
    var serialFields = matrix.fields.map(function (field) {
      return { key: field.key, kind: field.kind, selector: field.selector, label: field.label, stepIndex: field.stepIndex };
    });
    var serialMatrix = {
      cases: matrix.cases.map(function (testCase) {
        return { id: testCase.id, values: serialFields.map(function (field) { return testCase.values[field.key]; }) };
      }),
      fields: serialFields
    };
    var replayObjects = take.steps.slice(0, 120).map(function (step, index) {
      return { index: index, kind: step.kind, selector: step.selector, path: step.path, value: step.value, label: step.label, expected: step.expected };
    });
    var boundReplay = boundObjectsForSerialization(replayObjects, 120, 16000);
    var lines = [
      "import { test, expect } from '@playwright/test';",
      '',
      '// Data-driven regression pack generated from recorded boundaries. Validate expected outcomes per application rules.',
      'const baseURL = process.env.PROOFCODE_BASE_URL || ' + ts(baseURL) + ';',
      'const matrix: any = ' + safeScriptJson(serialMatrix) + ';',
      'const replaySteps: any[] = ' + safeScriptJson(boundReplay.items) + ';',
      '',
      'for (const testCase of matrix.cases) {',
      '  test(`variant ${testCase.id}`, async ({ page }) => {',
      '    const pageErrors: string[] = [];',
      '    const serverErrors: string[] = [];',
      '    page.on(\'pageerror\', error => pageErrors.push(String(error.message || error).slice(0, 300)));',
      '    page.on(\'response\', response => { if (response.status() >= 500) serverErrors.push(`${response.status()} ${response.url()}`); });',
      '    if (!replaySteps.length || replaySteps[0].kind !== \'navigate\') await page.goto(new URL(' + ts(pathFor(take.steps[0], take)) + ', baseURL).toString());',
      '    for (const step of replaySteps) {',
      '      if (step.kind === \'navigate\') {',
      '        await page.goto(new URL(step.path || \'/\', baseURL).toString());',
      '        continue;',
      '      }',
      '      if (step.kind === \'assert\') {',
      '        if (step.expected) await expect(page.locator(`text=${step.expected}`).first()).toBeVisible();',
      '        else await expect(page.locator(\'body\')).toBeVisible();',
      '        continue;',
      '      }',
      '      if (!step.selector) throw new Error(`Recorded step ${step.label || \'unnamed\'} has no CSS selector`);',
      '      const target = page.locator(step.selector).first();',
      '      const fieldIndex = matrix.fields.findIndex((field: any) => field.stepIndex === step.index);',
      '      const rawValue = fieldIndex >= 0 ? String(testCase.values[fieldIndex] ?? \'\') : String(step.value ?? \'\');',
      '      const value = rawValue === \'$empty\' ? \'\' : rawValue;',
      '      if (step.kind === \'fill\') await target.fill(value);',
      '      else if (step.kind === \'select\') {',
      '        const options = await target.evaluate(node => node instanceof HTMLSelectElement ? Array.from(node.options).map(option => option.value).filter(Boolean) : []);',
      '        const resolved = rawValue === \'$first-option\' ? options[0] : rawValue === \'$last-option\' ? options[options.length - 1] : value;',
      '        if (!resolved) throw new Error(`No selectable option found for ${step.label || \'select\'}`);',
      '        await target.selectOption(resolved);',
      '      }',
      '      else if (step.kind === \'check\') { if (value === \'true\') await target.check(); else await target.uncheck(); }',
      '      else await target.click();',
      '    }'
    ];
    if (matrix.warnings && matrix.warnings.length) {
      lines.splice.apply(lines, [3, 0].concat(matrix.warnings.map(function (warning) { return '// ' + commentText(warning); })));
    }
    lines.push('    await expect(page.locator(\'body\')).toBeVisible();');
    lines.push('    expect(pageErrors, \'uncaught page errors\').toEqual([]);');
    lines.push('    expect(serverErrors, \'5xx responses during variant replay\').toEqual([]);');
    lines.push('  });');
    lines.push('}');
    if (!matrix.cases.length) lines.push('// No input fields were available, so this pack intentionally contains no generated cases.');
    lines.push('');
    return capOutput(lines.join('\n'));
  }

  function compileDifferentialReplay(takeInput, options) {
    var take = normalizeTake(takeInput);
    options = options || {};
    var baseA = cleanBaseUrl(options.baseA, 'http://localhost:3000');
    var baseB = cleanBaseUrl(options.baseB, 'http://localhost:3001');
    var stepObjects = take.steps.slice(0, 120).map(function (step) {
      return { kind: step.kind, selector: step.selector, path: step.path, value: step.value, label: step.label, expected: step.expected };
    });
    var boundSteps = boundObjectsForSerialization(stepObjects, 120, 24000);
    var serialSteps = boundSteps.items;
    var lines = [
      "import { test } from '@playwright/test';",
      "import { writeFileSync } from 'node:fs';",
      '',
      '// Replays one recording against two local versions and compares semantic checkpoints.',
      '// Limits: dynamic timestamps, randomized ordering, animation timing, and deliberately secret input values are not semantically compared.',
      boundSteps.truncated ? '// Large input was truncated; split the recording to compare the omitted remainder.' : '',
      boundSteps.capped ? '// Very long recorded strings were capped at 500 characters to keep this artifact runnable.' : '',
      'const versions = { baseline: ' + ts(baseA) + ', candidate: ' + ts(baseB) + ' };',
      'const steps: any[] = ' + safeScriptJson(serialSteps) + ';',
      '',
      'async function snapshot(page, checkpoint) {',
      '  return {',
      '    checkpoint,',
      '    path: new URL(page.url()).pathname,',
      '    headings: await page.locator(\'h1,h2,h3\').evaluateAll(nodes => nodes.map(n => (n.textContent || \'\').replace(/\\s+/g, \' \').trim()).filter(Boolean).slice(0, 20)),',
      '    visibleText: await page.locator(\'h1,h2,h3,button,a,label,[role="alert"],[aria-live]\').evaluateAll(nodes => nodes.map(n => (n.textContent || \'\').replace(/\\s+/g, \' \').trim()).filter(Boolean).slice(0, 80).join(\' | \').slice(0, 1200)),',
      '    formState: await page.locator(\'input,select,textarea\').evaluateAll(nodes => nodes.slice(0, 50).map(n => ({',
      '      name: n.getAttribute(\'name\') || n.id || n.tagName.toLowerCase(), type: n.getAttribute(\'type\') || n.tagName.toLowerCase(),',
      '      checked: n instanceof HTMLInputElement ? n.checked : false, selectedIndex: n instanceof HTMLSelectElement ? n.selectedIndex : -1, disabled: n.disabled, required: n.required',
      '    }))',
      '  };',
      '}',
      '',
      'function replay(baseURL) {',
      '  const checkpoints: any[] = [];',
      '  return { run: async (page) => {',
      '    if (!steps.length || steps[0].kind !== \'navigate\') await page.goto(new URL(' + ts(pathFor(take.steps[0], take)) + ', baseURL).toString());',
      '    for (let index = 0; index < steps.length; index += 1) {',
      '      const step = steps[index];',
      '      let actionError = \'\';',
      '      try {',
      '        if (step.kind === \'navigate\') await page.goto(new URL(step.path || \'/\', baseURL).toString());',
      '        else {',
      '          const target = page.locator(step.selector || \'body\').first();',
      '          if (step.kind === \'fill\') await target.fill(step.value || \'\');',
      '          else if (step.kind === \'select\') await target.selectOption(step.value || \'\');',
      '          else if (step.kind === \'check\') await target.check();',
      '          else if (step.kind !== \'assert\') await target.click();',
      '        }',
      '      } catch (error) { actionError = String(error && error.message || error).slice(0, 500); }',
      '      await page.waitForLoadState(\'domcontentloaded\', { timeout: 2000 }).catch(() => {});',
      '      const checkpointSnapshot = await snapshot(page, `${index + 1}:${step.kind}:${step.label}`);',
      '      checkpointSnapshot.actionError = actionError;',
      '      checkpoints.push(checkpointSnapshot);',
      '    }',
      '    return checkpoints;',
      '  } };',
      '}',
      '',
      "test('differential replay', async ({ browser }) => {",
      '  const results: Record<string, any[]> = {};',
      '  for (const [name, url] of Object.entries(versions)) {',
      '    const page = await browser.newPage();',
      '    results[name] = await replay(url).run(page);',
      '    await page.close();',
      '  }',
      '  const differences: any[] = [];',
      '  for (let i = 0; i < results.baseline.length; i += 1) {',
      '    for (const key of [\'path\', \'headings\', \'visibleText\', \'formState\', \'actionError\']) {',
      '      const a = JSON.stringify(results.baseline[i][key]);',
      '      const b = JSON.stringify(results.candidate[i][key]);',
      '      if (a !== b) differences.push({ checkpoint: results.baseline[i].checkpoint, key, baseline: results.baseline[i][key], candidate: results.candidate[i][key] });',
      '    }',
      '  }',
      '  writeFileSync(\'differential-report.json\', JSON.stringify({ generatedAt: new Date().toISOString(), differences }, null, 2));',
      '  console.log(`${differences.length} semantic checkpoint differences written to differential-report.json`);',
      '});',
      ''
    ];
    return capOutput(lines.join('\n'));
  }

  function splitChunks(items, count) {
    var length = items.length;
    var chunks = [];
    var start = 0;
    count = Math.max(1, Math.min(count, Math.max(1, length)));
    for (var index = 0; index < count; index += 1) {
      var remaining = length - start;
      var slots = count - index;
      var size = Math.ceil(remaining / slots);
      chunks.push({ start: start, items: items.slice(start, start + size) });
      start += size;
    }
    return chunks.filter(function (chunk) { return chunk.items.length; });
  }

  function complementOf(items, chunk) {
    return items.slice(0, chunk.start).concat(items.slice(chunk.start + chunk.items.length));
  }

  function ddmin(items, test) {
    var current = (items || []).slice();
    if (!current.length) return { result: [], tests: 0, rounds: 0 };
    if (!test(current)) return { result: [], tests: 1, rounds: 0, initialNotReproducible: true };
    var n = 2;
    var tests = 1;
    var rounds = 0;
    while (current.length >= 2 && rounds < 80) {
      rounds += 1;
      var chunks = splitChunks(current, n);
      var reduced = false;
      for (var index = 0; index < chunks.length && !reduced; index += 1) {
        var complement = complementOf(current, chunks[index]);
        tests += 1;
        if (complement.length && test(complement)) {
          current = complement;
          n = Math.max(2, n - 1);
          reduced = true;
        }
      }
      if (!reduced) {
        if (n >= current.length) break;
        n = Math.min(current.length, n * 2);
      }
    }
    return { result: current, tests: tests, rounds: rounds };
  }

  function makeMinimizedTake(takeInput, keptIds) {
    var take = normalizeTake(takeInput);
    var keep = {};
    (keptIds || []).forEach(function (id) { keep[String(id)] = true; });
    take.steps = take.steps.filter(function (step) { return keep[step.id]; });
    take.title = 'Minimized reproduction: ' + take.title;
    take.id = (take.id || 'take') + '-minimized';
    return take;
  }

  function accessibilityPlan(takeInput, options) {
    options = options || {};
    var maxTabs = Math.max(5, Math.min(Number(options.maxTabs) || 30, 100));
    var take = normalizeTake(takeInput);
    var actions = [];
    var unreachable = [];
    take.steps.slice(0, 150).forEach(function (step, index) {
      if (step.kind === 'navigate') {
        actions.push({ type: 'navigate', path: step.path, label: step.label });
        return;
      }
      var interactive = step.kind !== 'assert';
      if (step.kind === 'assert') {
        actions.push({ type: 'assert', kind: 'assert', selector: step.selector, label: step.label, value: step.value, expected: step.expected, maxTabs: maxTabs, interactive: false });
        return;
      }
      if (!step.selector || /^(html|body)$/i.test(step.selector.trim())) {
        unreachable.push({ index: index, label: step.label, reason: 'No specific focusable target was recorded.' });
        return;
      }
      actions.push({
        type: 'focusThenActivate',
        kind: step.kind,
        selector: step.selector,
        label: step.label,
        value: step.value,
        maxTabs: maxTabs,
        activation: step.kind === 'check' || step.kind === 'click' ? (step.kind === 'check' ? 'Space' : 'Enter') : null,
        interactive: interactive
      });
    });
    return { take: take, actions: actions, unreachable: unreachable, maxTabs: maxTabs };
  }

  function compileAccessibilityTwin(takeInput, options) {
    var plan = accessibilityPlan(takeInput, options);
    var baseURL = cleanBaseUrl(options && options.baseURL, takeOrigin(plan.take));
    var boundActions = boundObjectsForSerialization(plan.actions, 150, 24000);
    var lines = [
      "import { test, expect } from '@playwright/test';",
      '',
      '// Keyboard-only alternative generated from a pointer demonstration.',
      '// Focus search is bounded; unmatched controls are reported rather than silently clicked by coordinates.',
      boundActions.truncated ? '// Large input was truncated; split the recording to keyboard-test the omitted remainder.' : '',
      boundActions.capped ? '// Very long recorded strings were capped at 500 characters to keep this artifact runnable.' : '',
      'const baseURL = process.env.PROOFCODE_BASE_URL || ' + ts(baseURL) + ';',
      'const actions: any[] = ' + safeScriptJson(boundActions.items) + ';',
      'const unreachable: any[] = ' + safeScriptJson(plan.unreachable) + ';',
      '',
      'async function focusByKeyboard(page, selector, maxTabs) {',
      '  const target = page.locator(selector).first();',
      '  if (!await target.count()) return false;',
      '  for (let i = 0; i < maxTabs; i += 1) {',
      '    if (await target.evaluate(node => node === document.activeElement).catch(() => false)) return true;',
      '    await page.keyboard.press(\'Tab\');',
      '  }',
      '  return target.evaluate(node => node === document.activeElement).catch(() => false);',
      '}',
      '',
      "test('keyboard accessibility twin', async ({ page }) => {",
      '  const selectAllKey = process.platform === \'darwin\' ? \'Meta+A\' : \'Control+A\';',
      '  await page.goto(new URL(' + ts(pathFor(plan.take.steps[0], plan.take)) + ', baseURL).toString());',
      '  for (const action of actions) {',
      '    if (action.type === \'navigate\') { await page.goto(new URL(action.path || \'/\', baseURL).toString()); continue; }',
      '    if (action.kind === \'assert\') { const assertionTarget = page.locator(action.selector).first(); if (action.expected) await expect(assertionTarget).toContainText(action.expected); else await expect(assertionTarget).toBeVisible(); continue; }',
      '    const focused = await focusByKeyboard(page, action.selector, action.maxTabs);',
      '    if (!focused) { unreachable.push({ label: action.label, selector: action.selector }); continue; }',
      '    if (action.kind === \'fill\') { await page.keyboard.press(selectAllKey); await page.keyboard.type(action.value || \'\'); }',
      '    else if (action.kind === \'select\') {',
      '      const target = page.locator(action.selector).first();',
      '      const optionIndex = await target.evaluate((node, value) => node instanceof HTMLSelectElement ? Array.from(node.options).findIndex(option => option.value === value || option.text === value) : -1, action.value || \'\');',
      '      if (optionIndex < 0) { unreachable.push({ label: action.label, selector: action.selector, reason: \'Recorded option is not present\' }); continue; }',
      '      await page.keyboard.press(\'Home\');',
      '      for (let optionStep = 0; optionStep < optionIndex; optionStep += 1) await page.keyboard.press(\'ArrowDown\');',
      '      await page.keyboard.press(\'Enter\');',
      '    }',
      '    else if (action.activation) await page.keyboard.press(action.activation);',
      '  }',
      '  expect(unreachable, JSON.stringify(unreachable, null, 2)).toEqual([]);',
      '});',
      ''
    ];
    return { code: capOutput(lines.join('\n')), plan: plan };
  }

  function renderTakeHtml(takeInput, title) {
    var take = normalizeTake(takeInput);
    var rows = take.steps.slice(0, 200).map(function (step, index) {
      return '<tr><td>' + (index + 1) + '</td><td>' + escapeHtml(step.kind) + '</td><td>' + escapeHtml(clampText(step.label, 160)) + '</td><td><code>' + escapeHtml(clampText(step.selector || step.path || '', 220)) + '</code></td><td>' + escapeHtml(clampText(step.expected || step.value || '', 220)) + '</td></tr>';
    }).join('\n');
    if (take.steps.length > 200) rows += '\n<tr><td colspan="5">Additional steps omitted to keep this offline artifact bounded.</td></tr>';
    return '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n<title>' + escapeHtml(title || take.title) + '</title>\n<style>body{margin:0;min-height:100vh;background:radial-gradient(circle at top left,#4a2458 0,#211326 34rem),#211326;color:#f4edf7;font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}main{max-width:1040px;margin:auto;padding:3rem 2rem}h1{margin:0 0 .4rem;font-size:clamp(1.8rem,4vw,3rem);letter-spacing:-.03em}main>p{max-width:720px}.card{margin-top:1.5rem;background:rgba(50,27,58,.92);border:1px solid #785087;border-radius:18px;padding:1rem;box-shadow:0 24px 70px rgba(0,0,0,.32);overflow:auto}table{width:100%;border-collapse:collapse}td,th{padding:.7rem .6rem;border-bottom:1px solid #553060;text-align:left;vertical-align:top}th{color:#efc7ff;font-size:.78rem;text-transform:uppercase;letter-spacing:.08em}tr:last-child td{border-bottom:0}tbody tr:hover{background:rgba(255,255,255,.035)}code{color:#ffd7a8;overflow-wrap:anywhere}.muted{color:#c9abcf}</style>\n</head>\n<body><main><h1>' + escapeHtml(title || take.title) + '</h1><p class="muted">Offline artifact generated by McCode². Selectors and assertions should be reviewed before use.</p><section class="card"><table><thead><tr><th>#</th><th>Kind</th><th>Label</th><th>Target</th><th>Value / expectation</th></tr></thead><tbody>\n' + rows + '\n</tbody></table></section></main></body>\n</html>\n';
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function button(label, primary) {
    var node = el('button', primary ? 'primary' : '', label);
    node.type = 'button';
    return node;
  }

  function field(labelText, input) {
    var label = el('label', 'stack');
    label.append(el('span', 'muted', labelText));
    label.append(input);
    return label;
  }

  function input(value, placeholder) {
    var node = document.createElement('input');
    node.value = value == null ? '' : String(value);
    if (placeholder) node.placeholder = placeholder;
    return node;
  }

  function textarea(value, rows) {
    var node = document.createElement('textarea');
    node.value = value == null ? '' : String(value);
    node.rows = rows || 5;
    return node;
  }

  function outputArea() {
    var node = textarea('', 12);
    node.spellcheck = false;
    node.setAttribute('aria-label', 'Editable generated output');
    return node;
  }

  function clear(root) {
    while (root.firstChild) root.removeChild(root.firstChild);
  }

  function getTake(ctx) {
    return ctx && ctx.take ? normalizeTake(ctx.take) : null;
  }

  function exampleButton(ctx, onUse) {
    var load = button('Load example');
    load.addEventListener('click', function () {
      var take = sampleTake();
      if (ctx.useTake) ctx.useTake(cloneTake(take));
      onUse(cloneTake(take));
    });
    return load;
  }

  function downloadButton(ctx, filename, getText, label) {
    var node = button(label || 'Download artifact', true);
    node.addEventListener('click', function () {
      ctx.download(filename, getText());
      ctx.note('Artifact downloaded. Review it, install Playwright if needed, then run it against your local app.');
    });
    return node;
  }

  function copyButton(ctx, getText) {
    var node = button('Copy output');
    node.addEventListener('click', function () { ctx.copy(getText()); ctx.note('Output copied.'); });
    return node;
  }

  function putButton(ctx, getText) {
    var node = button('Send to composer');
    node.addEventListener('click', function () { ctx.put(getText()); ctx.note('Output added to the composer for review; nothing was sent.'); });
    return node;
  }

  function parsePastedTake(text) {
    if (String(text || '').length > 1000000) return { error: 'Pasted demonstration is over the 1 MB safety limit.' };
    try {
      var parsed = JSON.parse(text);
      if (!parsed || !Array.isArray(parsed.steps)) return { error: 'JSON must contain a steps array.' };
      return { take: normalizeTake(parsed) };
    } catch (err) {
      return { error: 'Invalid JSON: ' + err.message };
    }
  }

  function takeLoader(ctx, onTake) {
    var box = el('div', 'card stack');
    var status = el('p', 'muted', getTake(ctx) ? 'Current demonstration loaded. Nothing is overwritten unless you choose an action.' : 'No current demonstration. Load the example or paste one.');
    var row = el('div', 'row');
    var useCurrent = button('Use current take');
    useCurrent.disabled = !getTake(ctx);
    useCurrent.addEventListener('click', function () { onTake(getTake(ctx)); status.textContent = 'Current demonstration copied into this tool.'; });
    var paste = textarea('', 4);
    paste.placeholder = 'Optional: paste demonstration JSON here';
    var usePaste = button('Use pasted JSON');
    usePaste.addEventListener('click', function () {
      var parsed = parsePastedTake(paste.value);
      if (parsed.error) status.textContent = parsed.error;
      else { onTake(parsed.take); status.textContent = 'Pasted demonstration loaded into this tool only.'; }
    });
    row.append(useCurrent, exampleButton(ctx, function (take) { onTake(take); status.textContent = 'Example loaded.'; }));
    if (ctx.takes && ctx.takes.length) {
      var select = document.createElement('select');
      select.setAttribute('aria-label', 'Available recorded demonstrations');
      ctx.takes.slice(0, 50).forEach(function (take, index) {
        var option = document.createElement('option');
        option.value = String(index);
        option.textContent = clampText(take.title || take.id || 'Recording ' + (index + 1), 80);
        select.append(option);
      });
      var useSelected = button('Use selected recording');
      useSelected.addEventListener('click', function () {
        var chosen = ctx.takes[Number(select.value) || 0];
        if (!chosen) { status.textContent = 'Selected recording is unavailable.'; return; }
        onTake(normalizeTake(chosen));
        status.textContent = 'Selected recording copied into this tool only.';
      });
      row.append(select, useSelected);
    }
    row.append(usePaste);
    box.append(status, row, paste);
    return { node: box, status: status };
  }

  function mountCompiler(root, ctx) {
    clear(root);
    var state = { take: getTake(ctx) || null };
    var intro = el('p', 'muted', 'Compile a recording into a runnable Playwright spec with an explicit baseURL and editable named values. Generated selectors remain CSS locators and should be reviewed for application-specific stability.');
    var loader = takeLoader(ctx, function (take) {
      state.take = normalizeTake(take);
      base.value = takeOrigin(state.take);
      name.value = state.take.title;
      render();
    });
    var controls = el('div', 'grid');
    var base = input(state.take ? takeOrigin(state.take) : 'http://localhost:3000', 'http://localhost:3000');
    var name = input(state.take ? state.take.title : 'Recorded demonstration');
    controls.append(field('Base URL', base), field('Test name', name));
    var output = outputArea();
    var actions = el('div', 'row');
    var compile = button('Compile spec', true);
    compile.addEventListener('click', render);
    actions.append(
      compile,
      copyButton(ctx, function () { return output.value; }),
      putButton(ctx, function () { return output.value; }),
      downloadButton(ctx, 'proofcode-recorded.spec.ts', function () { return output.value; }),
      downloadButton(ctx, 'proofcode-summary.html', function () { return renderTakeHtml(state.take || {}, name.value || 'Demonstration summary'); }, 'Download HTML summary')
    );
    var edge = el('p', 'warn');
    function render() {
      if (!state.take) { output.value = 'Load a demonstration first.'; edge.textContent = ''; return; }
      base.value = base.value || takeOrigin(state.take);
      output.value = compilePlaywright(state.take, { baseURL: base.value, testName: name.value });
      var missing = state.take.steps.filter(function (s) { return s.kind !== 'navigate' && !s.selector; }).length;
      edge.textContent = missing ? missing + ' step(s) lack selectors; the generated spec fails explicitly at those steps until the recording is repaired.' : 'Actionable next step: save the file in a Playwright project, set PROOFCODE_BASE_URL if needed, and run npx playwright test proofcode-recorded.spec.ts.';
    }
    root.append(intro, loader.node, controls, actions, output, edge);
    if (state.take) render();
  }

  function mountVariants(root, ctx) {
    clear(root);
    var state = { take: getTake(ctx) || null, matrix: null };
    var intro = el('p', 'muted', 'Build boundary and equivalence data for recorded inputs, inspect constrained cross-products, then export an executable data-driven regression pack. Values are capped at 160 characters and are heuristics, not proof of business-rule coverage.');
    var loader = takeLoader(ctx, function (take) {
      state.take = normalizeTake(take);
      baseInput.value = takeOrigin(state.take);
      renderEditor();
    });
    var editor = el('div', 'stack');
    var preview = el('div', 'grid');
    var summary = el('p', 'muted');
    var baseInput = input(state.take ? takeOrigin(state.take) : 'http://localhost:3000');
    var maxInput = input('24');
    maxInput.type = 'number';
    maxInput.min = '1';
    maxInput.max = String(MAX_CASES);
    var output = outputArea();
    var actions = el('div', 'row');
    var generate = button('Generate matrix', true);
    generate.addEventListener('click', function () { renderMatrix(); });
    actions.append(generate, copyButton(ctx, function () { return output.value; }), putButton(ctx, function () { return output.value; }), downloadButton(ctx, 'proofcode-variants.spec.ts', function () { return output.value; }));

    function renderEditor() {
      clear(editor);
      if (!state.take) { editor.append(el('p', 'muted', 'Load a demonstration to inspect fill, select, and check inputs.')); return; }
      var fields = fieldsFromTake(state.take);
      if (!fields.length) { editor.append(el('p', 'warn', 'This recording contains no input steps. Add fill, select, or check actions before generating variants.')); return; }
      fields.forEach(function (item) {
        var card = el('section', 'card stack');
        card.append(el('strong', '', item.label + ' (' + item.kind + ')'));
        card.append(el('code', 'muted', item.selector));
        var values = textarea(item.values.join('\n'), 4);
        values.setAttribute('aria-label', 'One test value per line for ' + item.label);
        card.append(field('Boundary/equivalence values, one per line ($empty, $first-option, $last-option are dynamic tokens)', values));
        card.__valuesInput = values;
        card.__field = item;
        editor.append(card);
      });
      editor.append(field('Base URL', baseInput));
      editor.append(field('Maximum generated cases', maxInput));
      renderMatrix();
    }

    function currentFields() {
      var result = [];
      Array.prototype.forEach.call(editor.querySelectorAll('.card'), function (card) {
        var item = card.__field;
        if (!item) return;
        item.values = unique(card.__valuesInput.value.split(/\r?\n/).map(function (v) { return v.trim(); }).filter(Boolean));
        result.push(item);
      });
      return result;
    }

    function renderMatrix() {
      if (!state.take) { output.value = 'Load a demonstration first.'; return; }
      state.matrix = buildVariantMatrix(currentFields(), { maxCases: Number(maxInput.value) || 24 });
      output.value = compileVariantPack(state.take, state.matrix, { baseURL: baseInput.value });
      summary.textContent = state.matrix.cases.length + ' executable case(s) selected from ' + state.matrix.totalPossible + ' possible combination(s).' + (state.matrix.capped ? ' Selection covers ' + state.matrix.coveredValues + ' of ' + state.matrix.totalValues + ' input values deterministically; it is not exhaustive.' : '');
      clear(preview);
      state.matrix.cases.slice(0, 8).forEach(function (testCase) {
        var card = el('section', 'card stack');
        card.append(el('strong', '', testCase.id));
        Object.keys(testCase.values).slice(0, 8).forEach(function (key) {
          card.append(el('span', 'muted', key + ': ' + clampText(testCase.values[key], 80)));
        });
        preview.append(card);
      });
      if (state.matrix.cases.length > 8) preview.append(el('p', 'muted', 'Showing 8 of ' + state.matrix.cases.length + ' cases; the downloaded spec contains all of them.'));
    }

    root.append(intro, loader.node, summary, editor, preview, actions, output);
    if (state.take) renderEditor();
  }

  function mountDifferential(root, ctx) {
    clear(root);
    var state = { take: getTake(ctx) || null };
    var intro = el('p', 'muted', 'Generate a local-only differential replay. It runs the same recording against baseline and candidate versions, snapshots headings, visible text, and form state without input values, then writes semantic differences by checkpoint.');
    var loader = takeLoader(ctx, function (take) { state.take = normalizeTake(take); render(); });
    var a = input('http://localhost:3000');
    var b = input('http://localhost:3001');
    var grid = el('div', 'grid');
    grid.append(field('Baseline local URL', a), field('Candidate local URL', b));
    var output = outputArea();
    var actions = el('div', 'row');
    var compile = button('Compile differential replay', true);
    compile.addEventListener('click', render);
    actions.append(compile, copyButton(ctx, function () { return output.value; }), putButton(ctx, function () { return output.value; }), downloadButton(ctx, 'proofcode-differential.spec.ts', function () { return output.value; }));
    var limits = el('p', 'warn', 'Limits: semantic snapshots are heuristic. Dynamic times, random ordering, animation, canvas pixels, and intentionally excluded input values may require manual assertions.');
    function render() {
      if (!state.take) { output.value = 'Load a demonstration first.'; return; }
      output.value = compileDifferentialReplay(state.take, { baseA: a.value, baseB: b.value });
    }
    root.append(intro, loader.node, grid, actions, output, limits);
    if (state.take) render();
  }

  function mountMinimizer(root, ctx) {
    clear(root);
    var state = { take: getTake(ctx) || null, candidates: null, undo: [], lastRemoved: [] };
    var intro = el('p', 'muted', 'Interactively minimize a reproduction with delta debugging. You judge each candidate as pass, fail, or invalid; undo is available. Pass means the problem still reproduces.');
    var loader = takeLoader(ctx, function (take) { reset(normalizeTake(take)); });
    var status = el('p', 'muted');
    var candidateBox = el('div', 'card stack');
    var controls = el('div', 'row');
    var pass = button('Problem reproduces (pass)', true);
    var fail = button('Problem absent (fail)');
    var invalid = button('Invalid / cannot judge');
    var undo = button('Undo decision');
    var finish = button('Finish and export');
    var useMinimized = button('Use minimized in host');
    useMinimized.addEventListener('click', function () {
      try {
        var minimized = JSON.parse(resultOut.value);
        if (!minimized || !Array.isArray(minimized.steps)) throw new Error('not a demonstration');
        ctx.useTake(minimized);
        ctx.note('Minimized copy loaded for other tools; it was not persisted automatically.');
      } catch (err) {
        ctx.note('Finish a valid minimized reproduction first.');
      }
    });
    controls.append(pass, fail, invalid, undo, finish, useMinimized);
    var resultOut = outputArea();
    var actions = el('div', 'row');
    actions.append(
      copyButton(ctx, function () { return resultOut.value; }),
      putButton(ctx, function () { return resultOut.value; }),
      downloadButton(ctx, 'proofcode-minimized-take.json', function () { return resultOut.value; }, 'Download minimized JSON'),
      downloadButton(ctx, 'proofcode-minimized.spec.ts', function () {
        try { return compilePlaywright(JSON.parse(resultOut.value), {}); } catch (err) { return '// Finish a minimized reproduction before exporting a spec.\n'; }
      }, 'Download runnable spec')
    );

    function reset(take) {
      state.take = take;
      state.undo = [];
      state.candidates = null;
      state.lastRemoved = [];
      startSession();
    }

    function startSession() {
      clear(candidateBox);
      if (!state.take || !state.take.steps.length) {
        status.textContent = 'Load a demonstration with recorded steps first.';
        candidateBox.append(el('p', 'warn', 'No steps available.'));
        return;
      }
      state.working = state.take.steps.slice();
      state.granularity = 2;
      state.round = 0;
      nextCandidate();
    }

    function propose() {
      var steps = state.working;
      if (!steps || steps.length < 2) return null;
      state.chunkIndex = state.chunkIndex == null ? 0 : state.chunkIndex;
      var chunks = splitChunks(steps, state.granularity);
      if (state.chunkIndex >= chunks.length) return null;
      var chunk = chunks[state.chunkIndex];
      var candidate = complementOf(steps, chunk);
      if (!candidate.length) return null;
      return { removed: chunk.items, candidate: candidate, start: chunk.start, size: chunk.items.length, chunkCount: chunks.length };
    }

    function nextCandidate() {
      clear(candidateBox);
      var proposal = propose();
      while (!proposal && state.granularity < state.working.length) {
        state.granularity = Math.min(state.working.length, state.granularity * 2);
        state.chunkIndex = 0;
        proposal = propose();
      }
      if (!proposal) {
        status.textContent = 'No further valid removals. The current working sequence is 1-minimal under your judgments.';
        showWorking('Finished candidate sequence.');
        state.current = null;
        return;
      }
      state.current = proposal;
      state.round += 1;
      status.textContent = 'Round ' + state.round + ': test the candidate without ' + proposal.removed.length + ' step(s), then choose the observed result.';
      candidateBox.append(el('strong', '', 'Candidate keeps ' + proposal.candidate.length + ' of ' + state.working.length + ' steps'));
      var list = el('ol', 'stack');
      proposal.candidate.slice(0, 30).forEach(function (step) {
        list.append(el('li', '', step.kind + ' — ' + step.label));
      });
      if (proposal.candidate.length > 30) list.append(el('li', 'muted', '… ' + (proposal.candidate.length - 30) + ' more'));
      candidateBox.append(list);
    }

    function remember() {
      state.undo.push({ working: state.working.slice(), granularity: state.granularity, chunkIndex: state.chunkIndex, round: state.round });
      if (state.undo.length > 100) state.undo.shift();
    }

    pass.addEventListener('click', function () {
      if (!state.current) return;
      remember();
      state.working = state.current.candidate;
      state.granularity = Math.max(2, state.granularity - 1);
      state.chunkIndex = 0;
      ctx.note('Reproduction accepted. Candidate became the new working sequence.');
      nextCandidate();
    });
    fail.addEventListener('click', function () {
      if (!state.current) return;
      remember();
      state.chunkIndex += 1;
      ctx.note('Removal rejected; trying the next chunk.');
      nextCandidate();
    });
    invalid.addEventListener('click', function () {
      if (!state.current) return;
      remember();
      state.chunkIndex += 1;
      ctx.note('Invalid outcome skipped without accepting the removal; the search continues conservatively.');
      nextCandidate();
    });
    undo.addEventListener('click', function () {
      var prior = state.undo.pop();
      if (!prior) { ctx.note('Nothing to undo.'); return; }
      state.working = prior.working;
      state.granularity = prior.granularity;
      state.chunkIndex = prior.chunkIndex;
      state.round = prior.round;
      nextCandidate();
    });
    finish.addEventListener('click', function () { showWorking('Exporting current minimized reproduction.'); });

    function showWorking(message) {
      if (!state.take || !state.working) { resultOut.value = 'Load a demonstration first.'; return; }
      var minimized = makeMinimizedTake(state.take, state.working.map(function (s) { return s.id; }));
      resultOut.value = JSON.stringify(minimized, null, 2);
      if (message) ctx.note(message);
    }

    root.append(intro, loader.node, status, candidateBox, controls, actions, resultOut);
    startSession();
  }

  function mountAccessibility(root, ctx) {
    clear(root);
    var state = { take: getTake(ctx) || null, result: null };
    var intro = el('p', 'muted', 'Create a keyboard-only Playwright twin using bounded Tab focus search and Space or Enter activation. This tests keyboard reachability but does not prove full accessibility compliance.');
    var loader = takeLoader(ctx, function (take) {
      state.take = normalizeTake(take);
      base.value = takeOrigin(state.take);
      render();
    });
    var maxTabs = input('30');
    maxTabs.type = 'number';
    maxTabs.min = '5';
    maxTabs.max = '100';
    var base = input(state.take ? takeOrigin(state.take) : 'http://localhost:3000');
    var grid = el('div', 'grid');
    grid.append(field('Maximum Tab presses per target', maxTabs), field('Base URL', base));
    var report = el('div', 'grid');
    var output = outputArea();
    var actions = el('div', 'row');
    var generate = button('Generate keyboard twin', true);
    generate.addEventListener('click', render);
    actions.append(generate, copyButton(ctx, function () { return output.value; }), putButton(ctx, function () { return output.value; }), downloadButton(ctx, 'proofcode-keyboard-twin.spec.ts', function () { return output.value; }));

    function render() {
      clear(report);
      if (!state.take) { output.value = 'Load a demonstration first.'; return; }
      state.result = compileAccessibilityTwin(state.take, { maxTabs: Number(maxTabs.value) || 30, baseURL: base.value });
      output.value = state.result.code;
      var good = el('section', 'card stack');
      good.append(el('strong', 'good', state.result.plan.actions.length + ' action(s) converted'));
      good.append(el('span', 'muted', 'Activation uses Enter for clicks and Space for checks. Filling occurs only after focus is confirmed.'));
      var risky = el('section', 'card stack');
      if (state.result.plan.unreachable.length) {
        risky.append(el('strong', 'bad', state.result.plan.unreachable.length + ' target(s) unreachable by construction'));
        state.result.plan.unreachable.forEach(function (item) { risky.append(el('span', 'warn', item.label + ': ' + item.reason)); });
      } else {
        risky.append(el('strong', 'warn', 'Runtime reachability still unknown'));
        risky.append(el('span', 'muted', 'The generated test reports controls that cannot be focused within the bound. Treat those as actionable accessibility or selector issues.'));
      }
      report.append(good, risky);
    }

    root.append(intro, loader.node, grid, actions, report, output);
    if (state.take) render();
  }

  var engine = {
    escapeHtml: escapeHtml,
    safeScriptJson: safeScriptJson,
    boundObjectsForSerialization: boundObjectsForSerialization,
    normalizeTake: normalizeTake,
    sampleTake: sampleTake,
    takeOrigin: takeOrigin,
    cleanBaseUrl: cleanBaseUrl,
    sturdyCssFallback: sturdyCssFallback,
    compilePlaywright: compilePlaywright,
    inferValues: inferValues,
    fieldsFromTake: fieldsFromTake,
    buildVariantMatrix: buildVariantMatrix,
    compileVariantPack: compileVariantPack,
    compileDifferentialReplay: compileDifferentialReplay,
    splitChunks: splitChunks,
    ddmin: ddmin,
    makeMinimizedTake: makeMinimizedTake,
    accessibilityPlan: accessibilityPlan,
    compileAccessibilityTwin: compileAccessibilityTwin,
    renderTakeHtml: renderTakeHtml,
    parsePastedTake: parsePastedTake
  };

  var suite = {
    id: 'proofcode',
    title: 'ProofCode development artifacts',
    tools: [
      { id: 'proofcode-1', title: 'Playwright compiler', description: 'Compile a demonstration into a runnable Playwright spec with explicit fixtures.', mount: mountCompiler },
      { id: 'proofcode-2', title: 'Variant matrix', description: 'Generate constrained boundary-data combinations and an executable regression pack.', mount: mountVariants },
      { id: 'proofcode-3', title: 'Differential replay', description: 'Compile a two-version replay that reports semantic checkpoint differences.', mount: mountDifferential },
      { id: 'proofcode-4', title: 'Repro minimizer', description: 'Interactively delta-debug a reproduction using pass, fail, and invalid feedback.', mount: mountMinimizer },
      { id: 'proofcode-5', title: 'Accessibility twin', description: 'Generate a bounded keyboard-only Playwright scenario and reachability report.', mount: mountAccessibility }
    ],
    engine: engine
  };

  if (typeof window !== 'undefined' && window.McLab && typeof window.McLab.register === 'function') {
    window.McLab.register(suite);
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = engine;
})();
