/* User-facing review and file-level restore for workspace checkpoints. */
(() => {
  const make = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  const post = async (body) => {
    const response = await fetch('/api/history', body
      ? { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-McCode': '1' }, body: JSON.stringify(body) }
      : { headers: { 'X-McCode': '1' } });
    const value = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(value.detail || 'Workspace history request failed (' + response.status + ').');
    return value;
  };

  function openWorkspaceHistory() {
    const content = workbench('Workspace history');
    content.classList.add('workspace-history-content');
    const intro = make('div', undefined, 'workspace-history-intro');
    const introCopy = make('div');
    introCopy.append(make('strong', 'Review your checkpoints'), make('p', 'Compare what changed between runs. Restore one file to an earlier checkpoint when you need to roll back.'));
    const refresh = make('button', '↻ Refresh', 'history-refresh');
    refresh.type = 'button';
    intro.append(introCopy, refresh);
    const layout = make('div', undefined, 'workspace-history-layout');
    const timeline = make('nav', undefined, 'workspace-history-timeline');
    timeline.setAttribute('aria-label', 'Workspace checkpoints');
    const detail = make('section', undefined, 'workspace-history-detail');
    detail.setAttribute('aria-live', 'polite');
    layout.append(timeline, detail);
    content.append(intro, layout);

    let versions = [];
    let selected = null;
    let baseline = null;
    let currentDiff = null;

    function showError(target, error) {
      target.replaceChildren(make('div', error.message, 'history-error'));
    }

    async function showFile(path, state, fileButton) {
      detail.querySelectorAll('.history-file.is-selected').forEach((node) => node.classList.remove('is-selected'));
      fileButton?.classList.add('is-selected');
      const selectedFile = make('div', undefined, 'history-selected-file');
      selectedFile.append(make('strong', path), make('span', state, 'history-state ' + state.toLowerCase()));
      const fileTools = make('div', undefined, 'history-file-tools');
      const open = make('button', 'Open in editor');
      open.type = 'button';
      open.onclick = () => {
        if (typeof window.editFile === 'function') window.editFile(path);
        else document.dispatchEvent(new CustomEvent('mc-open-artifact-file', { detail: { path } }));
      };
      fileTools.append(open);
      const restoreVersion = state === 'Added' ? null : baseline?.n;
      if (restoreVersion) {
        const restore = make('button', 'Restore from checkpoint #' + restoreVersion, 'history-restore');
        restore.type = 'button';
        restore.title = 'Replace this file with its contents from the previous checkpoint';
        restore.onclick = async () => {
          if (!window.confirm('Restore "' + path + '" from checkpoint #' + restoreVersion + '? McCode will keep a backup of the current file.')) return;
          restore.disabled = true;
          try {
            await post({ action: 'restore', version: restoreVersion, path });
            await showFile(path, state, fileButton);
            const preview = detail.querySelector('.history-file-preview');
            preview?.querySelector('.history-success')?.remove();
            preview?.querySelector('.history-file-tools')?.before(make('p', 'Restored from checkpoint #' + restoreVersion + '. The previous file contents were backed up.', 'history-success'));
          } catch (error) {
            fileTools.before(make('p', error.message, 'history-error'));
          } finally {
            restore.disabled = false;
          }
        };
        fileTools.append(restore);
      }
      const diffPanel = make('div', undefined, 'history-diff-panel');
      diffPanel.append(make('div', 'Loading file comparison…', 'history-muted'));
      detail.querySelector('.history-file-preview')?.remove();
      const preview = make('section', undefined, 'history-file-preview');
      preview.append(selectedFile, fileTools, diffPanel);
      detail.append(preview);
      try {
        const args = { action: 'diff', version: baseline?.n || selected.n, path };
        if (baseline) args.version2 = selected.n;
        const result = await post(args);
        diffPanel.replaceChildren();
        if (!result.diff) {
          diffPanel.append(make('p', 'This file has no text diff to preview. It may be binary or empty.', 'history-muted'));
          return;
        }
        const pre = make('pre', undefined, 'history-diff');
        for (const line of result.diff.split('\n')) {
          const row = make('span', line + '\n', line.startsWith('+++') || line.startsWith('---') ? 'history-diff-file' : line.startsWith('+') ? 'history-diff-add' : line.startsWith('-') ? 'history-diff-remove' : line.startsWith('@@') ? 'history-diff-hunk' : '');
          pre.append(row);
        }
        diffPanel.append(pre);
      } catch (error) { showError(diffPanel, error); }
    }

    async function selectVersion(entry) {
      selected = entry;
      baseline = versions.filter((item) => item.n < entry.n).sort((a, b) => b.n - a.n)[0] || null;
      timeline.querySelectorAll('.history-version').forEach((node) => node.classList.toggle('is-selected', Number(node.dataset.version) === entry.n));
      detail.replaceChildren();
      const heading = make('div', undefined, 'history-detail-heading');
      heading.append(make('span', 'CHECKPOINT #' + entry.n, 'history-kicker'), make('h3', entry.label || 'Workspace checkpoint'), make('p', entry.ts || ''));
      const stats = make('div', undefined, 'history-stat-row');
      stats.append(make('span', String(entry.changed || 0), 'history-stat-value'), make('span', 'files changed'), make('span', String(entry.files || 0), 'history-stat-value'), make('span', 'files captured'));
      detail.append(heading, stats);
      const label = make('h4', baseline ? 'Changes in this checkpoint' : 'Earliest retained checkpoint', 'history-section-title');
      detail.append(label);
      if (!baseline) {
        detail.append(make('p', 'There is no earlier retained checkpoint to compare with this one.', 'history-muted'));
        return;
      }
      const list = make('div', undefined, 'history-file-list');
      list.append(make('p', 'Comparing checkpoint #' + baseline.n + ' → #' + entry.n + '…', 'history-muted'));
      detail.append(list);
      try {
        currentDiff = await post({ action: 'diff', version: baseline.n, version2: entry.n });
        list.replaceChildren();
        const entries = [
          ...(currentDiff.modified || []).map((path) => [path, 'Modified']),
          ...(currentDiff.added || []).map((path) => [path, 'Added']),
          ...(currentDiff.removed || []).map((path) => [path, 'Removed'])
        ].sort((a, b) => a[0].localeCompare(b[0]));
        if (!entries.length) {
          list.append(make('p', 'No tracked file changes in this checkpoint.', 'history-muted'));
          return;
        }
        for (const [path, state] of entries) {
          const row = make('div', undefined, 'history-file');
          row.dataset.path = path;
          const open = make('button', path, 'history-file-name');
          open.type = 'button';
          const badge = make('span', state, 'history-state ' + state.toLowerCase());
          open.onclick = () => showFile(path, state, row);
          row.append(open, badge);
          list.append(row);
        }
      } catch (error) { showError(list, error); }
    }

    async function load() {
      timeline.replaceChildren(make('p', 'Loading checkpoints…', 'history-muted'));
      detail.replaceChildren();
      try {
        const result = await post(null);
        versions = result.versions || [];
        timeline.replaceChildren(make('h3', 'Recent checkpoints'));
        if (!versions.length) {
          timeline.append(make('p', 'McCode creates checkpoints after a run finishes. No checkpoints are recorded for this workspace yet.', 'history-muted'));
          detail.append(make('div', 'Your workspace files stay as they are. Review will appear here after the first checkpoint.', 'history-empty'));
          return;
        }
        for (const entry of versions) {
          const button = make('button', undefined, 'history-version');
          button.type = 'button';
          button.dataset.version = String(entry.n);
          const title = make('span', 'Checkpoint #' + entry.n, 'history-version-title');
          const date = make('span', entry.ts || '', 'history-version-date');
          const label = make('span', entry.label || 'Workspace', 'history-version-label');
          const stats = make('span', (entry.changed || 0) + ' changed · ' + (entry.files || 0) + ' captured', 'history-version-stats');
          button.append(title, date, label, stats);
          button.onclick = () => selectVersion(entry);
          timeline.append(button);
        }
        await selectVersion(versions.find((entry) => entry.changed > 0) || versions[0]);
      } catch (error) { showError(timeline, error); }
    }

    refresh.onclick = load;
    load();
  }

  window.openWorkspaceHistory = openWorkspaceHistory;
  document.querySelector('#historyBtn')?.addEventListener('click', openWorkspaceHistory);
})();
