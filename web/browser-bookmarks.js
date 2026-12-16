(() => {
  "use strict";
  const results = document.getElementById("bookmark-results");
  const search = document.getElementById("bookmark-search");
  const count = document.getElementById("bookmark-count");
  if (!results || !search || !count) return;

  const safeUrl = (value) => {
    try {
      const url = new URL(value);
      return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
    } catch (_) { return null; }
  };
  const el = (tag, text) => { const node = document.createElement(tag); if (text) node.textContent = text; return node; };
  let data;

  const matches = (node, query, profileName, folders, bookmarks) => {
    if (!query) return true;
    const item = node.bookmarkId ? bookmarks[node.bookmarkId] : null;
    return [node.title, profileName, folders.join("/"), item && item.title, item && item.url]
      .filter(Boolean).join(" ").toLowerCase().includes(query);
  };
  const renderNode = (node, query, profileName, folders, bookmarks) => {
    const childFolders = folders.concat(node.title || []);
    const matchingChildren = (node.children || []).filter((child) => child.children || matches(child, query, profileName, childFolders, bookmarks));
    if (node.children) {
      const nested = matchingChildren.map((child) => renderNode(child, query, profileName, childFolders, bookmarks)).filter(Boolean);
      if (query && !nested.length) return null;
      const details = el("details"); details.className = "bookmark-folder"; details.open = Boolean(query);
      const summary = el("summary", node.title || "Bookmarks"); details.append(summary, ...nested); return details;
    }
    if (!matches(node, query, profileName, folders, bookmarks)) return null;
    const bookmark = bookmarks[node.bookmarkId]; const href = bookmark && safeUrl(bookmark.url);
    if (!href) return null;
    const li = el("li"); const link = el("a", node.title || bookmark.title || href); link.href = href; link.rel = "noreferrer";
    const url = el("span", href); url.className = "bookmark-url"; li.append(link, url); return li;
  };
  const render = () => {
    results.replaceChildren();
    const query = search.value.trim().toLowerCase();
    const bookmarks = data.bookmarks || {};
    let visible = 0;
    (data.profiles || []).forEach((profile) => {
      const nodes = (profile.roots || []).map((root) => renderNode(root, query, profile.label || profile.id, [], bookmarks)).filter(Boolean);
      if (!nodes.length) return;
      const section = el("section"); section.className = "bookmark-profile";
      const heading = el("h3", profile.label || profile.id);
      const profileCount = el("span", `${profile.bookmarkCount || 0} saved`); profileCount.className = "bookmark-profile-count"; heading.append(profileCount);
      section.append(heading, ...nodes); results.append(section); visible += nodes.length;
    });
    if (!visible) results.append(el("p", query ? "No imported bookmarks match that search." : "No local Chrome bookmarks were available to import."));
  };
  function addImports(profiles) {
    const ids = new Map(Object.entries(data.bookmarks).map(([id, bookmark]) => [bookmark.url, id]));
    for (const [label, entries] of Object.entries(profiles)) {
      const roots = [];
      const folders = new Map();
      for (const item of entries) {
        const url = safeUrl(item.url);
        if (!url) continue;
        let id = ids.get(url);
        if (!id) {
          id = 'vault-' + ids.size;
          ids.set(url, id);
          data.bookmarks[id] = {url, title: item.title};
        }
        let children = roots;
        for (const title of item.folders) {
          if (!folders.has(children)) folders.set(children, new Map());
          const group = folders.get(children);
          if (!group.has(title)) {
            const node = {title, children: []};
            group.set(title, node);
            children.push(node);
          }
          children = group.get(title).children;
        }
        children.push({title: item.title, bookmarkId: id});
      }
      data.profiles.push({label, roots, bookmarkCount: entries.length});
    }
  }
  async function load() {
    const [packaged, local] = await Promise.allSettled([
      fetch('/static/imported-bookmarks.json', {cache: 'no-store'}).then(r => r.ok ? r.json() : Promise.reject()),
      fetch('/api/vault/bookmarks', {method:'POST', headers:{'X-McCode':'1'}, cache:'no-store'})
        .then(r => r.ok ? r.json() : Promise.reject())
    ]);
    data = packaged.value || {bookmarks:{}, profiles:[]};
    addImports(local.value || {});
    count.textContent = Object.keys(data.bookmarks).length + ' unique URLs';
    render();
    if (local.status === 'rejected') {
      results.prepend(el('p', 'Could not load vault bookmarks on this computer.'));
    }
  }
  search.addEventListener('input', () => { if (data) render(); });
  window.addEventListener('focus', load);
  load();
})();
document.head.insertAdjacentHTML('beforeend','<link rel="stylesheet" href="'+(window.MCCODE_PHONE_PREFIX||'')+'/static/plum-theme.css">');
