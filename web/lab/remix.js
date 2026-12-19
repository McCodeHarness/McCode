(function () {
  'use strict';

  var SUITE_ID = 'remix';

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
    });
  }

  function safeJson(value) {
    return JSON.stringify(value).replace(/</g, '\\u003c').replace(/>/g, '\\u003e').replace(/&/g, '\\u0026');
  }

  function clamp(number, min, max) {
    number = Number(number);
    if (!isFinite(number)) return min;
    return Math.max(min, Math.min(max, number));
  }

  function safeImage(value) {
    return typeof value === 'string' && value.indexOf('data:image/') === 0 && value.length <= 2000000 ? value : '';
  }

  function cleanText(value, max) {
    return String(value == null ? '' : value).slice(0, max || 500);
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

  function labelWrap(label, input) {
    var wrap = el('label', 'stack');
    wrap.append(el('span', 'muted', label), input);
    return wrap;
  }

  function input(value, type) {
    var node = document.createElement('input');
    node.type = type || 'text';
    node.value = value == null ? '' : String(value);
    return node;
  }

  function textarea(value, rows) {
    var node = document.createElement('textarea');
    node.rows = rows || 4;
    node.value = value == null ? '' : String(value);
    return node;
  }

  function select(options, value) {
    var node = document.createElement('select');
    options.forEach(function (option) {
      var item = document.createElement('option');
      item.value = option.value;
      item.textContent = option.label;
      node.append(item);
    });
    node.value = value;
    return node;
  }

  function downloadName(name) {
    return String(name || 'artifact').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'artifact';
  }

  function artifactShell(title, bodyHtml, extraCss) {
    return '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' +
      '<title>' + esc(title) + '</title><style>body{margin:0;background:#17101f;color:#f4edf8;font-family:Inter,system-ui,sans-serif;line-height:1.45}' +
      'main{max-width:1120px;margin:auto;padding:28px}button,input,textarea,select{font:inherit;border-radius:8px;border:1px solid #684278;background:#251832;color:#f4edf8;padding:9px}' +
      'button{cursor:pointer}.primary{background:#9f58c7;border-color:#c686e7;color:white}.card{background:#23172f;border:1px solid #553466;border-radius:14px;padding:16px;margin:12px 0;box-shadow:0 8px 24px #0005}' +
      '.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px}.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}.muted{color:#bda9c7}.good{color:#83db9c}.warn{color:#efc36f}.bad{color:#ff8d9a}' +
      'img{max-width:100%;border-radius:10px;border:1px solid #684278}textarea{width:100%;box-sizing:border-box}input[type=text],input[type=number],select{width:100%;box-sizing:border-box}a{color:#e8c8ff}.stack{display:flex;flex-direction:column;gap:5px}' +
      (extraCss || '') + '</style></head><body><main>' + bodyHtml + '</main></body></html>';
  }

  function syntheticStep(id, kind, label, path, seconds, expected) {
    return {
      id: id,
      kind: kind,
      label: label,
      selector: '[data-demo="' + id + '"]',
      path: path,
      value: kind === 'fill' ? 'sample value' : '',
      time: seconds * 1000,
      x: 0.2 + (seconds % 5) * 0.13,
      y: 0.25 + (seconds % 4) * 0.12,
      frame: '',
      expected: expected || ''
    };
  }

  function exampleFrame(title, subtitle, accent) {
    if(typeof document!=='undefined'){
      const canvas=document.createElement('canvas');canvas.width=960;canvas.height=540;
      const c=canvas.getContext('2d');
      c.fillStyle='#201327';c.fillRect(0,0,960,540);
      c.fillStyle='#2c1b38';c.strokeStyle=accent;c.lineWidth=4;
      c.beginPath();c.roundRect(54,54,852,432,28);c.fill();c.stroke();
      c.fillStyle=accent;c.fillRect(96,93,24,24);c.fillRect(96,348,420,54);
      c.fillStyle='#fff';c.font='30px Arial';c.fillText(title,150,122,710);
      c.font='bold 48px Arial';c.fillText(subtitle,96,292,768);
      c.font='23px Arial';c.fillText('Recorded example evidence',122,383);
      return canvas.toDataURL('image/png');
    }
    var svg = '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="540" viewBox="0 0 960 540">' +
      '<rect width="960" height="540" fill="#201327"/><rect x="54" y="54" width="852" height="432" rx="28" fill="#2c1b38" stroke="' + accent + '" stroke-width="4"/>' +
      '<circle cx="112" cy="112" r="18" fill="' + accent + '"/><text x="150" y="122" font-family="Arial,sans-serif" font-size="30" fill="#f5ebfa">' + esc(title) + '</text>' +
      '<text x="96" y="292" font-family="Arial,sans-serif" font-size="48" font-weight="700" fill="#ffffff">' + esc(subtitle) + '</text>' +
      '<rect x="96" y="348" width="420" height="54" rx="12" fill="' + accent + '" opacity="0.72"/><text x="122" y="383" font-family="Arial,sans-serif" font-size="23" fill="#fff">Recorded example evidence</text></svg>';
    return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  }

  function exampleTake(id, title, variant) {
    var prefix = variant ? variant + ' ' : '';
    var accent = variant ? '#d477c9' : '#8f6bd8';
    var steps = [
      syntheticStep(id + '-s1', 'navigate', prefix + 'Open workspace', '/workspace', 1, 'Workspace'),
      syntheticStep(id + '-s2', 'click', prefix + 'Create a project brief', '/workspace', 4, 'Brief created'),
      syntheticStep(id + '-s3', 'fill', prefix + 'Describe the audience', '/brief', 8, 'Audience saved'),
      syntheticStep(id + '-s4', 'select', prefix + 'Choose launch channel', '/brief', 12, 'Channel selected'),
      syntheticStep(id + '-s5', 'assert', prefix + 'Review generated plan', '/plan', 16, 'Plan ready')
    ];
    steps.forEach(function (step) {
      step.frame = exampleFrame('Recorded demonstration', step.expected || step.label, accent);
    });
    return {
      id: id,
      title: title,
      url: 'https://example.test/app',
      steps: steps
    };
  }

  function normalizeTake(take, fallbackId) {
    if (!take || !Array.isArray(take.steps) || !take.steps.length) return null;
    var cleanSteps = take.steps.filter(function (step) { return step && typeof step === 'object'; }).slice(0, 200).map(function (step, index) {
      return {
        id: cleanText(step.id || 'step-' + (index + 1), 120),
        kind: cleanText(step.kind || 'click', 40),
        label: cleanText(step.label || step.kind || 'Step ' + (index + 1), 240),
        selector: cleanText(step.selector || '', 300),
        path: cleanText(step.path || '', 300),
        value: cleanText(step.value || '', 500),
        time: clamp(step.time, 0, 86400000),
        x: clamp(step.x, 0, 1),
        y: clamp(step.y, 0, 1),
        frame: safeImage(step.frame),
        expected: cleanText(step.expected || '', 300)
      };
    });
    if (!cleanSteps.length) return null;
    return {
      id: cleanText(take.id || fallbackId || 'take', 120),
      title: cleanText(take.title || 'Untitled demonstration', 200),
      url: cleanText(take.url || '', 300),
      steps: cleanSteps
    };
  }

  function getTakes(ctx) {
    var takes = [];
    if (ctx.take) takes.push(normalizeTake(ctx.take, 'current'));
    (ctx.takes || []).forEach(function (take, index) {
      var normalized = normalizeTake(take, 'take-' + index);
      if (normalized && !takes.some(function (item) { return item.id === normalized.id; })) takes.push(normalized);
    });
    return takes.filter(Boolean);
  }

  function ensureTakes(ctx) {
    var takes = getTakes(ctx);
    if (!takes.length) takes = [exampleTake('example-a', 'Example flow A'), exampleTake('example-b', 'Example flow B', 'alternate')];
    if (takes.length === 1) takes.push(exampleTake('example-b', 'Example flow B', 'alternate'));
    return takes;
  }

  function shareExample(ctx, take) {
    if (ctx && typeof ctx.useTake === 'function') ctx.useTake(take);
  }

  function panelData(take) {
    var normalized = normalizeTake(take, 'take') || exampleTake('example', 'Example');
    return normalized.steps.slice(0, 40).map(function (step, index) {
      return {
        number: index + 1,
        stepId: step.id,
        title: step.label,
        kind: step.kind,
        path: step.path,
        frame: step.frame,
        time: step.time,
        dialogue: step.kind === 'navigate' ? 'I need to reach the right place before anything else.' : step.kind === 'fill' ? 'I provide information here and expect it to be understood.' : step.kind === 'select' ? 'This is a decision point; the choice should be clear.' : step.kind === 'check' ? 'I confirm this state before continuing.' : step.kind === 'assert' ? 'I check whether the promised outcome is visible.' : index === 0 ? 'I know where to begin.' : 'I expect ' + (step.expected || step.label).toLowerCase() + ' next.',
        caption: step.label,
        x: step.x,
        y: step.y
      };
    });
  }

  function comicHtml(title, panels) {
    var safePanels = (Array.isArray(panels) ? panels : []).filter(function (panel) { return panel && typeof panel === 'object'; }).slice(0, 40);
    var items = safePanels.map(function (panel) {
      var focus = clamp(panel.x * 100, 0, 100) + '% ' + clamp(panel.y * 100, 0, 100) + '%';
      var frameUrl = safeImage(panel.frame);
      var image = frameUrl ? '<img alt="evidence frame" style="object-position:' + focus + '" src="' + esc(frameUrl) + '">' : '<div class="shot">No captured frame</div>';
      return '<section class="panel card"><div class="num">' + esc(panel.number) + '</div><div class="crop">' + image +
        '<div class="balloon" style="left:' + clamp(panel.x * 100, 4, 78) + '%;top:' + clamp(panel.y * 100, 5, 70) + '%">' + esc(panel.dialogue) + '</div></div>' +
        '<h3>' + esc(panel.title) + '</h3><p>' + esc(panel.caption) + '</p><p class="muted">' + esc(panel.kind) + ' · ' + esc(panel.path) + ' · ' + Math.round(panel.time / 1000) + 's</p></section>';
    }).join('');
    return artifactShell(title, '<h1>' + esc(title) + '</h1><p class="muted">An interactive decision comic generated from a recorded workflow. Click balloons to inspect the intended thought.</p><div class="grid">' + items + '</div>' +
      '<script>(function(){document.querySelectorAll(".balloon").forEach(function(b){b.onclick=function(){b.classList.toggle("open")}})})();<' + '/script>',
      '.panel{position:relative}.num{position:absolute;z-index:2;background:#9f58c7;color:white;border-radius:50%;width:34px;height:34px;display:grid;place-items:center;font-weight:700}.crop{position:relative;min-height:150px;background:#140d1b;border-radius:10px;overflow:hidden}.crop img{display:block;width:100%;height:210px;object-fit:cover;filter:saturate(.9)}.shot{height:210px;display:grid;place-items:center;color:#8f759c}.balloon{position:absolute;max-width:58%;background:#fff7fb;color:#321b3d;border-radius:16px 16px 16px 3px;padding:8px 10px;font-size:13px;box-shadow:0 5px 15px #0007;cursor:pointer}.balloon:not(.open){overflow:hidden;white-space:nowrap;text-overflow:ellipsis}.balloon:after{content:"";position:absolute;left:6px;bottom:-8px;border:8px solid transparent;border-top-color:#fff7fb;border-left:0}');
  }

  function cleanBallot(raw) {
    if (!raw || typeof raw !== 'object') return null;
    var cleaned = {
      participant: cleanText(raw.participant || '', 120),
      preference: raw.preference === 'A' || raw.preference === 'B' ? raw.preference : 'neither',
      reason: cleanText(raw.reason || '', 500),
      created: cleanText(raw.created || '', 80),
      variantShown: cleanText(raw.variantShown || '', 40)
    };
    if (raw.variantMap && typeof raw.variantMap === 'object') cleaned.variantMap = { A: cleanText(raw.variantMap.A || '', 120), B: cleanText(raw.variantMap.B || '', 120) };
    if (raw.id) cleaned.id = cleanText(raw.id, 120);
    return cleaned;
  }

  function stableBallotId(ballot) {
    ballot = ballot && typeof ballot === 'object' ? ballot : {};
    var source = [ballot.participant || '', ballot.variantShown || '', ballot.preference || '', ballot.reason || '', ballot.created || ''].join('|');
    var hash = 0;
    for (var i = 0; i < source.length; i++) hash = ((hash << 5) - hash + source.charCodeAt(i)) | 0;
    return 'b' + (hash >>> 0).toString(36);
  }

  function aggregateBallots(ballots) {
    var seen = Object.create(null);
    var result = { total: 0, duplicates: 0, a: 0, b: 0, neither: 0, byVariant: Object.create(null), reasons: [] };
    (Array.isArray(ballots) ? ballots : []).forEach(function (raw) {
      raw = cleanBallot(raw);
      if (!raw) return;
      var id = raw.id || stableBallotId(raw);
      if (seen[id]) {
        result.duplicates += 1;
        return;
      }
      seen[id] = true;
      result.total += 1;
      if (raw.preference === 'A') result.a += 1;
      else if (raw.preference === 'B') result.b += 1;
      else result.neither += 1;
      var canonical = raw.variantMap && raw.variantMap[raw.preference] ? String(raw.variantMap[raw.preference]) : String(raw.preference || 'neither');
      result.byVariant[canonical] = (result.byVariant[canonical] || 0) + 1;
      if (raw.reason) result.reasons.push(String(raw.reason).slice(0, 300));
    });
    return result;
  }

  function variantTaskHtml(title, left, right) {
    left = normalizeTake(left, 'left') || exampleTake('example-a', 'Example flow A');
    right = normalizeTake(right, 'right') || exampleTake('example-b', 'Example flow B', 'alternate');
    function scriptFor(letter, take) {
      return '<section class="card"><h2>Variant ' + letter + '</h2>' + take.steps.slice(0, 20).map(function (step, index) {
        var frame = step.frame ? '<img src="' + esc(step.frame) + '" alt="variant evidence">' : '<div class="blank">Step ' + (index + 1) + '</div>';
        return '<details><summary>' + (index + 1) + '. ' + esc(step.label) + '</summary>' + frame + '<p>' + esc(step.expected || step.path || step.kind) + '</p></details>';
      }).join('') + '</section>';
    }
    var variantMap = safeJson({ A: String(left.id || 'left'), B: String(right.id || 'right') });
    return artifactShell(title, '<h1>' + esc(title) + '</h1><p>Review both anonymized variants, choose a preference, then complete the debrief. No identifying variant names are shown.</p><div class="grid">' + scriptFor('A', left) + scriptFor('B', right) + '</div>' +
      '<section class="card"><h2>Blind preference ballot</h2><div class="row"><label><input type="radio" name="pref" value="A"> A</label><label><input type="radio" name="pref" value="B"> B</label><label><input type="radio" name="pref" value="neither" checked> Neither</label></div><p><label>Why?<br><textarea id="reason" rows="4"></textarea></label></p><p><label>Participant code<br><input id="participant" type="text"></label></p><button class="primary" id="save">Show response JSON</button><pre id="out"></pre><p><a id="download" download="participant-ballot.json">Download response JSON</a></p></section>' +
      '<script>var VARIANT_MAP=' + variantMap + ';(function(){document.getElementById("save").onclick=function(){var p=document.querySelector("input[name=pref]:checked").value;var b={participant:document.getElementById("participant").value,preference:p,reason:document.getElementById("reason").value,created:new Date().toISOString(),variantMap:VARIANT_MAP};var text=JSON.stringify(b,null,2);document.getElementById("out").textContent=text;document.getElementById("download").href="data:application/json;charset=utf-8,"+encodeURIComponent(text)}})();<' + '/script>',
      'details{margin:10px 0}summary{cursor:pointer}.blank{height:100px;display:grid;place-items:center;background:#150e1c;color:#8f759c}pre{white-space:pre-wrap;background:#150e1c;padding:10px}');
  }

  function parseBallotText(text) {
    var trimmed = String(text || '').trim();
    if (!trimmed) return [];
    try {
      var parsed = JSON.parse(trimmed);
      return Array.isArray(parsed) ? parsed : [parsed];
    } catch (ignore) {
      return trimmed.split(/\n+/).map(function (line) {
        try { return JSON.parse(line); } catch (ignoreLine) { return null; }
      }).filter(Boolean);
    }
  }

  function bugRounds(take, divergenceId) {
    var normalized = normalizeTake(take, 'take') || exampleTake('example', 'Example');
    var foundIndex = normalized.steps.findIndex(function (step) { return step.id === divergenceId; });
    var index = foundIndex >= 0 ? foundIndex : Math.min(2, normalized.steps.length - 1);
    return {
      take: normalized,
      answerIndex: index,
      frames: normalized.steps.slice(0, 80).map(function (step, stepIndex) {
        return { index: stepIndex, id: step.id, label: step.label, frame: step.frame, path: step.path, expected: step.expected, kind: step.kind, x: step.x, y: step.y };
      })
    };
  }

  function bugHtml(title, round, annotation) {
    if (!round || !Array.isArray(round.frames) || !round.frames.length) round = bugRounds(exampleTake('example-a', 'Example flow A'));
    var cleanFrames = round.frames.filter(function (frame) { return frame && typeof frame === 'object'; }).slice(0, 80).map(function (frame, index) {
      return { index: index, id: String(frame.id || 'frame-' + index), label: String(frame.label || 'Frame ' + (index + 1)), frame: safeImage(frame.frame), path: String(frame.path || ''), expected: String(frame.expected || ''), kind: String(frame.kind || ''), x: clamp(frame.x, 0, 1), y: clamp(frame.y, 0, 1) };
    });
    if (!cleanFrames.length) {
      round = bugRounds(exampleTake('example-a', 'Example flow A'));
      cleanFrames = round.frames;
    }
    round = { frames: cleanFrames, answerIndex: clamp(round.answerIndex, 0, Math.max(0, cleanFrames.length - 1)) };
    var frameButtons = round.frames.map(function (frame) {
      var frameIndex = clamp(frame.index, 0, round.frames.length - 1);
      return '<button data-i="' + frameIndex + '">' + (frameIndex + 1) + '. ' + esc(frame.label) + '</button>';
    }).join('');
    var payload = safeJson({ frames: round.frames, answerIndex: round.answerIndex, annotation: annotation });
    return artifactShell(title, '<h1>' + esc(title) + '</h1><p>Navigate the evidence freely. Click the exact place where the outcome first diverges, explain why, then submit to reveal the annotated issue.</p><div class="row">' + frameButtons + '</div><section class="card"><div id="stage"></div><p><label>Your explanation<br><textarea id="why" rows="4"></textarea></label></p><button class="primary" id="submit">Submit diagnosis</button><div id="reveal"></div></section>' +
      '<script>var DATA=' + payload + ';(function(){var chosen=0,x=.5,y=.5,stage=document.getElementById("stage");function draw(){stage.textContent="";var f=DATA.frames[chosen];var h=document.createElement("h2");h.textContent=(chosen+1)+". "+f.label;stage.appendChild(h);var box=document.createElement("div");box.style.position="relative";box.style.minHeight="230px";box.style.background="#130c19";box.style.borderRadius="12px";if(f.frame){var im=document.createElement("img");im.src=f.frame;im.alt="evidence";box.appendChild(im)}var dot=document.createElement("div");dot.style.cssText="position:absolute;width:20px;height:20px;border:3px solid #ffdf70;border-radius:50%;transform:translate(-50%,-50%);left:"+(x*100)+"%;top:"+(y*100)+"%";box.appendChild(dot);box.onclick=function(ev){var r=box.getBoundingClientRect();x=(ev.clientX-r.left)/r.width;y=(ev.clientY-r.top)/r.height;draw()};stage.appendChild(box);var p=document.createElement("p");p.textContent=f.path+" · expected: "+(f.expected||"not recorded");stage.appendChild(p)}document.querySelectorAll("button[data-i]").forEach(function(b){b.onclick=function(){chosen=Number(b.dataset.i);draw()}});document.getElementById("submit").onclick=function(){var a=DATA.frames[DATA.answerIndex];var close=chosen===DATA.answerIndex;var reveal=document.getElementById("reveal");reveal.textContent="";var c=document.createElement("div");c.className="card";var h=document.createElement("h2");h.textContent=close?"Correct location":"Annotated issue";var p=document.createElement("p");p.textContent="Designer marked step "+(DATA.answerIndex+1)+": "+a.label+". "+DATA.annotation;var s=document.createElement("p");s.textContent="Your selection: step "+(chosen+1)+". Explanation: "+document.getElementById("why").value;var out=document.createElement("pre");out.textContent=JSON.stringify({step:chosen,x:Math.round(x*1000)/1000,y:Math.round(y*1000)/1000,explanation:document.getElementById("why").value},null,2);c.append(h,p,s,out);reveal.appendChild(c)};draw()})();<' + '/script>', '');
  }

  function collectEvidence(takes, selections) {
    var output = [];
    (Array.isArray(selections) ? selections : []).forEach(function (selection) {
      if (!selection || typeof selection !== 'object') return;
      var candidate = (Array.isArray(takes) ? takes : []).find(function (item) { return item && item.id === selection.takeId; });
      var take = normalizeTake(candidate, 'take');
      if (!take) return;
      var step = take.steps.find(function (item) { return item.id === selection.stepId; });
      if (!step) return;
      var stepIndex = take.steps.findIndex(function (item) { return item.id === selection.stepId; });
      var afterStep = stepIndex + 1 < take.steps.length ? take.steps[stepIndex + 1] : null;
      output.push({ takeId: take.id, takeTitle: take.title, stepId: step.id, label: step.label, frame: step.frame, beforeFrame: step.frame, afterFrame: afterStep ? afterStep.frame : '', path: step.path, time: step.time, claim: selection.claim || '', tags: selection.tags || [] });
    });
    return output.slice(0, 80);
  }

  function releaseNotesHtml(title, items) {
    var safeItems = (Array.isArray(items) ? items : []).filter(function (item) { return item && typeof item === 'object'; }).slice(0, 80);
    var sections = safeItems.map(function (item, index) {
      var beforeFrame = safeImage(item.beforeFrame);
      var afterFrame = safeImage(item.afterFrame || item.frame);
      var frame = beforeFrame && afterFrame ? '<div class="ba"><img class="before" src="' + esc(beforeFrame) + '" alt="before evidence"><img class="after" src="' + esc(afterFrame) + '" alt="after evidence"><span class="ba-label before-label">Before</span><span class="ba-label after-label">After</span><input type="range" min="0" max="100" value="50" aria-label="before after comparison"></div>' : '<div class="blank">Record a frame both before and after this step to compare.</div>';
      return '<section class="card release"><span class="tag">' + esc((item.tags || []).join(' · ') || 'release') + '</span><h2>' + esc(item.claim || item.label) + '</h2><p class="muted">Evidence: ' + esc(item.takeTitle) + ' / step ' + esc(item.stepId) + ' / ' + esc(item.path) + '</p><details><summary>Expand evidence ' + (index + 1) + '</summary>' + frame + '<p>' + esc(item.label) + '</p></details></section>';
    }).join('');
    return artifactShell(title, '<header><p class="tag">Release evidence report</p><h1>' + esc(title) + '</h1><p class="muted">Every claim links back to a recorded product moment. Expand evidence and drag the comparison slider.</p></header>' + sections +
      '<script>(function(){document.querySelectorAll(".ba input").forEach(function(r){function update(){r.parentElement.style.setProperty("--split",r.value+"%")}r.addEventListener("input",update);update()})})();<' + '/script>',
      '.tag{display:inline-block;background:#42204f;color:#e8c8ff;border-radius:99px;padding:4px 10px;font-size:12px}.ba{position:relative;overflow:hidden}.ba img{display:block;width:100%}.ba .after{position:absolute;inset:0;clip-path:inset(0 calc(100% - var(--split,50%)) 0 0)}.ba input{position:absolute;left:10%;right:10%;bottom:10px;width:80%}.ba-label{position:absolute;top:10px;background:#000a;color:white;border-radius:99px;padding:4px 9px;font-size:12px}.before-label{left:10px}.after-label{right:10px}.blank{height:140px;display:grid;place-items:center;background:#150e1c;color:#8f759c}');
  }

  function makeCues(steps, scriptLines) {
    var lines = Array.isArray(scriptLines) ? scriptLines : [];
    var safeSteps = (Array.isArray(steps) ? steps : []).filter(function (step) { return step && typeof step === 'object'; }).slice(0, 80);
    return safeSteps.map(function (step, index) {
      var own = cleanText(lines[index] || '', 500);
      var label = cleanText(step.label || 'Stage ' + (index + 1), 240);
      return {
        index: index,
        stepId: cleanText(step.id || 'step-' + (index + 1), 120),
        stage: label,
        at: clamp(step.time, 0, 86400000),
        duration: index + 1 < safeSteps.length ? Math.max(1000, clamp(safeSteps[index + 1].time, 0, 86400000) - clamp(step.time, 0, 86400000)) : 5000,
        narration: own || ('Show ' + label.toLowerCase() + ' and explain why it matters.')
      };
    });
  }

  function proposeRetiming(cues, actualMs) {
    var safeCues = (Array.isArray(cues) ? cues : []).filter(function (cue) { return cue && typeof cue === 'object'; });
    if (!safeCues.length) return [];
    var plannedTotal = safeCues.reduce(function (sum, cue) { return sum + clamp(cue.duration, 1000, 3600000); }, 0) || 1;
    var scale = clamp(actualMs, 1000, 86400000) / plannedTotal;
    return safeCues.map(function (cue, position) {
      var duration = clamp(cue.duration, 1000, 3600000);
      var cueIndex = isFinite(Number(cue.index)) ? clamp(cue.index, 0, safeCues.length - 1) : position;
      return { index: cueIndex, stage: cleanText(cue.stage || 'Stage ' + (position + 1), 240), oldDuration: duration, newDuration: Math.max(1000, Math.round(duration * scale / 100) * 100), narration: cleanText(cue.narration || '', 500) };
    });
  }

  function vttEscape(text) {
    return String(text == null ? '' : text).replace(/-->/g, '→').replace(/\r/g, '');
  }

  function webVtt(cues) {
    function stamp(ms) {
      ms = Math.max(0, Math.round(ms));
      var h = Math.floor(ms / 3600000), m = Math.floor(ms / 60000) % 60, s = Math.floor(ms / 1000) % 60, rest = ms % 1000;
      function pad(n, size) { return String(n).padStart(size, '0'); }
      return pad(h, 2) + ':' + pad(m, 2) + ':' + pad(s, 2) + '.' + pad(rest, 3);
    }
    var at = 0;
    var safeCues = (Array.isArray(cues) ? cues : []).filter(function (cue) { return cue && typeof cue === 'object'; }).slice(0, 80);
    return 'WEBVTT\n\n' + safeCues.map(function (cue, index) {
      var start = at;
      at += clamp(cue.duration, 1000, 3600000);
      return (index + 1) + '\n' + stamp(start) + ' --> ' + stamp(at) + '\n' + vttEscape(cleanText(cue.stage || 'Stage ' + (index + 1), 240) + ': ' + cleanText(cue.narration || '', 500)) + '\n';
    }).join('\n');
  }

  function prompterHtml(title, cues) {
    var safeCues = (Array.isArray(cues) ? cues : []).filter(function (cue) { return cue && typeof cue === 'object'; }).slice(0, 80);
    var sections = safeCues.map(function (cue, index) {
      return '<section class="cue card" data-i="' + index + '"><p class="count">' + Math.ceil(clamp(cue.duration, 1000, 3600000) / 1000) + '</p><div><h2>' + esc(cue.stage) + '</h2><p>' + esc(cue.narration) + '</p></div></section>';
    }).join('');
    return artifactShell(title, '<h1>' + esc(title) + '</h1><p class="muted">Focus the cue list, then use space or the button to advance. The large number is the cue budget, not a confidence measurement.</p><div class="row"><button class="primary" id="next">Advance cue</button><button id="restart">Restart</button><span id="status" class="muted"></span></div><div id="cues" tabindex="0">' + sections + '</div>' +
      '<script>(function(){var i=0;function draw(){document.querySelectorAll(".cue").forEach(function(c,n){c.classList.toggle("active",n===i);c.classList.toggle("done",n<i)});document.getElementById("status").textContent="Cue "+(i+1)+" of "+document.querySelectorAll(".cue").length}function next(){if(i<document.querySelectorAll(".cue").length-1)i++;draw()}document.getElementById("next").onclick=next;document.getElementById("restart").onclick=function(){i=0;draw()};document.getElementById("cues").onkeydown=function(e){if(e.code==="Space"){e.preventDefault();next()}};draw()})();<' + '/script>',
      '.cue{display:grid;grid-template-columns:90px 1fr;align-items:center;opacity:.62}.cue.active{opacity:1;border-color:#c686e7;transform:scale(1.01)}.cue.done{opacity:.32}.count{font-size:52px;color:#e8c8ff;text-align:center;margin:0}');
  }

  function renderFrame(container, frame, alt) {
    container.textContent = '';
    if (frame) {
      var img = document.createElement('img');
      img.src = frame;
      img.alt = alt || 'Recorded evidence frame';
      container.append(img);
    } else {
      container.append(el('div', 'muted', 'No screenshot was captured for this step.'));
    }
  }

  function mountComic(root, ctx) {
    var takes = ensureTakes(ctx);
    var state = { takeId: takes[0].id, panels: panelData(takes[0]) };
    var takePicker = select(takes.map(function (take) { return { value: take.id, label: take.title }; }), state.takeId);
    var titleInput = input('Decision comic: ' + takes[0].title);
    var list = el('div', 'grid');
    var status = el('p', 'muted');

    function rebuildPanels() {
      list.textContent = '';
      state.panels.slice(0, 24).forEach(function (panel) {
        var card = el('article', 'card stack');
        card.append(el('strong', '', panel.number + '. ' + panel.title));
        var shot = el('div', 'stack');
        renderFrame(shot, panel.frame, panel.title);
        var dialogue = textarea(panel.dialogue, 2);
        dialogue.addEventListener('input', function () { panel.dialogue = dialogue.value.slice(0, 240); });
        var caption = textarea(panel.caption, 2);
        caption.addEventListener('input', function () { panel.caption = caption.value.slice(0, 300); });
        card.append(shot, labelWrap('Character dialogue', dialogue), labelWrap('Panel caption', caption), el('span', 'muted', panel.kind + ' · ' + panel.path));
        list.append(card);
      });
      status.textContent = state.panels.length + ' panels. Dialogue and captions are editable; export uses safe escaping.';
    }

    function chooseTake() {
      var take = takes.find(function (item) { return item.id === takePicker.value; }) || takes[0];
      state.takeId = take.id;
      state.panels = panelData(take);
      titleInput.value = 'Decision comic: ' + take.title;
      rebuildPanels();
    }

    takePicker.addEventListener('change', chooseTake);
    var example = button('Load example');
    example.addEventListener('click', function () {
      takes = [exampleTake('example-a', 'Example flow A')];
      takePicker.textContent = '';
      takes.forEach(function (take) {
        var option = document.createElement('option');
        option.value = take.id;
        option.textContent = take.title;
        takePicker.append(option);
      });
      takePicker.value = takes[0].id;
      chooseTake();
      shareExample(ctx, takes[0]);
      ctx.note('Example storyboard loaded.');
    });
    var useCurrent = button('Use selected demonstration', true);
    useCurrent.addEventListener('click', function () {
      var normalized = normalizeTake(ctx.take, 'current');
      if (!normalized) {
        ctx.note('No current demonstration is selected; use Load example.');
        return;
      }
      if (!takes.some(function (take) { return take.id === normalized.id; })) {
        takes.unshift(normalized);
        var option = document.createElement('option');
        option.value = normalized.id;
        option.textContent = normalized.title;
        takePicker.prepend(option);
      }
      takePicker.value = normalized.id;
      chooseTake();
    });
    var exportButton = button('Export standalone HTML', true);
    exportButton.addEventListener('click', function () {
      ctx.download(downloadName(titleInput.value) + '.html', comicHtml(titleInput.value, state.panels));
      ctx.note('Comic exported. Share the HTML file directly; it works offline.');
    });

    var pickerGrid = el('div', 'grid');
    pickerGrid.append(labelWrap('Source demonstration', takePicker), labelWrap('Comic title', titleInput));
    root.append(el('h2', '', 'Interactive decision comic'), el('p', 'muted', 'Turn a recorded flow into numbered storyboard panels with editable character dialogue over evidence.'), pickerGrid);
    var controls = el('div', 'row');
    controls.append(useCurrent, example, exportButton);
    root.append(controls, status, list);
    rebuildPanels();
  }

  function mountMuteKit(root, ctx) {
    var takes = ensureTakes(ctx);
    var takeOptions = function () {
      return takes.map(function (take) { return { value: take.id, label: take.title }; });
    };
    var leftPicker = select(takeOptions(), takes[0].id);
    var rightPicker = select(takeOptions(), (takes[1] || takes[0]).id);
    var leftTake;
    var rightTake;
    var randomize = false;
    var first;
    var second;
    var titleInput = input('Blind workflow comparison');
    var participant = input('');
    var reason = textarea('', 4);
    var preference = select([{ value: 'A', label: 'Variant A' }, { value: 'B', label: 'Variant B' }, { value: 'neither', label: 'Neither' }], 'neither');
    var ballots = [];
    var paste = textarea('', 4);
    var output = el('pre', 'muted');
    var aggregate = el('div', 'card');

    function summarize() {
      var result = aggregateBallots(ballots);
      aggregate.textContent = '';
      aggregate.append(el('h3', '', 'Host aggregation'), el('p', '', result.total + ' unique ballots, ' + result.duplicates + ' duplicates ignored.'), el('p', 'good', 'A: ' + result.a + ' · B: ' + result.b + ' · Neither: ' + result.neither));
      var canonical = el('ul');
      Object.keys(result.byVariant).slice(0, 8).forEach(function (key) { canonical.append(el('li', '', key + ': ' + result.byVariant[key])); });
      var reasons = el('ul');
      result.reasons.slice(0, 8).forEach(function (text) { reasons.append(el('li', '', text)); });
      aggregate.append(el('h4', '', 'By underlying variant'), canonical, el('h4', '', 'Debrief themes'), reasons, el('p', 'muted', 'Action: prefer the winning variant only when the margin and reasons agree; otherwise run another round.'));
    }

    function addBallot() {
      var ballot = cleanBallot({ participant: participant.value, preference: preference.value, reason: reason.value, created: new Date().toISOString(), variantShown: randomize ? 'swapped' : 'original', variantMap: { A: first.id, B: second.id } });
      ballot.id = stableBallotId(ballot);
      ballots.push(ballot);
      output.textContent = JSON.stringify(ballot, null, 2);
      summarize();
    }

    function renderVariant(container, letter, take) {
      container.textContent = '';
      container.append(el('h3', '', 'Variant ' + letter));
      take.steps.slice(0, 8).forEach(function (step, index) {
        var details = el('details');
        var summary = el('summary', '', (index + 1) + '. ' + step.label);
        var body = el('div', 'stack');
        renderFrame(body, step.frame, step.label);
        body.append(el('p', '', step.expected || step.path || step.kind));
        details.append(summary, body);
        container.append(details);
      });
    }

    function arrangeVariants(freshRandomization) {
      leftTake = takes.find(function (take) { return take.id === leftPicker.value; }) || takes[0];
      rightTake = takes.find(function (take) { return take.id === rightPicker.value; }) || takes[1] || takes[0];
      if (leftTake && rightTake && leftTake.id === rightTake.id) {
        var alternate = takes.find(function (take) { return take.id !== leftTake.id; });
        if (alternate) rightTake = alternate;
        else ctx.note('Choose two different demonstrations for a meaningful comparison.');
      }
      if (!leftTake || !rightTake) return;
      if (freshRandomization) randomize = Math.random() < 0.5;
      first = randomize ? rightTake : leftTake;
      second = randomize ? leftTake : rightTake;
      renderVariant(leftCard, 'A', first);
      renderVariant(rightCard, 'B', second);
    }

    var grid = el('div', 'grid');
    var leftCard = el('section', 'card');
    var rightCard = el('section', 'card');
    grid.append(leftCard, rightCard);
    arrangeVariants(true);

    leftPicker.addEventListener('change', function () { arrangeVariants(true); });
    rightPicker.addEventListener('change', function () { arrangeVariants(true); });
    var rerandomize = button('Randomize blind order');
    rerandomize.addEventListener('click', function () {
      arrangeVariants(true);
      ctx.note('Variant positions rerandomized. Record a new ballot after reviewing.');
    });

    var submit = button('Record ballot', true);
    submit.addEventListener('click', addBallot);
    function importParsedBallots(parsed, sourceDescription) {
      if (!parsed.length) {
        ctx.note('No valid ballot JSON found in ' + sourceDescription + '.');
        return;
      }
      ballots = ballots.concat(parsed.slice(0, 500).map(cleanBallot).filter(Boolean));
      summarize();
      ctx.note(parsed.length + ' candidate ballots imported from ' + sourceDescription + '; duplicates are ignored in the aggregate.');
    }

    var importButton = button('Import pasted ballots');
    importButton.addEventListener('click', function () {
      importParsedBallots(parseBallotText(paste.value), 'pasted text');
    });
    var importFiles = button('Import ballot files');
    importFiles.addEventListener('click', function () {
      if (typeof ctx.files !== 'function') {
        ctx.note('File import is unavailable here; paste ballot JSON instead.');
        return;
      }
      var request;
      try {
        request = ctx.files();
      } catch (error) {
        ctx.note('Ballot files could not be opened; no responses were imported.');
        return;
      }
      request.then(function (files) {
        var parsed = [];
        (files || []).slice(0, 20).forEach(function (file) {
          parsed = parsed.concat(parseBallotText(String(file.content || '').slice(0, 200000)));
        });
        importParsedBallots(parsed, (files || []).length + ' selected file(s)');
      }, function () {
        ctx.note('Ballot files could not be read; no responses were imported.');
      });
    });
    var example = button('Load example');
    example.addEventListener('click', function () {
      var exampleA = exampleTake('example-a', 'Example flow A');
      var exampleB = exampleTake('example-b', 'Example flow B', 'alternate');
      takes = [exampleA, exampleB];
      leftPicker.textContent = '';
      rightPicker.textContent = '';
      takeOptions().forEach(function (optionData) {
        var leftOption = document.createElement('option');
        leftOption.value = optionData.value;
        leftOption.textContent = optionData.label;
        leftPicker.append(leftOption);
        var rightOption = document.createElement('option');
        rightOption.value = optionData.value;
        rightOption.textContent = optionData.label;
        rightPicker.append(rightOption);
      });
      leftPicker.value = exampleA.id;
      rightPicker.value = exampleB.id;
      arrangeVariants(true);
      shareExample(ctx, exampleA);
      ctx.note('Example variants loaded in a fresh randomized order.');
    });
    var exportKit = button('Export participant kit', true);
    exportKit.addEventListener('click', function () {
      ctx.download(downloadName(titleInput.value) + '-kit.html', variantTaskHtml(titleInput.value, first, second));
      ctx.note('Participant kit exported. Ask participants to paste back the response JSON.');
    });
    var exportResponses = button('Export responses JSON');
    exportResponses.addEventListener('click', function () {
      ctx.download(downloadName(titleInput.value) + '-responses.json', JSON.stringify(ballots, null, 2));
    });

    var controls = el('div', 'row');
    controls.append(example, rerandomize, exportKit, exportResponses);
    var pickerGrid = el('div', 'grid');
    pickerGrid.append(labelWrap('Original workflow', leftPicker), labelWrap('Alternate workflow', rightPicker));
    var form = el('section', 'card stack');
    form.append(el('h3', '', 'Moderator quick ballot'), labelWrap('Participant code', participant), labelWrap('Preference', preference), labelWrap('Debrief: what drove the choice?', reason), submit);
    var importCard = el('section', 'card stack');
    importCard.append(el('h3', '', 'Aggregate returned ballots'), labelWrap('Paste ballot JSON', paste), importButton, importFiles, aggregate);
    root.append(el('h2', '', 'Mute user test kit'), el('p', 'muted', 'Anonymized side-by-side variants with a blind preference task and deduplicated aggregation.'), labelWrap('Study title', titleInput), pickerGrid, controls, grid, form, output, importCard);
    summarize();
  }

  function mountBugSimulator(root, ctx) {
    var takes = ensureTakes(ctx);
    var takePicker = select(takes.map(function (take) { return { value: take.id, label: take.title }; }), takes[0].id);
    var round = bugRounds(takes[0]);
    var divergence = select(round.frames.map(function (frame) { return { value: frame.id, label: (frame.index + 1) + '. ' + frame.label }; }), round.frames[round.answerIndex].id);
    var annotation = textarea('The outcome first diverges here because the visible state no longer matches the user goal.', 3);
    var titleInput = input('Find the bug challenge');
    var stage = el('div', 'card stack');
    var explanation = textarea('', 4);
    var selected = { index: 0, x: 0.5, y: 0.5 };
    var submissions = [];
    var result = el('div');
    var nav = el('div', 'row');

    function refreshRound() {
      var take = takes.find(function (item) { return item.id === takePicker.value; }) || takes[0];
      round = bugRounds(take, divergence.value);
      if (!round.frames.some(function (frame) { return frame.id === divergence.value; })) divergence.value = round.frames[round.answerIndex].id;
      divergence.textContent = '';
      round.frames.forEach(function (frame) {
        var option = document.createElement('option');
        option.value = frame.id;
        option.textContent = (frame.index + 1) + '. ' + frame.label;
        divergence.append(option);
      });
      divergence.value = round.frames[round.answerIndex].id;
      selected.index = 0;
      renderNav();
      renderStage();
    }

    function renderNav() {
      nav.textContent = '';
      round.frames.forEach(function (frame) {
        var item = button((frame.index + 1) + '. ' + frame.label, frame.index === selected.index);
        item.addEventListener('click', function () { selected.index = frame.index; renderNav(); renderStage(); });
        nav.append(item);
      });
    }

    function renderStage() {
      stage.textContent = '';
      var frame = round.frames[selected.index] || round.frames[0];
      stage.append(el('h3', '', (frame.index + 1) + '. ' + frame.label));
      var shot = el('div', 'stack');
      renderFrame(shot, frame.frame, frame.label);
      shot.addEventListener('click', function (event) {
        var rect = shot.getBoundingClientRect();
        selected.x = clamp((event.clientX - rect.left) / Math.max(1, rect.width), 0, 1);
        selected.y = clamp((event.clientY - rect.top) / Math.max(1, rect.height), 0, 1);
        result.textContent = 'Marked viewport position ' + Math.round(selected.x * 100) + '%, ' + Math.round(selected.y * 100) + '%.';
      });
      stage.append(shot, el('p', 'muted', frame.path + ' · expected: ' + (frame.expected || 'not recorded')));
    }

    takePicker.addEventListener('change', refreshRound);
    divergence.addEventListener('change', function () {
      round = bugRounds(takes.find(function (item) { return item.id === takePicker.value; }) || takes[0], divergence.value);
    });
    var submit = button('Submit diagnosis', true);
    submit.addEventListener('click', function () {
      result.textContent = '';
      var correct = selected.index === round.answerIndex;
      submissions.push({ step: selected.index, x: Math.round(selected.x * 1000) / 1000, y: Math.round(selected.y * 1000) / 1000, explanation: explanation.value, correct: correct, created: new Date().toISOString() });
      result.append(el('p', correct ? 'good' : 'warn', correct ? 'Correct location.' : 'Not the marked divergence.'), el('p', '', 'Designer marked step ' + (round.answerIndex + 1) + ': ' + round.frames[round.answerIndex].label), el('p', '', annotation.value), el('p', 'muted', 'Participant explanation: ' + (explanation.value || 'none supplied') + ' · ' + submissions.length + ' response(s) collected.'));
    });
    var example = button('Load example');
    example.addEventListener('click', function () {
      takes = [exampleTake('example-a', 'Example flow A')];
      takePicker.textContent = '';
      var option = document.createElement('option');
      option.value = takes[0].id;
      option.textContent = takes[0].title;
      takePicker.append(option);
      takePicker.value = takes[0].id;
      refreshRound();
      shareExample(ctx, takes[0]);
    });
    var exportButton = button('Export offline challenge', true);
    exportButton.addEventListener('click', function () {
      ctx.download(downloadName(titleInput.value) + '.html', bugHtml(titleInput.value, round, annotation.value));
      ctx.note('Challenge exported. Participant answers remain local to the offline page.');
    });

    var exportResponses = button('Export responses JSON');
    exportResponses.addEventListener('click', function () {
      if (!submissions.length) {
        ctx.note('Submit at least one diagnosis before exporting responses.');
        return;
      }
      ctx.download(downloadName(titleInput.value) + '-responses.json', JSON.stringify(submissions, null, 2));
    });

    var controls = el('div', 'row');
    controls.append(example, exportButton, exportResponses);
    root.append(el('h2', '', 'Find-the-bug simulator'), el('p', 'muted', 'Design a divergence hunt, let participants navigate evidence freely, then reveal the annotated issue after submission.'), labelWrap('Source demonstration', takePicker), labelWrap('Divergent outcome step', divergence), labelWrap('Designer annotation', annotation), labelWrap('Challenge title', titleInput), controls, nav, stage, labelWrap('Participant explanation', explanation), submit, result);
    renderNav();
    renderStage();
  }

  function mountReleaseNotes(root, ctx) {
    var takes = ensureTakes(ctx);
    var selections = [];
    var titleInput = input('Evidence-linked release notes');
    var takePicker = select(takes.map(function (take) { return { value: take.id, label: take.title }; }), takes[0].id);
    var stepPicker = select([], '');
    var claim = input('');
    var tags = input('feature, evidence');
    var chosen = el('div', 'stack');

    function refreshSteps() {
      var take = takes.find(function (item) { return item.id === takePicker.value; }) || takes[0];
      stepPicker.textContent = '';
      take.steps.forEach(function (step) {
        var option = document.createElement('option');
        option.value = step.id;
        option.textContent = step.label;
        stepPicker.append(option);
      });
      if (take.steps[0]) stepPicker.value = take.steps[0].id;
    }

    function renderChosen() {
      chosen.textContent = '';
      if (!selections.length) chosen.append(el('p', 'muted', 'No evidence selected yet. Add moments from one or more recordings.'));
      selections.forEach(function (item, index) {
        var card = el('section', 'card stack');
        var editableClaim = textarea(item.claim, 2);
        editableClaim.addEventListener('input', function () { item.claim = editableClaim.value.slice(0, 400); });
        var editableTags = input((item.tags || []).join(', '));
        editableTags.addEventListener('input', function () { item.tags = editableTags.value.split(',').map(function (tag) { return tag.trim(); }).filter(Boolean).slice(0, 8); });
        var remove = button('Remove');
        remove.addEventListener('click', function () { selections.splice(index, 1); renderChosen(); });
        var visual = el('div', 'grid');
        var beforeBox = el('div', 'stack');
        renderFrame(beforeBox, item.beforeFrame, 'Before ' + item.label);
        beforeBox.prepend(el('span', 'muted', 'Before action'));
        var afterBox = el('div', 'stack');
        renderFrame(afterBox, item.afterFrame, 'After ' + item.label);
        afterBox.prepend(el('span', 'muted', 'After action (next recorded frame)'));
        visual.append(beforeBox, afterBox);
        card.append(el('strong', '', item.takeTitle + ' / ' + item.label), visual, labelWrap('Feature claim', editableClaim), labelWrap('Tags', editableTags), remove);
        chosen.append(card);
      });
    }

    takePicker.addEventListener('change', refreshSteps);
    refreshSteps();
    var add = button('Add evidence moment', true);
    add.addEventListener('click', function () {
      var item = collectEvidence(takes, [{ takeId: takePicker.value, stepId: stepPicker.value, claim: claim.value, tags: tags.value.split(',').map(function (tag) { return tag.trim(); }).filter(Boolean) }])[0];
      if (!item) {
        ctx.note('Choose a valid recording and step first.');
        return;
      }
      if (!item.claim) item.claim = item.label;
      selections.push(item);
      renderChosen();
    });
    var example = button('Load example');
    example.addEventListener('click', function () {
      takes = [exampleTake('example-a', 'Example flow A'), exampleTake('example-b', 'Example flow B', 'alternate')];
      takePicker.textContent = '';
      takes.forEach(function (take) {
        var option = document.createElement('option');
        option.value = take.id;
        option.textContent = take.title;
        takePicker.append(option);
      });
      takePicker.value = takes[0].id;
      refreshSteps();
      selections = collectEvidence(takes, [
        { takeId: 'example-a', stepId: 'example-a-s2', claim: 'Project briefs can be created without leaving the workspace.', tags: ['brief', 'workflow'] },
        { takeId: 'example-b', stepId: 'example-b-s5', claim: 'Generated plans are reviewable before launch.', tags: ['plan', 'review'] }
      ]);
      renderChosen();
      shareExample(ctx, takes[0]);
      ctx.note('Example evidence moments loaded.');
    });
    var exportButton = button('Export release page', true);
    exportButton.addEventListener('click', function () {
      if (!selections.length) {
        ctx.note('Add at least one evidence moment before exporting.');
        return;
      }
      ctx.download(downloadName(titleInput.value) + '.html', releaseNotesHtml(titleInput.value, selections));
      ctx.note('Release notes exported as a standalone evidence page.');
    });

    var pickerRow = el('div', 'grid');
    pickerRow.append(labelWrap('Recording', takePicker), labelWrap('Step', stepPicker), labelWrap('Feature claim', claim), labelWrap('Tags', tags));
    var controls = el('div', 'row');
    controls.append(add, example, exportButton);
    root.append(el('h2', '', 'Proof-linked release notes'), el('p', 'muted', 'Compose launch claims from evidence in different recordings; readers can inspect every claim.'), labelWrap('Page title', titleInput), pickerRow, controls, chosen);
    renderChosen();
  }

  function mountTeleprompter(root, ctx) {
    var takes = ensureTakes(ctx);
    var takePicker = select(takes.map(function (take) { return { value: take.id, label: take.title }; }), takes[0].id);
    var cues = makeCues(takes[0].steps, []);
    var titleInput = input('Demo rehearsal');
    var editor = el('div', 'stack');
    var runStage = el('section', 'card stack');
    var stats = el('p', 'muted');
    var running = { active: false, cueIndex: 0, started: 0, elapsed: 0, timer: null, pauses: 0, redos: 0, sessionStarted: 0, actualTotal: 0, completed: false };

    function currentTake() {
      return takes.find(function (item) { return item.id === takePicker.value; }) || takes[0];
    }

    function renderEditor() {
      editor.textContent = '';
      cues.forEach(function (cue) {
        var card = el('section', 'card grid');
        var narration = textarea(cue.narration, 2);
        narration.addEventListener('input', function () { cue.narration = narration.value.slice(0, 500); });
        var duration = input(Math.round(cue.duration / 1000), 'number');
        duration.min = '1';
        duration.addEventListener('input', function () { cue.duration = clamp(Number(duration.value) * 1000, 1000, 3600000); });
        card.append(el('strong', '', (cue.index + 1) + '. ' + cue.stage), labelWrap('Narration', narration), labelWrap('Cue seconds', duration));
        editor.append(card);
      });
    }

    function stopTimer() {
      if (running.timer) clearInterval(running.timer);
      running.timer = null;
    }

    function drawRun() {
      runStage.textContent = '';
      var cue = cues[running.cueIndex] || cues[0];
      if (!cue) {
        runStage.append(el('p', 'warn', 'No cues available.'));
        return;
      }
      var remaining = Math.max(0, cue.duration - running.elapsed);
      runStage.append(el('span', 'muted', 'Cue ' + (running.cueIndex + 1) + ' of ' + cues.length), el('h2', '', cue.stage), el('p', '', cue.narration), el('strong', remaining < 1000 ? 'warn' : 'good', Math.ceil(remaining / 1000) + ' seconds remaining'));
    }

    function tick() {
      if (!ctx.alive()) {
        stopTimer();
        return;
      }
      if (!running.active) return;
      running.elapsed = Date.now() - running.started;
      var cue = cues[running.cueIndex];
      if (cue && running.elapsed >= cue.duration) nextCue();
      else drawRun();
    }

    function startTimer() {
      stopTimer();
      running.timer = setInterval(tick, 250);
    }

    function nextCue() {
      if (running.cueIndex < cues.length - 1) {
        running.cueIndex += 1;
        running.started = Date.now();
        running.elapsed = 0;
      } else {
        running.active = false;
        running.completed = true;
        stopTimer();
        var total = cues.reduce(function (sum, cue) { return sum + cue.duration; }, 0);
        running.actualTotal = running.sessionStarted ? Date.now() - running.sessionStarted : total;
        stats.textContent = 'Rehearsal complete. Planned ' + Math.round(total / 1000) + 's, actual ' + Math.round(running.actualTotal / 1000) + 's, pauses ' + running.pauses + ', redos ' + running.redos + '.';
      }
      drawRun();
    }

    takePicker.addEventListener('change', function () {
      stopTimer();
      cues = makeCues(currentTake().steps, []);
      running.active = false;
      running.cueIndex = 0;
      running.elapsed = 0;
      running.sessionStarted = 0;
      running.actualTotal = 0;
      running.completed = false;
      renderEditor();
      drawRun();
    });

    var start = button('Start rehearsal', true);
    start.addEventListener('click', function () {
      if (running.completed) {
        running.cueIndex = 0;
        running.elapsed = 0;
        running.pauses = 0;
        running.redos = 0;
        running.actualTotal = 0;
        running.sessionStarted = 0;
        running.completed = false;
      }
      if (!running.sessionStarted) running.sessionStarted = Date.now();
      running.active = true;
      running.started = Date.now() - running.elapsed;
      startTimer();
      drawRun();
    });
    var pause = button('Pause');
    pause.addEventListener('click', function () {
      if (!running.active) return;
      running.active = false;
      running.pauses += 1;
      stopTimer();
      stats.textContent = 'Paused at cue ' + (running.cueIndex + 1) + '. Resume when ready.';
    });
    var redo = button('Redo cue');
    redo.addEventListener('click', function () {
      running.redos += 1;
      running.elapsed = 0;
      running.started = Date.now();
      drawRun();
    });
    var next = button('Next cue');
    next.addEventListener('click', nextCue);
    var retime = button('Propose retiming');
    retime.addEventListener('click', function () {
      var planned = cues.reduce(function (sum, cue) { return sum + cue.duration; }, 0);
      var actual = running.actualTotal || planned + running.pauses * 3000 + running.redos * 5000;
      var proposal = proposeRetiming(cues, actual);
      proposal.forEach(function (item) {
        if (cues[item.index]) cues[item.index].duration = item.newDuration;
      });
      renderEditor();
      stats.textContent = running.actualTotal ? 'Retiming proposed by proportionally scaling cues to measured wall-clock time. Review before the next run.' : 'No completed timing yet; retiming proportionally scales plan time plus a disclosed pause/redo allowance.';
    });
    var vtt = button('Export WebVTT');
    vtt.addEventListener('click', function () {
      ctx.download(downloadName(titleInput.value) + '.vtt', webVtt(cues));
    });
    var exportHtml = button('Export presentation', true);
    exportHtml.addEventListener('click', function () {
      ctx.download(downloadName(titleInput.value) + '-presentation.html', prompterHtml(titleInput.value, cues));
    });
    var example = button('Load example');
    example.addEventListener('click', function () {
      stopTimer();
      takes = [exampleTake('example-a', 'Example flow A')];
      takePicker.textContent = '';
      var option = document.createElement('option');
      option.value = takes[0].id;
      option.textContent = takes[0].title;
      takePicker.append(option);
      takePicker.value = takes[0].id;
      cues = makeCues(takes[0].steps, ['Welcome the audience and frame the problem.', 'Create the artifact live.', 'Explain the audience input.', 'Show the key decision.', 'Close with the outcome.']);
      running.active = false;
      running.cueIndex = 0;
      running.elapsed = 0;
      running.sessionStarted = 0;
      running.actualTotal = 0;
      running.completed = false;
      shareExample(ctx, takes[0]);
      renderEditor();
      drawRun();
    });

    var controls = el('div', 'row');
    controls.append(start, pause, redo, next, retime, vtt, exportHtml, example);
    root.append(el('h2', '', 'Rehearsal teleprompter'), el('p', 'muted', 'Edit narration against demo stages, rehearse with cue budgets, and export captions or an offline presenter.'), labelWrap('Demonstration', takePicker), labelWrap('Presentation title', titleInput), controls, runStage, stats, editor);
    renderEditor();
    drawRun();
  }

  var engine = {
    esc: esc,
    safeJson: safeJson,
    safeImage: safeImage,
    cleanText: cleanText,
    normalizeTake: normalizeTake,
    exampleTake: exampleTake,
    panelData: panelData,
    comicHtml: comicHtml,
    stableBallotId: stableBallotId,
    cleanBallot: cleanBallot,
    aggregateBallots: aggregateBallots,
    parseBallotText: parseBallotText,
    variantTaskHtml: variantTaskHtml,
    bugRounds: bugRounds,
    bugHtml: bugHtml,
    collectEvidence: collectEvidence,
    releaseNotesHtml: releaseNotesHtml,
    makeCues: makeCues,
    proposeRetiming: proposeRetiming,
    webVtt: webVtt,
    prompterHtml: prompterHtml,
    artifactShell: artifactShell
  };

  if (typeof module !== 'undefined' && module.exports) module.exports = engine;

  if (typeof window !== 'undefined' && window.McLab && typeof window.McLab.register === 'function') {
    window.McLab.register({
      id: SUITE_ID,
      title: 'Workflow Evidence Remix',
      engine: engine,
      tools: [
        { id: SUITE_ID + '-1', title: 'Decision comic', description: 'Turns a recording into editable numbered storyboard panels with evidence-backed dialogue.', mount: mountComic },
        { id: SUITE_ID + '-2', title: 'Mute test kit', description: 'Builds anonymized blind variant comparisons and deduplicates returned participant ballots.', mount: mountMuteKit },
        { id: SUITE_ID + '-3', title: 'Find-the-bug simulator', description: 'Creates a participant navigation challenge around a designer-marked divergent outcome.', mount: mountBugSimulator },
        { id: SUITE_ID + '-4', title: 'Proof release notes', description: 'Composes launch claims linked to selectable evidence moments from multiple recordings.', mount: mountReleaseNotes },
        { id: SUITE_ID + '-5', title: 'Rehearsal teleprompter', description: 'Synchronizes editable narration, cue budgets, rehearsal controls, captions, and offline presentation.', mount: mountTeleprompter }
      ]
    });
  }
})();


