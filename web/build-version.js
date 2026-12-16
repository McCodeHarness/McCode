// Build identity: shows the running version + release in the footer and keeps
// the per-device build history visible in a dialog. Data comes from
// /api/builds (current build_identity.info() + recorded sightings).
(() => {
  const badge = document.getElementById('buildBadge');
  const dialog = document.getElementById('buildDialog');
  const list = document.getElementById('buildHistory');
  if (!badge) return;

  function fmt(value) {
    if (!value) return '—';
    const d = new Date(value);
    return isNaN(d) ? value : d.toLocaleString(undefined, {dateStyle:'medium', timeStyle:'short'});
  }

  function render(data) {
    const c = data.current || {};
    const release = c.release && c.release !== 'dev' ? c.release : (c.frozen ? 'no manifest' : 'dev source');
    badge.textContent = 'v ' + (c.application_version || 'unknown') + ' · ' + release;
    badge.title = (c.frozen ? 'Installed build' : 'Source run') + ' ' + (c.application_version || '?') +
      (c.built_at ? '\nBuilt ' + fmt(c.built_at) + (c.built_by ? ' on ' + c.built_by : '') : '') +
      '\nClick for build history on this device';

    if (!list) return;
    list.replaceChildren();
    const entries = (data.history || []).slice().reverse();
    if (!entries.length) {
      list.append(Object.assign(document.createElement('p'), {textContent:'No builds recorded yet.', className:'build-empty'}));
      return;
    }
    for (const e of entries) {
      const row = document.createElement('div');
      row.className = 'build-row' + (e.application_version === c.application_version && e.executable_sha256 === c.executable_sha256 ? ' current' : '');
      const head = document.createElement('div');
      head.className = 'build-row-head';
      const name = document.createElement('strong');
      name.textContent = e.application_version || 'unknown';
      const rel = document.createElement('span');
      rel.className = 'build-release';
      rel.textContent = e.release || 'dev';
      head.append(name, rel);
      const meta = document.createElement('div');
      meta.className = 'build-meta';
      meta.textContent = 'built ' + fmt(e.built_at) + (e.built_by ? ' · ' + e.built_by : '') +
        ' · first seen ' + fmt(e.first_seen) + (e.host ? ' · ' + e.host : '');
      row.append(head, meta);
      list.append(row);
    }
  }

  async function load() {
    try {
      const r = await fetch('/api/builds', {headers:{'X-McCode':'1'}, cache:'no-store'});
      if (r.ok) render(await r.json());
    } catch (e) { /* leave last rendered state */ }
  }

  badge.addEventListener('click', () => { dialog?.showModal(); load(); });
  if (window.mcWorkspaceReady) load(); else window.addEventListener('mccode-ready', load, {once:true});
})();
