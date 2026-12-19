(function () {
  'use strict';

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function safeJson(value) {
    return JSON.stringify(value).replace(/</g, '\\u003c').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
  }
  function base64Encode(text) {
    var bytes = [], i, code;
    for (i = 0; i < text.length; i++) {
      code = text.charCodeAt(i);
      if (code >= 55296 && code <= 56319 && i + 1 < text.length) {
        var low = text.charCodeAt(i + 1);
        if (low >= 56320 && low <= 57343) { code = 65536 + ((code - 55296) << 10) + low - 56320; i++; }
      }
      if (code < 128) bytes.push(code);
      else if (code < 2048) bytes.push(192 | (code >> 6), 128 | (code & 63));
      else if (code < 65536) bytes.push(224 | (code >> 12), 128 | ((code >> 6) & 63), 128 | (code & 63));
      else bytes.push(240 | (code >> 18), 128 | ((code >> 12) & 63), 128 | ((code >> 6) & 63), 128 | (code & 63));
    }
    var alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/', out = '';
    for (i = 0; i < bytes.length; i += 3) {
      var a = bytes[i], hasB = i + 1 < bytes.length, hasC = i + 2 < bytes.length, b = hasB ? bytes[i + 1] : 0, c = hasC ? bytes[i + 2] : 0;
      out += alphabet[a >> 2] + alphabet[((a & 3) << 4) | (b >> 4)] + (hasB ? alphabet[((b & 15) << 2) | (c >> 6)] : '=') + (hasC ? alphabet[c & 63] : '=');
    }
    return out;
  }
  function ident(s) {
    var out = String(s || 'item').replace(/[^a-zA-Z0-9]+/g, '_').replace(/^_+|_+$/g, '');
    if (!out) out = 'item';
    if (/^[0-9]/.test(out)) out = 'x_' + out;
    return out;
  }
  function normPath(path) {
    path = String(path || '/').split('?')[0].split('#')[0];
    return path.charAt(0) === '/' ? path : '/' + path;
  }
  function cap(list, n) { return Array.isArray(list) ? list.slice(0, n || 80) : []; }
  function clone(v) { return JSON.parse(JSON.stringify(v)); }

  function sampleTake() {
    return {
      id: 'sample-checkout', title: 'Sample checkout demonstration', url: 'https://shop.example.test/checkout',
      steps: [
        { id: 's1', kind: 'navigate', label: 'Open cart', path: '/cart', selector: '', value: '', time: 100, x: 0, y: 0 },
        { id: 's2', kind: 'fill', label: 'Email', selector: '#email', path: '/cart', value: 'customer@example.test', time: 900, x: .4, y: .3 },
        { id: 's3', kind: 'select', label: 'Delivery speed', selector: '#shipping', path: '/cart', value: 'express', time: 1500, x: .4, y: .4 },
        { id: 's4', kind: 'check', label: 'Use billing address', selector: '#sameBilling', path: '/cart', value: 'true', time: 1900, x: .4, y: .5 },
        { id: 's5', kind: 'click', label: 'Continue to payment', selector: 'button.continue', path: '/cart', time: 2300, x: .5, y: .8 },
        { id: 's6', kind: 'navigate', label: 'Payment page', path: '/payment', selector: '', value: '', time: 2600, x: 0, y: 0 },
        { id: 's7', kind: 'fill', label: 'Card number', selector: '#card', path: '/payment', value: '4111111111111111', time: 3300, x: .4, y: .3 },
        { id: 's8', kind: 'click', label: 'Pay now', selector: '#pay', path: '/payment', time: 3900, x: .5, y: .7, expected: 'Thank you' },
        { id: 's9', kind: 'assert', label: 'Confirmation visible', selector: 'h1', path: '/payment', expected: 'Thank you', value: '', time: 4300, x: .5, y: .2 }
      ]
    };
  }
  function alternateTake() {
    var t = sampleTake();
    t.id = 'sample-checkout-standard'; t.title = 'Sample standard delivery';
    t.steps = t.steps.map(function (s) { return clone(s); });
    t.steps[2].value = 'standard';
    t.steps.splice(7, 1);
    return t;
  }
  function normalizeTakes(takes) {
    var arr = Array.isArray(takes) ? takes : (takes ? [takes] : []);
    return arr.filter(Boolean).slice(0, 12).map(function (take, ti) {
      return {
        id: String(take.id || 'take-' + ti), title: String(take.title || take.id || 'Demonstration'), url: String(take.url || ''),
        steps: cap(take.steps, 160).map(function (s, i) {
          return {
            id: String(s.id || ti + '-' + i), kind: String(s.kind || 'click'), label: String(s.label || s.selector || s.kind || 'step'),
            selector: String(s.selector || ''), path: normPath(s.path || '/'), value: String(s.value || ''),
            expected: String(s.expected || ''), time: Number(s.time) || i, index: i, take: String(take.id || 'take-' + ti)
          };
        }).sort(function (a, b) { return a.time - b.time; })
      };
    });
  }
  function fakeValue(label, kind, value) {
    if (value) return value;
    var l = String(label || '').toLowerCase();
    if (kind === 'check') return 'true';
    if (/email/.test(l)) return 'person@example.test';
    if (/phone/.test(l)) return '+1 555 0100';
    if (/card|number|quantity|age|zip|postal/.test(l)) return '1234';
    if (/date/.test(l)) return '2027-01-15';
    if (/country/.test(l)) return 'US';
    return kind === 'select' ? 'option-1' : 'Example value';
  }
  function controlKey(s) { return ident((s.path + ' ' + (s.selector || s.label)).toLowerCase()); }
  function stateName(path, count) { return normPath(path) + (count ? '#entry-' + count : ''); }

  function buildStateMachine(takes, resolutions) {
    resolutions = resolutions || {};
    var traces = normalizeTakes(takes), transitions = [], states = {}, ambiguous = [], seen = {}, bindings = {};
    traces.forEach(function (trace) {
      var counts = {}, current = trace.steps.length ? trace.steps[0].path : '/';
      states[stateName(current, 0)] = { id: stateName(current, 0), path: current, entries: 0 };
      trace.steps.forEach(function (s) {
        var key, to, from = stateName(current, counts[current] || 0), action = s.kind + ':' + (s.selector || s.path || s.label);
        if (s.kind === 'navigate') {
          current = s.path; to = stateName(current, counts[current] || 0);
        } else {
          counts[current] = (counts[current] || 0) + (s.kind === 'assert' ? 0 : 1);
          to = stateName(current, counts[current]);
        }
        states[from] = states[from] || { id: from, path: current, entries: counts[current] || 0 };
        states[to] = states[to] || { id: to, path: current, entries: counts[current] || 0 };
        key = from + '|' + action;
        var cand = { from: from, to: to, kind: s.kind, selector: s.selector, label: s.label, value: s.value, expected: s.expected, path: s.path, key: key };
        if (!seen[key]) seen[key] = [];
        var duplicate = seen[key].some(function (x) { return x.to === cand.to && x.value === cand.value && x.expected === cand.expected; });
        if (!duplicate) seen[key].push(cand);
        if ((s.kind === 'fill' || s.kind === 'select' || s.kind === 'check') && s.selector) {
          var ck = controlKey(s);
          if (!bindings[ck]) bindings[ck] = { key: ck, label: s.label, selector: s.selector, kind: s.kind, value: fakeValue(s.label, s.kind, s.value) };
        }
      });
    });
    Object.keys(seen).sort().forEach(function (key) {
      var options = seen[key], chosen = 0;
      if (options.length > 1) {
        var r = resolutions[key];
        chosen = typeof r === 'number' && r >= 0 && r < options.length ? r : 0;
        ambiguous.push({ key: key, options: options.map(function (o, i) { return { index: i, label: o.label, to: o.to, value: o.value, expected: o.expected }; }), selected: chosen, unresolved: typeof r !== 'number' });
      }
      var c = clone(options[chosen]); c.id = 't' + (transitions.length + 1); c.ambiguous = options.length > 1;
      transitions.push(c);
    });
    var first = traces[0] && traces[0].steps[0];
    var initial = first ? stateName(first.path, 0) : '/';
    if (!states[initial]) states[initial] = { id: initial, path: first ? first.path : '/', entries: 0 };
    return { initial: initial, states: Object.keys(states).sort().map(function (k) { return states[k]; }), transitions: transitions, bindings: bindings, ambiguities: ambiguous, traceCount: traces.length };
  }
  function availableTransitions(machine, state) {
    return machine.transitions.filter(function (t) { return t.from === state; });
  }
  function reduceMachine(machine, state, action) {
    var t = machine.transitions.filter(function (x) { return x.id === (action && action.type); })[0];
    if (!t || t.from !== state) return { state: state, ok: false, error: 'Action is not available in this state', data: {} };
    var data = {};
    if (t.selector) {
      var ck = controlKey(t);
      data[ck] = action.value != null ? String(action.value) : (machine.bindings[ck] ? machine.bindings[ck].value : t.value);
    }
    return { state: t.to, ok: true, transition: clone(t), data: data, checkpoint: t.expected || '' };
  }
  function reducerSource(machine) {
    return '/* Generated offline state machine reducer. No dependencies. */\n' +
      '(function(root,factory){if(typeof module==="object"&&module.exports)module.exports=factory();else root.FlowReducer=factory()}(typeof self!=="undefined"?self:this,function(){\n' +
      '"use strict";\nvar machine=' + safeJson(machine) + ';\n' +
      'function available(state){return machine.transitions.filter(function(t){return t.from===state})}\n' +
      'function key(t){return String((t.path+" "+(t.selector||t.label)).toLowerCase()).replace(/[^a-zA-Z0-9]+/g,"_").replace(/^_+|_+$/g,"")||"item"}\n' +
      'function reduce(state,action){var t=machine.transitions.filter(function(x){return x.id===(action&&action.type)})[0];if(!t||t.from!==state)return{state:state,ok:false,error:"Action is not available in this state",data:{}};var data={};if(t.selector)data[key(t)]=action.value!=null?String(action.value):(machine.bindings[key(t)]?machine.bindings[key(t)].value:t.value);return{state:t.to,ok:true,transition:t,data:data,checkpoint:t.expected||""}}\n' +
      'return{machine:machine,initial:machine.initial,available:available,reduce:reduce}\n}));\n';
  }
  function reducerTestSource(machine) {
    return 'const assert=require("node:assert/strict");\nconst flow=require("./reducer.js");\n' +
      'assert.equal(flow.machine.transitions.length,' + machine.transitions.length + ');\n' +
      'let state=flow.initial;const first=flow.available(state)[0];assert.ok(first,"expected an initial action");\n' +
      'const bad=flow.reduce(state,{type:"missing"});assert.equal(bad.ok,false);\n' +
      'const good=flow.reduce(state,{type:first.type||first.id});\n' +
      'assert.equal(good.ok,true);assert.equal(good.state,first.to);\nconsole.log("reducer tests passed");\n';
  }

  function inferFormModel(takes) {
    var traces = normalizeTakes(takes), fields = {}, steps = [];
    traces.forEach(function (trace) {
      var byPath = {};
      trace.steps.forEach(function (s) {
        if (!/^(fill|select|check)$/.test(s.kind)) return;
        var p = s.path, id = controlKey(s);
        if (!byPath[p]) { byPath[p] = { id: ident(p), title: p === '/' ? 'Start' : p.replace(/\//g, ' ').trim() || 'Start', path: p, fieldIds: [] }; steps.push(byPath[p]); }
        if (!fields[id]) {
          fields[id] = { id: id, label: s.label || s.selector, selector: s.selector, kind: s.kind, path: p, required: true, condition: '', sample: fakeValue(s.label, s.kind, s.value), type: /email/i.test(s.label) ? 'email' : (/number|quantity|age|zip|postal/i.test(s.label) ? 'number' : 'text') };
          byPath[p].fieldIds.push(id);
        } else if (byPath[p].fieldIds.indexOf(id) < 0) byPath[p].fieldIds.push(id);
      });
    });
    var unique = [], ids = {};
    steps.forEach(function (s) { if (!ids[s.id]) { ids[s.id] = 1; unique.push(s); } else unique.forEach(function (u) { if (u.id === s.id) s.fieldIds.forEach(function (f) { if (u.fieldIds.indexOf(f) < 0) u.fieldIds.push(f); }); }); });
    return { title: traces[0] ? traces[0].title + ' form' : 'Recovered form', steps: unique.slice(0, 12), fields: fields };
  }
  function validateSubmission(model, values) {
    var errors = {}, visible = {};
    model.steps.forEach(function (st) {
      st.fieldIds.forEach(function (id) {
        var f = model.fields[id], show = true;
        if (f.condition) {
          var m = f.condition.match(/^([A-Za-z0-9_]+)\s*=\s*(.+)$/);
          if (m) show = String(values[m[1]] || '') === m[2].trim(); else show = Boolean(values[f.condition]);
        }
        visible[id] = show;
        if (!show) return;
        var v = values[id];
        if (f.required && (v == null || String(v).trim() === '')) errors[id] = f.label + ' is required';
        else if (v != null && String(v).trim() !== '') {
          if (f.type === 'email' && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(v))) errors[id] = 'Enter a valid email address';
          if (f.type === 'number' && !/^-?\d+(\.\d+)?$/.test(String(v))) errors[id] = 'Enter a valid number';
        }
      });
    });
    return { ok: Object.keys(errors).length === 0, errors: errors, visible: visible };
  }
  function formHtml(model) {
    var data = safeJson(model);
    return '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + esc(model.title) + '</title><style>body{margin:0;background:#201022;color:#f4eafa;font-family:system-ui,sans-serif}main{max-width:760px;margin:auto;padding:32px}.card{background:#311832;border:1px solid #65406b;border-radius:14px;padding:22px;margin:16px 0}label{display:block;margin:14px 0 6px;color:#d9badc}input,select{width:100%;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid #81528a;background:#241126;color:white}button{margin:12px 8px 0 0;padding:10px 16px;border:0;border-radius:9px;background:#a646a8;color:white;font-weight:700}button.secondary{background:#503054}.err{color:#ff9aac}.muted{color:#caa9ce}</style></head><body><main><h1>' + esc(model.title) + '</h1><p class="muted">Offline multi-step form recovered from a demonstration. Nothing is sent anywhere.</p><form id="f" novalidate></form><pre id="out"></pre></main><script>var model=' + data + ';' +
      'var step=0,values={},form=document.getElementById("f"),out=document.getElementById("out");function esc(s){return String(s).replace(/[&<>\"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;"}[c]})}function visible(f){if(!f.condition)return true;var m=f.condition.match(/^([A-Za-z0-9_]+)\\s*=\\s*(.+)$/);return m?String(values[m[1]]||"")===m[2].trim():!!values[f.condition]}function validate(only){var e={};model.steps.forEach(function(st,si){if(only!=null&&si!==only)return;st.fieldIds.forEach(function(id){var f=model.fields[id];if(!visible(f))return;var v=values[id];if(f.required&&(v==null||String(v).trim()===""))e[id]=f.label+" is required";else if(v&&f.type==="email"&&!/^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/.test(v))e[id]="Enter a valid email";else if(v&&f.type==="number"&&!/^-?\\d+(\\.\\d+)?$/.test(v))e[id]="Enter a valid number"})});return e}function render(){var st=model.steps[step],h="<h2>"+esc(st.title)+"</h2>";st.fieldIds.forEach(function(id){var f=model.fields[id];if(!visible(f))return;h+="<label>"+esc(f.label)+(f.required?" *":"")+"</label>";var v=esc(values[id]||"");if(f.kind==="select")h+="<select name=\\""+id+"\\"><option value=\\"\\">Choose</option><option selected>"+v+"</option><option>standard</option><option>express</option></select>";else if(f.kind==="check")h+="<input type=\\"checkbox\\" name=\\""+id+"\\" "+(values[id]==="true"?"checked":"")+">";else h+="<input name=\\""+id+"\\" value=\\""+v+"\\">";});h+="<button type=\\"button\\" class=\\"secondary\\" id=\\"back\\">Back</button><button type=\\"submit\\">"+(step===model.steps.length-1?"Submit offline":"Continue")+"</button><div class=\\"err\\" id=\\"errs\\"></div>";while(form.firstChild)form.removeChild(form.firstChild);Array.prototype.slice.call(new DOMParser().parseFromString(h,"text/html").body.childNodes).forEach(function(n){form.appendChild(document.importNode(n,true))});document.getElementById("back").disabled=step===0}form.addEventListener("input",function(e){var n=e.target.name;if(n)values[n]=e.target.type==="checkbox"?String(e.target.checked):e.target.value});form.addEventListener("submit",function(e){e.preventDefault();var errs=step===model.steps.length-1?validate():validate(step),box=document.getElementById("errs");if(Object.keys(errs).length){box.textContent=Object.keys(errs).map(function(k){return errs[k]}).join("\\n");return}if(step<model.steps.length-1){step++;render()}else{var payload=JSON.stringify({submittedAt:new Date().toISOString(),values:values},null,2);out.textContent=payload;var a=document.createElement("a");a.href=URL.createObjectURL(new Blob([payload],{type:"application/json"}));a.download="submission.json";a.click();URL.revokeObjectURL(a.href)}});render();</script></body></html>';
  }

  function inferStages(takes) {
    var model = inferFormModel(takes);
    return model.steps.map(function (s, i) {
      return { id: s.id, title: s.title, fields: s.fieldIds.map(function (id) { return model.fields[id]; }) };
    }).filter(function (s) { return s.fields.length; });
  }
  function reactTsx(takes, componentName) {
    var stages = inferStages(takes), name = ident(componentName || 'RecoveredFlow');
    name = name.charAt(0).toUpperCase() + name.slice(1);
    var fields = {}, union = [];
    stages.forEach(function (s) { s.fields.forEach(function (f) { fields[f.id] = f; if (union.indexOf(f.id) < 0) union.push(f.id); }); });
    var lines = [];
    lines.push('import React, { useMemo, useState } from "react";', '', 'export type ' + name + 'Values = {');
    union.forEach(function (id) { lines.push('  ' + id + '?: string;'); });
    lines.push('};', '', 'export type ' + name + 'Props = {', '  initialValues?: Partial<' + name + 'Values>;', '  onStageChange?: (stageIndex: number, values: ' + name + 'Values) => void;', '  onComplete?: (values: ' + name + 'Values) => void;', '  onCancel?: () => void;', '};', '');
    lines.push('const stages = ' + safeJson(stages.map(function (s) { return { title: s.title, fields: s.fields.map(function (f) { return { id: f.id, label: f.label, kind: f.kind, required: f.required, type: f.type, sample: f.sample }; }) }; })) + ' as const;', '');
    lines.push('export function ' + name + '(props: ' + name + 'Props) {', '  const [stageIndex, setStageIndex] = useState(0);', '  const [values, setValues] = useState<' + name + 'Values>(() => ({ ...props.initialValues }));', '  const stage = stages[Math.min(stageIndex, stages.length - 1)];', '  const errors = useMemo(() => {', '    const next: Record<string, string> = {};', '    for (const field of stage.fields) if (field.required && !String(values[field.id as keyof ' + name + 'Values] ?? "").trim()) next[field.id] = `${field.label} is required`;', '    return next;', '  }, [stage, values]);', '  function setField(id: keyof ' + name + 'Values, value: string) { setValues((current) => ({ ...current, [id]: value })); }', '  function advance() {', '    if (Object.keys(errors).length) return;', '    if (stageIndex < stages.length - 1) { const next = stageIndex + 1; setStageIndex(next); props.onStageChange?.(next, values); }', '    else props.onComplete?.(values);', '  }', '  return <section aria-label="Recovered multi-stage flow" className="recovered-flow">', '    <h2>{stage.title}</h2>', '    <p>Stage {stageIndex + 1} of {stages.length}</p>', '    {stage.fields.map((field) => <label key={field.id} style={{ display: "block", marginBlock: 12 }}>', '      <span>{field.label}{field.required ? " *" : ""}</span>', '      {field.kind === "check" ?', '        <input type="checkbox" checked={values[field.id as keyof ' + name + 'Values] === "true"} onChange={(event) => setField(field.id as keyof ' + name + 'Values, String(event.currentTarget.checked))} /> :', '        <input type={field.type === "number" ? "number" : field.type === "email" ? "email" : "text"} value={values[field.id as keyof ' + name + 'Values] ?? ""} onChange={(event) => setField(field.id as keyof ' + name + 'Values, event.currentTarget.value)} />}', '      {errors[field.id] ? <strong role="alert">{errors[field.id]}</strong> : null}', '    </label>)}', '    <div>', '      <button type="button" onClick={props.onCancel}>Cancel</button>', '      <button type="button" disabled={stageIndex === 0} onClick={() => setStageIndex(stageIndex - 1)}>Back</button>', '      <button type="button" disabled={Object.keys(errors).length > 0} onClick={advance}>{stageIndex === stages.length - 1 ? "Finish" : "Continue"}</button>', '    </div>', '  </section>;', '}', '');
    return { name: name, source: lines.join('\n'), stages: stages };
  }

  function cliModel(takes) {
    var machine = buildStateMachine(takes);
    return machine;
  }
  function pythonCli(machine, title) {
    var data = safeJson(machine);
    return '#!/usr/bin/env python3\n"""Offline branching CLI generated from an observed user flow. Standard library only."""\nimport json, sys, base64, re\n\nMACHINE = json.loads(base64.b64decode("' + base64Encode(data) + '").decode("utf-8"))\n\ndef available(state):\n    return [t for t in MACHINE["transitions"] if t["from"] == state]\n\ndef fake_value(t):\n    key = ((t.get("path", "") + " " + (t.get("selector") or t.get("label") or "item")).lower())\n    key = re.sub(r"[^a-z0-9]+", "_", key).strip("_") or "item"\n    binding = MACHINE.get("bindings", {}).get(key, {})\n    return binding.get("value") or t.get("value") or "example"\n\ndef main():\n    state = MACHINE["initial"]\n    transcript = []\n    print(' + JSON.stringify(title || 'Recovered flow CLI') + ')\n    print("Type a number to act, q to quit. Inputs are synthetic and stay local.")\n    while True:\n        actions = available(state)\n        if not actions:\n            print("Journey complete.")\n            break\n        print("\\nState:", state)\n        for i, action in enumerate(actions, 1):\n            print(f"{i}. {action[\'kind\']}: {action[\'label\']}")\n        choice = input("> ").strip().lower()\n        if choice in {"q", "quit", "exit"}:\n            break\n        if not choice.isdigit() or not 1 <= int(choice) <= len(actions):\n            print("Unavailable action. Choose one of the listed numbers.", file=sys.stderr)\n            continue\n        action = actions[int(choice) - 1]\n        value = action.get("value", "")\n        if action["kind"] in {"fill", "select"}:\n            proposed = input(f"Value [{fake_value(action)}]: ").strip()\n            value = proposed or fake_value(action)\n        elif action["kind"] == "check":\n            value = "true" if input("Check? [Y/n] ").strip().lower() not in {"n", "no"} else "false"\n        event = {"state": state, "action": action["id"], "kind": action["kind"], "label": action["label"], "value": value, "next": action["to"]}\n        transcript.append(event)\n        print(json.dumps({"event": event}, sort_keys=True))\n        if action.get("expected"):\n            print("Checkpoint:", action["expected"])\n        state = action["to"]\n    print(json.dumps({"transcript": transcript}, sort_keys=True))\n\nif __name__ == "__main__":\n    main()\n';
  }

  function conversationModel(takes) {
    var form = inferFormModel(takes), machine = buildStateMachine(takes);
    var slots = Object.keys(form.fields).map(function (id) { var f = form.fields[id]; return { id: id, label: f.label, type: f.type, sample: f.sample, required: f.required }; });
    var confirmations = machine.transitions.filter(function (t) { return t.kind === 'click' || t.expected; }).slice(0, 12).map(function (t) { return { id: t.id, label: t.label, expected: t.expected, state: t.from } });
    var alternatives = [];
    machine.ambiguities.forEach(function (a) { a.options.forEach(function (o) { if (alternatives.length < 12) alternatives.push({ key: a.key, label: o.label, value: o.value }); }); });
    return { title: form.title.replace(/ form$/, ' assistant'), slots: slots, confirmations: confirmations, alternatives: alternatives, finish: machine.transitions.filter(function (t) { return t.expected; }).map(function (t) { return t.expected; })[0] || 'Done' };
  }
  function chatHtml(model) {
    return '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + esc(model.title) + '</title><style>body{margin:0;background:#201022;color:#f6ecfa;font-family:system-ui,sans-serif}main{max-width:820px;margin:auto;padding:28px}h1{color:#f3c7ff}.log{min-height:320px;background:#170a19;border:1px solid #68406e;border-radius:16px;padding:16px}.msg{margin:10px 0;padding:10px 13px;border-radius:12px;max-width:80%}.bot{background:#321834}.user{background:#71377b;margin-left:auto}.row{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}input{flex:1;min-width:240px;padding:11px;border-radius:9px;border:1px solid #81528a;background:#241126;color:white}button{padding:10px 14px;border:0;border-radius:9px;background:#a646a8;color:white;font-weight:700}button.alt{background:#503054}.check{border:1px solid #b984bf;padding:12px;border-radius:12px;margin:10px 0}.muted{color:#caa9ce}</style></head><body><main><h1>' + esc(model.title) + '</h1><p class="muted">Offline conversational prototype. Correct a slot with “change email to person@example.test”; undo reverses the last answer.</p><div class="log" id="log"></div><div class="row"><input id="text" placeholder="Type an answer or command"><button id="send">Send</button><button class="alt" id="undo">Undo</button><button class="alt" id="restart">Restart</button></div><div class="row" id="alts"></div></main><script>var model=' + safeJson(model) + ';' +
      'var log=document.getElementById("log"),input=document.getElementById("text"),alts=document.getElementById("alts"),values={},history=[],pos=0,done=false;function esc(s){return String(s).replace(/[&<>\"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;"}[c]})}function say(who,text){var d=document.createElement("div");d.className="msg "+who;d.textContent=text;log.appendChild(d);log.scrollTop=log.scrollHeight}function slot(){return model.slots[pos]}function prompt(){var s=slot();if(s)say("bot","Please provide "+s.label+(s.required?" (required)":" optional")+". Example: "+s.sample);else checkpoint()}function valid(s,v){if(!v&&s.required)return false;if(!v)return true;if(s.type==="email")return /^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/.test(v);if(s.type==="number")return /^-?\\d+(\\.\\d+)?$/.test(v);return true}function checkpoint(){done=true;var c=model.confirmations[0];say("bot","Checkpoint: "+(c?c.label:"Review")+". Confirm these values: "+JSON.stringify(values)+". Type yes to finish or correct any slot.")}function accept(text){if(done&&/^(y|yes|confirm)$/i.test(text)){say("bot",model.finish+". Prototype complete.");return}var m=text.match(/^change\\s+(.+?)\\s+to\\s+(.+)$/i);if(m){var hit=model.slots.filter(function(s){return m[1].toLowerCase().indexOf(s.label.toLowerCase())>=0||s.id===m[1]})[0];if(hit){values[hit.id]=m[2];say("bot","Updated "+hit.label+".");if(done)checkpoint();else pos=model.slots.indexOf(hit)+1,prompt()}else say("bot","I could not find that slot.");return}var s=slot();if(!s){checkpoint();return}if(!valid(s,text)){say("bot","That does not look valid for "+s.label+".");return}history.push({id:s.id,old:values[s.id],pos:pos});values[s.id]=text;pos++;say("user",text);prompt()}document.getElementById("send").onclick=function(){var v=input.value.trim();if(v)accept(v);input.value=""};input.onkeydown=function(e){if(e.key==="Enter")document.getElementById("send").click()};document.getElementById("undo").onclick=function(){var h=history.pop();if(!h){say("bot","Nothing to undo.");return}values[h.id]=h.old||"";pos=h.pos;done=false;say("bot","Undid "+h.id+".");prompt()};document.getElementById("restart").onclick=function(){values={};history=[];pos=0;done=false;log.textContent="";start()};model.alternatives.slice(0,5).forEach(function(a){var b=document.createElement("button");b.className="alt";b.textContent=a.label;b.onclick=function(){accept(a.value||a.label)};alts.appendChild(b)});function start(){say("bot","I can recreate the demonstrated journey. Required answers are validated locally.");prompt()}start();</script></body></html>';
  }

  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function btn(label, primary, fn) { var b = el('button', primary ? 'primary' : '', label); b.type = 'button'; b.addEventListener('click', fn); return b; }
  function input(labelText, value) { var l = el('label', 'stack', labelText), i = document.createElement('input'); i.value = value || ''; l.appendChild(i); return { label: l, input: i }; }
  function takeControls(root, ctx, load) {
    var box = el('div', 'row'); root.appendChild(box);
    box.appendChild(btn('Load example', true, function () { load([sampleTake(), alternateTake()], 'example'); }));
    if (ctx.take) box.appendChild(btn('Load current take', false, function () { load([ctx.take], 'current'); }));
    cap(ctx.takes, 6).forEach(function (t, i) { box.appendChild(btn('Load: ' + (t.title || 'take ' + (i + 1)), false, function () { if (ctx.useTake) ctx.useTake(t); load([t], t.id); })); });
    return box;
  }
  function pre(text) { var p = el('pre', 'card'); p.textContent = text.slice(0, 12000); return p; }
  function download(ctx, name, text) { ctx.download(name, text); ctx.note('Downloaded ' + name); }

  function mountStateMachine(root, ctx) {
    var machine = null, state = null, log = [], resolutions = {}, loadedTakes = null;
    var head = el('section', 'stack'); root.appendChild(head);
    head.appendChild(el('h2', null, 'Offline state machine generator'));
    head.appendChild(el('p', 'muted', 'Collapses one or more demonstrations into states and legal actions. Ambiguous branches stay explicit instead of being hidden.'));
    var picker = el('div'); head.appendChild(picker);
    var body = el('div', 'grid'); root.appendChild(body);
    var actionRow = el('div', 'row'); root.appendChild(actionRow);
    function render() {
      body.textContent = '';
      actionRow.textContent = '';
      if (!machine) { body.appendChild(el('p', 'muted', 'Load a demonstration or the example to begin.')); return; }
      var left = el('div', 'card stack'), right = el('div', 'card stack'); body.appendChild(left); body.appendChild(right);
      left.appendChild(el('h3', null, 'Machine'));
      left.appendChild(el('p', null, machine.states.length + ' states, ' + machine.transitions.length + ' actions, ' + machine.traceCount + ' trace(s).'));
      machine.ambiguities.forEach(function (a, ai) {
        var wrap = el('label', 'stack', 'Resolve branch: ' + a.key); var sel = document.createElement('select');
        a.options.forEach(function (o) { var op = document.createElement('option'); op.value = String(o.index); op.textContent = o.label + ' → ' + o.to + (o.value ? ' (' + o.value + ')' : ''); sel.appendChild(op); });
        sel.value = String(resolutions[a.key] != null ? resolutions[a.key] : 0);
        sel.addEventListener('change', function () { resolutions[a.key] = Number(sel.value); machine = buildStateMachine(loadedTakes || [], resolutions); state = machine.initial; log = []; render(); });
        wrap.appendChild(sel); left.appendChild(wrap);
      });
      Object.keys(machine.bindings).slice(0, 10).forEach(function (k) {
        var b = machine.bindings[k], f = input(b.label + ' fake binding', b.value);
        f.input.addEventListener('change', function () { b.value = f.input.value.slice(0, 200); render(); });
        left.appendChild(f.label);
      });
      right.appendChild(el('h3', null, 'Test drive'));
      right.appendChild(el('p', null, 'Current state: ' + state));
      var row = el('div', 'row'); right.appendChild(row);
      availableTransitions(machine, state).forEach(function (t) {
        row.appendChild(btn(t.kind + ': ' + t.label, true, function () {
          var r = reduceMachine(machine, state, { type: t.id }); state = r.state; log.unshift((r.ok ? '✓ ' : '✗ ') + t.label + ' → ' + r.state + (r.checkpoint ? ' checkpoint: ' + r.checkpoint : '')); render();
        }));
      });
      if (!availableTransitions(machine, state).length) right.appendChild(el('p', 'good', 'Terminal state reached. Reset to test another branch.'));
      right.appendChild(btn('Reset run', false, function () { state = machine.initial; log = []; render(); }));
      log.slice(0, 8).forEach(function (x) { right.appendChild(el('div', 'muted', x)); });
      var actions = actionRow;
      actions.appendChild(btn('Download reducer.js', true, function () { download(ctx, 'reducer.js', reducerSource(machine)); }));
      actions.appendChild(btn('Download reducer.test.js', false, function () { download(ctx, 'reducer.test.js', reducerTestSource(machine)); }));
      actions.appendChild(btn('Copy reducer source', false, function () { ctx.copy(reducerSource(machine)); ctx.note('Reducer source copied'); }));
    }
    takeControls(picker, ctx, function (takes) { loadedTakes = takes; machine = buildStateMachine(takes, resolutions); state = machine.initial; log = []; render(); });
    render();
  }

  function mountFormMaker(root, ctx) {
    var model = null;
    var head = el('section', 'stack'); root.appendChild(head);
    head.appendChild(el('h2', null, 'Progressive disclosure form maker'));
    head.appendChild(el('p', 'muted', 'Reconstructs observed fill, select and check actions as a typed multi-step offline form.'));
    var picker = el('div'); head.appendChild(picker);
    var body = el('div', 'grid'); root.appendChild(body);
    var actionRow = el('div', 'row'); root.appendChild(actionRow);
    function render() {
      body.textContent = '';
      actionRow.textContent = '';
      if (!model) { body.appendChild(el('p', 'muted', 'Load a demonstration or example.')); return; }
      model.steps.forEach(function (st) {
        var card = el('div', 'card stack'); body.appendChild(card);
        card.appendChild(el('h3', null, st.title));
        st.fieldIds.forEach(function (id) {
          var f = model.fields[id], row = el('div', 'row'); card.appendChild(row);
          row.appendChild(el('strong', null, f.label));
          var req = el('label', 'muted'); var cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = f.required; req.appendChild(cb); req.appendChild(document.createTextNode(' required'));
          cb.addEventListener('change', function () { f.required = cb.checked; }); row.appendChild(req);
          var cond = input('Conditional rule (field=value)', f.condition); cond.input.addEventListener('change', function () { f.condition = cond.input.value.slice(0, 120); }); card.appendChild(cond.label);
        });
      });
      var test = el('div', 'card stack'); body.appendChild(test); test.appendChild(el('h3', null, 'Validation test drive'));
      var values = {}, editors = [];
      Object.keys(model.fields).slice(0, 14).forEach(function (id) {
        var f = model.fields[id], x = input(f.label, f.sample); values[id] = f.sample; editors.push({ id: id, input: x.input });
        x.input.addEventListener('input', function () { values[id] = x.input.value; }); test.appendChild(x.label);
      });
      var out = el('p'); test.appendChild(out);
      test.appendChild(btn('Validate entries', true, function () {
        editors.forEach(function (e) { values[e.id] = e.input.value; });
        var r = validateSubmission(model, values);
        out.className = r.ok ? 'good' : 'bad'; out.textContent = r.ok ? 'Valid. Submission can be downloaded as JSON from the generated app.' : Object.keys(r.errors).map(function (k) { return r.errors[k]; }).join('; ');
      }));
      var row = actionRow;
      row.appendChild(btn('Download single-file HTML form', true, function () { download(ctx, 'recovered-form.html', formHtml(model)); }));
      row.appendChild(btn('Copy form model JSON', false, function () { ctx.copy(JSON.stringify(model, null, 2)); ctx.note('Form model copied'); }));
    }
    takeControls(picker, ctx, function (takes) { model = inferFormModel(takes); if (!model.steps.length) ctx.note('No fill, select, or check steps found.'); render(); });
    render();
  }

  function mountReactComponent(root, ctx) {
    var result = null, takes = null;
    var head = el('section', 'stack'); root.appendChild(head);
    head.appendChild(el('h2', null, 'Reusable interaction component'));
    head.appendChild(el('p', 'muted', 'Turns an observed sequence into a controlled React TypeScript component with stage navigation and callbacks.'));
    var picker = el('div'); head.appendChild(picker);
    var nameInput = input('Component name', 'RecoveredCheckoutFlow'); head.appendChild(nameInput.label);
    var body = el('div', 'grid'); root.appendChild(body);
    var actionRow = el('div', 'row'); root.appendChild(actionRow);
    function render() {
      body.textContent = '';
      actionRow.textContent = '';
      if (!result) { body.appendChild(el('p', 'muted', 'Load a demonstration or example.')); return; }
      var preview = el('div', 'card stack'), code = el('div', 'card stack'); body.appendChild(preview); body.appendChild(code);
      preview.appendChild(el('h3', null, 'Rendered text mock preview'));
      result.stages.forEach(function (st, i) {
        preview.appendChild(el('h4', null, (i + 1) + '. ' + st.title));
        st.fields.forEach(function (f) { preview.appendChild(el('div', 'muted', f.label + ' — ' + f.kind + (f.required ? ', required' : '') + ', sample: ' + f.sample)); });
      });
      preview.appendChild(el('p', 'good', 'Callbacks: onStageChange(index, values), onComplete(values), onCancel().'));
      code.appendChild(el('h3', null, result.name + '.tsx'));
      code.appendChild(pre(result.source));
      var row = actionRow;
      row.appendChild(btn('Download TSX component', true, function () { download(ctx, result.name + '.tsx', result.source); }));
      row.appendChild(btn('Copy TSX', false, function () { ctx.copy(result.source); ctx.note('Component copied'); }));
    }
    function rebuild(ts) { takes = ts; result = reactTsx(takes, nameInput.input.value); if (!result.stages.length) ctx.note('No input steps found; output is empty but valid.'); render(); }
    nameInput.input.addEventListener('change', function () { if (takes) rebuild(takes); });
    takeControls(picker, ctx, rebuild); render();
  }

  function mountCli(root, ctx) {
    var machine = null, source = '';
    var head = el('section', 'stack'); root.appendChild(head);
    head.appendChild(el('h2', null, 'Flow-to-CLI compiler'));
    head.appendChild(el('p', 'muted', 'Builds a branching Python standard-library CLI that only permits actions valid in the current state and prints structured JSON events.'));
    var picker = el('div'); head.appendChild(picker);
    var body = el('div', 'grid'); root.appendChild(body);
    var actionRow = el('div', 'row'); root.appendChild(actionRow);
    function render() {
      body.textContent = '';
      actionRow.textContent = '';
      if (!machine) { body.appendChild(el('p', 'muted', 'Load a demonstration or example.')); return; }
      var sim = el('div', 'card stack'), out = el('div', 'card stack'); body.appendChild(sim); body.appendChild(out);
      sim.appendChild(el('h3', null, 'Branching preview'));
      machine.states.slice(0, 12).forEach(function (s) {
        var avail = availableTransitions(machine, s.id);
        sim.appendChild(el('div', null, s.id + ' — ' + avail.map(function (t) { return t.kind + ': ' + t.label; }).join(' | ')));
      });
      sim.appendChild(el('p', 'muted', 'The generated CLI enforces these branches, asks for synthetic input values, and writes every event plus the final transcript as JSON to stdout.'));
      out.appendChild(el('h3', null, 'Generated Python'));
      out.appendChild(pre(source));
      var row = actionRow;
      row.appendChild(btn('Download flow_cli.py', true, function () { download(ctx, 'flow_cli.py', source); }));
      row.appendChild(btn('Copy Python source', false, function () { ctx.copy(source); ctx.note('Python source copied'); }));
    }
    takeControls(picker, ctx, function (takes) { machine = cliModel(takes); source = pythonCli(machine, normalizeTakes(takes)[0].title + ' CLI'); render(); });
    render();
  }

  function mountTwin(root, ctx) {
    var model = null, values = {}, history = [], pos = 0, done = false;
    var head = el('section', 'stack'); root.appendChild(head);
    head.appendChild(el('h2', null, 'Offline conversational twin'));
    head.appendChild(el('p', 'muted', 'Compiles a demonstration into a chat-style prototype with slot correction, undo, alternatives and visible confirmation checkpoints.'));
    var picker = el('div'); head.appendChild(picker);
    var body = el('div', 'grid'); root.appendChild(body);
    var actionRow = el('div', 'row'); root.appendChild(actionRow);
    function currentSlot() { return model && model.slots[pos]; }
    function validSlot(s, v) {
      if (!v && s.required) return false; if (!v) return true;
      if (s.type === 'email') return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v);
      if (s.type === 'number') return /^-?\d+(\.\d+)?$/.test(v);
      return true;
    }
    function render() {
      body.textContent = '';
      actionRow.textContent = '';
      if (!model) { body.appendChild(el('p', 'muted', 'Load a demonstration or example.')); return; }
      var chat = el('div', 'card stack'), side = el('div', 'card stack'); body.appendChild(chat); body.appendChild(side);
      chat.appendChild(el('h3', null, 'Plain DOM test drive'));
      chat.appendChild(el('p', null, done ? 'Checkpoint reached. Confirm or correct a slot.' : currentSlot() ? 'Assistant: Please provide ' + currentSlot().label + '. Example: ' + currentSlot().sample : 'Ready.'));
      if (done) chat.appendChild(el('p', 'warn', 'Confirmation checkpoint: ' + JSON.stringify(values).slice(0, 500)));
      var inp = input('Your answer or correction', ''); chat.appendChild(inp.label);
      var row = el('div', 'row'); chat.appendChild(row);
      row.appendChild(btn('Send', true, function () {
        var text = inp.input.value.trim(); if (!text) return;
        var m = text.match(/^change\s+(.+?)\s+to\s+(.+)$/i);
        if (m) {
          var hit = model.slots.filter(function (s) { return m[1].toLowerCase().indexOf(s.label.toLowerCase()) >= 0 || s.id === m[1]; })[0];
          if (hit) { values[hit.id] = m[2]; if (!done) pos = Math.min(pos, model.slots.indexOf(hit) + 1); }
        } else if (done && /^(yes|y|confirm)$/i.test(text)) {
          chat.appendChild(el('p', 'good', model.finish + ' — prototype complete.')); return render();
        } else {
          var s = currentSlot(); if (!s) done = true;
          else if (!validSlot(s, text)) { chat.appendChild(el('p', 'bad', 'Invalid value for ' + s.label)); return; }
          else { history.push({ id: s.id, old: values[s.id], pos: pos }); values[s.id] = text; pos++; }
        }
        if (pos >= model.slots.length) done = true;
        inp.input.value = ''; render();
      }));
      row.appendChild(btn('Undo', false, function () { var h = history.pop(); if (h) { values[h.id] = h.old || ''; pos = h.pos; done = false; } render(); }));
      row.appendChild(btn('Restart', false, function () { values = {}; history = []; pos = 0; done = false; render(); }));
      model.alternatives.slice(0, 5).forEach(function (a) { row.appendChild(btn(a.label, false, function () { inp.input.value = a.value || a.label; })); });
      side.appendChild(el('h3', null, 'Compiled conversation model'));
      side.appendChild(el('p', null, model.slots.length + ' typed slots, ' + model.confirmations.length + ' checkpoint(s), ' + model.alternatives.length + ' intent alternative(s).'));
      model.slots.slice(0, 10).forEach(function (s) { side.appendChild(el('div', 'muted', s.label + ' — ' + s.type + (s.required ? ', required' : ''))); });
      var actions = actionRow;
      actions.appendChild(btn('Download chat prototype HTML', true, function () { download(ctx, 'conversational-twin.html', chatHtml(model)); }));
      actions.appendChild(btn('Copy model JSON', false, function () { ctx.copy(JSON.stringify(model, null, 2)); ctx.note('Conversation model copied'); }));
    }
    takeControls(picker, ctx, function (takes) { model = conversationModel(takes); values = {}; history = []; pos = 0; done = false; render(); });
    render();
  }

  var engine = {
    sampleTake: sampleTake, alternateTake: alternateTake, normalizeTakes: normalizeTakes,
    buildStateMachine: buildStateMachine, availableTransitions: availableTransitions, reduceMachine: reduceMachine,
    reducerSource: reducerSource, reducerTestSource: reducerTestSource,
    inferFormModel: inferFormModel, validateSubmission: validateSubmission, formHtml: formHtml,
    inferStages: inferStages, reactTsx: reactTsx, cliModel: cliModel, pythonCli: pythonCli,
    conversationModel: conversationModel, chatHtml: chatHtml,
    _private: { esc: esc, safeJson: safeJson, ident: ident }
  };

  var suite = {
    id: 'fabric', title: 'Take to App Fabrication', engine: engine,
    tools: [
      { id: 'fabric-1', title: 'State machine', description: 'Collapse demonstration traces into an offline reducer with explicit ambiguity resolution.', mount: mountStateMachine },
      { id: 'fabric-2', title: 'Progressive form', description: 'Reconstruct typed multi-step forms with editable rules and offline JSON submission.', mount: mountFormMaker },
      { id: 'fabric-3', title: 'React component', description: 'Generate a controlled reusable TypeScript component from interaction stages.', mount: mountReactComponent },
      { id: 'fabric-4', title: 'CLI compiler', description: 'Compile the journey into a branching standard-library Python command line program.', mount: mountCli },
      { id: 'fabric-5', title: 'Conversational twin', description: 'Create an offline chat prototype with typed slots, correction, undo and checkpoints.', mount: mountTwin }
    ]
  };
  if (typeof module === 'object' && module.exports) module.exports = engine;
  if (typeof window !== 'undefined' && window.McLab && window.McLab.register) window.McLab.register(suite);
}());

