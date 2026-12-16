(() => {
  'use strict';
  const sidebar = document.querySelector('aside');
  if (!sidebar || document.getElementById('sidebarTabBar')) return;

  const definitions = [
    {id: 'projectPanel', name: 'Project folder', label: 'Project', icon: '▣'},
    {id: 'conversationPanel', name: 'Conversations', label: 'Chats', icon: '☰'},
    {id: 'mcpPanel', name: 'Active MCPs', label: 'MCPs', icon: '◇'},
    {id: 'serverInfoPanel', name: 'Paid model', label: 'Paid', icon: '◉'},
    {id: 'sidebarTools', name: 'Tools', label: 'Tools', icon: '⚙'},
  ].map(item => ({...item, panel: document.getElementById(item.id)})).filter(item => item.panel);
  if (!definitions.length) return;

  const heading = document.createElement('div');
  heading.className = 'sidebar-tab-heading';
  heading.setAttribute('aria-hidden', 'true');
  sidebar.insertBefore(heading, document.getElementById('projectPanel'));

  const bar = document.createElement('nav');
  bar.id = 'sidebarTabBar';
  bar.className = 'sidebar-tab-bar';
  bar.setAttribute('role', 'tablist');
  bar.setAttribute('aria-label', 'Sidebar sections');
  const toolsResize = document.getElementById('sidebarToolsResize');
  const storageKey = 'mccode-sidebar-tab-v1';
  let selected = 'conversationPanel';
  try { selected = localStorage.getItem(storageKey) || selected; } catch {}
  if (!definitions.some(item => item.id === selected)) selected = definitions[0].id;

  for (const item of definitions) {
    const button = document.createElement('button');
    button.type = 'button';
    button.id = 'sidebarTab-' + item.id;
    button.setAttribute('role', 'tab');
    button.setAttribute('aria-label', item.name);
    button.setAttribute('aria-controls', item.id);
    button.title = item.name;
    const icon = document.createElement('span');
    icon.className = 'sidebar-tab-icon';
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = item.icon;
    const label = document.createElement('span');
    label.className = 'sidebar-tab-label';
    label.setAttribute('aria-hidden', 'true');
    label.textContent = item.label;
    button.append(icon, label);
    item.button = button;
    item.panel.dataset.sidebarPanel = 'true';
    item.panel.setAttribute('role', 'tabpanel');
    item.panel.setAttribute('aria-labelledby', button.id);
    if (item.panel.tagName === 'DETAILS') item.panel.open = true;
    button.addEventListener('click', event => {
      // The mobile sidebar normally closes after a sidebar button click.
      // A tab changes the visible section and must leave the pane open.
      event.stopPropagation();
      activate(item.id);
    });
    button.addEventListener('keydown', event => {
      const index = definitions.indexOf(item);
      let next;
      if (event.key === 'ArrowRight' || event.key === 'ArrowDown') next = (index + 1) % definitions.length;
      else if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') next = (index - 1 + definitions.length) % definitions.length;
      else if (event.key === 'Home') next = 0;
      else if (event.key === 'End') next = definitions.length - 1;
      else return;
      event.preventDefault();
      activate(definitions[next].id);
      definitions[next].button.focus();
    });
    bar.append(button);
  }

  function activate(id) {
    selected = id;
    const current = definitions.find(item => item.id === id);
    if (!current) return;
    for (const item of definitions) {
      const active = item === current;
      item.panel.hidden = !active;
      item.button.setAttribute('aria-selected', String(active));
      item.button.tabIndex = active ? 0 : -1;
    }
    if (toolsResize) toolsResize.hidden = id !== 'sidebarTools';
    heading.textContent = current.name;
    try { localStorage.setItem(storageKey, id); } catch {}
    // A hidden mobile drawer has zero height; resizing it at that point
    // would clamp the saved chat-list height to its minimum.
    const bounds = sidebar.getBoundingClientRect();
    if (bounds.width && bounds.height) window.dispatchEvent(new Event('resize'));
  }

  sidebar.classList.add('sidebar-tabbed');
  sidebar.append(bar);
  activate(selected);
})();
