/* Desktop vault. Sensitive profile fields are read individually, on request. */
(() => {
  'use strict';
  const panel = $('#workbench');
  const titles = {password:'Login', address:'Address', card:'Card', ssh:'SSH'};
  const banking = [
    ['bank_name','Bank name'], ['bank_account','Bank account number'], ['routing','Routing number'],
    ['debit_name','Name on debit card'], ['debit_number','Debit card number'],
    ['debit_exp_month','Expiration month'], ['debit_exp_year','Expiration year']
  ];
  const profiles = {
    personal: [['proper_name','Proper name'], ['home_address','Home address'], ['phone','Phone number'], ['ssn','Social Security number']],
    business: [['title','Business title / role'], ['business_name','Business name'], ['business_address','Business address'],
      ['business_phone','Business phone'], ['business_website','Business website'], ['ein','Employer identification number (EIN)']]
  };
  const createFields = {
    password:[['label','Label'],['account','Google account / label'],['url','Website URL'],['username','Username / email'],['password','Password','password'],['notes','Notes']],
    address:[['label','Label'],['name','Full name'],['given_name','First name'],['family_name','Last name'],['email','Email'],['phone','Phone'],['organization','Company'],['line1','Address line 1'],['line2','Address line 2'],['city','City'],['state','State / province'],['postal_code','Postal code'],['country','Country code']],
    card:[['label','Card label'],['name','Name on card'],['number','Card number','password'],['exp_month','Expiration month'],['exp_year','Expiration year'],['billing_address','Billing address label']]
  };

  function button(text, handler, cls='') {
    const b = el('button', text, cls);
    b.type = 'button';
    b.onclick = async () => {
      b.disabled = true;
      try { await handler(); }
      catch (error) { toast(error.message); }
      finally { b.disabled = false; }
    };
    return b;
  }

  function row(...children) {
    const r = el('div', undefined, 'mv-row');
    r.append(...children);
    return r;
  }

  function open(section='items') {
    const container = workbench('Personal vault');
    const root = el('div', undefined, 'mv');
    const tabs = el('div', undefined, 'mv-tabs');
    for (const [id, label] of [['items','Saved items'], ['personal','Personal'], ['business','Business'], ['google','Import from Google']]) {
      const tab = button(label, () => open(id));
      tab.setAttribute('aria-pressed', String(id === section));
      tabs.append(tab);
    }
    const content = el('div', undefined, 'mv-content');
    root.append(tabs, content);
    container.append(root);
    panel.scrollTop = 0;
    if (section === 'google') imports(content);
    else if (profiles[section]) profile(content, section).catch(e => content.append(el('p',e.message,'error')));
    else saved(content).catch(e => content.append(el('p',e.message,'error')));
  }

  panel.addEventListener('close', () => panel.querySelector('.mv')?.remove());

  async function saved(c) {
    const search = el('input');
    search.type = 'search';
    search.placeholder = 'Search labels, sites and accounts';
    search.setAttribute('aria-label', search.placeholder);
    const select = el('select');
    select.setAttribute('aria-label','Item type');
    select.add(new Option('All types',''));
    for (const [key, label] of Object.entries(titles)) select.add(new Option(label,key));
    const controls = row(search, select, ...Object.keys(createFields).map(key =>
      button('+ ' + titles[key], () => add(c, key))));
    controls.classList.add('mv-tools');
    const count = el('p','Reading encrypted items…','muted');
    const list = el('div', undefined, 'mv-list');
    c.append(controls, count, list);
    const items = await api('/vault');
    function render() {
      const query = search.value.trim().toLowerCase();
      const filtered = items.filter(x => (!select.value || x.kind === select.value) &&
        [x.label, x.account, x.username, x.url, x.host, x.kind, x.last4].join(' ').toLowerCase().includes(query));
      count.textContent = filtered.length + ' of ' + items.length + ' items · Encrypted for your Windows account';
      list.replaceChildren();
      if (!filtered.length) list.append(el('p', items.length ? 'No saved items match these filters.' :
        'Add a login, address or card above, or import your Google exports.', 'muted'));
      for (const item of filtered) {
        const detail = el('div',undefined,'mv-detail');
        detail.append(el('b', item.label || item.host || item.url || titles[item.kind]),
          el('div',[item.account,item.username,item.kind === 'card' ? '•••• ' + item.last4 : item.url || item.host].filter(Boolean).join(' · '),'muted'));
        const entry = row(el('span', titles[item.kind] || item.kind,'mv-kind'), detail);
        entry.classList.add('mv-entry');
        if (item.kind === 'password') entry.append(button('Open website', () => openBrowser(item.url)));
        if (item.kind === 'ssh') entry.append(button('Connections', showSSH));
        else entry.append(button('Autofill current tab', async () => {
          const r = await api('/vault/autofill',{id:item.id});
          toast(r.filled.length ? 'Filled ' + r.filled.join(', ') : 'No matching form fields found.');
        }));
        entry.append(button('Remove', async () => {
          if (!confirm('Remove this saved ' + titles[item.kind].toLowerCase() + ' from your vault?')) return;
          await api('/vault/delete',{id:item.id});
          items.splice(items.indexOf(item),1);
          render();
        },'mv-remove'));
        list.append(entry);
      }
    }
    search.oninput = select.onchange = render;
    render();
  }

  function add(c, kind) {
    const grid = el('div',undefined,'mv-grid');
    const inputs = {};
    c.replaceChildren(el('h3','New ' + titles[kind].toLowerCase()),grid);
    for (const [key,label,type] of createFields[kind]) {
      inputs[key] = field(grid,label,'',type || 'text');
      inputs[key].autocomplete = type === 'password' ? 'new-password' : 'off';
    }
    if (kind === 'card') c.append(el('p','Security codes and PINs are not stored.','muted'));
    const error = el('p','','error');
    c.append(row(button('Save to vault', async () => {
      try {
        const item = {kind};
        for (const [key,input] of Object.entries(inputs)) item[key] = input.value;
        await api('/vault',item);
        open();
      } catch (e) { error.textContent = e.message; }
    },'primary'),button('Cancel', () => open())),error);
  }

  async function profile(c, kind) {
    c.append(el('p','Saved fields stay hidden until you choose Show. Leave a field blank to keep it. Only changed fields are saved.','muted'));
    const status = await api('/vault/profiles',{});
    const saved = new Set(status[kind]);
    const changes = new Map();
    const error = el('p','','error');
    error.setAttribute('role','alert');
    let hidePrevious = () => {};
    for (const [title,fields] of [[kind === 'personal' ? 'Personal information' : 'Business information',profiles[kind]],
      [kind === 'personal' ? 'Personal banking' : 'Business banking', banking.slice(0,3)],
      [kind === 'personal' ? 'Personal debit card' : 'Business debit card', banking.slice(3)]]) {
      const grid = el('div',undefined,'mv-grid');
      c.append(el('h3',title),grid);
      for (const [key,label] of fields) {
        const group = el('div');
        const caption = el('label',label);
        caption.htmlFor = 'mv-' + key;
        const input = el('input');
        input.id = caption.htmlFor;
        input.type = 'password';
        input.autocomplete = 'new-password';
        input.spellcheck = false;
        input.maxLength = 2048;
        const placeholder = saved.has(key) ? '••••••  Saved' : 'Not set';
        input.placeholder = placeholder;
        let timer;
        const hide = () => {
          clearTimeout(timer);
          input.type = 'password';
          if (!changes.has(key)) input.value = '';
          reveal.textContent = 'Show';
        };
        const reveal = button('Show', async () => {
          if (input.type === 'text') return hide();
          hidePrevious();
          hidePrevious = hide;
          if (saved.has(key) && !changes.has(key)) {
            const data = await api('/vault/profiles/' + kind + '/' + key,{});
            if (hidePrevious !== hide || !input.isConnected || changes.has(key)) return;
            input.value = data.value;
          }
          input.type = 'text';
          reveal.textContent = 'Hide';
          timer = setTimeout(hide,30000);
        });
        reveal.setAttribute('aria-label','Show or hide ' + label);
        const controls = row(input,reveal);
        if (saved.has(key)) {
          const clear = button('Clear', () => {
            hide();
            input.value = '';
            input.disabled = !input.disabled;
            reveal.disabled = input.disabled;
            if (input.disabled) changes.set(key,'');
            else changes.delete(key);
            clear.textContent = input.disabled ? 'Undo' : 'Clear';
            input.placeholder = input.disabled ? 'Clears on save' : placeholder;
          });
          clear.setAttribute('aria-label','Clear or restore ' + label);
          controls.append(clear);
        }
        input.oninput = () => {
          if (input.value.trim()) changes.set(key,input.value);
          else changes.delete(key);
        };
        group.append(caption,controls);
        grid.append(group);
      }
    }
    c.append(el('p','These details stay separate from browser autofill. Security codes and PINs are not stored.','muted'),error);
    const actions = row(button('Save changes', async () => {
      if (!changes.size) return toast('No changes to save.');
      try {
        await api('/vault/profiles/' + kind,Object.fromEntries(changes));
        hidePrevious();
        if (c.isConnected) open(kind);
        toast('Profile saved');
      } catch (e) { error.textContent = e.message; }
    },'primary'),button('Cancel', () => open()));
    actions.classList.add('mv-footer');
    c.append(actions);
  }

  function imports(c) {
    const sources = el('div',undefined,'mv-grid');
    for (const [heading,body] of [
      ['Passwords · CSV','In Google Password Manager settings, export passwords. Matching website, username and account entries will be updated.'],
      ['Bookmarks · HTML','Export bookmarks from Chrome’s Bookmark Manager or extract Bookmarks.html from Google Takeout. Folder names are kept on the Browser home page.']
    ]) {
      const box = el('div',undefined,'mv-source');
      box.append(el('b',heading),el('p',body,'muted'));
      sources.append(box);
    }
    c.append(sources);
    const account = field(c,'Google account or profile label','');
    account.placeholder = 'Optional · defaults to the file name';
    account.autocomplete = 'off';
    const file = field(c,'Choose Google exports','','file');
    file.multiple = true;
    file.accept = '.csv,.html,.htm';
    const result = el('div',undefined,'mv-log');
    result.setAttribute('aria-live','polite');
    const submit = button('Import selected files', async () => {
      if (!file.files.length) return toast('Choose at least one export.');
      result.replaceChildren();
      const selectedFiles = Array.from(file.files);
      const label = account.value.trim();
      for (const selected of selectedFiles) {
        const line = el('p',selected.name + ' · Importing…');
        result.append(line);
        try {
          const html = /\.html?$/i.test(selected.name);
          if (!html && !/\.csv$/i.test(selected.name)) throw Error('Choose a CSV or HTML file.');
          const form = new FormData();
          form.append('file',selected);
          form.append('account',label || selected.name);
          const response = await fetch('/api/vault/' + (html ? 'bookmarks/import' : 'import'),
            {method:'POST',headers:{'X-McCode':'1'},body:form});
          const data = await response.json();
          if (!response.ok) throw Error(data.detail || 'Import failed.');
          line.textContent = selected.name + ' · ' + data.imported + ' added, ' + data.updated + ' updated, ' + data.skipped + ' skipped';
        } catch (e) { line.textContent = selected.name + ' · ' + e.message; line.className = 'error'; }
      }
      file.value = '';
    },'primary');
    c.append(el('p','Use a different label for each Google account. CSV files contain readable passwords. Remove the exports when finished.','muted'),
      row(submit,button('Open Browser bookmarks', () => openBrowser(undefined,true))),result);
  }

  $('#vaultBtn').onclick = () => open();
})();
