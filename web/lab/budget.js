(function () {
  'use strict';

  var MAX_CHARS = 240000;
  var MAX_MESSAGES = 500;
  var MAX_PARAGRAPHS = 700;
  var FORMAT_OVERHEAD_TOKENS = 5;

  function isFiniteNumber(value) {
    return typeof value === 'number' && isFinite(value);
  }

  function clampInt(value, min, max, fallback) {
    var n = Math.floor(Number(value));
    if (!isFinite(n)) return fallback;
    if (n < min) return min;
    if (n > max) return max;
    return n;
  }

  function assertPositiveBudget(value, name) {
    var n = Number(value);
    if (!isFinite(n) || n <= 0) throw new RangeError(name + ' must be a positive finite number');
    return Math.floor(n);
  }

  function asArrayMessages(messages) {
    if (!Array.isArray(messages)) throw new TypeError('messages must be an array');
    var output = [];
    var remainingChars = MAX_CHARS;
    var limit = Math.min(messages.length, MAX_MESSAGES);
    for (var index = 0; index < limit && remainingChars > 0; index += 1) {
      var message = messages[index];
      if (!message || typeof message !== 'object') throw new TypeError('message ' + index + ' must be an object');
      var text = typeof message.text === 'string' ? message.text.slice(0, Math.min(20000, remainingChars)) : '';
      remainingChars -= text.length;
      output.push({
        role: typeof message.role === 'string' && message.role ? message.role : 'unknown',
        text: text,
        index: index
      });
    }
    return output;
  }

  function estimateTokens(text) {
    if (typeof text !== 'string') return 0;
    if (!text) return 0;
    var asciiish = 0;
    var other = 0;
    for (var i = 0; i < text.length; i += 1) {
      if (text.charCodeAt(i) < 128) asciiish += 1;
      else other += 1;
    }
    return Math.max(1, Math.ceil(asciiish / 4) + other);
  }

  function estimateJsonTokens(value) {
    var seen = [];
    var nodes = 0;
    function walk(item, depth) {
      if (item == null) return 1;
      var type = typeof item;
      if (type === 'string') return estimateTokens(item.slice(0, 5000));
      if (type === 'number' || type === 'boolean') return 2;
      if (type !== 'object') return 2;
      if (seen.indexOf(item) >= 0) return 2;
      if (depth > 6 || nodes >= 250) return 3;
      seen.push(item);
      nodes += 1;
      var total = 4;
      if (Array.isArray(item)) {
        for (var i = 0; i < Math.min(item.length, 100); i += 1) total += walk(item[i], depth + 1);
        if (item.length > 100) total += 8;
        return total;
      }
      var keys = Object.keys(item).slice(0, 60);
      for (var ki = 0; ki < keys.length; ki += 1) {
        total += estimateTokens(keys[ki]) + walk(item[keys[ki]], depth + 1);
      }
      if (Object.keys(item).length > keys.length) total += 8;
      return total;
    }
    return walk(value, 0);
  }

  function estimateEventTokens(events) {
    if (!Array.isArray(events)) throw new TypeError('events must be an array');
    return events.slice(0, 200).reduce(function (sum, event) {
      return sum + estimateJsonTokens(event) + FORMAT_OVERHEAD_TOKENS;
    }, 0);
  }

  var STOP_WORDS = {};
  ('the and for with that this from are was were will would should could have has had not you your our their its into about when where which then than them they use used using can cannot must never always file code function return error fix change make sure'.split(' ')).forEach(function (word) {
    STOP_WORDS[word] = true;
  });

  function keywordSet(text) {
    var result = {};
    if (typeof text !== 'string') return result;
    var words = text.toLowerCase().match(/[a-z0-9_./-]{3,}/g) || [];
    words.slice(0, 2500).forEach(function (word) {
      var cleaned = word.replace(/^[-./]+|[-./]+$/g, '');
      if (cleaned.length >= 3 && !STOP_WORDS[cleaned]) result[cleaned] = true;
    });
    return result;
  }

  function overlapCount(a, b) {
    var count = 0;
    Object.keys(a).forEach(function (key) {
      if (b[key]) count += 1;
    });
    return count;
  }

  function clipText(text, maxChars) {
    var source = typeof text === 'string' ? text : '';
    var cap = clampInt(maxChars, 1, MAX_CHARS, MAX_CHARS);
    if (source.length <= cap) return { text: source, truncated: false };
    return { text: source.slice(0, cap), truncated: true };
  }

  function normalizeWhitespace(text) {
    return String(text || '').replace(/\s+/g, ' ').trim();
  }

  function messageScores(messages, queryText, priorities) {
    var queryKeys = keywordSet(queryText || '');
    var querySize = Math.max(1, Object.keys(queryKeys).length);
    var total = Math.max(1, messages.length);
    return messages.map(function (message, position) {
      var keys = keywordSet(message.text);
      var relevance = overlapCount(keys, queryKeys) / Math.sqrt(querySize);
      var recency = total === 1 ? 1 : position / (total - 1);
      var roleWeight = message.role === 'system' ? 1.2 : message.role === 'user' ? 1.0 : message.role === 'assistant' ? 0.9 : 0.7;
      var manual = priorities && isFiniteNumber(Number(priorities[position])) ? Number(priorities[position]) : 0;
      var lengthPenalty = Math.min(1.2, estimateTokens(message.text) / 5000);
      return {
        index: position,
        score: relevance * 2.5 + recency * 1.4 + roleWeight + manual - lengthPenalty,
        relevance: relevance,
        recency: recency,
        manual: manual
      };
    });
  }

  function packMessages(messagesInput, options) {
    var messages = asArrayMessages(messagesInput);
    var opts = options || {};
    var budget = assertPositiveBudget(opts.budgetTokens == null ? 4000 : opts.budgetTokens, 'budgetTokens');
    var pins = {};
    var exclusions = {};
    var priorities = opts.priorities || {};
    (opts.pins || []).forEach(function (index) { pins[index] = true; });
    (opts.exclusions || []).forEach(function (index) { exclusions[index] = true; });

    if (!messages.length) {
      return { selected: [], omitted: [], tokenCount: 0, budgetTokens: budget, handoff: '', warnings: ['No messages were supplied.'], error: 'Nothing to pack.' };
    }

    var scores = messageScores(messages, opts.query || '', priorities);
    var items = messages.map(function (message, index) {
      var tokenCount = estimateTokens(message.text) + FORMAT_OVERHEAD_TOKENS;
      return {
        index: index,
        role: message.role,
        text: message.text,
        tokenCount: tokenCount,
        pinned: !!pins[index],
        excluded: !!exclusions[index],
        priority: isFiniteNumber(Number(priorities[index])) ? Number(priorities[index]) : 0,
        score: scores[index].score,
        relevance: scores[index].relevance
      };
    });

    var candidates = [];
    var omitted = [];
    items.forEach(function (item) {
      if (item.excluded) {
        var copy = shallowCopy(item);
        copy.reason = 'excluded';
        omitted.push(copy);
      } else {
        candidates.push(item);
      }
    });

    var mandatory = candidates.filter(function (item) { return item.pinned; }).sort(function (a, b) { return a.index - b.index; });
    var mandatoryTokens = mandatory.reduce(function (sum, item) { return sum + item.tokenCount; }, 0);
    if (mandatoryTokens > budget) {
      return {
        selected: [],
        omitted: items.map(function (item) { var copy = shallowCopy(item); copy.reason = item.excluded ? 'excluded' : 'unpacked'; return copy; }),
        tokenCount: 0,
        budgetTokens: budget,
        mandatoryTokens: mandatoryTokens,
        handoff: '',
        warnings: [],
        error: 'Pinned messages need ' + mandatoryTokens + ' estimated tokens, exceeding the ' + budget + ' token budget.'
      };
    }

    var available = budget - mandatoryTokens;
    var chosen = mandatory.slice();
    var chosenIds = {};
    mandatory.forEach(function (item) { chosenIds[item.index] = true; });
    var ranked = candidates.filter(function (item) { return !item.pinned; }).sort(function (a, b) {
      if (b.score !== a.score) return b.score - a.score;
      return a.index - b.index;
    });
    ranked.forEach(function (item) {
      if (item.tokenCount <= available) {
        chosen.push(item);
        chosenIds[item.index] = true;
        available -= item.tokenCount;
      }
    });
    candidates.forEach(function (item) {
      if (!chosenIds[item.index]) {
        var copy = shallowCopy(item);
        copy.reason = 'budget';
        omitted.push(copy);
      }
    });
    chosen.sort(function (a, b) { return a.index - b.index; });
    omitted.sort(function (a, b) { return a.index - b.index; });
    var tokenCount = chosen.reduce(function (sum, item) { return sum + item.tokenCount; }, 0);
    var handoff = formatMessagePack(chosen);
    return {
      selected: chosen,
      omitted: omitted,
      tokenCount: tokenCount,
      budgetTokens: budget,
      handoff: handoff,
      warnings: tokenCount === 0 ? ['No message fit the budget.'] : [],
      error: null
    };
  }

  function shallowCopy(item) {
    var copy = {};
    Object.keys(item).forEach(function (key) { copy[key] = item[key]; });
    return copy;
  }

  function formatMessagePack(selected) {
    if (!Array.isArray(selected) || !selected.length) return '';
    var lines = ['# Packed chat context', ''];
    selected.forEach(function (item) {
      lines.push('## [' + item.index + '] ' + item.role + ' (~' + item.tokenCount + ' tokens)');
      lines.push(item.text.trim());
      lines.push('');
    });
    return lines.join('\n').trim() + '\n';
  }

  function normalizeParagraph(text) {
    return String(text || '')
      .toLowerCase()
      .replace(/^\s*(?:[-*•]|\d+[.)])\s+/, '')
      .replace(/[“”]/g, '"')
      .replace(/[‘’]/g, "'")
      .replace(/[^\p{L}\p{N}_./-]+/gu, ' ')
      .replace(/\s+/g, ' ')
      .trim();
  }

  function extractParagraphs(input) {
    var messages;
    if (typeof input === 'string') {
      messages = [{ role: 'text', text: input, index: 0 }];
    } else {
      messages = asArrayMessages(input);
    }
    var paragraphs = [];
    var id = 0;
    for (var mi = 0; mi < messages.length; mi += 1) {
      var message = messages[mi];
      var parts = String(message.text || '').split(/\n[ \t]*\n/);
      if (parts.length === 1 && parts[0].split('\n').length > 1 && parts[0].length < 12000) {
        var lines = parts[0].split('\n');
        var allSmall = true;
        for (var li = 0; li < lines.length; li += 1) {
          if (lines[li].length > 1000) allSmall = false;
        }
        if (allSmall) parts = lines;
      }
      var offset = 0;
      for (var pi = 0; pi < parts.length; pi += 1) {
        var raw = parts[pi];
        var start = message.text.indexOf(raw, offset);
        if (start < 0) start = offset;
        offset = start + raw.length;
        var text = raw.trim();
        if (text) {
          if (paragraphs.length >= MAX_PARAGRAPHS) {
            return { paragraphs: paragraphs, truncated: true, messageCount: messages.length };
          }
          var clipped = clipText(text, 5000);
          paragraphs.push({
            id: id,
            messageIndex: mi,
            paragraphIndex: pi,
            role: message.role,
            text: clipped.text,
            startOffset: start,
            endOffset: start + clipped.text.length,
            normalized: normalizeParagraph(clipped.text),
            tokenCount: estimateTokens(clipped.text),
            truncated: clipped.truncated
          });
          id += 1;
        }
      }
    }
    return { paragraphs: paragraphs, truncated: false, messageCount: messages.length };
  }

  function hashString(text) {
    var h = 2166136261;
    for (var i = 0; i < text.length; i += 1) {
      h ^= text.charCodeAt(i);
      h = (h * 16777619) >>> 0;
    }
    return h >>> 0;
  }

  function shinglesFor(text) {
    var words = normalizeParagraph(text).split(' ').filter(Boolean).slice(0, 320);
    var shingles = {};
    if (words.length < 4) {
      words.forEach(function (word) { shingles['w:' + word] = true; });
      return { shingles: shingles, wordCount: words.length };
    }
    var step = words.length > 180 ? 2 : 1;
    for (var i = 0; i + 2 < words.length; i += step) {
      shingles[words[i] + ' ' + words[i + 1] + ' ' + words[i + 2]] = true;
    }
    return { shingles: shingles, wordCount: words.length };
  }

  function jaccardKeys(a, b) {
    var small = Object.keys(a).length <= Object.keys(b).length ? a : b;
    var large = small === a ? b : a;
    var intersection = 0;
    Object.keys(small).forEach(function (key) {
      if (large[key]) intersection += 1;
    });
    var union = Object.keys(a).length + Object.keys(b).length - intersection;
    return union ? intersection / union : 0;
  }

  function occurrenceView(paragraph) {
    return {
      id: paragraph.id,
      messageIndex: paragraph.messageIndex,
      paragraphIndex: paragraph.paragraphIndex,
      role: paragraph.role,
      startOffset: paragraph.startOffset,
      endOffset: paragraph.endOffset,
      tokenCount: paragraph.tokenCount,
      preview: normalizeWhitespace(paragraph.text).slice(0, 180),
      text: paragraph.text
    };
  }

  function findDuplicateParagraphs(input, options) {
    var opts = options || {};
    var threshold = Number(opts.threshold == null ? 0.72 : opts.threshold);
    if (!isFinite(threshold) || threshold <= 0 || threshold > 1) throw new RangeError('threshold must be greater than 0 and at most 1');
    var extracted = extractParagraphs(input);
    var paragraphs = extracted.paragraphs;
    var exactByKey = {};
    var signatures = [];
    paragraphs.forEach(function (paragraph) {
      if (paragraph.normalized.length < 25) return;
      if (!exactByKey[paragraph.normalized]) exactByKey[paragraph.normalized] = [];
      exactByKey[paragraph.normalized].push(paragraph);
      var sh = shinglesFor(paragraph.text);
      var keys = Object.keys(sh.shingles);
      if (!keys.length) return;
      var hashes = keys.map(hashString).sort(function (a, b) { return a - b; });
      paragraph._shingles = sh.shingles;
      signatures.push({
        paragraph: paragraph,
        sigs: [hashes[0], hashes[Math.floor(hashes.length / 2)], hashes[hashes.length - 1]]
      });
    });

    var exactGroups = [];
    Object.keys(exactByKey).forEach(function (key) {
      var list = exactByKey[key];
      if (list.length > 1) {
        exactGroups.push({
          id: 'exact-' + exactGroups.length,
          kind: 'exact',
          similarity: 1,
          occurrenceCount: list.length,
          occurrences: list.map(occurrenceView)
        });
      }
    });

    var candidatePairs = {};
    var buckets = {};
    signatures.forEach(function (entry) {
      entry.sigs.forEach(function (sig, sigIndex) {
        var key = sigIndex + ':' + sig;
        if (!buckets[key]) buckets[key] = [];
        buckets[key].push(entry);
      });
    });
    Object.keys(buckets).forEach(function (key) {
      var bucket = buckets[key].slice(0, 60);
      for (var i = 0; i < bucket.length; i += 1) {
        for (var j = i + 1; j < bucket.length; j += 1) {
          var a = bucket[i].paragraph;
          var b = bucket[j].paragraph;
          if (a.id === b.id) continue;
          var pairKey = a.id < b.id ? a.id + ':' + b.id : b.id + ':' + a.id;
          candidatePairs[pairKey] = [a, b];
        }
      }
    });

    var nearPairs = [];
    Object.keys(candidatePairs).slice(0, 12000).forEach(function (pairKey) {
      var pair = candidatePairs[pairKey];
      var a = pair[0];
      var b = pair[1];
      if (a.normalized === b.normalized) return;
      var similarity = jaccardKeys(a._shingles || {}, b._shingles || {});
      if (similarity >= threshold) {
        nearPairs.push({
          id: 'near-' + nearPairs.length,
          kind: 'near',
          similarity: Math.round(similarity * 1000) / 1000,
          occurrenceCount: 2,
          occurrences: [occurrenceView(a), occurrenceView(b)]
        });
      }
    });
    nearPairs.sort(function (a, b) { return b.similarity - a.similarity; });
    exactGroups.sort(function (a, b) { return b.occurrenceCount - a.occurrenceCount || a.occurrences[0].id - b.occurrences[0].id; });
    var warnings = [];
    if (extracted.truncated) warnings.push('Input was capped at ' + MAX_PARAGRAPHS + ' paragraphs; later paragraphs were not compared.');
    if (Object.keys(candidatePairs).length > 12000) warnings.push('Near-duplicate comparison was capped in a very repetitive input.');
    return {
      paragraphCount: paragraphs.length,
      exactGroups: exactGroups,
      nearPairs: nearPairs.slice(0, 200),
      warnings: warnings,
      truncated: extracted.truncated
    };
  }

  function chooseDuplicateRemovals(duplicateInfo, strategy, explicitIds) {
    if (!duplicateInfo || typeof duplicateInfo !== 'object') throw new TypeError('duplicateInfo must be an object');
    var remove = {};
    if (Array.isArray(explicitIds)) {
      explicitIds.forEach(function (id) { remove[String(id)] = true; });
      return remove;
    }
    var mode = strategy || 'keep-first';
    if (mode !== 'keep-first' && mode !== 'keep-last' && mode !== 'none') throw new RangeError('strategy must be keep-first, keep-last, or none');
    if (mode === 'none') return remove;
    (duplicateInfo.exactGroups || []).forEach(function (group) {
      var occurrences = (group.occurrences || []).slice().sort(function (a, b) { return a.id - b.id; });
      var keeper = mode === 'keep-first' ? occurrences[0] : occurrences[occurrences.length - 1];
      occurrences.forEach(function (occurrence) {
        if (!keeper || occurrence.id !== keeper.id) remove[String(occurrence.id)] = true;
      });
    });
    (duplicateInfo.nearPairs || []).forEach(function (pair) {
      var occurrences = (pair.occurrences || []).slice().sort(function (a, b) { return a.id - b.id; });
      if (occurrences.length === 2) {
        var removal = mode === 'keep-first' ? occurrences[1] : occurrences[0];
        remove[String(removal.id)] = true;
      }
    });
    return remove;
  }

  function deduplicateToHandoff(input, duplicateInfo, options) {
    var opts = options || {};
    var extracted = extractParagraphs(input);
    var removals = chooseDuplicateRemovals(duplicateInfo || { exactGroups: [], nearPairs: [] }, opts.strategy || 'keep-first', opts.removeIds);
    var messages = typeof input === 'string' ? [{ role: 'text', text: input, index: 0 }] : asArrayMessages(input);
    var byMessage = [];
    var removedCount = 0;
    var removedTokens = 0;
    extracted.paragraphs.forEach(function (paragraph) {
      if (!byMessage[paragraph.messageIndex]) byMessage[paragraph.messageIndex] = [];
      var remove = !!removals[String(paragraph.id)];
      if (remove) {
        removedCount += 1;
        removedTokens += paragraph.tokenCount;
      }
      byMessage[paragraph.messageIndex].push({ paragraph: paragraph, remove: remove });
    });
    var lines = ['# Deduplicated handoff', ''];
    var includedMessages = 0;
    messages.forEach(function (message, index) {
      var entries = byMessage[index] || [];
      var kept = entries.filter(function (entry) { return !entry.remove; });
      if (!kept.length) return;
      includedMessages += 1;
      lines.push('## [' + index + '] ' + message.role);
      kept.forEach(function (entry) {
        lines.push(entry.paragraph.text.trim());
        lines.push('');
      });
    });
    if (!includedMessages) lines.push('No content remains after the selected removals.');
    return {
      handoff: lines.join('\n').trim() + '\n',
      removedCount: removedCount,
      removedTokens: removedTokens,
      removalIds: Object.keys(removals).map(function (id) { return Number(id); }).sort(function (a, b) { return a - b; }),
      warnings: extracted.truncated ? ['Input was capped before deduplication.'] : []
    };
  }

  function profileReserve(model, profile) {
    var context = Math.max(1, Math.floor(Number(model && model.context) || 0));
    var maxTokens = Math.max(0, Math.floor(Number(model && model.max_tokens) || 0));
    var standardCap = maxTokens || 4096;
    var desired;
    if (profile === 'concise') desired = Math.min(1024, standardCap);
    else if (profile === 'extended') desired = maxTokens || Math.min(8192, Math.floor(context * 0.25));
    else desired = Math.min(4096, standardCap);
    return Math.max(128, Math.min(Math.floor(context * 0.8), desired));
  }

  function normalizeUsage(usage) {
    if (!usage || typeof usage !== 'object') throw new TypeError('usage must be an object');
    var chat = Number(usage.chatTokens || 0);
    var draft = Number(usage.draftTokens || 0);
    var events = Number(usage.eventTokens || 0);
    var overhead = Number(usage.overheadTokens == null ? 300 : usage.overheadTokens);
    if (!isFinite(chat) || chat < 0 || !isFinite(draft) || draft < 0 || !isFinite(events) || events < 0 || !isFinite(overhead) || overhead < 0) {
      throw new RangeError('usage token counts must be non-negative finite numbers');
    }
    return { chatTokens: Math.floor(chat), draftTokens: Math.floor(draft), eventTokens: Math.floor(events), overheadTokens: Math.floor(overhead) };
  }

  function planCapacity(modelsInput, usageInput, options) {
    if (!Array.isArray(modelsInput)) throw new TypeError('models must be an array');
    var usage = normalizeUsage(usageInput || {});
    var opts = options || {};
    var profile = opts.profile || 'standard';
    if (['concise', 'standard', 'extended'].indexOf(profile) < 0) throw new RangeError('profile must be concise, standard, or extended');
    var additional = Number(opts.additionalTokens || 0);
    var required = Number(opts.requiredTokens || 0);
    if (!isFinite(additional) || additional < 0 || !isFinite(required) || required < 0) throw new RangeError('additionalTokens and requiredTokens must be non-negative finite numbers');
    var baseUsed = usage.chatTokens + usage.draftTokens + usage.eventTokens + usage.overheadTokens + Math.floor(additional);
    var warnings = [];
    var rows = modelsInput.slice(0, 80).map(function (model, index) {
      if (!model || typeof model !== 'object') {
        warnings.push('Model entry ' + index + ' was ignored because it is not an object.');
        return null;
      }
      var originalContext = Math.floor(Number(model.context));
      if (!isFinite(originalContext) || originalContext <= 0) {
        warnings.push((model.name || model.id || 'Model ' + index) + ' was ignored because its context is invalid.');
        return null;
      }
      var overrideContext = opts.contextOverrides && Number(opts.contextOverrides[model.id]);
      var context = isFinite(overrideContext) && overrideContext > 0 ? Math.floor(overrideContext) : originalContext;
      var overrideReserve = opts.reserveOverrides && Number(opts.reserveOverrides[model.id]);
      var reserve = isFinite(overrideReserve) && overrideReserve >= 0 ? Math.floor(overrideReserve) : profileReserve(model, profile);
      reserve = Math.min(reserve, context);
      var free = context - baseUsed - reserve;
      var usableForOutput = Math.max(0, Math.min(reserve, free + reserve));
      var fit = free >= Math.floor(required);
      var utilization = context > 0 ? Math.min(999, Math.round(((baseUsed + reserve) / context) * 1000) / 10) : 0;
      return {
        id: typeof model.id === 'string' ? model.id : 'model-' + index,
        name: model.name || model.model || model.id || 'Model ' + index,
        model: model.model || '',
        selected: !!model.selected,
        context: context,
        originalContext: originalContext,
        reserveOutput: reserve,
        usedTokens: baseUsed,
        freeTokens: free,
        requiredTokens: Math.floor(required),
        fit: fit,
        utilizationPercent: utilization,
        usableForOutput: usableForOutput,
        headroomAfterRequired: free - Math.floor(required),
        overridden: context !== originalContext || (isFinite(overrideReserve) && overrideReserve >= 0)
      };
    }).filter(Boolean);
    rows.sort(function (a, b) {
      if (a.fit !== b.fit) return a.fit ? -1 : 1;
      if (b.headroomAfterRequired !== a.headroomAfterRequired) return b.headroomAfterRequired - a.headroomAfterRequired;
      if (a.selected !== b.selected) return a.selected ? -1 : 1;
      return a.name.localeCompare(b.name);
    });
    return {
      usage: {
        chatTokens: usage.chatTokens,
        draftTokens: usage.draftTokens,
        eventTokens: usage.eventTokens,
        overheadTokens: usage.overheadTokens,
        additionalTokens: Math.floor(additional),
        totalInputTokens: baseUsed,
        requiredTokens: Math.floor(required)
      },
      profile: profile,
      models: rows,
      bestFit: rows.length && rows[0].fit ? rows[0] : null,
      warnings: warnings
    };
  }

  function formatCapacityPlan(plan) {
    if (!plan || typeof plan !== 'object') return '';
    var lines = ['# Model capacity plan', ''];
    lines.push('Input need: ~' + plan.usage.totalInputTokens + ' tokens (chat ' + plan.usage.chatTokens + ', draft ' + plan.usage.draftTokens + ', events ' + plan.usage.eventTokens + ', overhead ' + plan.usage.overheadTokens + ', what-if ' + plan.usage.additionalTokens + ').');
    lines.push('Required slack after output reserve: ' + plan.usage.requiredTokens + ' tokens. Reserve profile: ' + plan.profile + '.');
    lines.push('');
    plan.models.forEach(function (row, index) {
      lines.push((index + 1) + '. ' + row.name + ' — ' + (row.fit ? 'fits' : 'does not fit') + '; free ' + row.freeTokens + ' tokens after ~' + row.reserveOutput + ' output reserve (' + row.utilizationPercent + '% committed).');
    });
    if (plan.bestFit) lines.push('', 'Best fit: ' + plan.bestFit.name + '.');
    else lines.push('', 'No listed model fits; reduce context, lower reserve, or choose a larger-context model.');
    return lines.join('\n');
  }

  function lineLooksLikeCodeStart(line) {
    return /^\s*(?:export\s+)?(?:async\s+)?(?:function|class|interface|type|enum|const|let|var|def |public\s+|private\s+|protected\s+|static\s+|fn\s+|struct\s+|impl\s+|package\s+|import\s+|from\s+)/.test(line);
  }

  function updateHeadingStack(stack, line) {
    var match = /^(#{1,6})\s+(.+?)\s*#*\s*$/.exec(line);
    if (!match) return null;
    var level = match[1].length;
    var title = match[2].trim();
    while (stack.length && stack[stack.length - 1].level >= level) stack.pop();
    stack.push({ level: level, title: title });
    return stack.map(function (entry) { return entry.title; }).join(' / ');
  }

  function codeCrumb(line) {
    var match = /^\s*(?:export\s+)?(?:async\s+)?(?:function\s+([A-Za-z_$][\w$]*)|class\s+([A-Za-z_$][\w$]*)|def\s+([A-Za-z_]\w*)|fn\s+([A-Za-z_]\w*)|(?:const|let|var)\s+([A-Za-z_$][\w$]*))/.exec(line);
    if (!match) return '';
    for (var i = 1; i < match.length; i += 1) if (match[i]) return match[i];
    return '';
  }

  function splitLongTextLines(text, maxLineTokens) {
    var rawLines = String(text).split('\n');
    var lines = [];
    var cap = Math.max(32, Math.floor(maxLineTokens));
    rawLines.forEach(function (line, lineIndex) {
      var lineNo = lineIndex + 1;
      if (estimateTokens(line) <= cap) {
        lines.push({ text: line, lineNo: lineNo });
        return;
      }
      var pos = 0;
      while (pos < line.length) {
        var low = 1;
        var high = Math.min(line.length - pos, cap * 4 + 8);
        var best = 1;
        while (low <= high) {
          var mid = Math.floor((low + high) / 2);
          if (estimateTokens(line.slice(pos, pos + mid)) <= cap) {
            best = mid;
            low = mid + 1;
          } else {
            high = mid - 1;
          }
        }
        lines.push({ text: line.slice(pos, pos + best), lineNo: lineNo, continuation: pos > 0 });
        pos += best;
      }
    });
    return lines;
  }

  function buildSemanticSegments(source, budgetTokens) {
    var lines = splitLongTextLines(source, Math.max(48, budgetTokens - 32));
    var segments = [];
    var current = [];
    var currentStart = 1;
    var stack = [];
    var currentCrumb = '';
    var inFence = false;

    function closeSegment(endLine) {
      if (!current.length) return;
      var text = current.join('\n');
      segments.push({
        startLine: currentStart,
        endLine: endLine,
        text: text,
        tokenCount: estimateTokens(text),
        breadcrumb: currentCrumb
      });
      current = [];
    }

    for (var i = 0; i < lines.length; i += 1) {
      var line = lines[i].text;
      var lineNo = lines[i].lineNo;
      var trimmed = line.trim();
      var isHeading = /^#{1,6}\s+/.test(trimmed);
      var isFence = /^```/.test(trimmed);
      var boundary = false;
      if (isHeading || isFence) boundary = true;
      else if (!trimmed) boundary = true;
      else if (!inFence && lineLooksLikeCodeStart(line)) boundary = true;
      if ((boundary || lines[i].continuation) && current.length) closeSegment(lines[i-1].lineNo);
      if (!current.length) currentStart = lineNo;
      if (!inFence && isHeading) {
        var crumb = updateHeadingStack(stack, line);
        if (crumb) currentCrumb = crumb;
      } else if (!inFence && lineLooksLikeCodeStart(line)) {
        var name = codeCrumb(line);
        currentCrumb = currentCrumb ? currentCrumb + ' / ' + (name || 'code') : (name || 'code');
      }
      if (isFence) inFence = !inFence;
      current.push(line);
      if (!trimmed) closeSegment(lineNo);
    }
    closeSegment(lines.at(-1).lineNo);

    var sized = [];
    segments.forEach(function (segment) {
      if (segment.tokenCount <= Math.max(64, budgetTokens - 32)) {
        sized.push(segment);
        return;
      }
      var partLines = segment.text.split('\n');
      var part = [];
      var tokens = 0;
      var start = segment.startLine;
      for (var i = 0; i < partLines.length; i += 1) {
        var lineTokens = estimateTokens(partLines[i]) + 1;
        if (part.length && tokens + lineTokens > Math.max(64, budgetTokens - 32)) {
          var text = part.join('\n');
          sized.push({ startLine: start, endLine: segment.startLine + i - 1, text: text, tokenCount: estimateTokens(text), breadcrumb: segment.breadcrumb });
          part = [];
          tokens = 0;
          start = segment.startLine + i;
        }
        part.push(partLines[i]);
        tokens += lineTokens;
      }
      if (part.length) {
        var rest = part.join('\n');
        sized.push({ startLine: start, endLine: segment.endLine, text: rest, tokenCount: estimateTokens(rest), breadcrumb: segment.breadcrumb });
      }
    });
    return sized;
  }

  function chunkText(sourceInput, options) {
    if (typeof sourceInput !== 'string') throw new TypeError('source must be a string');
    var opts = options || {};
    var budget = assertPositiveBudget(opts.budgetTokens == null ? 1200 : opts.budgetTokens, 'budgetTokens');
    if (budget < 80) throw new RangeError('budgetTokens must be at least 80 for useful packets');
    var overlap = clampInt(opts.overlapTokens == null ? 80 : opts.overlapTokens, 0, Math.floor(budget / 2), 80);
    var maxChars = clampInt(opts.maxChars == null ? MAX_CHARS : opts.maxChars, 1000, MAX_CHARS, MAX_CHARS);
    var clipped = clipText(sourceInput, maxChars);
    var source = clipped.text;
    if (!source.trim()) {
      return { chunks: [], warnings: ['No source text was supplied.'], truncated: false, totalTokens: 0, budgetTokens: budget, overlapTokens: overlap };
    }
    var reserveOverlap = overlap;
    var segments = buildSemanticSegments(source, budget);
    var chunks = [];
    var currentEntries = [];
    var currentTokens = 0;
    var overlapCarry = [];
    var overlapTokens = 0;
    var startLine = 1;

    function beginChunk() {
      currentEntries = overlapCarry.map(function (entry) {
        return { text: entry.text, line: entry.line, overlap: true, breadcrumb: entry.breadcrumb };
      });
      currentTokens = overlapTokens;
      startLine = currentEntries.length ? currentEntries[0].line : 1;
    }

    function closeChunk() {
      if (!currentEntries.length) return;
      var nonOverlap = currentEntries.filter(function (entry) { return !entry.overlap; });
      if (!nonOverlap.length) {
        currentEntries = [];
        currentTokens = 0;
        return;
      }
      var text = currentEntries.map(function (entry) { return entry.text; }).join('\n');
      var firstContent = nonOverlap[0];
      var lastContent = nonOverlap[nonOverlap.length - 1];
      var segmentCrumb = firstContent.breadcrumb || lastContent.breadcrumb || '';
      var carry = [];
      var carryTokens = 0;
      for (var i = nonOverlap.length - 1; i >= 0 && carry.length < 20; i -= 1) {
        var t = estimateTokens(nonOverlap[i].text) + 1;
        if (carryTokens + t > reserveOverlap) break;
        carry.unshift({ text: nonOverlap[i].text, line: nonOverlap[i].line, breadcrumb: nonOverlap[i].breadcrumb });
        carryTokens += t;
      }
      var leadingOverlap = currentEntries.filter(function (entry) { return entry.overlap; });
      var leadingOverlapTokens = leadingOverlap.reduce(function (sum, entry) { return sum + estimateTokens(entry.text) + 1; }, 0);
      chunks.push({
        index: chunks.length,
        startLine: firstContent.line,
        endLine: lastContent.line,
        text: text,
        tokenCount: estimateTokens(text),
        contentTokenCount: Math.max(0, currentTokens - leadingOverlapTokens),
        overlapTokenCount: leadingOverlapTokens,
        nextOverlapTokenCount: carryTokens,
        breadcrumb: segmentCrumb,
        overlapLines: leadingOverlap.length
      });
      overlapCarry = carry;
      overlapTokens = carryTokens;
      currentEntries = [];
      currentTokens = 0;
    }

    beginChunk();
    for (var si = 0; si < segments.length; si += 1) {
      var segment = segments[si];
      var segmentCost = segment.tokenCount + 1;
      if (!currentEntries.length) beginChunk();
      if (currentTokens + segmentCost > budget && currentEntries.some(function (entry) { return !entry.overlap; })) {
        closeChunk();
        beginChunk();
      }
      if (currentTokens + segmentCost > budget && overlapCarry.length) {
        overlapCarry = [];
        overlapTokens = 0;
        beginChunk();
      }
      var segmentLines = segment.text.split('\n');
      for (var li = 0; li < segmentLines.length; li += 1) {
        currentEntries.push({ text: segmentLines[li], line: segment.startLine + li, overlap: false, breadcrumb: segment.breadcrumb });
      }
      currentTokens += segmentCost;
      if (currentTokens >= budget) closeChunk();
    }
    closeChunk(segments.length ? segments[segments.length - 1].endLine : 1);
    chunks.forEach(function (chunk, index) { chunk.index = index; });
    var warnings = [];
    if (clipped.truncated) warnings.push('Source was capped at ' + maxChars + ' characters; chunk only the relevant portion or raise the cap deliberately.');
    if (!chunks.length) warnings.push('No chunks could be produced under this budget.');
    return {
      chunks: chunks,
      warnings: warnings,
      truncated: clipped.truncated,
      totalTokens: chunks.reduce(function (sum, chunk) { return sum + chunk.tokenCount; }, 0),
      budgetTokens: budget,
      overlapTokens: overlap,
      packetCount: chunks.length
    };
  }

  function formatChunkPacket(chunk, index, total) {
    if (!chunk || typeof chunk !== 'object') return '';
    var crumb = chunk.breadcrumb ? ' — ' + chunk.breadcrumb : '';
    return [
      '# Context packet ' + (index + 1) + ' of ' + total + crumb,
      'Lines ' + chunk.startLine + '-' + chunk.endLine + '; approximately ' + chunk.tokenCount + ' tokens.',
      '',
      chunk.text
    ].join('\n').trim() + '\n';
  }

  function classifyLine(line) {
    var text = line.trim();
    if (!text) return null;
    var filePattern = /(?:^|[\s`'"(])([A-Za-z0-9_./-]+\.(?:js|jsx|ts|tsx|py|rb|go|rs|java|cs|cpp|c|h|hpp|css|scss|html|json|yaml|yml|toml|xml|sql|sh|bat|ps1|md))(?=$|[\s`'"`),:;])/i;
    if (filePattern.test(text)) return 'files';
    if (/\b(?:must|never|always|do not|don't|required|requirement|constraint|should not|shall not|avoid|without|only if|no network|no frameworks)\b/i.test(text)) return 'constraints';
    if (/\b(?:decided|decision|agreed|approved|chosen|we will|we'll|use\s+\S+\s+instead|going with|settled on|final answer)\b/i.test(text)) return 'decisions';
    return null;
  }

  function takeLinesUnderBudget(entries, budget) {
    var cap = assertPositiveBudget(budget, 'layer budget');
    var chosen = [];
    var tokens = 0;
    var omitted = 0;
    entries.forEach(function (entry) {
      var cost = estimateTokens(entry.text) + 4;
      if (tokens + cost <= cap) {
        chosen.push(entry);
        tokens += cost;
      } else {
        omitted += 1;
      }
    });
    return { entries: chosen, tokenCount: tokens, omittedCount: omitted, budgetTokens: cap };
  }

  function distillChat(messagesInput, budgetsInput) {
    var messages = asArrayMessages(messagesInput);
    var budgets = budgetsInput || {};
    var layerBudgets = {
      constraints: budgets.constraints == null ? 700 : budgets.constraints,
      decisions: budgets.decisions == null ? 700 : budgets.decisions,
      files: budgets.files == null ? 500 : budgets.files,
      recent: budgets.recent == null ? 1800 : budgets.recent
    };
    Object.keys(layerBudgets).forEach(function (key) { layerBudgets[key] = assertPositiveBudget(layerBudgets[key], key + ' budget'); });
    var extracted = { constraints: [], decisions: [], files: [] };
    var seenFiles = {};
    var truncatedMessages = 0;
    messages.forEach(function (message, messageIndex) {
      var lines = message.text.split('\n').slice(0, 180);
      if (message.text.split('\n').length > 180) truncatedMessages += 1;
      lines.forEach(function (line, lineIndex) {
        var kind = classifyLine(line);
        if (!kind) return;
        var normalized = normalizeWhitespace(line).slice(0, 500);
        if (!normalized) return;
        if (kind === 'files') {
          var key = normalized.toLowerCase();
          if (seenFiles[key]) return;
          seenFiles[key] = true;
        }
        extracted[kind].push({
          messageIndex: messageIndex,
          lineIndex: lineIndex,
          role: message.role,
          text: normalized,
          recency: messages.length <= 1 ? 1 : messageIndex / (messages.length - 1)
        });
      });
    });
    Object.keys(extracted).forEach(function (kind) {
      extracted[kind].sort(function (a, b) {
        if (a.messageIndex !== b.messageIndex) return a.messageIndex - b.messageIndex;
        return a.lineIndex - b.lineIndex;
      });
    });

    var recentBudget = layerBudgets.recent;
    var recent = [];
    var recentTokens = 0;
    var omittedRecent = 0;
    for (var i = messages.length - 1; i >= 0; i -= 1) {
      var message = messages[i];
      var compact = normalizeWhitespace(message.text).slice(0, 2500);
      if (!compact) continue;
      var cost = estimateTokens(compact) + 10;
      if (recentTokens + cost <= recentBudget || !recent.length) {
        if (recentTokens + cost > recentBudget && !recent.length) {
          var approxChars = Math.max(120, (recentBudget - 10) * 4);
          compact = compact.slice(0, approxChars);
          cost = estimateTokens(compact) + 10;
        }
        recent.unshift({ messageIndex: i, role: message.role, text: compact, tokenCount: cost });
        recentTokens += cost;
      } else {
        omittedRecent += 1;
      }
    }

    var layers = {
      constraints: takeLinesUnderBudget(extracted.constraints, layerBudgets.constraints),
      decisions: takeLinesUnderBudget(extracted.decisions, layerBudgets.decisions),
      files: takeLinesUnderBudget(extracted.files, layerBudgets.files),
      recent: {
        entries: recent,
        tokenCount: recentTokens,
        omittedCount: omittedRecent,
        budgetTokens: recentBudget
      }
    };
    var result = {
      layers: layers,
      budgets: layerBudgets,
      messageCount: messages.length,
      totalTokens: layers.constraints.tokenCount + layers.decisions.tokenCount + layers.files.tokenCount + layers.recent.tokenCount,
      warnings: []
    };
    if (truncatedMessages) result.warnings.push(truncatedMessages + ' very long message(s) had only their first 180 lines classified.');
    if (!messages.length) result.warnings.push('No chat messages were supplied.');
    result.handoff = formatDistillation(result);
    return result;
  }

  function formatDistillation(distillation) {
    if (!distillation || typeof distillation !== 'object') return '';
    var lines = ['# Progressive chat distillation', ''];
    function layer(title, data, formatter) {
      lines.push('## ' + title + ' (~' + data.tokenCount + '/' + data.budgetTokens + ' tokens)');
      if (!data.entries.length) lines.push('- None retained.');
      data.entries.forEach(function (entry) { lines.push(formatter(entry)); });
      if (data.omittedCount) lines.push('- ' + data.omittedCount + ' additional item(s) omitted by this layer budget.');
      lines.push('');
    }
    layer('Constraints', distillation.layers.constraints, function (entry) {
      return '- [m' + entry.messageIndex + ' ' + entry.role + '] ' + entry.text;
    });
    layer('Decisions', distillation.layers.decisions, function (entry) {
      return '- [m' + entry.messageIndex + ' ' + entry.role + '] ' + entry.text;
    });
    layer('File references', distillation.layers.files, function (entry) {
      return '- [m' + entry.messageIndex + ' ' + entry.role + '] ' + entry.text;
    });
    layer('Recent turns', distillation.layers.recent, function (entry) {
      return '- [m' + entry.messageIndex + ' ' + entry.role + '] ' + entry.text;
    });
    if (distillation.warnings.length) {
      lines.push('## Heuristic notes');
      distillation.warnings.forEach(function (warning) { lines.push('- ' + warning); });
    }
    return lines.join('\n').trim() + '\n';
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function makeButton(text, primary) {
    var button = el('button', primary ? 'primary' : '', text);
    button.type = 'button';
    return button;
  }

  function makeLabel(text, control) {
    var label = el('label', 'stack');
    label.append(el('span', 'muted', text));
    label.append(control);
    return label;
  }

  function numberInput(value, min, max) {
    var input = document.createElement('input');
    input.type = 'number';
    input.value = String(value);
    if (min != null) input.min = String(min);
    if (max != null) input.max = String(max);
    return input;
  }

  function textInput(value, placeholder) {
    var input = document.createElement('input');
    input.type = 'text';
    input.value = value || '';
    if (placeholder) input.placeholder = placeholder;
    return input;
  }

  function textarea(value, rows, placeholder) {
    var area = document.createElement('textarea');
    area.rows = rows || 8;
    if (value) area.value = value;
    if (placeholder) area.placeholder = placeholder;
    return area;
  }

  function actionRow() {
    return el('div', 'row');
  }

  function outputArea() {
    var output = textarea('', 10, 'Results will appear here.');
    output.readOnly = true;
    return output;
  }

  function setOutput(area, text) {
    area.value = text || '';
  }

  function saveControlState(ctx, key, controls) {
    if (!ctx || typeof ctx.save !== 'function') return;
    var state = {};
    controls.forEach(function (control) {
      if (!control.name) return;
      state[control.name] = control.type === 'checkbox' ? !!control.checked : control.value;
    });
    ctx.save(key, state);
  }

  function restoreControlState(ctx, key, controls) {
    if (!ctx || typeof ctx.load !== 'function') return;
    var state = ctx.load(key, null);
    if (!state || typeof state !== 'object') return;
    controls.forEach(function (control) {
      if (!control.name || !(control.name in state)) return;
      if (control.type === 'checkbox') control.checked = !!state[control.name];
      else control.value = String(state[control.name]);
    });
  }

  function wireActions(ctx, buttons, getText, filename) {
    buttons.copy.addEventListener('click', function () {
      var text = getText();
      if (!text) return ctx.note('Nothing to copy yet.');
      ctx.copy(text);
      ctx.note('Copied result.');
    });
    buttons.put.addEventListener('click', function () {
      var text = getText();
      if (!text) return ctx.note('Nothing to add yet.');
      ctx.put(text);
      ctx.note('Added result to the composer for review.');
    });
    buttons.download.addEventListener('click', function () {
      var text = getText();
      if (!text) return ctx.note('Nothing to download yet.');
      ctx.download(filename, text);
      ctx.note('Downloaded result.');
    });
  }

  function appendActionButtons(root, ctx, getText, filename) {
    var row = actionRow();
    var copy = makeButton('Copy result');
    var put = makeButton('Review in composer', true);
    var download = makeButton('Download');
    row.append(copy, put, download);
    root.append(row);
    wireActions(ctx, { copy: copy, put: put, download: download }, getText, filename);
  }

  var sampleMessages = [
    { role: 'system', text: 'You are working in McCode². Preserve user constraints exactly and never send content automatically.' },
    { role: 'user', text: 'Build a context budgeting helper.\n\nIt must avoid network calls, must use vanilla JavaScript, and should expose pure logic for tests.' },
    { role: 'assistant', text: 'I inspected src/context.js and src/tokenizer.js. Decision: use a deterministic four-character token estimate and label it approximate.' },
    { role: 'user', text: 'The budget is 4000 tokens. Keep recent implementation details, but omit repetitive status updates.' },
    { role: 'assistant', text: 'Implemented the first pass in src/context.js. The packer preserves original order after ranking candidates by relevance.' },
    { role: 'user', text: 'Do not alter the original transcript. Create a handoff that can be reviewed before use.' }
  ];

  var sampleMarkdown = '# Project guide\n\nThis project uses local-only tooling. The parser must be deterministic and cheap enough for large transcripts.\n\n## Architecture\n\nThe suite exposes pure functions and small DOM adapters.\n\n```js\nfunction estimateTokens(text) {\n  return Math.ceil(text.length / 4);\n}\n```\n\n## Implementation notes\n\nChunking follows headings, fenced code, declarations, and blank-line boundaries. Overlap is repeated only at packet starts.\n\n### Edge cases\n\nOversized units are split by lines. Very large input is capped and the user is warned.\n\nfunction chunkText(source, options) {\n  const budget = options.budgetTokens;\n  return semanticPack(source, budget);\n}\n\nThe output is a navigable packet set, not a summary replacement.\n';

  function mountPacker(root, ctx) {
    var wrap = el('section', 'stack');
    var title = el('h2', '', 'Interactive message packer');
    var intro = el('p', 'muted', 'Rank transcript messages against the current draft, pin essentials, exclude noise, and preserve original order in a bounded handoff. Token counts are estimates.');
    wrap.append(title, intro);

    var controls = el('div', 'row');
    var budgetInput = numberInput(4000, 100, 200000);
    budgetInput.name = 'budget';
    var queryInput = textInput(ctx.draft || '', 'Relevance query; defaults to current draft');
    queryInput.name = 'query';
    controls.append(makeLabel('Token budget', budgetInput), makeLabel('Relevance query', queryInput));
    wrap.append(controls);
    restoreControlState(ctx, 'packer-controls', [budgetInput, queryInput]);

    var list = el('div', 'grid');
    wrap.append(list);
    var output = outputArea();
    var status = el('p', 'muted', 'Adjust rows, then pack.');
    var resultText = '';
    var rows = [];

    function chatMessages() {
      return (ctx.chat && Array.isArray(ctx.chat.messages) ? ctx.chat.messages : []).map(function (message) {
        return { role: message.role || 'unknown', text: message.text || '' };
      });
    }
    var messages = chatMessages();

    function stateFromRows() {
      var pins = [];
      var exclusions = [];
      var priorities = {};
      rows.forEach(function (row) {
        if (row.pin.checked) pins.push(row.index);
        if (row.exclude.checked) exclusions.push(row.index);
        priorities[row.index] = Number(row.priority.value);
      });
      return {
        budgetTokens: Number(budgetInput.value),
        query: queryInput.value,
        pins: pins,
        exclusions: exclusions,
        priorities: priorities
      };
    }

    function renderRows() {
      list.textContent = '';
      rows = [];
      if (!messages.length) {
        list.append(el('p', 'warn', 'No chat messages are available. Use the sample to try the packer.'));
        return;
      }
      messages.forEach(function (message, index) {
        var card = el('article', 'card stack');
        var head = el('div', 'row');
        head.append(el('strong', '', '[' + index + '] ' + message.role), el('span', 'muted', '~' + estimateTokens(message.text || '') + ' tokens'));
        var preview = el('p', '', normalizeWhitespace(message.text || '').slice(0, 240) || '(empty)');
        var pin = document.createElement('input');
        pin.type = 'checkbox';
        var exclude = document.createElement('input');
        exclude.type = 'checkbox';
        var priority = document.createElement('select');
        [
          ['-2', 'low priority'],
          ['0', 'normal'],
          ['2', 'high priority']
        ].forEach(function (pair) {
          var option = document.createElement('option');
          option.value = pair[0];
          option.textContent = pair[1];
          priority.append(option);
        });
        var rowControls = el('div', 'row');
        rowControls.append(makeLabel('Pin', pin), makeLabel('Exclude', exclude), makeLabel('Priority', priority));
        card.append(head, preview, rowControls);
        list.append(card);
        rows.push({ index: index, pin: pin, exclude: exclude, priority: priority });
      });
    }

    function runPack() {
      try {
        saveControlState(ctx, 'packer-controls', [budgetInput, queryInput]);
        var result = packMessages(messages, stateFromRows());
        resultText = result.handoff;
        setOutput(output, result.handoff || result.error || 'No messages selected.');
        status.className = result.error ? 'bad' : result.omitted.length ? 'warn' : 'good';
        status.textContent = result.error || ('Selected ' + result.selected.length + ' of ' + messages.length + ' messages, ~' + result.tokenCount + '/' + result.budgetTokens + ' tokens; ' + result.omitted.length + ' omitted.');
      } catch (error) {
        status.className = 'bad';
        status.textContent = error.message;
      }
    }

    var actions = actionRow();
    var pack = makeButton('Pack messages', true);
    var sample = makeButton('Load sample rows');
    pack.addEventListener('click', runPack);
    sample.addEventListener('click', function () {
      messages = sampleMessages.map(function (message) { return { role: message.role, text: message.text }; });
      queryInput.value = 'deterministic token estimate context budget original transcript';
      renderRows();
      ctx.note('Sample loaded inside this tool only.');
    });
    actions.append(pack, sample);
    wrap.append(actions, status, output);
    appendActionButtons(wrap, ctx, function () { return resultText; }, 'packed-context.md');
    renderRows();
    root.append(wrap);
  }

  function mountDuplicates(root, ctx) {
    var wrap = el('section', 'stack');
    wrap.append(el('h2', '', 'Duplicate paragraph detector'));
    wrap.append(el('p', 'muted', 'Find exact and near-duplicate paragraphs across the chat, compare occurrences, then choose what to remove from a new handoff. The transcript itself is never modified.'));

    var controls = el('div', 'row');
    var threshold = numberInput(0.72, 0.3, 1);
    threshold.step = '0.01';
    threshold.name = 'threshold';
    var strategy = document.createElement('select');
    strategy.name = 'strategy';
    [['keep-first', 'Keep first occurrence'], ['keep-last', 'Keep last occurrence'], ['none', 'Manual selections only']].forEach(function (pair) {
      var option = document.createElement('option');
      option.value = pair[0];
      option.textContent = pair[1];
      strategy.append(option);
    });
    controls.append(makeLabel('Near-match threshold', threshold), makeLabel('Default strategy', strategy));
    wrap.append(controls);
    restoreControlState(ctx, 'duplicate-controls', [threshold, strategy]);

    var groupsBox = el('div', 'grid');
    var status = el('p', 'muted', 'Scan the chat to compare repeated paragraphs.');
    var output = outputArea();
    var resultText = '';
    var info = null;
    var manualRemove = {};
    var sampleSource = null;

    function sourceMessages() {
      if (sampleSource) return sampleSource;
      return (ctx.chat && Array.isArray(ctx.chat.messages) ? ctx.chat.messages : []).map(function (message) {
        return { role: message.role || 'unknown', text: message.text || '' };
      });
    }

    function occurrenceLabel(occurrence) {
      return 'm' + occurrence.messageIndex + ' p' + occurrence.paragraphIndex + ' • ' + occurrence.role + ' • ~' + occurrence.tokenCount + ' tokens';
    }

    function renderGroups() {
      groupsBox.textContent = '';
      if (!info) return;
      var groups = info.exactGroups.concat(info.nearPairs);
      if (!groups.length) {
        groupsBox.append(el('p', 'good', 'No duplicate paragraphs found at this threshold.'));
        return;
      }
      groups.slice(0, 80).forEach(function (group) {
        var card = el('article', 'card stack');
        card.append(el('strong', '', group.kind === 'exact' ? 'Exact duplicate group' : 'Near duplicate pair'));
        card.append(el('span', 'muted', 'Similarity ' + Math.round(group.similarity * 100) + '% • ' + group.occurrenceCount + ' occurrence(s)'));
        group.occurrences.forEach(function (occurrence) {
          var row = el('div', 'row');
          var check = document.createElement('input');
          check.type = 'checkbox';
          check.checked = !!manualRemove[String(occurrence.id)];
          check.addEventListener('change', function () {
            manualRemove[String(occurrence.id)] = check.checked;
          });
          row.append(makeLabel('Remove', check), el('strong', '', occurrenceLabel(occurrence)));
          card.append(row);
          card.append(el('p', '', occurrence.preview));
        });
        groupsBox.append(card);
      });
    }

    function scan() {
      try {
        saveControlState(ctx, 'duplicate-controls', [threshold, strategy]);
        info = findDuplicateParagraphs(sourceMessages(), { threshold: Number(threshold.value) });
        manualRemove = chooseDuplicateRemovals(info, strategy.value);
        renderGroups();
        var count = info.exactGroups.length + info.nearPairs.length;
        status.className = count ? 'warn' : 'good';
        status.textContent = 'Compared ' + info.paragraphCount + ' paragraphs: ' + info.exactGroups.length + ' exact group(s), ' + info.nearPairs.length + ' near pair(s).' + (info.warnings.length ? ' ' + info.warnings.join(' ') : '');
      } catch (error) {
        status.className = 'bad';
        status.textContent = error.message;
      }
    }

    function build() {
      if (!info) scan();
      if (!info) return;
      var explicit = [];
      Object.keys(manualRemove).forEach(function (id) { if (manualRemove[id]) explicit.push(Number(id)); });
      var result = deduplicateToHandoff(sourceMessages(), info, { removeIds: explicit });
      resultText = result.handoff;
      setOutput(output, result.handoff);
      status.className = result.removedCount ? 'good' : 'warn';
      status.textContent = 'Created a new handoff with ' + result.removedCount + ' paragraph occurrence(s) removed, saving ~' + result.removedTokens + ' tokens.';
    }

    var actions = actionRow();
    var scanButton = makeButton('Scan duplicates', true);
    var buildButton = makeButton('Build deduplicated handoff');
    var sampleButton = makeButton('Load sample');
    scanButton.addEventListener('click', scan);
    buildButton.addEventListener('click', build);
    sampleButton.addEventListener('click', function () {
      sampleSource = [
        { role: 'user', text: 'Use vanilla JavaScript and no network calls.\n\nKeep the UI accessible.' },
        { role: 'assistant', text: 'Use vanilla JavaScript and no network calls.\n\nI will implement the parser first.' },
        { role: 'user', text: 'Keep the UI accessible.\n\nPlease also preserve file references exactly.' }
      ];
      scan();
      ctx.note('Sample loaded inside this tool only.');
    });
    actions.append(scanButton, buildButton, sampleButton);
    wrap.append(actions, status, groupsBox, output);
    appendActionButtons(wrap, ctx, function () { return resultText; }, 'deduplicated-handoff.md');
    root.append(wrap);
  }

  function chatTokenTotal() {
    var messages = (arguments.length ? arguments[0] : null) || [];
    return messages.reduce(function (sum, message) { return sum + estimateTokens(message.text || '') + FORMAT_OVERHEAD_TOKENS; }, 0);
  }

  function mountCapacity(root, ctx) {
    var wrap = el('section', 'stack');
    wrap.append(el('h2', '', 'Model capacity planner'));
    wrap.append(el('p', 'muted', 'Compare actual chat plus draft demand against each model context after an output reserve. Overrides are what-if inputs; they do not change host settings.'));

    var modelsFromCtx = (ctx.models || []).map(function (model) {
      return {
        id: model.id || model.model || model.name || 'model',
        name: model.name || model.model || model.id || 'model',
        model: model.model || '',
        context: Number(model.context) || 0,
        max_tokens: Number(model.max_tokens) || 0,
        selected: !!model.selected
      };
    });
    var models = modelsFromCtx.slice();
    var controls = el('div', 'row');
    var profile = document.createElement('select');
    profile.name = 'profile';
    [['concise', 'Concise reserve'], ['standard', 'Standard reserve'], ['extended', 'Extended reserve']].forEach(function (pair) {
      var option = document.createElement('option');
      option.value = pair[0];
      option.textContent = pair[1];
      profile.append(option);
    });
    profile.value = 'standard';
    var additional = numberInput(0, 0, 100000);
    additional.name = 'additional';
    var required = numberInput(0, 0, 100000);
    required.name = 'required';
    controls.append(makeLabel('Output reserve profile', profile), makeLabel('What-if extra input tokens', additional), makeLabel('Required slack', required));
    wrap.append(controls);
    restoreControlState(ctx, 'capacity-controls', [profile, additional, required]);

    var cards = el('div', 'grid');
    var ranking = el('div', 'stack');
    var output = outputArea();
    var status = el('p', 'muted', 'Run the planner for ranked fits.');
    var resultText = '';
    var reserveInputs = {};
    var contextInputs = {};

    function renderModelInputs() {
      cards.textContent = '';
      if (!models.length) {
        cards.append(el('p', 'warn', 'No host model list is available. Load the sample set to test planning.'));
        return;
      }
      models.forEach(function (model) {
        var card = el('article', 'card stack');
        card.append(el('strong', '', model.name + (model.selected ? ' (selected)' : '')));
        card.append(el('span', 'muted', 'Context ' + model.context + ' • max output ' + model.max_tokens));
        var reserve = numberInput('', 0, model.context);
        reserve.placeholder = 'auto output reserve';
        var contextOverride = numberInput('', 1, 2000000);
        contextOverride.placeholder = 'what-if context';
        reserveInputs[model.id] = reserve;
        contextInputs[model.id] = contextOverride;
        var row = el('div', 'row');
        row.append(makeLabel('Reserve override', reserve), makeLabel('Context override', contextOverride));
        card.append(row);
        cards.append(card);
      });
    }

    function collectOptions() {
      var reserves = {};
      var contexts = {};
      Object.keys(reserveInputs).forEach(function (id) {
        if (reserveInputs[id].value !== '') reserves[id] = Number(reserveInputs[id].value);
      });
      Object.keys(contextInputs).forEach(function (id) {
        if (contextInputs[id].value !== '') contexts[id] = Number(contextInputs[id].value);
      });
      return {
        profile: profile.value,
        additionalTokens: Number(additional.value),
        requiredTokens: Number(required.value),
        reserveOverrides: reserves,
        contextOverrides: contexts
      };
    }

    function runPlan() {
      try {
        saveControlState(ctx, 'capacity-controls', [profile, additional, required]);
        var messages = (ctx.chat && ctx.chat.messages) || [];
        var usage = {
          chatTokens: chatTokenTotal(messages),
          draftTokens: estimateTokens(ctx.draft || ''),
          eventTokens: estimateEventTokens((ctx.chat && Array.isArray(ctx.chat.events) ? ctx.chat.events : [])),
          overheadTokens: 300
        };
        var plan = planCapacity(models, usage, collectOptions());
        resultText = formatCapacityPlan(plan);
        setOutput(output, resultText);
        ranking.textContent = '';
        plan.models.slice(0, 8).forEach(function (row, index) {
          var card = el('article', 'card stack');
          var state = row.fit ? 'good' : 'bad';
          card.append(el('strong', state, (index + 1) + '. ' + row.name + ' — ' + (row.fit ? 'fits' : 'does not fit')));
          card.append(el('span', '', 'Free after reserve: ' + row.freeTokens + ' tokens; reserve ' + row.reserveOutput + '; committed ' + row.utilizationPercent + '%.'));
          if (row.overridden) card.append(el('span', 'muted', 'Includes what-if override.'));
          ranking.append(card);
        });
        status.className = plan.bestFit ? 'good' : 'bad';
        status.textContent = plan.bestFit ? ('Best fit: ' + plan.bestFit.name + '. Use this ranking to choose or justify a model switch.') : 'No model fits. Reduce input, lower output reserve, or use a larger context window.';
        if (plan.warnings.length) status.textContent += ' ' + plan.warnings.join(' ');
      } catch (error) {
        status.className = 'bad';
        status.textContent = error.message;
      }
    }

    var actions = actionRow();
    var run = makeButton('Plan capacity', true);
    var sample = makeButton('Load sample models');
    run.addEventListener('click', runPlan);
    sample.addEventListener('click', function () {
      models = [
        { id: 'small-local', name: 'Small local', model: 'small-local', context: 8192, max_tokens: 2048, selected: false },
        { id: 'balanced', name: 'Balanced coder', model: 'balanced', context: 32768, max_tokens: 4096, selected: true },
        { id: 'large-frontier', name: 'Large frontier', model: 'large-frontier', context: 128000, max_tokens: 8192, selected: false }
      ];
      renderModelInputs();
      runPlan();
      ctx.note('Sample models loaded inside this tool only.');
    });
    actions.append(run, sample);
    wrap.append(actions, status, cards, ranking, output);
    appendActionButtons(wrap, ctx, function () { return resultText; }, 'capacity-plan.md');
    renderModelInputs();
    root.append(wrap);
  }

  function mountChunker(root, ctx) {
    var wrap = el('section', 'stack');
    wrap.append(el('h2', '', 'Semantic source chunker'));
    wrap.append(el('p', 'muted', 'Split pasted markdown or code into budgeted packets using headings, fenced blocks, declarations, and blank lines as heuristic boundaries. Overlap aids continuity but cannot guarantee semantic completeness.'));

    var source = textarea('', 10, 'Paste markdown or code here. Use the sample button for a demonstration.');
    var controls = el('div', 'row');
    var budget = numberInput(1200, 80, 20000);
    budget.name = 'budget';
    var overlap = numberInput(80, 0, 5000);
    overlap.name = 'overlap';
    controls.append(makeLabel('Packet token budget', budget), makeLabel('Overlap tokens', overlap));
    wrap.append(makeLabel('Source', source), controls);
    restoreControlState(ctx, 'chunker-controls', [budget, overlap]);

    var nav = el('div', 'row');
    var preview = outputArea();
    var status = el('p', 'muted', 'Chunk source to create navigable prompt packets.');
    var resultText = '';
    var chunks = [];

    function selectChunk(index) {
      if (!chunks[index]) return;
      var packet = formatChunkPacket(chunks[index], index, chunks.length);
      setOutput(preview, packet);
      resultText = packet;
      status.className = 'good';
      status.textContent = 'Packet ' + (index + 1) + ' selected. Review it, then copy or place it in the composer.';
    }

    function renderNav() {
      nav.textContent = '';
      chunks.forEach(function (chunk, index) {
        var button = makeButton((index + 1) + ' • ' + chunk.tokenCount + ' tok');
        button.title = chunk.breadcrumb || 'No breadcrumb';
        button.addEventListener('click', function () { selectChunk(index); });
        nav.append(button);
      });
    }

    function runChunk() {
      try {
        saveControlState(ctx, 'chunker-controls', [budget, overlap]);
        var result = chunkText(source.value, { budgetTokens: Number(budget.value), overlapTokens: Number(overlap.value) });
        chunks = result.chunks;
        renderNav();
        if (!chunks.length) {
          resultText = '';
          setOutput(preview, 'No chunks produced.');
          status.className = 'bad';
          status.textContent = result.warnings.join(' ') || 'No chunks produced.';
          return;
        }
        selectChunk(0);
        status.textContent = 'Created ' + chunks.length + ' packet(s), total ~' + result.totalTokens + ' tokens including overlap.' + (result.warnings.length ? ' ' + result.warnings.join(' ') : '');
      } catch (error) {
        status.className = 'bad';
        status.textContent = error.message;
      }
    }

    function allPackets() {
      return chunks.map(function (chunk, index) { return formatChunkPacket(chunk, index, chunks.length); }).join('\n---\n\n');
    }

    var actions = actionRow();
    var run = makeButton('Create packets', true);
    var sample = makeButton('Load sample');
    var all = makeButton('Preview all packets');
    run.addEventListener('click', runChunk);
    sample.addEventListener('click', function () {
      source.value = sampleMarkdown;
      runChunk();
    });
    all.addEventListener('click', function () {
      if (!chunks.length) runChunk();
      resultText = allPackets();
      setOutput(preview, resultText);
      status.className = 'good';
      status.textContent = 'All packets are in the preview; individual navigation remains available above.';
    });
    actions.append(run, sample, all);
    wrap.append(actions, status, nav, preview);
    appendActionButtons(wrap, ctx, function () { return resultText; }, 'context-packets.md');
    root.append(wrap);
  }

  function mountDistiller(root, ctx) {
    var wrap = el('section', 'stack');
    wrap.append(el('h2', '', 'Progressive chat distillation'));
    wrap.append(el('p', 'muted', 'Extract constraints, decisions, file references, and recent turns into separately budgeted layers. Extraction is heuristic; inspect the preview before relying on it.'));

    var controls = el('div', 'row');
    var constraints = numberInput(700, 100, 20000);
    constraints.name = 'constraints';
    var decisions = numberInput(700, 100, 20000);
    decisions.name = 'decisions';
    var files = numberInput(500, 100, 20000);
    files.name = 'files';
    var recent = numberInput(1800, 100, 30000);
    recent.name = 'recent';
    controls.append(makeLabel('Constraints budget', constraints), makeLabel('Decisions budget', decisions), makeLabel('Files budget', files), makeLabel('Recent turns budget', recent));
    wrap.append(controls);
    restoreControlState(ctx, 'distiller-controls', [constraints, decisions, files, recent]);

    var layerCards = el('div', 'grid');
    var output = outputArea();
    var status = el('p', 'muted', 'Distill the active chat or load the sample.');
    var resultText = '';
    var sampleActive = false;

    function currentMessages() {
      if (sampleActive) return sampleMessages;
      return ((ctx.chat && ctx.chat.messages) || []).map(function (message) {
        return { role: message.role || 'unknown', text: message.text || '' };
      });
    }

    function budgets() {
      return {
        constraints: Number(constraints.value),
        decisions: Number(decisions.value),
        files: Number(files.value),
        recent: Number(recent.value)
      };
    }

    function renderLayers(distillation) {
      layerCards.textContent = '';
      [['constraints', 'Constraints'], ['decisions', 'Decisions'], ['files', 'File references'], ['recent', 'Recent turns']].forEach(function (pair) {
        var data = distillation.layers[pair[0]];
        var card = el('article', 'card stack');
        card.append(el('strong', '', pair[1]));
        card.append(el('span', 'muted', '~' + data.tokenCount + '/' + data.budgetTokens + ' tokens • ' + data.entries.length + ' retained • ' + data.omittedCount + ' omitted'));
        var first = data.entries[0];
        card.append(el('p', '', first ? first.text.slice(0, 180) : 'No items in this layer.'));
        layerCards.append(card);
      });
    }

    function runDistill() {
      try {
        saveControlState(ctx, 'distiller-controls', [constraints, decisions, files, recent]);
        var result = distillChat(currentMessages(), budgets());
        renderLayers(result);
        resultText = result.handoff;
        setOutput(output, result.handoff);
        status.className = result.totalTokens ? 'good' : 'warn';
        status.textContent = 'Distilled ' + result.messageCount + ' message(s) into ~' + result.totalTokens + ' tokens across four layers.' + (result.warnings.length ? ' ' + result.warnings.join(' ') : '');
      } catch (error) {
        status.className = 'bad';
        status.textContent = error.message;
      }
    }

    var actions = actionRow();
    var run = makeButton('Distill chat', true);
    var sample = makeButton('Load sample');
    var live = makeButton('Use live chat');
    run.addEventListener('click', runDistill);
    sample.addEventListener('click', function () {
      sampleActive = true;
      runDistill();
      ctx.note('Sample loaded inside this tool only.');
    });
    live.addEventListener('click', function () {
      sampleActive = false;
      runDistill();
    });
    actions.append(run, sample, live);
    wrap.append(actions, status, layerCards, output);
    appendActionButtons(wrap, ctx, function () { return resultText; }, 'chat-distillation.md');
    root.append(wrap);
  }

  var engine = {
    estimateTokens: estimateTokens,
    estimateJsonTokens: estimateJsonTokens,
    estimateEventTokens: estimateEventTokens,
    keywordSet: keywordSet,
    packMessages: packMessages,
    formatMessagePack: formatMessagePack,
    extractParagraphs: extractParagraphs,
    findDuplicateParagraphs: findDuplicateParagraphs,
    chooseDuplicateRemovals: chooseDuplicateRemovals,
    deduplicateToHandoff: deduplicateToHandoff,
    profileReserve: profileReserve,
    planCapacity: planCapacity,
    formatCapacityPlan: formatCapacityPlan,
    chunkText: chunkText,
    formatChunkPacket: formatChunkPacket,
    distillChat: distillChat,
    formatDistillation: formatDistillation
  };

  var suite = {
    id: 'budget',
    title: 'Context engineering budget lab',
    tools: [
      {
        id: 'budget-1',
        title: 'Message packer',
        description: 'Fit prioritized transcript messages into an ordered, exportable context handoff.',
        mount: mountPacker
      },
      {
        id: 'budget-2',
        title: 'Duplicate detector',
        description: 'Compare repeated chat paragraphs and selectively build a leaner handoff.',
        mount: mountDuplicates
      },
      {
        id: 'budget-3',
        title: 'Capacity planner',
        description: 'Rank models by whether current input and output reserves fit their context windows.',
        mount: mountCapacity
      },
      {
        id: 'budget-4',
        title: 'Semantic chunker',
        description: 'Turn pasted code or markdown into navigable, overlapped prompt packets under a budget.',
        mount: mountChunker
      },
      {
        id: 'budget-5',
        title: 'Chat distiller',
        description: 'Progressively retain constraints, decisions, file references, and recent turns in layered budgets.',
        mount: mountDistiller
      }
    ],
    engine: engine
  };

  if (typeof window !== 'undefined' && window.McLab && typeof window.McLab.register === 'function') {
    window.McLab.register(suite);
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = engine;
    module.exports.suite = suite;
  }
}());

