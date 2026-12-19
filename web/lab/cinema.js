'use strict';

const API = '/api/director';
const MAX_SHOTS = 20;
const MAX_SECONDS = 60;
const STORAGE_KEY = 'mccode-director-plan-v1';

const nativeSizes = {
  draft: { wide: '384×224', vertical: '224×384', steps: 16 },
  standard: { wide: '576×320', vertical: '320×576', steps: 26 },
  fine: { wide: '832×480', vertical: '480×832', steps: 36 }
};

const state = {
  plan: {
    title: 'Gold Hour',
    bible: 'A refined cinematic product world: charcoal glass, plum shadow, warm gold practicals, precise engineering, confident human hands, elegant minimal environments, consistent color science.',
    aspect: '16:9',
    quality: 'standard',
    grade: 'amber',
    fps: 24,
    audio: '',
    shots: []
  },
  selectedShot: 0,
  jobs: [],
  service: null,
  undoStack: [],
  redoStack: [],
  polling: false,
  playTimer: 0,
  timelineTime: 0,
  playingTimeline: false
};

const $ = id => document.getElementById(id);
const els = {
  serviceStatus: $('serviceStatus'), closeBtn: $('closeBtn'), setupBtn: $('setupBtn'), downloadBytes: $('downloadBytes'), ffmpegState: $('ffmpegState'),
  playBtn: $('playBtn'), stopBtn: $('stopBtn'), timecode: $('timecode'), previewVideo: $('previewVideo'), emptyPreview: $('emptyPreview'),
  monitorWrap: $('monitorWrap'), monitorLabel: $('monitorLabel'), monitorDetails: $('monitorDetails'),
  timelineTrack: $('timelineTrack'), timelineRuler: $('timelineRuler'), playhead: $('playhead'), durationSummary: $('durationSummary'), selectionSummary: $('selectionSummary'),
  undoBtn: $('undoBtn'), redoBtn: $('redoBtn'), templateBtn: $('templateBtn'), addShotBtn: $('addShotBtn'), duplicateBtn: $('duplicateBtn'), splitBtn: $('splitBtn'),
  moveLeftBtn: $('moveLeftBtn'), moveRightBtn: $('moveRightBtn'), deleteBtn: $('deleteBtn'),
  titleInput: $('titleInput'), bibleInput: $('bibleInput'), aspectInput: $('aspectInput'), qualityInput: $('qualityInput'), gradeInput: $('gradeInput'), fpsInput: $('fpsInput'),
  noSelection: $('noSelection'), shotEditor: $('shotEditor'), shotId: $('shotId'), shotPrompt: $('shotPrompt'), shotCaption: $('shotCaption'), shotSeconds: $('shotSeconds'),
  shotCamera: $('shotCamera'), shotLens: $('shotLens'), shotSeed: $('shotSeed'), seedLock: $('seedLock'), sourceValue: $('sourceValue'), clearSourceBtn: $('clearSourceBtn'),
  audioFile: $('audioFile'), uploadAudioBtn: $('uploadAudioBtn'), removeAudioBtn: $('removeAudioBtn'), audioState: $('audioState'),
  scriptBox: $('scriptBox'), importLinesBtn: $('importLinesBtn'), exportJsonBtn: $('exportJsonBtn'), importJsonBtn: $('importJsonBtn'), saveLocalBtn: $('saveLocalBtn'), loadLocalBtn: $('loadLocalBtn'),
  randomizeSeedsBtn: $('randomizeSeedsBtn'), validationBox: $('validationBox'), renderBtn: $('renderBtn'), jobsList: $('jobsList'), refreshBtn: $('refreshBtn')
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 bytes';
  const units = ['bytes', 'KB', 'MB', 'GB'];
  let n = bytes;
  let unit = 0;
  while (n >= 1024 && unit < units.length - 1) { n /= 1024; unit += 1; }
  return `${n >= 100 ? Math.round(n) : n.toFixed(1)} ${units[unit]}`;
}

function pad2(n) { return String(Math.floor(n)).padStart(2, '0'); }
function timecode(seconds) {
  const s = Math.max(0, Number(seconds) || 0);
  return `${pad2(s / 60)}:${pad2(s % 60)}`;
}

function totalSeconds() {
  return state.plan.shots.reduce((sum, shot) => sum + Number(shot.seconds || 0), 0);
}

function randomSeed() {
  return Math.floor(Math.random() * 2147483647) + 1;
}

function makeShot(index) {
  return {
    id: `shot${index}`,
    prompt: 'A precise cinematic detail in the established world, motivated practical light, elegant composition, premium commercial finish.',
    seconds: 3,
    seed: randomSeed(),
    camera: 'push',
    lens: '35mm',
    caption: `Beat ${index}`,
    source: '',
    lockedSeed: false,
    sourceCleared: false
  };
}

function sanitizePlanForApi() {
  return {
    title: String(state.plan.title || ''),
    bible: String(state.plan.bible || ''),
    aspect: state.plan.aspect,
    quality: state.plan.quality,
    grade: state.plan.grade,
    fps: Number(state.plan.fps),
    audio: state.plan.audio || '',
    shots: state.plan.shots.map(shot => ({
      id: String(shot.id || ''),
      prompt: String(shot.prompt || ''),
      seconds: Number(shot.seconds),
      seed: Number(shot.seed),
      camera: shot.camera,
      lens: shot.lens,
      caption: String(shot.caption || ''),
      source: String(shot.source || '')
    }))
  };
}

function snapshot() {
  return clone({ plan: state.plan, selectedShot: state.selectedShot });
}

function pushUndo() {
  state.undoStack.push(snapshot());
  if (state.undoStack.length > 80) state.undoStack.shift();
  state.redoStack = [];
  updateUndoButtons();
}

function restore(snap) {
  state.plan = clone(snap.plan);
  state.selectedShot = Math.min(snap.selectedShot, state.plan.shots.length - 1);
  syncPlanInputs();
  renderAll();
}

function undo() {
  if (!state.undoStack.length) return;
  state.redoStack.push(snapshot());
  restore(state.undoStack.pop());
  updateUndoButtons();
}

function redo() {
  if (!state.redoStack.length) return;
  state.undoStack.push(snapshot());
  restore(state.redoStack.pop());
  updateUndoButtons();
}

function updateUndoButtons() {
  els.undoBtn.disabled = state.undoStack.length === 0;
  els.redoBtn.disabled = state.redoStack.length === 0;
}

async function apiGet() {
  const response = await fetch(API, { headers: { 'Accept': 'application/json' } });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || `Studio service error ${response.status}`);
  return data;
}

async function apiPost(body) {
  const response = await fetch(API, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-McCode': '1', 'Accept': 'application/json' },
    body: JSON.stringify(body)
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || `Studio service error ${response.status}`);
  return data;
}

async function refreshStatus() {
  try {
    const data = await apiGet();
    state.service = data;
    state.jobs = Array.isArray(data.jobs) ? data.jobs : [];
    renderService();
    renderJobs();
    if (!state.polling) {
      state.polling = true;
      window.setInterval(refreshStatus, 2500);
    }
  } catch (error) {
    els.serviceStatus.textContent = 'Studio service unavailable';
    els.serviceStatus.className = 'status-pill error';
    els.ffmpegState.textContent = error.message;
  }
}

function renderService() {
  const service = state.service || {};
  const ready = service.ready === true;
  els.serviceStatus.textContent = ready ? 'Studio ready' : 'Runtime not installed';
  els.serviceStatus.className = `status-pill${ready ? ' ready' : ''}`;
  els.downloadBytes.textContent = formatBytes(Number(service.download_bytes || 0));
  els.ffmpegState.textContent = `FFmpeg ${service.ffmpeg ? 'available' : 'not detected'} · runtime ${ready ? 'ready' : 'requires setup'}`;
  els.setupBtn.disabled = ready;
}

function syncPlanInputs() {
  els.titleInput.value = state.plan.title;
  els.bibleInput.value = state.plan.bible;
  els.aspectInput.value = state.plan.aspect;
  els.qualityInput.value = state.plan.quality;
  els.gradeInput.value = state.plan.grade;
  els.fpsInput.value = String(state.plan.fps);
  updateAudioState();
  updateQualityCopy();
}

function updateQualityCopy() {
  const q = nativeSizes[state.plan.quality];
  const native = state.plan.aspect === '9:16' ? q.vertical : q.wide;
  els.monitorDetails.textContent = `1080p delivery · native ${native} · ${q.steps} diffusion steps · ${state.plan.fps} fps`;
}

function updateAudioState() {
  els.audioState.textContent = state.plan.audio ? `Attached audio asset: ${state.plan.audio}` : 'No audio attached';
}

function renderAll() {
  renderTimeline();
  renderInspector();
  renderRuler();
  updateQualityCopy();
  updateMonitorAspect();
  updateUndoButtons();
  clearValidation();
}

function updateMonitorAspect() {
  els.monitorWrap.classList.toggle('vertical', state.plan.aspect === '9:16');
  els.monitorWrap.classList.toggle('square', state.plan.aspect === '1:1');
}

function renderRuler() {
  els.timelineRuler.textContent = '';
  const total = Math.max(totalSeconds(), 1);
  const increments = total <= 12 ? 2 : total <= 30 ? 5 : 10;
  for (let t = 0; t <= total; t += increments) {
    const mark = el('span', '', `${t}s`);
    mark.style.left = `${(t / total) * 100}%`;
    els.timelineRuler.appendChild(mark);
  }
}

function clipWidth(shot) {
  return Math.max(76, Math.min(250, Number(shot.seconds || 1) * 38));
}

function renderTimeline() {
  els.timelineTrack.textContent = '';
  state.plan.shots.forEach((shot, index) => {
    const card = el('button', 'clip-card');
    card.type = 'button';
    card.style.width = `${clipWidth(shot)}px`;
    card.setAttribute('role', 'option');
    card.setAttribute('aria-selected', index === state.selectedShot ? 'true' : 'false');
    card.dataset.index = String(index);

    const id = el('span', 'clip-id', shot.id);
    const caption = el('span', 'clip-caption', shot.caption || shot.prompt || 'Untitled shot');
    const meta = el('span', 'clip-meta');
    meta.appendChild(el('span', '', `${shot.seconds}s`));
    meta.appendChild(el('span', '', `${shot.camera} · ${shot.lens}`));
    card.appendChild(id);
    card.appendChild(caption);
    card.appendChild(meta);

    if (shot.source || shot.sourceCleared) {
      const dot = el('span', `reuse-dot${shot.sourceCleared && !shot.source ? ' cleared' : ''}`);
      dot.title = shot.source ? 'Reusing cached clip' : 'Cached source cleared by edit';
      card.appendChild(dot);
    }

    card.addEventListener('click', () => {
      state.selectedShot = index;
      renderTimeline();
      renderInspector();
    });
    els.timelineTrack.appendChild(card);
  });
  const count = state.plan.shots.length;
  els.durationSummary.textContent = `${count} shot${count === 1 ? '' : 's'} · ${totalSeconds()}s total · limit ${MAX_SHOTS} shots / ${MAX_SECONDS}s`;
  els.selectionSummary.textContent = count ? `Selected ${state.plan.shots[state.selectedShot]?.id || 'none'}` : 'No shot selected';
  positionPlayhead();
}

function selectedShot() {
  if (!state.plan.shots.length) return null;
  state.selectedShot = Math.max(0, Math.min(state.selectedShot, state.plan.shots.length - 1));
  return state.plan.shots[state.selectedShot];
}

function renderInspector() {
  const shot = selectedShot();
  els.noSelection.hidden = Boolean(shot);
  els.shotEditor.hidden = !shot;
  if (!shot) return;
  els.shotId.value = shot.id;
  els.shotPrompt.value = shot.prompt;
  els.shotCaption.value = shot.caption;
  els.shotSeconds.value = String(shot.seconds);
  els.shotCamera.value = shot.camera;
  els.shotLens.value = shot.lens;
  els.shotSeed.value = String(shot.seed);
  els.seedLock.checked = Boolean(shot.lockedSeed);
  els.sourceValue.textContent = shot.source || (shot.sourceCleared ? 'cleared by render-affecting edit' : 'none');
}

function mutateSelected(mutator, renderAffecting) {
  const shot = selectedShot();
  if (!shot) return;
  pushUndo();
  mutator(shot);
  if (renderAffecting && shot.source) {
    shot.source = '';
    shot.sourceCleared = true;
  } else if (renderAffecting) {
    shot.sourceCleared = true;
  }
  renderTimeline();
  renderInspector();
}

function bindEditor(field, key, renderAffecting, transform) {
  els[field].addEventListener('input', () => {
    mutateSelected(shot => {
      shot[key] = transform ? transform(els[field].value) : els[field].value;
    }, renderAffecting);
  });
}

function bindPlanInput(input, key, transform) {
  input.addEventListener('input', () => {
    pushUndo();
    state.plan[key] = transform ? transform(input.value) : input.value;
    if (['aspect', 'quality', 'grade', 'fps'].includes(key)) {
      state.plan.shots.forEach(shot => {
        if (shot.source) {
          shot.source = '';
          shot.sourceCleared = true;
        }
      });
    }
    renderTimeline();
    renderInspector();
    updateQualityCopy();
    updateMonitorAspect();
  });
}

function validatePlan() {
  const errors = [];
  const plan = sanitizePlanForApi();
  if (!plan.title.trim()) errors.push('Title is required.');
  if (!['16:9', '9:16', '1:1'].includes(plan.aspect)) errors.push('Aspect must be 16:9, 9:16, or 1:1.');
  if (!['draft', 'standard', 'fine'].includes(plan.quality)) errors.push('Quality must be draft, standard, or fine.');
  if (!['natural', 'amber', 'cool', 'noir', 'vivid'].includes(plan.grade)) errors.push('Grade is invalid.');
  if (![24, 30].includes(plan.fps)) errors.push('FPS must be 24 or 30.');
  if (!plan.shots.length) errors.push('At least one shot is required.');
  if (plan.shots.length > MAX_SHOTS) errors.push(`Maximum ${MAX_SHOTS} shots.`);
  const total = plan.shots.reduce((sum, shot) => sum + shot.seconds, 0);
  if (total > MAX_SECONDS) errors.push(`Total duration is ${total}s; maximum is ${MAX_SECONDS}s.`);
  const ids = new Set();
  plan.shots.forEach((shot, index) => {
    const label = shot.id || `#${index + 1}`;
    if (!/^[A-Za-z0-9]{1,20}$/.test(shot.id)) errors.push(`${label}: id must be alphanumeric, maximum 20 characters.`);
    if (ids.has(shot.id)) errors.push(`${label}: duplicate shot id.`);
    ids.add(shot.id);
    if (!shot.prompt.trim()) errors.push(`${label}: prompt is required.`);
    if (!Number.isInteger(shot.seconds) || shot.seconds < 1 || shot.seconds > 6) errors.push(`${label}: seconds must be an integer from 1 to 6.`);
    if (!Number.isInteger(shot.seed) || shot.seed < 1 || shot.seed > 2147483647) errors.push(`${label}: seed must be an integer from 1 to 2147483647.`);
    if (!['locked', 'push', 'pull', 'orbit', 'handheld', 'crane', 'tracking', 'macro'].includes(shot.camera)) errors.push(`${label}: invalid camera.`);
    if (!['24mm', '35mm', '50mm', '85mm'].includes(shot.lens)) errors.push(`${label}: invalid lens.`);
    if (shot.source && !/^[A-Za-z0-9_-]+\/[A-Za-z0-9]+$/.test(shot.source)) errors.push(`${label}: source must be blank or job id / shot id.`);
  });
  return errors;
}

function showValidation(errors) {
  if (!errors.length) {
    clearValidation();
    return;
  }
  els.validationBox.textContent = errors.join('\n');
  els.validationBox.classList.add('visible');
}

function clearValidation() {
  els.validationBox.textContent = '';
  els.validationBox.classList.remove('visible');
}

function insertTemplate() {
  pushUndo();
  state.plan.title = 'Aurum One — launch film';
  state.plan.bible = 'Shared continuity anchors: the Aurum One device is matte charcoal with one fine gold seam; scenes remain in a premium plum-charcoal studio world; warm amber practicals; exacting hands; shallow cinematic depth of field; no text overlays; consistent product silhouette and restrained luxury tone.';
  state.plan.aspect = '16:9';
  state.plan.quality = 'standard';
  state.plan.grade = 'amber';
  state.plan.fps = 24;
  state.plan.shots = [
    { id: 'open', prompt: 'Extreme macro of a matte charcoal device edge, a fine gold seam catching warm amber light, slow reveal, luxury commercial atmosphere, premium engineering.', seconds: 3, seed: 8118221, camera: 'macro', lens: '85mm', caption: 'Gold seam reveal', source: '', lockedSeed: true, sourceCleared: false },
    { id: 'hands', prompt: 'Confident hands rotate the Aurum One device on a dark plum reflective surface, controlled studio practicals, refined tactile product cinematography.', seconds: 4, seed: 5112007, camera: 'orbit', lens: '50mm', caption: 'Tactile product turn', source: '', lockedSeed: true, sourceCleared: false },
    { id: 'detail', prompt: 'Precision close-up of machined buttons and subtle texture, charcoal and plum tones, gold edge reflections, meticulous industrial design.', seconds: 3, seed: 3499012, camera: 'tracking', lens: '85mm', caption: 'Craft details', source: '', lockedSeed: true, sourceCleared: false },
    { id: 'wide', prompt: 'Wide cinematic product tableau, Aurum One centered on charcoal glass with architectural plum shadows and warm amber rim light, elegant negative space.', seconds: 4, seed: 7209911, camera: 'push', lens: '35mm', caption: 'Hero tableau', source: '', lockedSeed: true, sourceCleared: false },
    { id: 'close', prompt: 'Final locked hero composition, product silhouette crisp against deep plum darkness, restrained golden glow, premium commercial ending frame.', seconds: 3, seed: 1100203, camera: 'locked', lens: '50mm', caption: 'Final hero', source: '', lockedSeed: true, sourceCleared: false }
  ];
  state.selectedShot = 0;
  syncPlanInputs();
  renderAll();
}

function addShot() {
  if (state.plan.shots.length >= MAX_SHOTS) return;
  pushUndo();
  let n = state.plan.shots.length + 1;
  const existing = new Set(state.plan.shots.map(s => s.id));
  while (existing.has(`shot${n}`)) n += 1;
  const shot = makeShot(n);
  state.plan.shots.splice(state.selectedShot + 1, 0, shot);
  state.selectedShot += 1;
  renderAll();
}

function duplicateShot() {
  const shot = selectedShot();
  if (!shot || state.plan.shots.length >= MAX_SHOTS) return;
  pushUndo();
  const copy = clone(shot);
  let n = 2;
  let base = `${shot.id}x`;
  if (base.length > 18) base = base.slice(0, 18);
  let id = base;
  const ids = new Set(state.plan.shots.map(s => s.id));
  while (ids.has(id) || id.length > 20) {
    id = `${base}${n}`.slice(0, 20);
    n += 1;
    if (n > 99) break;
  }
  copy.id = id;
  copy.source = '';
  copy.sourceCleared = false;
  state.plan.shots.splice(state.selectedShot + 1, 0, copy);
  state.selectedShot += 1;
  renderAll();
}

function splitShot() {
  const shot = selectedShot();
  if (!shot || shot.seconds < 2 || state.plan.shots.length >= MAX_SHOTS) return;
  pushUndo();
  const firstSeconds = Math.floor(shot.seconds / 2);
  const secondSeconds = shot.seconds - firstSeconds;
  shot.seconds = firstSeconds;
  const second = clone(shot);
  second.seconds = secondSeconds;
  second.seed = shot.lockedSeed ? shot.seed : randomSeed();
  let suffix = 'b';
  let id = `${shot.id}${suffix}`.slice(0, 20);
  const ids = new Set(state.plan.shots.map(s => s.id));
  let n = 2;
  while (ids.has(id)) {
    id = `${shot.id}b${n}`.slice(0, 20);
    n += 1;
  }
  second.id = id;
  second.source = '';
  second.sourceCleared = true;
  shot.source = '';
  shot.sourceCleared = true;
  state.plan.shots.splice(state.selectedShot + 1, 0, second);
  renderAll();
}

function moveShot(delta) {
  const from = state.selectedShot;
  const to = from + delta;
  if (from < 0 || to < 0 || to >= state.plan.shots.length) return;
  pushUndo();
  const [shot] = state.plan.shots.splice(from, 1);
  state.plan.shots.splice(to, 0, shot);
  state.selectedShot = to;
  renderAll();
}

function deleteShot() {
  if (!state.plan.shots.length) return;
  pushUndo();
  state.plan.shots.splice(state.selectedShot, 1);
  state.selectedShot = Math.max(0, Math.min(state.selectedShot, state.plan.shots.length - 1));
  renderAll();
}

function renderJobs() {
  els.jobsList.textContent = '';
  if (!state.jobs.length) {
    els.jobsList.appendChild(el('div', 'notice', 'No jobs yet. Queue a render when your cut is ready.'));
    return;
  }
  state.jobs.slice().reverse().forEach(job => {
    const card = el('article', 'job-card');
    const top = el('div', 'job-top');
    top.appendChild(el('span', 'job-title', job.plan?.title || job.id || 'Untitled job'));
    top.appendChild(el('span', `job-state ${job.state || ''}`, job.state || 'unknown'));
    card.appendChild(top);

    const shell = el('div', 'progress-shell');
    const bar = el('div', 'progress-bar');
    bar.style.width = `${Math.max(0, Math.min(100, Number(job.progress || 0)))}%`;
    shell.appendChild(bar);
    card.appendChild(shell);

    const detailText = `${job.stage || 'waiting'} · ${Math.round(Number(job.progress || 0))}%${job.error ? ` · ${job.error}` : ''}`;
    card.appendChild(el('div', 'job-detail', detailText));

    const actions = el('div', 'job-actions');
    if (job.video) {
      actions.appendChild(actionButton('Play final', () => loadVideo(job.video, `Final master · ${job.plan?.title || job.id}`)));
      const download = document.createElement('a');
      download.href = job.video;
      download.download = '';
      download.textContent = 'Download final';
      download.className = 'download-link';
      const wrap = document.createElement('button');
      wrap.type = 'button';
      wrap.addEventListener('click', () => download.click());
      wrap.textContent = 'Download final';
      actions.appendChild(wrap);
    }
    if (job.state === 'queued' || job.state === 'running') {
      actions.appendChild(actionButton('Cancel', async () => {
        try {
          await apiPost({ action: 'cancel', id: job.id });
          await refreshStatus();
        } catch (error) { showValidation([error.message]); }
      }));
    }
    if (job.state === 'done' && Array.isArray(job.shots) && job.shots.length) {
      actions.appendChild(actionButton('Reuse matching shots', () => reuseMatchingShots(job)));
    }
    card.appendChild(actions);

    if (Array.isArray(job.shots) && job.shots.length) {
      const shots = el('div', 'job-shots');
      job.shots.forEach(shot => {
        const row = el('div', 'job-shot-row');
        row.appendChild(el('span', 'job-detail', `${shot.id} · ${shot.width}×${shot.height} · ${shot.frames} frames · seed ${shot.seed}`));
        const rowActions = el('span', 'job-actions');
        if (shot.url) {
          rowActions.appendChild(actionButton('Play', () => loadVideo(shot.url, `Shot ${shot.id} · native ${shot.width}×${shot.height}`)));
          rowActions.appendChild(actionButton('Download', () => downloadUrl(shot.url)));
        }
        rowActions.appendChild(actionButton('Use as source', () => useShotAsSource(job.id, shot.id)));
        row.appendChild(rowActions);
        shots.appendChild(row);
      });
      card.appendChild(shots);
    }
    els.jobsList.appendChild(card);
  });
}

function actionButton(label, handler) {
  const button = el('button', '', label);
  button.type = 'button';
  button.addEventListener('click', handler);
  return button;
}

function downloadUrl(url) {
  const a = document.createElement('a');
  a.href = url;
  a.download = '';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

function reuseMatchingShots(job) {
  if (!job || !Array.isArray(job.shots)) return;
  pushUndo();
  const byId = new Map(job.shots.map(shot => [shot.id, shot]));
  let used = 0;
  state.plan.shots.forEach(shot => {
    if (byId.has(shot.id)) {
      shot.source = `${job.id}/${shot.id}`;
      shot.sourceCleared = false;
      used += 1;
    }
  });
  renderAll();
  if (!used) showValidation(['No timeline shot IDs match that completed job.']);
}

function useShotAsSource(jobId, shotId) {
  const shot = selectedShot();
  if (!shot) {
    showValidation(['Select a timeline shot before assigning a cached source.']);
    return;
  }
  pushUndo();
  shot.source = `${jobId}/${shotId}`;
  shot.sourceCleared = false;
  renderAll();
}

function loadVideo(url, label) {
  els.previewVideo.src = url;
  els.previewVideo.load();
  els.emptyPreview.classList.add('hidden');
  els.monitorLabel.textContent = label || 'Selected picture';
}

function positionPlayhead() {
  const total = Math.max(totalSeconds(), 1);
  const x = 8 + (Math.min(state.timelineTime, total) / total) * Math.max(0, els.timelineTrack.clientWidth - 16);
  els.playhead.style.left = `${x}px`;
  els.timecode.textContent = `${timecode(state.timelineTime)} / ${timecode(totalSeconds())}`;
}

function stopTimeline() {
  state.playingTimeline = false;
  window.clearInterval(state.playTimer);
  state.playTimer = 0;
  els.playBtn.textContent = '▶';
  els.previewVideo.pause();
}

function playTimeline() {
  if (state.playingTimeline) {
    stopTimeline();
    return;
  }
  state.playingTimeline = true;
  els.playBtn.textContent = 'Ⅱ';
  if (els.previewVideo.src) els.previewVideo.play().catch(() => {});
  const started = performance.now() - state.timelineTime * 1000;
  state.playTimer = window.setInterval(() => {
    state.timelineTime = (performance.now() - started) / 1000;
    if (state.timelineTime >= totalSeconds()) {
      state.timelineTime = totalSeconds();
      stopTimeline();
    }
    positionPlayhead();
  }, 100);
}

function scrubTimeline(event) {
  const rect = els.timelineTrack.getBoundingClientRect();
  const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left - 8) / Math.max(1, rect.width - 16)));
  state.timelineTime = ratio * totalSeconds();
  if (els.previewVideo.src && Number.isFinite(els.previewVideo.duration) && els.previewVideo.duration > 0) {
    els.previewVideo.currentTime = ratio * els.previewVideo.duration;
  }
  positionPlayhead();
}

function importLines() {
  const lines = els.scriptBox.value.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
  if (!lines.length) {
    showValidation(['Paste one shot per line before importing.']);
    return;
  }
  if (lines.length > MAX_SHOTS) {
    showValidation([`Script has ${lines.length} lines; maximum ${MAX_SHOTS} shots.`]);
    return;
  }
  pushUndo();
  const used = new Set();
  const shots = lines.map((line, index) => {
    const parts = line.split('|').map(part => part.trim());
    const seconds = Math.max(1, Math.min(6, parseInt(parts[0], 10) || 3));
    const camera = ['locked','push','pull','orbit','handheld','crane','tracking','macro'].includes(parts[1]) ? parts[1] : 'push';
    const lens = ['24mm','35mm','50mm','85mm'].includes(parts[2]) ? parts[2] : '35mm';
    const caption = parts[3] || `Beat ${index + 1}`;
    const prompt = parts.slice(4).join(' | ') || line;
    let id = `s${index + 1}`;
    while (used.has(id)) id = `${id}x`.slice(0, 20);
    used.add(id);
    return { id, prompt, seconds, seed: randomSeed(), camera, lens, caption, source: '', lockedSeed: false, sourceCleared: false };
  });
  state.plan.shots = shots;
  state.selectedShot = 0;
  renderAll();
}

function exportJson() {
  els.scriptBox.value = JSON.stringify(sanitizePlanForApi(), null, 2);
  els.scriptBox.focus();
  els.scriptBox.select();
}

function normalizeImportedShot(raw, index) {
  const shot = raw && typeof raw === 'object' ? raw : {};
  return {
    id: String(shot.id || `s${index + 1}`).replace(/[^A-Za-z0-9]/g, '').slice(0, 20) || `s${index + 1}`,
    prompt: String(shot.prompt || ''),
    seconds: Math.max(1, Math.min(6, parseInt(shot.seconds, 10) || 3)),
    seed: Math.max(1, Math.min(2147483647, parseInt(shot.seed, 10) || randomSeed())),
    camera: ['locked','push','pull','orbit','handheld','crane','tracking','macro'].includes(shot.camera) ? shot.camera : 'push',
    lens: ['24mm','35mm','50mm','85mm'].includes(shot.lens) ? shot.lens : '35mm',
    caption: String(shot.caption || `Beat ${index + 1}`),
    source: typeof shot.source === 'string' ? shot.source : '',
    lockedSeed: Boolean(shot.lockedSeed),
    sourceCleared: false
  };
}

function importJson() {
  try {
    const raw = JSON.parse(els.scriptBox.value);
    if (!raw || typeof raw !== 'object' || !Array.isArray(raw.shots)) throw new Error('JSON must be a plan object with a shots array.');
    pushUndo();
    state.plan.title = String(raw.title || state.plan.title);
    state.plan.bible = String(raw.bible || '');
    state.plan.aspect = ['16:9','9:16','1:1'].includes(raw.aspect) ? raw.aspect : '16:9';
    state.plan.quality = ['draft','standard','fine'].includes(raw.quality) ? raw.quality : 'standard';
    state.plan.grade = ['natural','amber','cool','noir','vivid'].includes(raw.grade) ? raw.grade : 'natural';
    state.plan.fps = Number(raw.fps) === 30 ? 30 : 24;
    state.plan.audio = typeof raw.audio === 'string' ? raw.audio : '';
    state.plan.shots = raw.shots.slice(0, MAX_SHOTS).map(normalizeImportedShot);
    state.selectedShot = 0;
    syncPlanInputs();
    renderAll();
  } catch (error) {
    showValidation([`JSON import failed: ${error.message}`]);
  }
}

function saveLocal() {
  const payload = snapshot();
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
  els.scriptBox.value = 'Saved locally. Use “Load saved” only when you explicitly want to restore this plan.';
}

function loadLocal() {
  const raw = window.localStorage.getItem(STORAGE_KEY);
  if (!raw) {
    showValidation(['No locally saved plan exists.']);
    return;
  }
  try {
    const snap = JSON.parse(raw);
    if (!snap.plan || !Array.isArray(snap.plan.shots)) throw new Error('Saved data is not a valid plan.');
    pushUndo();
    state.plan = snap.plan;
    state.plan.audio = typeof state.plan.audio === 'string' ? state.plan.audio : '';
    state.plan.shots = state.plan.shots.map(normalizeImportedShot);
    state.selectedShot = Math.max(0, Math.min(Number(snap.selectedShot) || 0, state.plan.shots.length - 1));
    syncPlanInputs();
    renderAll();
  } catch (error) {
    showValidation([`Load failed: ${error.message}`]);
  }
}

async function setupRuntime() {
  els.setupBtn.disabled = true;
  els.setupBtn.textContent = 'Installing runtime…';
  try {
    await apiPost({ action: 'setup' });
  } catch (error) {
    showValidation([error.message]);
  } finally {
    els.setupBtn.textContent = 'Install runtime now';
    els.setupBtn.disabled = state.service?.ready === true;
    refreshStatus();
  }
}

async function queueRender() {
  const errors = validatePlan();
  if (errors.length) {
    showValidation(errors);
    return;
  }
  els.renderBtn.disabled = true;
  els.renderBtn.textContent = 'Queueing…';
  try {
    await apiPost({ action: 'render', plan: sanitizePlanForApi() });
    await refreshStatus();
  } catch (error) {
    showValidation([error.message]);
  } finally {
    els.renderBtn.disabled = false;
    els.renderBtn.textContent = 'Queue render';
  }
}

async function uploadAudio() {
  const file = els.audioFile.files && els.audioFile.files[0];
  if (!file) {
    showValidation(['Choose an audio file before uploading.']);
    return;
  }
  if (file.size > 100 * 1024 * 1024) {
    showValidation(['Audio file exceeds the 100MB limit.']);
    return;
  }
  const form = new FormData();
  form.append('file', file);
  els.uploadAudioBtn.disabled = true;
  els.uploadAudioBtn.textContent = 'Uploading…';
  try {
    const response = await fetch('/api/director/audio', { method: 'POST', headers: { 'X-McCode': '1' }, body: form });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || `Audio upload error ${response.status}`);
    pushUndo();
    state.plan.audio = data.id || '';
    updateAudioState();
  } catch (error) {
    showValidation([error.message]);
  } finally {
    els.uploadAudioBtn.disabled = false;
    els.uploadAudioBtn.textContent = 'Upload audio';
  }
}

function bindEvents() {
  els.closeBtn.addEventListener('click', () => window.parent===window ? window.close() : parent.postMessage('mc-close-director', location.origin));
  els.setupBtn.addEventListener('click', setupRuntime);
  els.renderBtn.addEventListener('click', queueRender);
  els.refreshBtn.addEventListener('click', refreshStatus);
  els.templateBtn.addEventListener('click', insertTemplate);
  els.addShotBtn.addEventListener('click', addShot);
  els.duplicateBtn.addEventListener('click', duplicateShot);
  els.splitBtn.addEventListener('click', splitShot);
  els.moveLeftBtn.addEventListener('click', () => moveShot(-1));
  els.moveRightBtn.addEventListener('click', () => moveShot(1));
  els.deleteBtn.addEventListener('click', deleteShot);
  els.undoBtn.addEventListener('click', undo);
  els.redoBtn.addEventListener('click', redo);
  els.playBtn.addEventListener('click', playTimeline);
  els.stopBtn.addEventListener('click', () => { state.timelineTime = 0; stopTimeline(); positionPlayhead(); });

  els.timelineTrack.addEventListener('pointerdown', event => {
    if (event.target.closest('.clip-card')) return;
    scrubTimeline(event);
    const move = e => scrubTimeline(e);
    const up = () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  });

  bindPlanInput(els.titleInput, 'title');
  bindPlanInput(els.bibleInput, 'bible');
  bindPlanInput(els.aspectInput, 'aspect');
  bindPlanInput(els.qualityInput, 'quality');
  bindPlanInput(els.gradeInput, 'grade');
  bindPlanInput(els.fpsInput, 'fps', value => Number(value));

  bindEditor('shotId', 'id', false, value => value.replace(/[^A-Za-z0-9]/g, '').slice(0, 20));
  bindEditor('shotPrompt', 'prompt', true);
  bindEditor('shotCaption', 'caption', false);
  bindEditor('shotSeconds', 'seconds', true, value => Math.max(1, Math.min(6, parseInt(value, 10) || 1)));
  bindEditor('shotCamera', 'camera', true);
  bindEditor('shotLens', 'lens', true);
  bindEditor('shotSeed', 'seed', true, value => Math.max(1, Math.min(2147483647, parseInt(value, 10) || 1)));
  els.seedLock.addEventListener('change', () => mutateSelected(shot => { shot.lockedSeed = els.seedLock.checked; }, false));
  els.clearSourceBtn.addEventListener('click', () => mutateSelected(shot => { shot.source = ''; shot.sourceCleared = true; }, false));

  els.uploadAudioBtn.addEventListener('click', uploadAudio);
  els.removeAudioBtn.addEventListener('click', () => { pushUndo(); state.plan.audio = ''; updateAudioState(); });
  els.importLinesBtn.addEventListener('click', importLines);
  els.exportJsonBtn.addEventListener('click', exportJson);
  els.importJsonBtn.addEventListener('click', importJson);
  els.saveLocalBtn.addEventListener('click', saveLocal);
  els.loadLocalBtn.addEventListener('click', loadLocal);
  els.randomizeSeedsBtn.addEventListener('click', () => {
    pushUndo();
    state.plan.shots.forEach(shot => {
      if (!shot.lockedSeed) {
        shot.seed = randomSeed();
        shot.source = '';
        shot.sourceCleared = true;
      }
    });
    renderAll();
  });

  window.addEventListener('resize', positionPlayhead);
  document.addEventListener('keydown', event => {
    const editing = ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName || '');
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z' && !event.shiftKey && !editing) {
      event.preventDefault();
      undo();
    } else if (((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'y') || ((event.ctrlKey || event.metaKey) && event.shiftKey && event.key.toLowerCase() === 'z')) {
      event.preventDefault();
      redo();
    }
  });
}

function init() {
  state.plan.shots = [makeShot(1), makeShot(2), makeShot(3)];
  state.plan.shots[0].caption = 'Opening image';
  state.plan.shots[1].caption = 'Middle beat';
  state.plan.shots[2].caption = 'Closing image';
  bindEvents();
  syncPlanInputs();
  renderAll();
  refreshStatus();
}

init();
