/* Tidy progressive UI layer for McCode²'s main chat column.
   It moves existing controls into disclosure menus without cloning them. */
(() => {
  'use strict';

  if (window.mcTidyChatUi) return;
  window.mcTidyChatUi = true;

  const main = document.querySelector('main');
  if (!main) return;

  const directChild = tag => Array.from(main.children).find(el => el.tagName.toLowerCase() === tag);
  const header = directChild('header') || main.querySelector('header');
  const footer = directChild('footer') || main.querySelector('footer');
  const conversation = main.querySelector('#conversation');
  const composer = main.querySelector('.composer');
  const byId = id => document.getElementById(id);

  document.body.classList.add('tidy-ui');
  main.classList.add('tidy-main');
  if (header) header.classList.add('tidy-header');
  if (conversation) conversation.classList.add('tidy-conversation');
  if (footer) footer.classList.add('tidy-footer');
  if (composer) composer.classList.add('tidy-composer');

  const compactText = el => (el && el.textContent ? el.textContent : '').replace(/\s+/g, ' ').trim();
  const controlWords = el => [
    el.id || '',
    typeof el.className === 'string' ? el.className : '',
    compactText(el),
    el.getAttribute('title') || '',
    el.getAttribute('aria-label') || ''
  ].join(' ').toLowerCase();

  function setTooltip(el, text) {
    if (!el || !text) return;
    el.title = text;
    if (el.tagName === 'BUTTON' && !el.getAttribute('aria-label') && compactText(el).length < 3) {
      el.setAttribute('aria-label', text);
    }
  }

  function closeOtherMenus(current) {
    document.querySelectorAll('.tidy-more[open]').forEach(menu => {
      if (menu !== current) menu.open = false;
    });
  }

  function createMore(id, className, label) {
    const root = document.createElement('details');
    root.id = id;
    root.className = 'tidy-more ' + className;

    const summary = document.createElement('summary');
    summary.className = 'tidy-more-trigger';
    summary.title = label;
    summary.setAttribute('aria-label', label);

    const text = document.createElement('span');
    text.className = 'tidy-more-label';
    text.textContent = 'More';

    const chevron = document.createElement('span');
    chevron.className = 'tidy-more-chevron';
    chevron.setAttribute('aria-hidden', 'true');
    chevron.textContent = '⌄';

    const panel = document.createElement('div');
    panel.className = 'tidy-more-panel';
    panel.setAttribute('role', 'group');
    panel.setAttribute('aria-label', label);

    summary.append(text, chevron);
    root.append(summary, panel);

    root.addEventListener('toggle', () => {
      if (root.open) closeOtherMenus(root);
    });

    panel.addEventListener('click', event => {
      if (!(event.target instanceof Element)) return;
      const button = event.target.closest('button');
      if (button && panel.contains(button) && !button.disabled) {
        window.setTimeout(() => { root.open = false; }, 0);
      }
    });

    return { root, summary, panel };
  }

  document.addEventListener('click', event => {
    document.querySelectorAll('.tidy-more[open]').forEach(menu => {
      if (!menu.contains(event.target)) menu.open = false;
    });
  });

  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    document.querySelectorAll('.tidy-more[open]').forEach(menu => {
      const hadFocus = menu.contains(document.activeElement);
      menu.open = false;
      if (hadFocus) {
        const summary = menu.querySelector('summary');
        if (summary) summary.focus();
      }
    });
  });

  function captionFor(el) {
    const words = controlWords(el);
    if (/attach|image|photo|upload|\bfile\b/.test(words)) return 'Add files or images';
    if (/voice|dictat|microphone|\bmic\b/.test(words)) return 'Dictate a message';
    if (/queue/.test(words)) return 'Review queued messages';
    if (/recipe|template|snippet/.test(words)) return 'Use a saved prompt';
    if (/search|find/.test(words)) return 'Search this conversation';
    if (/command/.test(words)) return 'Find anything';
    return el.getAttribute('aria-label') || el.getAttribute('title') || compactText(el);
  }

  function preparePanelControl(el) {
    el.classList.add('tidy-more-control');
    if (el.tagName !== 'BUTTON') return;
    if (compactText(el).length < 3) {
      const caption = captionFor(el);
      if (caption) el.dataset.tidyCaption = caption;
    }
  }

  function applyStaticTooltips() {
    const tooltips = {
      menuBtn: 'Open navigation',
      chatFindBtn: 'Search this conversation (Ctrl+F)',
      commandBtnTop: 'Find anything (Ctrl+K)',
      focusModeBtn: 'Hide the side panels for more room (Alt+Shift+F)',
      botsBtn: 'Open bot controls',
      threadBadge: 'Copy this conversation reference. Shift-click inserts it into the message.',
      profileSwitch: 'Browse all model profiles (Alt+M)',
      modelDot: 'Check that the selected model is working',
      modelQuick: 'Choose the model for this chat',
      attachBtn: 'Add files or images to this message',
      mic: 'Dictate a message',
      queueBtn: 'Review messages waiting to send',
      stop: 'Stop the current reply',
      send: 'Send message'
    };

    for (const [id, text] of Object.entries(tooltips)) {
      const el = byId(id);
      if (el && main.contains(el)) setTooltip(el, text);
    }

    const fallback = byId('autoFallbackTop');
    const fallbackLabel = fallback && fallback.closest('label');
    if (fallbackLabel && header && header.contains(fallbackLabel)) {
      fallbackLabel.title = 'Use another available model if this one is unavailable.';
      fallback.title = fallbackLabel.title;
    }

    const prompt = byId('prompt');
    if (prompt && composer && composer.contains(prompt) && !prompt.getAttribute('aria-label')) {
      prompt.setAttribute('aria-label', 'New message');
    }
  }

  function markComposerControls() {
    if (!composer) return;
    composer.querySelectorAll('button, label, input, select').forEach(el => {
      const control = el.closest('label') || el;
      const words = controlWords(control) + ' ' + (el.id || '').toLowerCase();
      let type = '';
      let tooltip = '';

      if (/goal/.test(words)) {
        type = 'goal';
        tooltip = 'Use a goal to guide this conversation.';
      } else if (/persist/.test(words)) {
        type = 'persist';
        tooltip = 'Keep /persist active for later messages.';
      } else if (/harness|h²|\bh2\b/.test(words)) {
        type = 'harness';
        tooltip = 'Compare answers with Harness² before choosing one.';
      }

      if (!type) return;
      control.dataset.tidyControl = type;
      setTooltip(control, tooltip);
      if (control !== el && el.matches('input, select')) el.title = tooltip;
    });
  }

  function setupComposerMenu() {
    if (!composer) return;
    const bar = composer.querySelector('.composer-bar');
    if (!bar) return;

    const groups = Array.from(bar.children).filter(el =>
      el.classList && (el.classList.contains('composer-left') || el.classList.contains('composer-right'))
    );
    if (!groups.length) return;

    const explicit = new Set(['attachBtn', 'mic', 'queueBtn']);
    const auxiliaryWords = /attach|image|photo|upload|\bfile\b|voice|dictat|microphone|\bmic\b|queue|recipe|template|snippet/;
    const essentialWords = /goal|persist|harness|h²|\bh2\b/;

    const candidates = [];
    for (const group of groups) {
      for (const el of Array.from(group.children)) {
        if (el.id === 'micLevel') continue;
        if (!el.matches('button, label, select, [role="button"]')) continue;
        const words = controlWords(el);
        if (el.id === 'send' || el.id === 'stop' || essentialWords.test(words)) continue;
        if (explicit.has(el.id) || auxiliaryWords.test(words)) candidates.push(el);
      }
    }

    const controls = Array.from(new Set(candidates));
    if (controls.length < 2) return;

    const more = createMore('tidyComposerMore', 'tidy-composer-more', 'More message tools');
    const right = groups.find(group => group.classList.contains('composer-right'));
    bar.insertBefore(more.root, right || null);
    bar.classList.add('tidy-composer-bar', 'tidy-has-composer-more');

    for (const el of controls) {
      preparePanelControl(el);
      if (el.id === 'mic') {
        const meter = byId('micLevel');
        if (meter && composer.contains(meter)) {
          const combo = document.createElement('div');
          combo.className = 'tidy-more-combo';
          more.panel.append(combo);
          combo.append(el, meter);
          continue;
        }
      }
      more.panel.append(el);
    }
  }

  function setupHeaderMenu() {
    if (!header) return;
    const ids = ['chatFindBtn', 'commandBtnTop', 'botsBtn'];
    const controls = ids.map(byId).filter(el => el && header.contains(el));
    if (controls.length < 2) return;

    const records = controls.map(el => ({ el, parent: el.parentNode, next: el.nextSibling }));
    const more = createMore('tidyHeaderMore', 'tidy-header-more', 'More chat actions');
    controls.forEach(preparePanelControl);
    let compact = false;

    function makeCompact() {
      if (compact) return;
      records[0].parent.insertBefore(more.root, records[0].el);
      records.forEach(record => more.panel.append(record.el));
      compact = true;
    }

    function restore() {
      if (!compact) return;
      more.root.open = false;
      more.root.remove();
      records.slice().reverse().forEach(record => {
        if (!record.parent) return;
        if (record.next && record.next.parentNode === record.parent) {
          record.parent.insertBefore(record.el, record.next);
          return;
        }
        const index = records.indexOf(record);
        const later = records.slice(index + 1).find(item => item.el.parentNode === record.parent);
        if (later) record.parent.insertBefore(record.el, later.el);
        else record.parent.append(record.el);
      });
      compact = false;
    }

    const query = typeof window.matchMedia === 'function' ? window.matchMedia('(max-width: 700px)') : null;
    const sync = () => {
      if ((query && query.matches) || (!query && window.innerWidth <= 700)) makeCompact();
      else restore();
    };

    sync();
    if (query) {
      if (typeof query.addEventListener === 'function') query.addEventListener('change', sync);
      else if (typeof query.addListener === 'function') query.addListener(sync);
    }
  }

  applyStaticTooltips();
  markComposerControls();
  setupComposerMenu();
  setupHeaderMenu();
})();
