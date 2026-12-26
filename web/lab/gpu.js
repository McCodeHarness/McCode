(() => {
  'use strict';

  const FPS = 24;
  const MIN_SECONDS = 1;
  const MAX_SECONDS = 60;
  const GENERATION_WIDTH = 1088;
  const GENERATION_HEIGHT = 1920;
  const OUTPUT_WIDTH = 1080;
  const OUTPUT_HEIGHT = 1920;
  const CHUNK_FRAMES = 97;
  const CHUNK_CARRY = 25;
  const SOURCE_COMMIT = 'c3a7efb18256cba2d76cc32f5b47811d7c9ad642';
  const encoder = new TextEncoder();

  const byId = (id) => document.getElementById(id);
  const els = {
    status: byId('statusPill'),
    close: byId('closeBtn'),
    portraitInput: byId('portraitInput'),
    portraitImg: byId('portraitImg'),
    portraitEmpty: byId('portraitEmpty'),
    portraitName: byId('portraitName'),
    portraitDims: byId('portraitDims'),
    portraitSize: byId('portraitSize'),
    audioInput: byId('audioInput'),
    audioPreview: byId('audioPreview'),
    audioName: byId('audioName'),
    audioDetails: byId('audioDetails'),
    prompt: byId('promptInput'),
    seed: byId('seedInput'),
    randomSeed: byId('randomSeedBtn'),
    frameSummary: byId('frameSummary'),
    chunkSummary: byId('chunkSummary'),
    rights: byId('rightsInput'),
    issueList: byId('issueList'),
    exportBtn: byId('exportBtn')
  };

  const state = {
    imageFile: null,
    imageFormat: '',
    imageWidth: 0,
    imageHeight: 0,
    imageUrl: '',
    imageError: '',
    imageToken: 0,
    audioFile: null,
    audioUrl: '',
    audioDuration: 0,
    audioMeta: null,
    audioError: '',
    audioToken: 0,
    exporting: false
  };

  function setStatus(text, kind) {
    els.status.textContent = text;
    els.status.classList.remove('ready', 'error');
    if (kind) els.status.classList.add(kind);
  }

  function fmtBytes(bytes) {
    if (!Number.isFinite(bytes) || bytes < 0) return '—';
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MiB`;
  }

  function fmtSeconds(seconds) {
    return `${seconds.toFixed(3).replace(/0+$/, '').replace(/\.$/, '')} s`;
  }

  function framesForDuration(seconds) {
    const required = Math.max(1, seconds * FPS);
    const k = Math.max(0, Math.ceil((required - 1 - 1e-9) / 8));
    return 8 * k + 1;
  }

  function chunkEstimate(frames) {
    if (frames <= CHUNK_FRAMES) return 1;
    return 1 + Math.ceil((frames - CHUNK_FRAMES) / (CHUNK_FRAMES - CHUNK_CARRY));
  }

  function extensionOf(name) {
    const clean = String(name || '').toLowerCase();
    const dot = clean.lastIndexOf('.');
    return dot >= 0 ? clean.slice(dot + 1) : '';
  }

  async function sniffImage(file) {
    const head = new Uint8Array(await file.slice(0, 16).arrayBuffer());
    if (head.length >= 3 && head[0] === 0xff && head[1] === 0xd8 && head[2] === 0xff) return 'jpg';
    if (
      head.length >= 8 && head[0] === 0x89 && head[1] === 0x50 && head[2] === 0x4e && head[3] === 0x47 &&
      head[4] === 0x0d && head[5] === 0x0a && head[6] === 0x1a && head[7] === 0x0a
    ) return 'png';
    return '';
  }

  function clearPortrait() {
    state.imageFile = null;
    state.imageFormat = '';
    state.imageWidth = 0;
    state.imageHeight = 0;
    state.imageError = '';
    if (state.imageUrl) URL.revokeObjectURL(state.imageUrl);
    state.imageUrl = '';
    els.portraitImg.removeAttribute('src');
    els.portraitImg.hidden = true;
    els.portraitEmpty.hidden = false;
    els.portraitName.textContent = '—';
    els.portraitDims.textContent = '—';
    els.portraitSize.textContent = '—';
  }

  async function handlePortrait() {
    const file = els.portraitInput.files && els.portraitInput.files[0];
    const token = ++state.imageToken;
    clearPortrait();
    if (!file) {
      updateValidation();
      return;
    }
    try {
      if (!file.size) throw new Error('The selected portrait is empty.');
      const ext = extensionOf(file.name);
      const format = await sniffImage(file);
      if (!format || !['jpg', 'jpeg', 'png'].includes(ext)) {
        throw new Error('Choose a real JPG or PNG image with a matching file extension.');
      }
      if (format === 'jpg' && ext === 'png') throw new Error('This file contains JPEG data but uses a PNG extension.');
      if (format === 'png' && ext !== 'png') throw new Error('This file contains PNG data but uses a JPG extension.');
      const url = URL.createObjectURL(file);
      state.imageUrl = url;
      els.portraitImg.src = url;
      await els.portraitImg.decode();
      if (token !== state.imageToken) return;
      state.imageFile = file;
      state.imageFormat = format;
      state.imageWidth = els.portraitImg.naturalWidth;
      state.imageHeight = els.portraitImg.naturalHeight;
      els.portraitImg.hidden = false;
      els.portraitEmpty.hidden = true;
      els.portraitName.textContent = file.name;
      els.portraitDims.textContent = `${state.imageWidth}×${state.imageHeight}px`;
      els.portraitSize.textContent = fmtBytes(file.size);
    } catch (error) {
      if (token !== state.imageToken) return;
      clearPortrait();
      state.imageError = error instanceof Error ? error.message : 'Could not read the selected portrait.';
    }
    updateValidation();
  }

  function clearAudio() {
    state.audioFile = null;
    state.audioDuration = 0;
    state.audioMeta = null;
    state.audioError = '';
    if (state.audioUrl) URL.revokeObjectURL(state.audioUrl);
    state.audioUrl = '';
    els.audioPreview.removeAttribute('src');
    els.audioPreview.hidden = true;
    els.audioName.textContent = 'No audio selected';
    els.audioDetails.textContent = 'Duration, frame count, and size will appear here.';
    els.frameSummary.textContent = 'Select audio to calculate';
    els.chunkSummary.textContent = '97-frame windows, 25-frame carry';
  }

  function readAscii(view, offset, length) {
    let out = '';
    for (let i = 0; i < length; i += 1) out += String.fromCharCode(view.getUint8(offset + i));
    return out;
  }

  async function inspectWav(file) {
    const probeSize = Math.min(file.size, 262144);
    const data = await file.slice(0, probeSize).arrayBuffer();
    const view = new DataView(data);
    if (data.byteLength < 44 || readAscii(view, 0, 4) !== 'RIFF' || readAscii(view, 8, 4) !== 'WAVE') return null;
    let format = null;
    let dataBytes = 0;
    let offset = 12;
    while (offset + 8 <= data.byteLength) {
      const id = readAscii(view, offset, 4);
      const size = view.getUint32(offset + 4, true);
      const body = offset + 8;
      if (body > data.byteLength) break;
      if (id === 'fmt ' && size >= 16 && body + 16 <= data.byteLength) {
        format = {
          encoding: view.getUint16(body, true),
          channels: view.getUint16(body + 2, true),
          sampleRate: view.getUint32(body + 4, true),
          byteRate: view.getUint32(body + 8, true),
          blockAlign: view.getUint16(body + 12, true),
          bitsPerSample: view.getUint16(body + 14, true)
        };
      }
      if (id === 'data') {
        dataBytes = size;
        break;
      }
      offset = body + size + (size % 2);
    }
    if (!format || !dataBytes || !format.byteRate || !format.sampleRate || !format.channels) return null;
    return {
      duration: dataBytes / format.byteRate,
      channels: format.channels,
      sampleRate: format.sampleRate,
      bitsPerSample: format.bitsPerSample,
      encoding: format.encoding
    };
  }

  function browserAudioDuration(file, url) {
    return new Promise((resolve, reject) => {
      const audio = els.audioPreview;
      const onLoad = () => {
        cleanup();
        resolve(audio.duration);
      };
      const onError = () => {
        cleanup();
        reject(new Error('The browser could not decode this WAV file.'));
      };
      const cleanup = () => {
        audio.removeEventListener('loadedmetadata', onLoad);
        audio.removeEventListener('error', onError);
      };
      audio.addEventListener('loadedmetadata', onLoad, { once: true });
      audio.addEventListener('error', onError, { once: true });
      audio.src = url;
      audio.load();
    });
  }

  async function handleAudio() {
    const file = els.audioInput.files && els.audioInput.files[0];
    const token = ++state.audioToken;
    clearAudio();
    if (!file) {
      updateValidation();
      return;
    }
    try {
      if (!file.size) throw new Error('The selected WAV file is empty.');
      if (extensionOf(file.name) !== 'wav') throw new Error('Choose a WAV file with a .wav extension.');
      const url = URL.createObjectURL(file);
      state.audioUrl = url;
      els.audioPreview.hidden = false;
      let meta = await inspectWav(file);
      if (!meta) {
        const seconds = await browserAudioDuration(file, url);
        if (!Number.isFinite(seconds) || seconds <= 0) throw new Error('Could not determine the WAV duration.');
        meta = { duration: seconds, channels: 0, sampleRate: 0, bitsPerSample: 0, encoding: 0 };
      } else {
        els.audioPreview.src = url;
      }
      if (token !== state.audioToken) return;
      state.audioFile = file;
      state.audioDuration = meta.duration;
      state.audioMeta = meta;
      const frames = framesForDuration(meta.duration);
      const chunks = chunkEstimate(frames);
      els.audioName.textContent = file.name;
      const formatBits = meta.sampleRate
        ? ` · ${meta.sampleRate} Hz · ${meta.channels} ch · ${meta.bitsPerSample || 'compressed'}-bit fmt`
        : '';
      els.audioDetails.textContent = `${fmtSeconds(meta.duration)} · ${fmtBytes(file.size)}${formatBits}`;
      els.frameSummary.textContent = `${frames} frames (${fmtSeconds(frames / FPS)} conditioning grid)`;
      els.chunkSummary.textContent = `${chunks} estimated chunk${chunks === 1 ? '' : 's'} · 97-frame windows · 25-frame carry`;
    } catch (error) {
      if (token !== state.audioToken) return;
      clearAudio();
      state.audioError = error instanceof Error ? error.message : 'Could not read the selected WAV file.';
    }
    updateValidation();
  }

  function promptValue() {
    return els.prompt.value.replace(/\s+/g, ' ').trim();
  }

  function seedValue() {
    if (!/^\d+$/.test(els.seed.value.trim())) return NaN;
    return Number(els.seed.value.trim());
  }

  function validationChecks() {
    const imageOk = Boolean(state.imageFile) && !state.imageError;
    const audioOk = Boolean(state.audioFile) && !state.audioError &&
      state.audioDuration >= MIN_SECONDS && state.audioDuration <= MAX_SECONDS;
    const prompt = promptValue();
    const seed = seedValue();
    return [
      {
        ok: imageOk,
        text: state.imageError || (state.imageFile ? 'Portrait image readable and accepted.' : 'Select a JPG or PNG presenter portrait.')
      },
      {
        ok: audioOk,
        text: state.audioError || (state.audioFile
          ? (audioOk ? 'WAV duration is within 1–60 seconds.' : `WAV duration must be 1–60 seconds; measured ${fmtSeconds(state.audioDuration)}.`)
          : 'Select your own WAV voice performance.')
      },
      {
        ok: prompt.length >= 20,
        text: prompt.length >= 20 ? 'Performance direction is present.' : 'Write at least 20 characters of performance direction.'
      },
      {
        ok: Number.isInteger(seed) && seed >= 0 && seed <= 4294967295,
        text: Number.isInteger(seed) && seed >= 0 && seed <= 4294967295
          ? 'Seed is a valid unsigned 32-bit integer.'
          : 'Seed must be an integer from 0 through 4294967295.'
      },
      {
        ok: els.rights.checked,
        text: els.rights.checked ? 'Rights and authorization confirmed.' : 'Confirm portrait and audio rights.'
      }
    ];
  }

  function updateValidation() {
    const checks = validationChecks();
    els.issueList.replaceChildren();
    checks.forEach((check) => {
      const li = document.createElement('li');
      li.className = check.ok ? 'pass' : 'missing';
      li.textContent = check.text;
      els.issueList.appendChild(li);
    });
    const ready = checks.every((check) => check.ok);
    els.exportBtn.disabled = !ready || state.exporting;
    if (state.exporting) {
      setStatus('Building zip…', '');
    } else if (state.imageError || state.audioError) {
      setStatus('Input needs attention', 'error');
    } else if (ready) {
      setStatus('Ready to export', 'ready');
    } else {
      setStatus('Waiting for inputs', '');
    }
    return ready;
  }

  function randomizeSeed() {
    if (window.crypto && window.crypto.getRandomValues) {
      const values = new Uint32Array(1);
      window.crypto.getRandomValues(values);
      els.seed.value = String(values[0]);
    } else {
      els.seed.value = String(Math.floor(Math.random() * 4294967296));
    }
    updateValidation();
  }

  let crcTable = null;
  function getCrcTable() {
    if (crcTable) return crcTable;
    crcTable = new Uint32Array(256);
    for (let n = 0; n < 256; n += 1) {
      let c = n;
      for (let k = 0; k < 8; k += 1) c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
      crcTable[n] = c >>> 0;
    }
    return crcTable;
  }

  function crc32(data) {
    const table = getCrcTable();
    let crc = 0xffffffff;
    for (let i = 0; i < data.length; i += 1) {
      crc = table[(crc ^ data[i]) & 0xff] ^ (crc >>> 8);
    }
    return (crc ^ 0xffffffff) >>> 0;
  }

  function bytesFor(data) {
    if (typeof data === 'string') return encoder.encode(data);
    if (data instanceof Uint8Array) return data;
    return new Uint8Array(data);
  }

  function dosDateTime(date) {
    const year = Math.min(2107, Math.max(1980, date.getFullYear()));
    const time = (date.getHours() << 11) | (date.getMinutes() << 5) | Math.floor(date.getSeconds() / 2);
    const day = ((year - 1980) << 9) | ((date.getMonth() + 1) << 5) | date.getDate();
    return { time, day };
  }

  function makeLocalHeader(crc, size, nameLength, stamp) {
    const out = new Uint8Array(30);
    const view = new DataView(out.buffer);
    view.setUint32(0, 0x04034b50, true);
    view.setUint16(4, 20, true);
    view.setUint16(6, 0x0800, true);
    view.setUint16(8, 0, true);
    view.setUint16(10, stamp.time, true);
    view.setUint16(12, stamp.day, true);
    view.setUint32(14, crc, true);
    view.setUint32(18, size, true);
    view.setUint32(22, size, true);
    view.setUint16(26, nameLength, true);
    view.setUint16(28, 0, true);
    return out;
  }

  function makeCentralHeader(entry, stamp) {
    const out = new Uint8Array(46);
    const view = new DataView(out.buffer);
    view.setUint32(0, 0x02014b50, true);
    view.setUint16(4, 20, true);
    view.setUint16(6, 20, true);
    view.setUint16(8, 0x0800, true);
    view.setUint16(10, 0, true);
    view.setUint16(12, stamp.time, true);
    view.setUint16(14, stamp.day, true);
    view.setUint32(16, entry.crc, true);
    view.setUint32(20, entry.size, true);
    view.setUint32(24, entry.size, true);
    view.setUint16(28, entry.nameBytes.length, true);
    view.setUint16(30, 0, true);
    view.setUint16(32, 0, true);
    view.setUint16(34, 0, true);
    view.setUint16(36, 0, true);
    view.setUint32(38, 0, true);
    view.setUint32(42, entry.offset, true);
    return out;
  }

  function makeEndRecord(count, centralSize, centralOffset) {
    const out = new Uint8Array(22);
    const view = new DataView(out.buffer);
    view.setUint32(0, 0x06054b50, true);
    view.setUint16(4, 0, true);
    view.setUint16(6, 0, true);
    view.setUint16(8, count, true);
    view.setUint16(10, count, true);
    view.setUint32(12, centralSize, true);
    view.setUint32(16, centralOffset, true);
    view.setUint16(20, 0, true);
    return out;
  }

  function createZip(entries) {
    if (!entries.length || entries.length > 65535) throw new Error('ZIP entry count is unsupported.');
    const stamp = dosDateTime(new Date());
    const parts = [];
    const central = [];
    let offset = 0;
    entries.forEach((entry) => {
      const nameBytes = encoder.encode(entry.name);
      const data = bytesFor(entry.data);
      if (nameBytes.length > 65535) throw new Error(`ZIP path is too long: ${entry.name}`);
      if (data.length >= 0xffffffff) throw new Error(`ZIP entry is too large for ZIP32: ${entry.name}`);
      const crc = crc32(data);
      const local = makeLocalHeader(crc, data.length, nameBytes.length, stamp);
      const entryOffset = offset;
      parts.push(local, nameBytes, data);
      offset += local.length + nameBytes.length + data.length;
      central.push({ nameBytes, crc, size: data.length, offset: entryOffset });
    });
    const centralOffset = offset;
    let centralSize = 0;
    central.forEach((entry) => {
      const header = makeCentralHeader(entry, stamp);
      parts.push(header, entry.nameBytes);
      centralSize += header.length + entry.nameBytes.length;
    });
    if (centralOffset + centralSize >= 0xffffffff) throw new Error('ZIP is too large for ZIP32. Use smaller inputs.');
    parts.push(makeEndRecord(central.length, centralSize, centralOffset));
    return new Blob(parts, { type: 'application/zip' });
  }

  function inputImagePath() {
    return `inputs/portrait.${state.imageFormat === 'png' ? 'png' : 'jpg'}`;
  }

  function buildPlan() {
    const duration = state.audioDuration;
    const frames = framesForDuration(duration);
    return {
      schema: 'mccode2.gpu-presenter-plan',
      version: 1,
      created_at: new Date().toISOString(),
      offline: true,
      source_docs: {
        project: 'LTX-2 pipelines',
        commit: SOURCE_COMMIT,
        verified_files: ['README.md', 'a2vid_two_stage.py', 'args.py']
      },
      inputs: {
        portrait: inputImagePath(),
        audio: 'inputs/voice.wav'
      },
      direction: {
        prompt: promptValue(),
        seed: seedValue()
      },
      timing: {
        audio_seconds: Number(duration.toFixed(6)),
        frame_rate: FPS,
        target_num_frames: frames,
        conditioning_seconds: Number((frames / FPS).toFixed(6)),
        grid_rule: 'num_frames = 8k + 1',
        max_audio_seconds: MAX_SECONDS
      },
      generation: {
        pipeline_module: 'ltx_pipelines.a2vid_two_stage',
        width: GENERATION_WIDTH,
        height: GENERATION_HEIGHT,
        chunked: true,
        chunk_pixel_frames: CHUNK_FRAMES,
        chunk_carry_frames: CHUNK_CARRY,
        chunk_blend_frames: CHUNK_CARRY,
        image_conditioning: ['--image', inputImagePath(), '0', '1.0', 'replace']
      },
      output: {
        width: OUTPUT_WIDTH,
        height: OUTPUT_HEIGHT,
        frame_rate: FPS,
        video_codec: 'h264',
        audio_codec: 'aac',
        audio_source: 'original input WAV',
        duration_policy: 'trim generated video and pad only the tail if needed; mux the unaltered input WAV audio'
      },
      rights: {
        confirmed_at_export: true,
        portrait: 'user-confirmed authorized adult non-public original fictional presenter',
        audio: 'user-confirmed owned or fully rights-cleared WAV recording'
      },
      not_included: ['model weights', 'Python environment', 'ffmpeg', 'cloud rendering', 'paid API access']
    };
  }

  function buildInstructions(plan) {
    const image = plan.inputs.portrait;
    const audio = plan.inputs.audio;
    return [
      'McCode² GPU Presenter Kit — quick instructions',
      '',
      'This zip is an offline render package. It contains your selected inputs, plan.json,',
      'render.py, and gpu-guide.txt. It intentionally does not contain model weights, Python,',
      'ffmpeg, credentials, or access to any hosted/paid rendering API.',
      '',
      `Inputs: ${image} and ${audio}`,
      `Planned output: ${plan.output.width}x${plan.output.height}, ${plan.output.frame_rate} fps, H.264 video + AAC audio`,
      `Seed: ${plan.direction.seed}`,
      '',
      '1. Prepare the official local LTX-2 Python environment as described in gpu-guide.txt.',
      '2. Ensure ffmpeg and ffprobe are installed locally and available on PATH.',
      '3. Open a terminal in this extracted zip directory.',
      '4. Validate without rendering:',
      '',
      'python render.py --plan plan.json --ltx-repo /path/to/LTX-2 \\',
      '  --checkpoint-path /path/to/checkpoint.safetensors \\',
      '  --gemma-root /path/to/gemma \\',
      '  --distilled-lora /path/to/distilled_lora.safetensors \\',
      '  --spatial-upsampler-path /path/to/spatial_upsampler.safetensors \\',
      '  --dry-run',
      '',
      '5. Remove --dry-run and run the same command to render. If the repository virtual',
      '   environment is not active, pass --python /path/to/repo-python.',
      '',
      'Read gpu-guide.txt for split-model commands, memory options, limitations, and troubleshooting.'
    ].join('\n');
  }

  async function fetchStaticText(name) {
    const response = await fetch(name, { cache: 'no-store' });
    if (!response.ok) throw new Error(`Could not fetch ${name} from the static lab directory.`);
    return response.text();
  }

  function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 5000);
  }

  async function exportZip() {
    if (!updateValidation() || state.exporting) return;
    state.exporting = true;
    updateValidation();
    try {
      const [renderPy, guideText, imageBytes, audioBytes] = await Promise.all([
        fetchStaticText('render.py'),
        fetchStaticText('gpu-guide.txt'),
        state.imageFile.arrayBuffer(),
        state.audioFile.arrayBuffer()
      ]);
      const plan = buildPlan();
      const entries = [
        { name: inputImagePath(), data: imageBytes },
        { name: 'inputs/voice.wav', data: audioBytes },
        { name: 'plan.json', data: `${JSON.stringify(plan, null, 2)}\n` },
        { name: 'render.py', data: renderPy },
        { name: 'gpu-guide.txt', data: guideText },
        { name: 'INSTRUCTIONS.txt', data: `${buildInstructions(plan)}\n` }
      ];
      const zip = createZip(entries);
      const seed = plan.direction.seed;
      downloadBlob(zip, `mccode2-gpu-presenter-seed-${seed}.zip`);
      setStatus('Zip exported locally', 'ready');
    } catch (error) {
      setStatus(error instanceof Error ? error.message : 'Export failed.', 'error');
    } finally {
      state.exporting = false;
      updateValidation();
    }
  }

  els.portraitInput.addEventListener('change', handlePortrait);
  els.audioInput.addEventListener('change', handleAudio);
  els.prompt.addEventListener('input', updateValidation);
  els.seed.addEventListener('input', updateValidation);
  els.rights.addEventListener('change', updateValidation);
  els.randomSeed.addEventListener('click', randomizeSeed);
  els.exportBtn.addEventListener('click', exportZip);
  els.close.addEventListener('click', () => {
    parent.postMessage('mc-close-director', location.origin);
  });

  clearPortrait();
  clearAudio();
  updateValidation();
})();
