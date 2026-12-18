/* Searchable, pinned model switcher at the point of use. */
(() => {
  const $ = (selector) => document.querySelector(selector);
  const dialog = $('#modelSwitchDialog');
  const profile = $('#profile');
  const trigger = $('#profileSwitch');
  const search = $('#modelSearch');
  const list = $('#modelSwitchList');
  const providerFilter = $('#modelProviderFilter');
  const labTabs = $('#modelLabTabs');
  const favoriteKey = 'mccode-pinned-models-v1';
  const taskFilters = [
    { id: 'coding', label: 'Coding', terms: /\b(code|coding|coder|programming|developer|software|repository|repo|agentic)\b/i },
    { id: 'vision', label: 'Vision', terms: /\b(vision|image|visual|multimodal)\b/i },
    { id: 'fast', label: 'Fast', terms: /\b(fast|speed|latency|quick|instant)\b/i },
    { id: 'long-context', label: 'Long context', terms: /\b(long context|context length|128k|200k|256k|512k|1m)\b/i },
  ];
  let settings = { profiles: [], providers: [], default_profile: '' };
  let pinned = readPinned();
  let filter = 'all';
  let labFilter = '';
  let taskFilter = '';
  let runpodState = null;
  let runpodRequest = null;

  function readPinned() {
    try {
      const value = JSON.parse(localStorage.getItem(favoriteKey) || '[]');
      return new Set(Array.isArray(value) ? value.filter((id) => typeof id === 'string') : []);
    } catch { return new Set(); }
  }
  function writePinned() {
    try { localStorage.setItem(favoriteKey, JSON.stringify([...pinned])); } catch { }
  }
  function providerName(id) {
    return settings.providers.find((provider) => provider.id === id)?.name || id || 'Unknown provider';
  }
  const modelLabs = [
    ['Qwen', /qwen/i],
    ['Google DeepMind', /gemini|gemma|deepmind/i],
    ['OpenAI', /openai|chatgpt|(?:^|[\s/])gpt[-_]|^chat-latest|^o[1-9](?:$|[-_])/i],
    ['Anthropic', /claude|anthropic/i],
    ['xAI', /grok|(?:^|\/)x-ai\//i],
    ['NVIDIA', /nemotron|nvidia\//i],
    ['Z.ai', /(?:^|[\s/])glm[-_.]|z-ai\/|zai-org\//i],
    ['DeepSeek', /deepseek/i],
    ['Mistral AI', /mistral|codestral|devstral|magistral|ministral|pixtral/i],
    ['Meta', /llama|meta-llama/i],
    ['Cohere', /cohere|north-mini/i],
    ['Inception', /mercury[-_]|inception/i],
    ['poolside', /laguna|poolside/i],
    ['InclusionAI', /inclusionai|(?:^|[\s/])ling[-_.]/i],
    ['Aion Labs', /aion/i],
  ];
  function modelLab(item) {
    const explicitLab = String(item.lab || '').trim();
    return explicitLab || modelLabs.find(([, pattern]) => pattern.test(item.model || ''))?.[0]
      || providerName(item.provider);
  }
  function isLocalProfile(item) {
    const provider = settings.providers.find((entry) => entry.id === item.provider);
    if (typeof item.local === 'boolean') return item.local;
    if (typeof provider?.local === 'boolean') return provider.local;
    if (/colab|runpod/i.test(item.provider || '') || provider?.runpod_managed) return false;
    try {
      return ['localhost', '127.0.0.1', '[::1]'].includes(new URL(provider?.base_url).hostname);
    } catch {
      return false;
    }
  }
  function renderLabTabs() {
    const labs = [...new Set(settings.profiles.map(modelLab))].sort((a, b) => a.localeCompare(b));
    const filters = [['', 'All labs']];
    if (settings.profiles.some(isLocalProfile)) filters.push(['local', 'Local']);
    filters.push(...labs.map((lab) => ['lab:' + lab, lab]));
    if (!filters.some(([id]) => id === labFilter)) labFilter = '';
    labTabs.replaceChildren();
    for (const [id, name] of filters) {
      const tab = document.createElement('button');
      tab.type = 'button';
      tab.textContent = name;
      tab.setAttribute('aria-pressed', String(labFilter === id));
      tab.addEventListener('click', () => {
        labFilter = id;
        for (const button of labTabs.children) button.setAttribute('aria-pressed', String(button === tab));
        list.scrollTop = 0;
        render();
      });
      labTabs.append(tab);
    }
    labTabs.hidden = !settings.profiles.length;
  }
  function profileText(item) {
    return [item.name, item.model, item.id, item.description].filter(Boolean).join(' ');
  }
  function renderTaskFilters() {
    const container = $('#modelTaskFilters');
    container.replaceChildren();
    for (const task of taskFilters) {
      const matching = settings.profiles.filter((item) => task.terms.test(profileText(item)));
      if (!matching.length) continue;
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'model-task-filter' + (taskFilter === task.id ? ' active' : '');
      button.textContent = task.label;
      button.setAttribute('aria-pressed', String(taskFilter === task.id));
      button.title = `${matching.length} profile${matching.length === 1 ? '' : 's'} explicitly mention ${task.label.toLowerCase()} capabilities`;
      button.addEventListener('click', () => {
        taskFilter = taskFilter === task.id ? '' : task.id;
        renderTaskFilters();
        render();
      });
      container.append(button);
    }
    container.hidden = !container.childElementCount;
  }
  function selectedProfile() {
    return settings.profiles.find((item) => item.id === profile.value);
  }
  function isRunpodProfile(item) {
    return settings.providers.some((provider) => provider.id === item.provider && provider.runpod_managed);
  }
  function runpodAvailability() {
    const state = runpodState;
    if (!state) return { state: 'checking', label: 'RunPod · Checking status', detail: 'Checking existing Pod state; this never starts compute.' };
    if (!state.configured) return { state: 'setup', label: 'RunPod · Setup required', detail: 'Open RunPod controls to finish API and Pod settings.' };
    if (state.ready) return { state: 'ready', label: `RunPod · API ready${Number(state.hourly_usd) > 0 ? ` · $${Number(state.hourly_usd).toFixed(2)}/h` : ''}`, detail: 'Model API is ready. Compute may be billing while the Pod runs.' };
    if (state.replacement_pending && !state.pod_found_id) return { state: 'searching', label: 'RunPod · Verifying placement', detail: 'McCode is checking for an earlier Pod; a replacement is paused.' };
    if (state.capacity_retry) return { state: 'searching', label: 'RunPod · Searching for a GPU', detail: state.remote_status === 'EXITED' ? 'Compute remains stopped while capacity is being searched.' : 'Capacity retry is active; check the live startup status.' };
    if (state.stop_pending || state.unmanaged_stop) return { state: 'stopping', label: 'RunPod · Stopping', detail: 'Shutdown is not confirmed yet; compute may still bill.' };
    if (state.session) return { state: 'starting', label: 'RunPod · Starting', detail: 'The Pod session is active; wait for the model API readiness check.' };
    if (state.remote_status === 'EXITED') return { state: 'stopped', label: 'RunPod · Stopped', detail: 'The Pod is confirmed stopped. Start it explicitly from RunPod controls.' };
    if (state.remote_status === 'RUNNING') return { state: 'unknown', label: 'RunPod · Pod needs checking', detail: 'The Pod is running without confirmed model readiness; compute may bill.' };
    return { state: 'unknown', label: 'RunPod · Status unconfirmed', detail: 'The current server state could not be confirmed.' };
  }
  function updateRunpodSummary() {
    const summary = $('#modelRunpodSummary');
    const managed = settings.profiles.some(isRunpodProfile);
    summary.hidden = !managed;
    if (!managed) return;
    const availability = runpodAvailability();
    summary.dataset.state = availability.state;
    $('#modelRunpodSummaryText').textContent = availability.detail;
    $('#modelRunpodControls').textContent = availability.state === 'ready' ? 'View RunPod controls' : availability.state === 'stopped' || availability.state === 'setup' ? 'Open RunPod controls' : 'View startup status';
    $('#modelRunpodControls').title = 'Opens RunPod controls only; it does not start or stop compute.';
  }
  async function refreshRunpodState() {
    if (!settings.profiles.some(isRunpodProfile)) { runpodState = null; updateRunpodSummary(); return; }
    updateRunpodSummary();
    if (runpodRequest) return runpodRequest;
    runpodRequest = fetch('/api/runpod', { headers: { 'X-McCode': '1' }, cache: 'no-store' })
      .then((response) => { if (!response.ok) throw new Error('RunPod status request failed'); return response.json(); })
      .then((state) => { runpodState = state; updateRunpodSummary(); render(); })
      .catch(() => { runpodState = { configured: true, remote_status: 'UNKNOWN' }; updateRunpodSummary(); render(); })
      .finally(() => { runpodRequest = null; });
    return runpodRequest;
  }
  const quick = $('#modelQuick');
  const menu = $('#modelQuickList');
  const alphabetic = new Intl.Collator(undefined, {sensitivity:'base', numeric:true});
  function setHealth(row, option) {
    const state = window.mcModelHealth?.[option.value];
    row.dataset.health = !state ? 'unknown' : state.ok ? 'up' : 'down';
    row.title = option.title || 'Not tested yet';
    row.setAttribute('aria-label', (pinned.has(option.value) ? 'Starred, ' : '') +
      option.text + ', ' + row.title);
  }
  function sortedOptions() {
    return Array.from(profile.options).sort((a, b) =>
      Number(pinned.has(b.value)) - Number(pinned.has(a.value)) ||
      alphabetic.compare(a.text, b.text));
  }
  window.mcQuickModels = () => sortedOptions().map(option => ({
    id: option.value, name: option.text, selected: option.selected,
    starred: pinned.has(option.value), health: option.className, title: option.title
  }));
  function showModels() {
    if (menu.matches(':popover-open')) return menu.hidePopover();
    const entries = sortedOptions();
    if (!entries.length) return;
    menu.replaceChildren();
    for (const [index, option] of entries.entries()) {
      const starred = pinned.has(option.value);
      if (index && !starred && pinned.has(entries[index - 1].value)) {
        const rule = document.createElement('hr');
        rule.setAttribute('role', 'separator');
        menu.append(rule);
      }
      const row = document.createElement('button');
      row.type = 'button';
      row.tabIndex = -1;
      row.setAttribute('role', 'option');
      row.setAttribute('aria-selected', String(option.selected));
      row.dataset.starred = String(starred);
      row.textContent = option.text;
      row.value = option.value;
      setHealth(row, option);
      row.onclick = () => {
        menu.hidePopover();
        profile.value = option.value;
        profile.dispatchEvent(new Event('change', {bubbles:true}));
        quick.focus();
      };
      menu.append(row);
    }
    const rect = quick.getBoundingClientRect();
    menu.style.top = (rect.bottom + 4) + 'px';
    menu.style.maxHeight = Math.min(460, innerHeight - rect.bottom - 14) + 'px';
    menu.showPopover();
    menu.style.left = Math.max(8, Math.min(rect.left, innerWidth - menu.offsetWidth - 8)) + 'px';
    quick.setAttribute('aria-expanded', 'true');
    const current = menu.querySelector('[aria-selected=true]') || menu.firstElementChild;
    current.focus({preventScroll:true});
    menu.scrollTop = 0;
  }
  quick.addEventListener('click', showModels);
  quick.addEventListener('keydown', event => {
    if (['ArrowDown', 'ArrowUp'].includes(event.key)) {
      event.preventDefault();
      showModels();
    }
  });
  menu.addEventListener('toggle', () =>
    quick.setAttribute('aria-expanded', String(menu.matches(':popover-open'))));
  window.addEventListener('resize', () => menu.hidePopover());
  let prefix = '', typedAt = 0;
  menu.addEventListener('keydown', event => {
    const rows = Array.from(menu.querySelectorAll('button'));
    const index = rows.indexOf(event.target);
    const move = {ArrowUp:index-1, ArrowDown:index+1, Home:0, End:rows.length-1};
    if (event.key === 'Tab') { menu.hidePopover(); quick.focus(); return; }
    if (Object.hasOwn(move, event.key)) {
      event.preventDefault();
      rows[Math.max(0, Math.min(rows.length - 1, move[event.key]))].focus();
    } else if (event.key.length === 1 && event.key !== ' ' && !event.ctrlKey && !event.metaKey && !event.altKey) {
      const now = performance.now();
      prefix = (now - typedAt < 800 ? prefix : '') + event.key.toLocaleLowerCase();
      typedAt = now;
      rows.find(row => row.textContent.toLocaleLowerCase().startsWith(prefix))?.focus();
    }
  });
  document.addEventListener('mccode:model-health', () => {
    if (!menu.matches(':popover-open')) return;
    const options = new Map(Array.from(profile.options, o => [o.value, o]));
    for (const row of menu.querySelectorAll('button')) {
      const option = options.get(row.value);
      if (option) setHealth(row, option);
    }
  });
  function syncTrigger() {
    menu.hidePopover();
    const option = profile.selectedOptions?.[0];
    const name = option?.textContent || 'Choose a model';
    $('#profileSwitchName').textContent = name;
    quick.title = name + ' · Choose a model for your next message';
    quick.setAttribute('aria-label', 'Selected model: ' + name + '. Choose a model for your next message.');
    if (option) quick.dataset.profile = option.value;
  }
  function loadSettings() {
    return fetch('/api/config', { headers: { 'X-McCode': '1' } }).then((response) => {
      if (!response.ok) throw new Error('Could not load model profiles');
      return response.json();
    }).then((value) => {
      settings = value;
      if(value.kaggle_direct_available){
        settings.providers.push({id:'kaggle-direct',name:'Kaggle',local:false});
        settings.profiles.push({id:'kaggle-qwen4-35b-direct',name:'Qwen4 35B · Kaggle T4 ×2',provider:'kaggle-direct',model:'Qwen4 35B-A3B · UD-Q4_K_XL',description:'Private Qwen4 session · Automatic shutdown after 10 idle minutes.'});
      }
      renderProviderFilter();
      renderLabTabs();
      renderTaskFilters();
      render();
      syncTrigger();
    }).catch((error) => {
      $('#modelSwitchFeedback').textContent = error.message;
    });
  }
  function renderProviderFilter() {
    const previous = providerFilter.value;
    providerFilter.replaceChildren(new Option('Every provider', ''));
    const providers = [...new Map(settings.profiles.map((item) => [item.provider, providerName(item.provider)])).entries()]
      .sort((a, b) => a[1].localeCompare(b[1]));
    for (const [id, name] of providers) providerFilter.append(new Option(name, id));
    providerFilter.value = providers.some(([id]) => id === previous) ? previous : '';
  }
  function render() {
    const query = search.value.trim().toLocaleLowerCase();
    const provider = providerFilter.value;
    const matches = settings.profiles.filter((item) => {
      if (filter === 'pinned' && !pinned.has(item.id)) return false;
      if (labFilter === 'local' && !isLocalProfile(item)) return false;
      if (labFilter.startsWith('lab:') && modelLab(item) !== labFilter.slice(4)) return false;
      if (provider && item.provider !== provider) return false;
      if (taskFilter && !taskFilters.find((task) => task.id === taskFilter)?.terms.test(profileText(item))) return false;
      const haystack = [profileText(item), modelLab(item), providerName(item.provider)].filter(Boolean).join(' ').toLocaleLowerCase();
      return !query || haystack.includes(query);
    });
    $('#modelSwitchCount').textContent = matches.length + (matches.length === 1 ? ' profile' : ' profiles');
    list.replaceChildren();
    if (!matches.length) {
      const empty = document.createElement('div');
      empty.className = 'model-switch-empty';
      empty.append(document.createElement('strong'), document.createElement('span'));
      empty.firstChild.textContent = filter === 'pinned' ? 'No pinned models yet' : 'No matching models';
      empty.lastChild.textContent = filter === 'pinned' ? 'Use the star beside a profile to keep it close.' : taskFilter ? 'Profiles appear here when their name or description explicitly mentions this capability. Add that detail in Settings to make the profile discoverable.' : 'Try a model name, provider, or task phrase.';
      list.append(empty);
      return;
    }
    const groups = new Map();
    for (const item of matches) {
      const key = isLocalProfile(item) ? 'local' : 'lab:' + modelLab(item);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(item);
    }
    const groupEntries = [...groups.entries()].sort(([a], [b]) =>
      Number(b === 'local') - Number(a === 'local') || a.localeCompare(b));
    for (const [key, items] of groupEntries) {
      const section = document.createElement('section');
      section.className = 'model-provider-group';
      const heading = document.createElement('div');
      heading.className = 'model-provider-heading';
      const title = document.createElement('strong');
      title.textContent = key === 'local' ? 'Local models' : key.slice(4);
      const count = document.createElement('span');
      count.textContent = String(items.length);
      heading.append(title, count);
      section.append(heading);
      for (const item of items.sort((a, b) =>
        Number(b.id === settings.default_profile) - Number(a.id === settings.default_profile)
        || (a.name || a.id).localeCompare(b.name || b.id))) {
        const row = document.createElement('div');
        row.className = 'model-option' + (item.id === profile.value ? ' is-current' : '');
        const health = window.mcModelHealth?.[item.id];
        if (health) row.classList.add(health.ok ? 'health-up' : 'health-down');
        const choose = document.createElement('button');
        choose.type = 'button';
        choose.className = 'model-option-main';
        choose.setAttribute('aria-current', item.id === profile.value ? 'true' : 'false');
        choose.onclick = () => {
          profile.value = item.id;
          profile.dispatchEvent(new Event('change', { bubbles: true }));
          syncTrigger();
          dialog.close();
          trigger.focus();
        };
        const copy = document.createElement('span');
        copy.className = 'model-option-copy';
        const nameLine = document.createElement('span');
        nameLine.className = 'model-option-name-line';
        const name = document.createElement('strong');
        name.textContent = item.name || item.id;
        nameLine.append(name);
        if (item.id === profile.value) nameLine.append(makeBadge('Selected', 'selected'));
        if (item.id === settings.default_profile) nameLine.append(makeBadge('Default', 'default'));
        if (isRunpodProfile(item)) {
          const availability = runpodAvailability();
          const badge = makeBadge(availability.label.replace('RunPod · ', ''), 'runpod-' + availability.state);
          badge.title = availability.detail;
          nameLine.append(badge);
        }
        const model = document.createElement('span');
        model.className = 'model-option-id';
        model.textContent = (item.model || item.id) + ' · ' + providerName(item.provider);
        const pricing = item.pricing || settings.providers.find((provider) => provider.id === item.provider)?.pricing;
        if (pricing) {
          model.title = pricing;
          model.setAttribute('aria-label', `${item.model || item.id}. ${pricing}`);
        }
        copy.append(nameLine, model);
        if (item.description) {
          const description = document.createElement('span');
          description.className = 'model-option-description';
          description.textContent = item.description;
          copy.append(description);
        }
        const arrow = document.createElement('span');
        arrow.className = 'model-option-arrow';
        arrow.textContent = item.id === profile.value ? 'Using' : 'Use model';
        choose.append(copy, arrow);
        const status = document.createElement('button');
        status.type = 'button';
        status.className = 'model-option-dot' + (health ? (health.ok ? ' up' : ' down') : '');
        status.title = health ? (health.ok ? 'Responded in the last hourly check' : 'Not responding: ' + (health.error || 'no reply')) : 'Test this model';
        status.setAttribute('aria-label', `Test ${item.name || item.id}`);
        status.onclick = async (event) => {
          event.stopPropagation();
          status.classList.add('testing');
          status.title = 'Checking…';
          const result = await window.pingModel(item.id);
          status.classList.remove('testing');
          status.classList.add(result?.ok ? 'up' : 'down');
          status.title = result?.ok ? 'Model responded' : `Model failed: ${result?.error || 'unknown error'}`;
        };
        const star = document.createElement('button');
        star.type = 'button';
        star.className = 'model-pin' + (pinned.has(item.id) ? ' is-pinned' : '');
        star.textContent = pinned.has(item.id) ? '★' : '☆';
        star.title = pinned.has(item.id) ? 'Unpin ' + (item.name || item.id) : 'Pin ' + (item.name || item.id);
        star.setAttribute('aria-label', star.title);
        star.setAttribute('aria-pressed', pinned.has(item.id) ? 'true' : 'false');
        star.onclick = () => {
          if (pinned.has(item.id)) pinned.delete(item.id); else pinned.add(item.id);
          writePinned();
          render();
          const restore = list.querySelector(`[data-profile-id="${CSS.escape(item.id)}"] .model-pin`);
          restore?.focus();
        };
        row.dataset.profileId = item.id;
        row.append(choose, status, star);
        section.append(row);
      }
      list.append(section);
    }
  }
  function makeBadge(label, kind) {
    const badge = document.createElement('span');
    badge.className = 'model-option-badge ' + kind;
    badge.textContent = label;
    return badge;
  }
  function open() {
    if (!dialog.open) dialog.showModal();
    trigger.setAttribute('aria-expanded', 'true');
    filter = 'all';
    labFilter = '';
    taskFilter = '';
    $('#modelFilterAll').classList.add('active');
    $('#modelFilterPinned').classList.remove('active');
    search.value = '';
    providerFilter.value = '';
    renderLabTabs();
    render();
    renderTaskFilters();
    loadSettings().finally(() => { search.focus(); refreshRunpodState(); });
  }
  function close() {
    trigger.setAttribute('aria-expanded', 'false');
    trigger.focus();
  }
  trigger.addEventListener('click', open);
  document.addEventListener('mccode:model-health', () => { if (dialog.open) render(); });
  $('#modelSwitchClose').addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', close);
  search.addEventListener('input', render);
  providerFilter.addEventListener('change', render);
  $('#modelFilterAll').addEventListener('click', () => {
    filter = 'all';
    $('#modelFilterAll').classList.add('active');
    $('#modelFilterPinned').classList.remove('active');
    render();
  });
  $('#modelFilterPinned').addEventListener('click', () => {
    filter = 'pinned';
    $('#modelFilterPinned').classList.add('active');
    $('#modelFilterAll').classList.remove('active');
    render();
  });
  $('#modelTestSelected').addEventListener('click', async (event) => {
    const button = event.currentTarget;
    const feedback = $('#modelSwitchFeedback');
    const item = selectedProfile();
    if (!item) return;
    if (item.id === 'kaggle-qwen4-35b-direct') {
      feedback.textContent='Kaggle starts only on Send. No GPU time used for tests.';
      return;
    }
    button.disabled = true;
    button.textContent = 'Checking…';
    feedback.textContent = 'Testing ' + (item.name || item.id) + ' with a one-word reply request…';
    try {
      const result = await window.pingModel(item.id);
      feedback.textContent = result?.ok ? (item.name || item.id) + ' responded. This short request may use provider API credits.' : (item.name || item.id) + ' did not respond: ' + (result?.error || 'unknown error') + ' · the test request may use provider API credits.';
    } catch (error) {
      feedback.textContent = error.message;
    } finally {
      button.disabled = false;
      button.textContent = 'Test selected · API use';
    }
  });
  $('#modelRunpodControls').addEventListener('click', () => {
    dialog.close();
    $('#runpodBtn')?.click();
  });
  document.addEventListener('mccode:runpod-status', (event) => {
    runpodState = event.detail || null;
    updateRunpodSummary();
    render();
  });
  profile.addEventListener('change', syncTrigger);
  new MutationObserver(syncTrigger).observe(profile, { childList: true });
  document.addEventListener('keydown', (event) => {
    if (event.altKey && event.key.toLowerCase() === 'm' && !event.ctrlKey && !event.metaKey) {
      event.preventDefault();
      open();
    }
  });
  loadSettings();
})();
