(() => {
  'use strict';

  const DEFAULT_ENDPOINT = '/api/bot-roster';
  let instanceCounter = 0;

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function asArray(value) {
    return Array.isArray(value) ? value : [];
  }

  function textValue(value) {
    if (value === null || value === undefined) return '';
    if (typeof value === 'object') {
      return String(value.name || value.label || value.id || value.value || '');
    }
    return String(value);
  }

  function normalizeOption(option, index) {
    if (option && typeof option === 'object') {
      const id = option.id ?? option.name ?? option.value ?? option.slug ?? `option-${index}`;
      const label = option.label ?? option.title ?? option.name ?? option.value ?? id;
      return {id: String(id), label: String(label)};
    }
    const value = String(option ?? `option-${index}`);
    return {id: value, label: value};
  }

  function normalizeOptions(value) {
    const seen = new Set();
    const options = [];
    asArray(value).forEach((item, index) => {
      const option = normalizeOption(item, index);
      if (!option.id || seen.has(option.id)) return;
      seen.add(option.id);
      options.push(option);
    });
    return options;
  }

  function normalizeIdList(value) {
    const values = Array.isArray(value) ? value : (value === null || value === undefined || value === '' ? [] : [value]);
    return values.map(item => textValue(item)).filter(Boolean).map(String);
  }

  function botId(bot) {
    if (!bot || typeof bot !== 'object') return '';
    return bot.id === null || bot.id === undefined ? '' : String(bot.id);
  }

  function botName(bot) {
    return textValue(bot && bot.name) || 'Unnamed bot';
  }

  function sameId(left, right) {
    if (left === null || left === undefined || right === null || right === undefined) return false;
    return String(left) === String(right);
  }

  function fieldValue(bot, keys) {
    if (!bot || typeof bot !== 'object') return '';
    for (const key of keys) {
      if (bot[key] !== null && bot[key] !== undefined && bot[key] !== '') return bot[key];
    }
    return '';
  }

  function formatActivity(value) {
    if (value === null || value === undefined || value === '') return 'Never';
    if (value instanceof Date && !Number.isNaN(value.getTime())) return formatDate(value);
    if (typeof value === 'number') {
      const milliseconds = value < 100000000000 ? value * 1000 : value;
      const date = new Date(milliseconds);
      return Number.isNaN(date.getTime()) ? String(value) : formatDate(date);
    }
    const raw = String(value);
    const date = new Date(raw);
    return Number.isNaN(date.getTime()) ? raw : formatDate(date);
  }

  function formatDate(date) {
    try {
      return new Intl.DateTimeFormat(undefined, {dateStyle: 'medium', timeStyle: 'short'}).format(date);
    } catch (_) {
      return date.toLocaleString();
    }
  }

  function errorMessageFrom(data, fallback) {
    if (!data) return fallback;
    if (typeof data.error === 'string' && data.error) return data.error;
    if (typeof data.message === 'string' && data.message) return data.message;
    if (typeof data.detail === 'string' && data.detail) return data.detail;
    return fallback;
  }

  function extractFieldErrors(data) {
    const source = data && (data.field_errors || data.validation_errors || data.errors);
    if (!source || typeof source !== 'object' || Array.isArray(source)) return null;
    const errors = {};
    for (const [rawKey, rawValue] of Object.entries(source)) {
      const key = rawKey.replace(/^bot\./, '');
      const value = Array.isArray(rawValue) ? rawValue[0] : rawValue;
      if (value) errors[key] = String(value);
    }
    return Object.keys(errors).length ? errors : null;
  }

  function looksLikeRoster(data) {
    return Boolean(data && typeof data === 'object' && Array.isArray(data.bots));
  }

  function sharedApiTransport() {
    if (typeof window !== 'undefined' && typeof window.api === 'function') {
      return window.api.bind(window);
    }
    if (typeof api === 'function') return api;
    return null;
  }

  function sharedTransportEndpoint(url) {
    return url.startsWith('/api/') ? url.slice(4) : url;
  }

  function open(container, options = {}) {
    if (!(container instanceof Element)) {
      throw new Error('McCodeRoster.open(container) requires a DOM element.');
    }

    instanceCounter += 1;
    const scope = `mcr-${instanceCounter}`;
    const endpoint = options.endpoint || DEFAULT_ENDPOINT;
    const transport = typeof options.transport === 'function' ? options.transport : sharedApiTransport();
    const state = {
      bots: [],
      managerId: null,
      hasManagerId: false,
      profiles: [],
      tools: [],
      mcpServers: [],
      assignments: [],
      loading: false,
      destroyed: false,
      error: '',
      notice: '',
      refreshing: null
    };

    const root = el('section', 'mcr');
    const titleId = `${scope}-title`;
    root.setAttribute('aria-labelledby', titleId);

    const header = el('div', 'mcr-header');
    const headingWrap = el('div', 'mcr-heading');
    const title = el('h2', undefined, 'Persistent bots');
    title.id = titleId;
    const subtitle = el('p', 'mcr-muted', 'Manage long-running bots, their capabilities, and the roster manager.');
    headingWrap.append(title, subtitle);

    const toolbar = el('div', 'mcr-toolbar');
    const addButton = button('Add bot', 'mcr-button mcr-button-primary');
    const refreshButton = button('Refresh', 'mcr-button');
    const clearManagerButton = button('Clear manager', 'mcr-button');
    const teamButton = button('Start team chat', 'mcr-button mcr-button-team');
    teamButton.setAttribute('aria-describedby', `${scope}-team-help`);
    toolbar.append(addButton, refreshButton, clearManagerButton, teamButton);
    header.append(headingWrap, toolbar);

    const teamHelp = el('p', 'mcr-muted mcr-team-help', 'Starts a new chat led by the designated roster manager. Ordinary chats stay ordinary.');
    teamHelp.id = `${scope}-team-help`;
    const status = el('p', 'mcr-status', 'Loading bots…');
    status.setAttribute('role', 'status');
    const errorBox = el('div', 'mcr-alert', '');
    errorBox.setAttribute('role', 'alert');
    errorBox.hidden = true;
    const listRegion = el('div', 'mcr-list-region');
    listRegion.setAttribute('aria-live', 'off');
    const assignmentsRegion = el('section', 'mcr-assignments');
    assignmentsRegion.setAttribute('aria-live', 'polite');

    root.append(header, teamHelp, status, errorBox, listRegion, assignmentsRegion);
    container.replaceChildren(root);

    addButton.addEventListener('click', () => openForm(null));
    refreshButton.addEventListener('click', () => {
      state.notice = '';
      refresh();
    });
    clearManagerButton.addEventListener('click', () => {
      updateManager(null, clearManagerButton);
    });
    teamButton.addEventListener('click', () => {
      startTeamChat();
    });

    renderAssignments();
    refresh();

    return {
      refresh,
      destroy,
      element: root
    };

    function destroy() {
      state.destroyed = true;
      root.remove();
    }

    async function refresh() {
      if (state.refreshing) return state.refreshing;
      state.loading = true;
      renderStatus();
      renderList();
      state.refreshing = requestRoster()
        .then(data => {
          if (state.destroyed) return;
          applyRoster(data);
          state.error = '';
        })
        .catch(error => {
          if (state.destroyed) return;
          state.error = error.message || 'Unable to load the bot roster.';
        })
        .finally(() => {
          if (state.destroyed) return;
          state.loading = false;
          state.refreshing = null;
          renderStatus();
          renderList();
          renderAssignments();
        });
      return state.refreshing;
    }

    function applyRoster(data) {
      state.bots = asArray(data && data.bots).slice();
      state.hasManagerId = Boolean(data && Object.prototype.hasOwnProperty.call(data, 'manager_id'));
      if (state.hasManagerId) {
        state.managerId = data.manager_id;
      } else {
        const manager = state.bots.find(bot => bot && bot.is_manager === true);
        state.managerId = manager ? botId(manager) : null;
      }
      state.profiles = normalizeOptions(data && (data.model_profiles ?? data.profiles));
      state.tools = normalizeOptions(data && (data.builtin_tools ?? data.tools));
      state.mcpServers = normalizeOptions(data && (data.mcp_servers ?? data.mcpServers));
      state.assignments = asArray(data && data.assignments);
    }

    async function requestRoster() {
      return apiRequest(endpoint);
    }

    async function postRoster(payload) {
      return apiRequest(endpoint, payload);
    }

    async function apiRequest(url, payload) {
      if (transport) {
        const sharedUrl = sharedTransportEndpoint(url);
        return payload === undefined ? transport(sharedUrl) : transport(sharedUrl, payload);
      }

      const headers = {Accept: 'application/json'};
      const init = {credentials: 'same-origin', headers};
      if (payload !== undefined) {
        init.method = 'POST';
        headers['Content-Type'] = 'application/json';
        headers['X-McCode'] = '1';
        const csrf = document.querySelector('meta[name="csrf-token"]');
        if (csrf && csrf.content) headers['X-CSRF-Token'] = csrf.content;
        init.body = JSON.stringify(payload);
      }

      let response;
      try {
        response = await fetch(url, init);
      } catch (_) {
        throw new Error('Unable to reach the bot roster server. Check the connection and try again.');
      }

      const text = await response.text();
      let data = null;
      if (text) {
        try { data = JSON.parse(text); }
        catch (_) { data = null; }
      }
      if (!response.ok) {
        const fallback = `The server rejected the request (${response.status}).`;
        const error = new Error(errorMessageFrom(data, fallback));
        error.status = response.status;
        error.fieldErrors = extractFieldErrors(data);
        throw error;
      }
      return data;
    }

    function botIsManager(bot) {
      if (state.hasManagerId) return sameId(botId(bot), state.managerId);
      return Boolean(bot && bot.is_manager) || sameId(botId(bot), state.managerId);
    }

    async function startTeamChat() {
      state.error = '';
      state.notice = '';
      const manager = state.bots.find(bot => botIsManager(bot));
      if (!manager) {
        state.error = 'Designate a roster manager before starting a team chat.';
        renderStatus();
        return;
      }
      if (typeof window.mcArmTeamChat !== 'function') {
        state.error = 'Team chat activation is unavailable in this interface.';
        renderStatus();
        return;
      }
      try {
        await window.mcArmTeamChat({manager});
        state.notice = `Team chat armed with manager ${botName(manager)}. Send the first message in the new chat.`;
      } catch (error) {
        state.error = error.message || 'Unable to start a team chat.';
      }
      renderStatus();
    }

    function renderStatus() {
      const count = state.bots.length;
      const manager = state.bots.find(bot => sameId(botId(bot), state.managerId));
      const base = state.loading ? 'Loading bots…' :
        `${count} persistent bot${count === 1 ? '' : 's'}${manager ? ` · Manager: ${botName(manager)}` : ''}`;
      status.textContent = state.notice || base;
      errorBox.hidden = !state.error;
      errorBox.textContent = state.error;
      clearManagerButton.hidden = state.managerId === null || state.managerId === undefined || state.managerId === '';
      teamButton.disabled = state.loading;
      teamButton.title = manager ? `Start a new team chat led by ${botName(manager)}` : 'Designate a roster manager before starting a team chat';
      teamButton.setAttribute('aria-label', manager ? `Start team chat — led by ${botName(manager)}` : 'Start team chat — designate a roster manager first');
    }

    function renderList() {
      listRegion.replaceChildren();
      if (state.loading && !state.bots.length) {
        listRegion.append(el('p', 'mcr-muted', 'Loading bot roster…'));
        return;
      }
      if (!state.bots.length) {
        const empty = el('div', 'mcr-empty');
        empty.append(
          el('h3', undefined, 'No persistent bots yet'),
          el('p', 'mcr-muted', 'Add a bot to make it available for future tasks.')
        );
        listRegion.append(empty);
        return;
      }

      const wrapper = el('div', 'mcr-table-wrap');
      const table = el('table', 'mcr-table');
      const thead = document.createElement('thead');
      const headRow = document.createElement('tr');
      for (const label of ['Name', 'Role', 'Model profile', 'Manager', 'Last activity', 'Actions']) {
        const th = el('th', undefined, label);
        th.scope = 'col';
        headRow.append(th);
      }
      thead.append(headRow);
      const tbody = document.createElement('tbody');
      for (const bot of state.bots) tbody.append(renderRow(bot));
      table.append(thead, tbody);
      wrapper.append(table);
      listRegion.append(wrapper);
    }

    function renderAssignments() {
      assignmentsRegion.replaceChildren();
      const heading = el('h3', 'mcr-assignments-title', 'Assignments');
      const subtitle = el('p', 'mcr-muted', 'Persistent manager-delegated work and its recorded outcome.');
      assignmentsRegion.append(heading, subtitle);
      if (!state.assignments.length) {
        assignmentsRegion.append(el('p', 'mcr-muted', 'No manager assignments have been recorded yet.'));
        return;
      }
      const wrapper = el('div', 'mcr-table-wrap');
      const table = el('table', 'mcr-table mcr-assignment-table');
      const thead = document.createElement('thead');
      const headRow = document.createElement('tr');
      for (const label of ['Bot', 'Status', 'Task', 'Result', 'Updated']) {
        const th = el('th', undefined, label);
        th.scope = 'col';
        headRow.append(th);
      }
      thead.append(headRow);
      const tbody = document.createElement('tbody');
      for (const assignment of state.assignments) tbody.append(renderAssignmentRow(assignment));
      table.append(thead, tbody);
      wrapper.append(table);
      assignmentsRegion.append(wrapper);
    }

    function renderAssignmentRow(assignment) {
      const row = document.createElement('tr');
      const botCell = cell('Bot');
      botCell.append(el('strong', undefined, textValue(assignment.bot_name) || 'Bot'));
      const manager = textValue(assignment.manager_name);
      if (manager) botCell.append(el('small', 'mcr-muted mcr-block', `Manager: ${manager}`));
      const statusCell = cell('Status');
      const statusName = textValue(assignment.status) || 'unknown';
      const badge = el('span', `mcr-badge mcr-assignment-${statusName}`, statusName);
      statusCell.append(badge);
      if (assignment.harness2) {
        const trials = Number.isFinite(Number(assignment.harness2_trials)) ? ` · ${assignment.harness2_trials} trial${Number(assignment.harness2_trials) === 1 ? '' : 's'}` : '';
        statusCell.append(el('small', 'mcr-muted mcr-block', `Harness²${trials}`));
      }
      const taskCell = cell('Task');
      taskCell.textContent = textValue(assignment.task) || '—';
      const resultCell = cell('Result');
      resultCell.textContent = textValue(assignment.result) || '—';
      const updatedCell = cell('Updated');
      updatedCell.textContent = formatActivity(assignment.updated_at || assignment.created_at);
      row.append(botCell, statusCell, taskCell, resultCell, updatedCell);
      return row;
    }

    function renderRow(bot) {
      const row = document.createElement('tr');
      const id = botId(bot);
      const isManager = botIsManager(bot);
      const name = botName(bot);
      const nameCell = cell('Name');
      nameCell.append(el('strong', undefined, name));
      const activityState = textValue(fieldValue(bot, ['status', 'state']));
      if (activityState) nameCell.append(el('small', 'mcr-muted mcr-block', `Status: ${activityState}`));

      const roleCell = cell('Role');
      roleCell.textContent = textValue(bot.role) || '—';
      const modelCell = cell('Model profile');
      const profile = state.profiles.find(option => sameId(option.id, bot.model_profile_id));
      modelCell.textContent = profile ? profile.label : (textValue(bot.model_profile_id) || '—');
      const managerCell = cell('Manager');
      managerCell.append(el('span', isManager ? 'mcr-badge mcr-badge-manager' : 'mcr-badge', isManager ? 'Manager' : 'Not manager'));
      const activityCell = cell('Last activity');
      activityCell.textContent = formatActivity(fieldValue(bot, ['last_activity', 'last_active', 'last_seen', 'updated_at']));

      const actionsCell = cell('Actions');
      actionsCell.className = 'mcr-actions';
      const editButton = button('Edit', 'mcr-button mcr-button-small');
      editButton.addEventListener('click', () => openForm(bot));
      const managerButton = button(isManager ? 'Clear manager' : 'Set manager', 'mcr-button mcr-button-small');
      managerButton.disabled = !id;
      if (!id) managerButton.title = 'This bot cannot be managed because it has no id.';
      managerButton.addEventListener('click', () => updateManager(isManager ? null : id, managerButton));
      const deleteButton = button('Remove', 'mcr-button mcr-button-small mcr-button-danger');
      deleteButton.disabled = !id;
      if (!id) deleteButton.title = 'This bot cannot be removed because it has no id.';
      deleteButton.addEventListener('click', () => removeBot(bot, deleteButton));
      actionsCell.append(editButton, managerButton, deleteButton);
      row.append(nameCell, roleCell, modelCell, managerCell, activityCell, actionsCell);
      return row;
    }

    function cell(label) {
      const td = document.createElement('td');
      td.setAttribute('data-label', label);
      return td;
    }

    async function completeMutation(payload, successNotice) {
      const data = await postRoster(payload);
      state.error = '';
      state.notice = successNotice;
      if (looksLikeRoster(data)) {
        applyRoster(data);
      } else {
        await refresh();
      }
      renderStatus();
      renderList();
    }

    async function updateManager(id, control) {
      control.disabled = true;
      state.notice = '';
      try {
        await completeMutation({action: 'manager', id}, id === null ? 'Manager cleared.' : 'Manager updated.');
      } catch (error) {
        state.error = error.message || 'Unable to update the manager.';
        renderStatus();
      } finally {
        if (control.isConnected) control.disabled = false;
      }
    }

    async function removeBot(bot, control) {
      const id = botId(bot);
      const name = botName(bot);
      if (!id) return;
      if (!window.confirm(`Remove ${name}? This cannot be undone.`)) return;
      control.disabled = true;
      state.notice = '';
      try {
        await completeMutation({action: 'delete', id}, 'Bot removed.');
      } catch (error) {
        state.error = error.message || 'Unable to remove the bot.';
        renderStatus();
      } finally {
        if (control.isConnected) control.disabled = false;
      }
    }

    function openForm(existing) {
      const editing = Boolean(existing);
      const dialog = document.createElement('dialog');
      dialog.className = 'mcr-dialog';
      const dialogTitleId = `${scope}-form-title`;
      dialog.setAttribute('aria-labelledby', dialogTitleId);
      const form = document.createElement('form');
      form.noValidate = true;
      form.className = 'mcr-form';
      const formTitle = el('h3', undefined, editing ? `Edit ${botName(existing)}` : 'Add bot');
      formTitle.id = dialogTitleId;
      const formError = el('div', 'mcr-alert', '');
      formError.setAttribute('role', 'alert');
      formError.hidden = true;

      const nameField = inputField('Name', 'name', textValue(existing && existing.name), {
        autocomplete: 'off', maxlength: '160', required: true
      });
      const roleField = inputField('Role', 'role', textValue(existing && existing.role), {
        autocomplete: 'off', maxlength: '160', required: true
      });
      const instructionsField = textareaField('Instructions', 'instructions', textValue(existing && existing.instructions), {
        rows: 6
      });
      const profileField = selectField('Model profile', 'model_profile_id', profileOptions(existing));
      const toolChecks = checkboxGroup('Allowed built-in tools', state.tools, normalizeIdList(existing && existing.allowed_builtin_tools));
      const mcpChecks = checkboxGroup('Allowed MCP servers', state.mcpServers, normalizeIdList(existing && existing.allowed_mcp_servers));

      const actions = el('div', 'mcr-form-actions');
      const saveButton = button(editing ? 'Save changes' : 'Add bot', 'mcr-button mcr-button-primary');
      saveButton.type = 'submit';
      const cancelButton = button('Cancel', 'mcr-button');
      cancelButton.type = 'button';
      actions.append(saveButton, cancelButton);
      form.append(
        formTitle, formError, nameField.wrapper, roleField.wrapper, instructionsField.wrapper,
        profileField.wrapper, toolChecks, mcpChecks, actions
      );
      dialog.append(form);
      document.body.append(dialog);

      const returnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      let closed = false;
      dialog.addEventListener('close', () => {
        closed = true;
        dialog.remove();
        restoreFocus(returnFocus);
      });
      dialog.addEventListener('cancel', event => {
        event.preventDefault();
        closeDialog(dialog, returnFocus);
      });
      cancelButton.addEventListener('click', () => closeDialog(dialog, returnFocus));

      form.addEventListener('submit', async event => {
        event.preventDefault();
        const values = readFormValues();
        const fields = {
          name: nameField,
          role: roleField,
          instructions: instructionsField,
          model_profile_id: profileField
        };
        clearFieldErrors(fields);
        formError.hidden = true;
        formError.textContent = '';
        const validationErrors = validateBot(values);
        if (Object.keys(validationErrors).length) {
          showFieldErrors(fields, validationErrors);
          focusFirstInvalid(fields, validationErrors);
          return;
        }

        saveButton.disabled = true;
        cancelButton.disabled = true;
        try {
          const bot = editing ? {...existing} : {};
          bot.name = values.name;
          bot.role = values.role;
          bot.instructions = values.instructions;
          bot.model_profile_id = values.model_profile_id;
          bot.allowed_builtin_tools = values.allowed_builtin_tools;
          bot.allowed_mcp_servers = values.allowed_mcp_servers;
          bot.is_manager = editing ? botIsManager(existing) : false;
          await completeMutation({action: 'save', bot}, editing ? 'Bot updated.' : 'Bot added.');
          closeDialog(dialog, returnFocus);
        } catch (error) {
          const serverFieldErrors = error.fieldErrors || null;
          if (serverFieldErrors) {
            showFieldErrors(fields, serverFieldErrors);
            focusFirstInvalid(fields, serverFieldErrors);
          }
          formError.textContent = error.message || 'The server could not save this bot.';
          formError.hidden = false;
        } finally {
          if (!closed) {
            saveButton.disabled = false;
            cancelButton.disabled = false;
          }
        }
      });

      showDialog(dialog);
      nameField.input.focus();

      function readFormValues() {
        return {
          name: nameField.input.value.trim(),
          role: roleField.input.value.trim(),
          instructions: instructionsField.input.value,
          model_profile_id: profileField.input.value,
          allowed_builtin_tools: checkedValues(toolChecks),
          allowed_mcp_servers: checkedValues(mcpChecks)
        };
      }
    }

    function profileOptions(existing) {
      const options = state.profiles.slice();
      const existingValue = textValue(existing && existing.model_profile_id);
      if (existingValue && !options.some(option => option.id === existingValue)) {
        options.push({id: existingValue, label: existingValue});
      }
      return {options, selected: existingValue, emptyLabel: 'Select a model profile'};
    }

    function inputField(labelText, key, value, attributes) {
      const wrapper = el('div', 'mcr-field');
      const label = document.createElement('label');
      const input = document.createElement('input');
      const id = `${scope}-${key}`;
      input.id = id;
      input.name = key;
      input.type = 'text';
      input.value = value || '';
      for (const [name, attributeValue] of Object.entries(attributes || {})) {
        if (attributeValue === true) input.setAttribute(name, '');
        else if (attributeValue !== false && attributeValue !== undefined) input.setAttribute(name, attributeValue);
      }
      const error = el('p', 'mcr-field-error', '');
      error.id = `${id}-error`;
      input.setAttribute('aria-describedby', error.id);
      label.setAttribute('for', id);
      label.textContent = labelText;
      wrapper.append(label, input, error);
      return {wrapper, input, error, key};
    }

    function textareaField(labelText, key, value, attributes) {
      const wrapper = el('div', 'mcr-field');
      const label = document.createElement('label');
      const textarea = document.createElement('textarea');
      const id = `${scope}-${key}`;
      textarea.id = id;
      textarea.name = key;
      textarea.value = value || '';
      for (const [name, attributeValue] of Object.entries(attributes || {})) {
        if (attributeValue === true) textarea.setAttribute(name, '');
        else if (attributeValue !== false && attributeValue !== undefined) textarea.setAttribute(name, attributeValue);
      }
      const error = el('p', 'mcr-field-error', '');
      error.id = `${id}-error`;
      textarea.setAttribute('aria-describedby', error.id);
      label.setAttribute('for', id);
      label.textContent = labelText;
      wrapper.append(label, textarea, error);
      return {wrapper, input: textarea, error, key};
    }

    function selectField(labelText, key, config) {
      const wrapper = el('div', 'mcr-field');
      const label = document.createElement('label');
      const select = document.createElement('select');
      const id = `${scope}-${key}`;
      select.id = id;
      select.name = key;
      const empty = document.createElement('option');
      empty.value = '';
      empty.textContent = config.emptyLabel || 'No profile';
      select.append(empty);
      for (const option of config.options) {
        const node = document.createElement('option');
        node.value = option.id;
        node.textContent = option.label;
        select.append(node);
      }
      select.value = config.selected || '';
      const error = el('p', 'mcr-field-error', '');
      error.id = `${id}-error`;
      select.setAttribute('aria-describedby', error.id);
      label.setAttribute('for', id);
      label.textContent = labelText;
      wrapper.append(label, select, error);
      return {wrapper, input: select, error, key};
    }

    function checkboxGroup(labelText, options, selectedValues) {
      const selected = new Set(selectedValues || []);
      const fieldset = document.createElement('fieldset');
      fieldset.className = 'mcr-checkbox-group';
      fieldset.append(el('legend', undefined, labelText));
      if (!options.length) {
        fieldset.append(el('p', 'mcr-muted', `No ${labelText.toLowerCase()} are configured.`));
        return fieldset;
      }
      const grid = el('div', 'mcr-checkbox-grid');
      options.forEach((option, index) => {
        const id = `${scope}-${labelText.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-${index}`;
        const label = document.createElement('label');
        label.className = 'mcr-checkbox';
        label.setAttribute('for', id);
        const input = document.createElement('input');
        input.type = 'checkbox';
        input.id = id;
        input.name = labelText.toLowerCase().replace(/\s+/g, '-');
        input.value = option.id;
        input.checked = selected.has(option.id);
        label.append(input, el('span', undefined, option.label));
        grid.append(label);
      });
      fieldset.append(grid);
      return fieldset;
    }

    function checkedValues(fieldset) {
      return Array.from(fieldset.querySelectorAll('input[type="checkbox"]:checked')).map(input => input.value);
    }

    function validateBot(values) {
      const errors = {};
      if (!values.name) errors.name = 'Enter a bot name.';
      if (!values.role) errors.role = 'Enter a role.';
      if (!values.model_profile_id) errors.model_profile_id = 'Select a model profile.';
      return errors;
    }

    function clearFieldErrors(fields) {
      for (const field of Object.values(fields)) {
        field.input.removeAttribute('aria-invalid');
        field.error.textContent = '';
      }
    }

    function showFieldErrors(fields, errors) {
      for (const [key, message] of Object.entries(errors)) {
        const field = fields[key];
        if (!field) continue;
        field.input.setAttribute('aria-invalid', 'true');
        field.error.textContent = message;
      }
    }

    function focusFirstInvalid(fields, errors) {
      for (const key of Object.keys(errors)) {
        if (fields[key]) {
          fields[key].input.focus();
          return;
        }
      }
    }
  }

  function button(label, className) {
    const node = el('button', className, label);
    node.type = 'button';
    return node;
  }

  function showDialog(dialog) {
    if (typeof dialog.showModal === 'function') {
      dialog.showModal();
    } else {
      dialog.setAttribute('open', '');
      dialog.classList.add('mcr-dialog-fallback');
    }
  }

  function closeDialog(dialog, returnFocus) {
    if (!dialog.isConnected) return;
    if (typeof dialog.close === 'function' && dialog.open) {
      dialog.close();
    } else {
      dialog.remove();
      restoreFocus(returnFocus);
    }
  }

  function restoreFocus(node) {
    if (node && node.isConnected && typeof node.focus === 'function') node.focus();
  }

  window.McCodeRoster = Object.freeze({open});
})();
