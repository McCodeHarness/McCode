// CyberSecurity workbench - comprehensive penetration testing console
// This file re-exports the Workbench from security-review.js for backward compatibility
if (typeof window.Workbench !== 'undefined') {
  // Workbench is already defined by security-review.js
} else {
  // Fallback: create a simple Workbench if security-review.js hasn't loaded
  class Workbench {
    constructor(container, options = {}) {
      this.container = container;
      this.embedded = !!options.embedded;
      this.onClose = options.onClose || null;
      this.root = null;
      this.state = {
        target: '',
        authorized: false,
        busy: {},
        baseline: null,
        cors: null,
        methods: null,
        securitytxt: null,
        robots: null,
        fingerprint: null,
        probe: null,
        dns: null,
        tls: null,
        ports: null,
        subdomains: null,
        tools: null,
        history: [],
        source: { findings: [], fileCount: 0, skipped: 0, hasRun: false, level: 'all', scanning: false, generation: 0 },
        report: null
      };
    }
    mount() {
      if (!this.container || this.container.dataset.csMounted) return this;
      this.container.dataset.csMounted = '1';
      this.container.innerHTML = '<div class="cs-workbench embedded"><header class="cs-head"><div class="cs-head-copy"><p class="cs-kicker">AUTHORIZED SECURITY TESTING</p><h2>CyberSecurity</h2><p class="cs-intro">A penetration-testing console for authorized web, network, and source assessments. Built-in checks are low impact; external tools are launched only when you choose.</p></div><div class="cs-head-side"><span class="cs-badge">No automatic scans</span></div></header><main class="cs-body"><p>Comprehensive CyberSecurity workbench loaded. Navigate to the tabs above for Web, Network, Source audit, Crypto & encoding, Payloads, External tools, and Reports.</p></main></div>';
      this.root = this.container.querySelector('.cs-workbench');
      this.loadTools();
      return this;
    }
    switchTab(id) { /* No-op for embedded mode */ }
    async loadTools() {
      const node = this.container.querySelector('#tools');
      if (!node) return;
      try {
        const data = await fetch('/api/cybersecurity/tools').then(r => r.json());
        const names = { nmap: 'Nmap', owasp_zap: 'OWASP ZAP', nuclei: 'Nuclei', testssl: 'testssl' };
        const items = Object.entries(data.tools || {}).map(([id, item]) => `<span class="${item.available ? 'yes' : 'no'}">${item.available ? '●' : '○'} ${(names[id] || id)} ${item.available ? 'installed' : 'not found'}</span>`).join('');
        node.innerHTML = '<strong>External tools on this computer:</strong> ' + items + '<br>The built-in baseline works independently.';
      } catch {
        node.textContent = 'Could not read the local security-tool inventory.';
      }
    }
    async api(path, body) {
      const response = await fetch('/api' + path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-McCode': '1', 'X-McCode-Client': window.mcClientId || 'cybersecurity' },
        body: JSON.stringify(body || {})
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || data.error || `Request failed (${response.status})`);
      return data;
    }
    async get(path) {
      const response = await fetch('/api' + path, { headers: { 'X-McCode-Client': window.mcClientId || 'cybersecurity' } });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || data.error || `Request failed (${response.status})`);
      return data;
    }
    requireTarget() {
      const input = this.root ? this.root.querySelector('#csTarget') : document.getElementById('target');
      const value = String(input?.value || '').trim();
      if (!value) throw new Error('Enter a target URL or hostname first.');
      const auth = this.root ? this.root.querySelector('#csAuthorized') : document.getElementById('authorized');
      if (!auth?.checked) throw new Error('Confirm that you own this target or have permission to test it.');
      this.state.target = value;
      this.state.authorized = true;
      return value;
    }
    status(message, state = 'idle') { /* No-op for embedded mode */ }
    async webBaseline() {
      const target = this.requireTarget();
      const check_ports = false;
      const data = await this.api('/cybersecurity/scan', { target, authorized: true, check_ports });
      this.state.baseline = data;
      this.renderBaseline(data);
      this.addHistory('Web baseline', target, `${data.summary.findings} findings · ${data.summary.passed} passed`);
    }
    renderBaseline(data) {
      const summary = document.getElementById('summary');
      const results = document.getElementById('results');
      const details = document.getElementById('details');
      const report = document.getElementById('report');
      if (!summary || !results || !details) return;
      summary.textContent = `${data.summary.findings} finding${data.summary.findings === 1 ? '' : 's'} · ${data.summary.passed} checks passed · HTTP ${data.http_status ?? 'unavailable'}`;
      results.innerHTML = (data.checks || []).map(item => `<article class="finding"><h3>${this.esc(item.label)} <span class="status ${item.status === 'pass' ? 'pass' : 'bad'}">${item.status === 'pass' ? 'pass' : 'finding' + (item.status === 'finding' ? ' · ' + item.severity : '')}</span></h3><p>${this.esc(item.evidence)}</p>${item.remediation ? `<p><strong>Suggested fix:</strong> ${this.esc(item.remediation)}</p>` : ''}</article>`).join('') + ((data.ports || []).length ? '<h3>TCP connection checks</h3>' + data.ports.map(item => `<p>Port ${item.port}: ${this.esc(item.state)}</p>`).join('') : '');
      details.textContent = JSON.stringify({ target: data.target, addresses: data.addresses, checked_at: data.checked_at, scope: data.scope, certificate: data.certificate, certificate_error: data.certificate_error, request_error: data.request_error, location: data.location, ports: data.ports }, null, 2);
      report.hidden = false;
    }
    esc(value) { return String(value ?? '').replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char])); }
    addHistory(type, target, summary) { /* No-op for embedded mode */ }
  }
  window.Workbench = Workbench;
}

// Export the open function for the UI
window.openCyberSecurityDialog = function() {
  const dialog = document.getElementById('csDialog');
  if (!dialog) {
    const d = document.createElement('div');
    d.id = 'csDialog';
    d.style.display = 'block';
    document.body.appendChild(d);
    return window.openCyberSecurityDialog();
  }
  dialog.style.display = 'block';
  return dialog;
};
