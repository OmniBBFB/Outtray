const el = id => document.getElementById(id);
const all = query => [...document.querySelectorAll(query)];

if (location.hash === '#workdays') {
  const query = new URLSearchParams(location.search);
  if (query.get('shelf') === 'daily') {
    query.set('shelf', 'calendar');
    history.replaceState(null, '', '/?' + query);
  }
}

if (el('logout')) el('logout').onclick = async () => {
  try {
    const response = await fetch('/logout', {method: 'POST', headers: {'X-Outtray': 'reader'}});
    if (response.ok || response.status === 401) return location.reload();
  } catch {}
  alert('退出失败，请检查连接后重试');
};

if (el('search')) {
  el('search').oninput = event => {
    const query = event.target.value.trim().toLowerCase();
    for (const a of all('.card')) a.hidden = !a.textContent.toLowerCase().includes(query);
    el('no-matches').hidden = !query || !!document.querySelector('.card:not([hidden])');
    const empty = el('empty-shelf');
    if (empty) empty.hidden = !!query || !!document.querySelector('.card');
  };
  document.onkeydown = e => { if (e.key === '/' && e.target !== el('search') && !document.querySelector('dialog[open]')) { e.preventDefault(); el('search').focus(); } };
} else if (el('report')) {
  initReader();
}

if (el('delete-bundle')) initDeletion();

function initDeletion() {
  const dialog = el('delete-bundle');
  const cancel = el('bundle-cancel');
  const confirm = el('bundle-confirm');
  const error = el('bundle-error');
  let pending;
  cancel.onclick = () => dialog.close();
  dialog.oncancel = e => { if (cancel.disabled) e.preventDefault(); };
  for (const button of all('button[data-bundle]')) {
    button.onclick = async () => {
      const url = button.dataset.bundle;
      pending?.abort();
      const request = new AbortController();
      pending = request;
      confirm.disabled = true;
      confirm.onclick = null;
      error.textContent = '';
      el('bundle-folder').textContent = '正在核对文件夹…';
      el('bundle-impact').textContent = '';
      el('bundle-reports').replaceChildren();
      dialog.showModal();
      try {
        const response = await fetch(url, {signal: request.signal});
        const preview = await response.json();
        if (request !== pending || !dialog.open) return;
        if (!response.ok) throw Error(preview.detail);
        el('bundle-folder').textContent = preview.folder;
        el('bundle-impact').textContent = `书架会移除这 ${preview.reports.length} 份报告。整个文件夹连同附件和其他文件都会移入工作机的回收站。`;
        for (const report of preview.reports) {
          const row = document.createElement('li');
          row.textContent = report.title;
          el('bundle-reports').append(row);
        }
        confirm.onclick = () => remove(url, preview);
        confirm.disabled = false;
      } catch (e) {
        if (request !== pending) return;
        el('bundle-folder').textContent = '';
        error.textContent = e.message || '无法核对文件夹，请刷新后重试。';
      }
    };
  }

  async function remove(url, {fingerprint, reports}) {
    cancel.disabled = confirm.disabled = true;
    try {
      const response = await fetch(url, {
        method: 'DELETE', headers: {'Content-Type': 'application/json', 'X-Outtray': 'reader'},
        body: JSON.stringify({fingerprint})
      });
      if (!response.ok) throw Error((await response.json()).detail);
      if (response.status === 200) alert((await response.json()).warning);
      if (!el('search')) return location.replace(document.querySelector('.brand').href);
      const removed = reports.map(report =>
        document.querySelector(`.card[href="/r/${report.key}"]`)?.closest('.report-row')
      ).filter(Boolean);
      for (const row of removed) row.remove();
      const shelf = removed[0]?.dataset.shelf;
      for (const label of all(`.shelves [data-shelf="${shelf}"] small, .shelves [data-shelf="all"] small`)) {
        label.textContent = Number(label.textContent) - removed.length;
      }
      dialog.close();
      el('search').dispatchEvent(new Event('input'));
    } catch (e) {
      error.textContent = e.message || '无法确认删除结果，请刷新检查。';
    } finally {
      cancel.disabled = false;
    }
  }
}

function hideBatchLinks(period) {
  const date = period.slice(5).replace('-', '/');
  for (const p of all('#report > #block-overview > p')) {
    const dates = p.textContent.trim().split(/\s+/);
    const links = [...p.children];
    if (links.length < 2 || dates.length !== links.length + 1 || !dates.includes(date)) continue;
    if (!dates.every(d => /^\d{2}\/\d{2}$/.test(d))) continue;
    if (links.every(a => a.matches('a[href]') && /^\/r\/[\w-]+$/.test(a.pathname)
        && (a.origin === location.origin || a.hostname === '127.0.0.1')
        && dates.includes(a.textContent) && a.textContent !== date)) {
      p.hidden = true;
    }
  }
}

function initReader() {
  const toc = el('date-toc');
  if (toc && matchMedia('(max-width: 940px)').matches) toc.open = false;
  const daily = el('report').dataset.daily;
  if (daily) hideBatchLinks(daily);
  const blocks = all('#report section[id]');
  const {state, days} = document.querySelector('main').dataset;
  if (days) {
    const bySection = new Map(Object.entries(JSON.parse(days)));
    const links = all('.chronology .calendar-link');
    const calendar = new URL(links[0].href);
    const end = calendar.searchParams.get('day');
    function syncCalendarLinks() {
      calendar.searchParams.set('day', bySection.get(location.hash.slice(1)) ?? end);
      for (const link of links) link.href = calendar.pathname + calendar.search;
    }
    syncCalendarLinks();
    window.addEventListener('hashchange', syncCalendarLinks);
  }
  async function send(path, body, method = 'POST') {
    const response = await fetch(state + path, {
      method, keepalive: true, headers: {'Content-Type': 'application/json','X-Outtray': 'reader'},
      body: JSON.stringify(body)
    });
    if (!response.ok) throw Error(response.status);
    return response.json();
  }
  const intro = document.querySelector('#report > section#block-intro[data-study]');
  const reveal = intro && window.initStudy?.(intro, send, state);
  el('revision').onchange = e => location.search = '?v=' + e.target.value;
  blocks.forEach((block,i) => {
    const a = document.createElement('a');
    a.href = '#' + encodeURIComponent(block.id);
    a.textContent = block.querySelector('h1,h2,h3,h4')?.textContent || '章节 ' + (i+1);
    if (reveal) {
      if (block === intro) a.textContent = '题库首页';
      if (block.dataset.topic) a.textContent = block.id.slice('block-'.length) + ' · ' + a.textContent;
      a.onclick = () => reveal(block);
    }
    el('toc').append(a);
  });

  const progress = el('progress');
  const height = () => document.documentElement.scrollHeight - innerHeight;
  if (!location.hash) scrollTo(0, progress.value * height());
  let timer;
  function save() {
    clearTimeout(timer);
    timer = null;
    send('/position', {fraction: progress.value}).catch(() => el('tip').textContent = '阅读进度暂未同步');
  }
  window.onscroll = () => {
    progress.value = height() > 0 ? scrollY / height() : 1;
    clearTimeout(timer);
    timer = setTimeout(save, 250);
  };
  window.addEventListener('pagehide', () => { if(timer) save(); });

  const ranges = new Map();
  function paint() {
    if (CSS.highlights) CSS.highlights.set('notes', new Highlight(...ranges.values()));
  }
  function bind(note) {
    const quote = note.querySelector('.quote');
    const block = el(note.dataset.block);
    if (block && blocks.includes(block)) {
      const walk = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
      let start = Number(note.dataset.start), end = start + quote.textContent.length;
      const range = new Range();
      while (walk.nextNode()) {
        const n = walk.currentNode;
        if (start >= 0 && start < n.length) range.setStart(n, start);
        if (end <= n.length) {
          range.setEnd(n, end);
          if (range.toString() === quote.textContent) ranges.set(note, range);
          break;
        }
        start -= n.length; end -= n.length;
      }
      quote.onclick = () => {
        const r = ranges.get(note);
        reveal?.(block);
        const answer = r?.startContainer.parentElement.closest('details');
        if (answer) answer.open = true;
        if (r) scrollBy(0, r.getBoundingClientRect().top - innerHeight / 3);
        else block.scrollIntoView();
      };
    }
    note.querySelector('.remove').onclick = async () => {
      if (!confirm('删除这条批注？')) return;
      try {
        await send('/notes/' + note.dataset.id, undefined, 'DELETE');
        note.remove(); ranges.delete(note); paint();
      } catch { alert('删除失败，请重试'); }
    };
  }
  all('.note').forEach(bind);
  paint();
  let draft;
  function add() {
    const sel = getSelection();
    if (sel.rangeCount && !sel.isCollapsed) {
      const range = sel.getRangeAt(0);
      const block = blocks.find(b => b.contains(range.commonAncestorContainer));
      if (block && range.toString().trim() && range.toString().length <= 4000) {
        const pre = range.cloneRange();
        pre.selectNodeContents(block);
        pre.setEnd(range.startContainer, range.startOffset);
        draft = {block: block.id, start: pre.toString().length, quote: range.toString()};
        el('quote').textContent = draft.quote;
        el('editor').showModal(); el('note-text').focus();
        return;
      }
    }
    alert('请在同一章节内选择 1 到 4000 个字符。');
  }
  el('note-add').onmousedown = e => e.preventDefault();
  el('note-add').onclick = add;
  el('cancel').onclick = () => el('editor').close();
  el('note-save').onclick = async () => {
    draft.body = el('note-text').value;
    el('note-save').disabled = true;
    try {
      const {id} = await send('/notes', draft);
      const note = document.createElement('div');
      note.className = 'note';
      Object.assign(note.dataset, {id, block:draft.block, start:draft.start});
      note.innerHTML = '<button class="quote"></button><p></p><button class="remove">删除</button>';
      note.firstChild.textContent = draft.quote;
      note.querySelector('p').textContent = draft.body;
      el('notes').append(note);
      bind(note); paint();
      el('note-text').value = '';
      el('editor').close();
    } catch { alert('批注未保存，请检查连接或文字长度'); }
    finally { el('note-save').disabled = false; }
  };
  el('help').onclick = () => el('guide').showModal();
  el('close-help').onclick = () => el('guide').close();
  let lastG = 0;
  document.onkeydown = e => {
    if (e.altKey || e.metaKey || e.ctrlKey || document.querySelector('dialog[open]') || e.target.matches('input,textarea,select')) return;
    const jumps = {j:80,k:-80,d:innerHeight/2,u:-innerHeight/2};
    if (Object.hasOwn(jumps,e.key)) scrollBy(0,jumps[e.key]);
    if (e.key === 'G') scrollTo(0,height());
    if (e.key === 'g') { if (Date.now()-lastG<600) scrollTo(0,0); lastG=Date.now(); }
    if (e.key === 'a') add();
    if (e.key === '?') el('guide').showModal();
    if (e.key === ']' || e.key === '[') {
      const visible = blocks.filter(b => !b.hidden);
      const top = parseFloat(getComputedStyle(visible[0]).scrollMarginTop);
      const next = e.key === ']'
        ? visible.find(b => b.getBoundingClientRect().top > top + 5)
        : visible.findLast(b => b.getBoundingClientRect().top < top - 5);
      next?.scrollIntoView();
    }
  };
}
