(() => {
  if (window !== window.top || !/^https?:$/.test(location.protocol)) return;
  new QWebChannel(qt.webChannelTransport, channel => {
    const bridge = channel.objects.mccodePasswords;
    let last = '', recentUser = '';
    const visible = el => !el.disabled && el.getClientRects().length;
    function capture(form) {
      const root = form || document;
      const passwords = [...root.querySelectorAll('input[type="password"]')].filter(visible);
      const fresh = passwords.filter(el => el.autocomplete === 'new-password');
      const field = fresh[0] || passwords[0];
      if (!field || !field.value) return;
      if (fresh.length > 1 && fresh.some(el => el.value !== field.value)) return;
      const users = [...root.querySelectorAll('input[autocomplete="username"],input[type="email"],input[name*="user" i],input[name*="email" i]')].filter(el => el.type !== 'password' && visible(el));
      const username = (users.find(el => el.value.trim())?.value || recentUser).trim();
      const payload = JSON.stringify({url: location.origin, username, password: field.value});
      if (payload === last) return;
      last = payload;
      bridge.submitted(payload);
    }
    document.addEventListener('input', event => {
      const el = event.target;
      if (el.matches?.('input[autocomplete="username"],input[type="email"]')) recentUser = el.value;
    }, true);
    document.addEventListener('submit', event => capture(event.target), true);
    document.addEventListener('click', event => {
      const button = event.target.closest?.('button,input[type="submit"]');
      if (!button) return;
      const type = (button.type || '').toLowerCase();
      const text = (button.textContent || button.value || '').trim();
      if (type === 'submit' || /^(sign in|log in|login|continue|change password|update password|save password)$/i.test(text)) capture(button.form || button.closest('form'));
    }, true);
    document.addEventListener('keydown', event => {
      if (event.key === 'Enter' && event.target.matches?.('input[type="password"]')) capture(event.target.form);
    }, true);
  });
})();
