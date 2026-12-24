function initStudy(intro, send, state) {
  const deck = intro.dataset.study;
  const version = 1;
  const cards = all('#report > section[data-priority][data-topic]').map(card => {
    const id = card.id.slice('block-'.length);
    const text = [id, card.dataset.topic, card.textContent].join(' ').toLowerCase();
    const select = el('study-rating').content.firstElementChild.cloneNode(true);
    select.dataset.id = id;
    select.setAttribute('aria-label', id + ' 自测状态');
    // Keep all report text ahead of the control so note offsets stay stable.
    card.append(select);
    return {card, id, text, select, details: card.querySelector('details')};
  });
  if (!cards.length) return;
  document.querySelector('.reading').classList.add('study');
  intro.after(el('study-tools').content);
  cards.at(-1).card.after(el('study-backup').content);

  const [search, priority, section, rating] = ['study-search', 'priority', 'section', 'rating'].map(el);
  const shortcuts = all('button[data-filter]');
  const expand = el('expand');
  const random = el('random');
  const notice = el('notice');
  const toc = el('toggle-toc');
  const visible = () => cards.filter(({card}) => !card.hidden);
  const answers = () => visible().map(({details}) => details).filter(Boolean);
  const allOpen = list => list.length && list.every(answer => answer.open);
  let picked;
  let ratings;
  for (const topic of new Set(cards.map(({card}) => card.dataset.topic))) {
    section.add(new Option(topic, topic));
  }

  function updateExpand() {
    const list = answers();
    expand.disabled = !list.length;
    expand.textContent = allOpen(list) ? '收起当前要点' : '展开当前要点';
  }

  function render() {
    const query = search.value.trim().toLowerCase();
    const filter = rating.value;
    const counts = {yes: 0, partial: 0, no: 0, unrated: 0};
    let shown = 0;
    for (const {card, text, select} of cards) {
      const value = select.value || 'unrated';
      counts[value]++;
      const matchesRating = !filter || filter === value ||
        (filter === 'review' && (value === 'partial' || value === 'no'));
      card.hidden = !matchesRating ||
        (priority.value && priority.value !== card.dataset.priority) ||
        (section.value && section.value !== card.dataset.topic) ||
        !text.includes(query);
      if (!card.hidden) shown++;
    }
    for (const [key, count] of Object.entries(counts)) {
      el('n-' + key).textContent = count;
      if (key !== 'unrated') el('bar-' + key).style.width = 100 * count / cards.length + '%';
    }
    for (const button of shortcuts) {
      const active = !query && !priority.value && !section.value && filter === button.dataset.filter;
      button.setAttribute('aria-pressed', active);
    }
    const progress = ratings ? `已自测 ${cards.length - counts.unrated} 题` : '尚未读取进度';
    el('status').textContent = `显示 ${shown} / ${cards.length} 题 · ${progress}`;
    el('empty').hidden = shown > 0;
    random.disabled = !shown;
    updateExpand();
  }

  function showAll(value = '') {
    search.value = priority.value = section.value = '';
    rating.value = value;
    render();
  }

  function showStart() {
    if (el('study-toolbar').getBoundingClientRect().top <= document.querySelector('header').offsetHeight) {
      (visible()[0]?.card || el('empty')).scrollIntoView();
    }
  }
  for (const control of [search, priority, section, rating]) {
    control.oninput = () => {
      render();
      showStart();
    };
    control.onchange = render;
  }
  el('clear').onclick = () => {
    showAll();
    showStart();
  };
  for (const button of shortcuts) {
    button.onclick = () => {
      showAll(button.getAttribute('aria-pressed') === 'true' ? '' : button.dataset.filter);
      showStart();
    };
  }
  expand.onclick = () => {
    const list = answers();
    const open = !allOpen(list);
    for (const answer of list) answer.open = open;
    updateExpand();
  };

  function focusCard(card) {
    picked?.classList.remove('picked');
    picked = card;
    card.classList.add('picked');
    card.scrollIntoView();
  }

  random.onclick = () => {
    const list = visible();
    const pool = list.length > 1 ? list.filter(({card}) => card !== picked) : list;
    focusCard(pool[Math.floor(Math.random() * pool.length)].card);
  };
  toc.onclick = () => toc.setAttribute('aria-expanded', toc.getAttribute('aria-expanded') !== 'true');
  function reveal(block) {
    toc.setAttribute('aria-expanded', 'false');
    if (block.hidden) showAll();
  }
  function followHash() {
    const id = location.hash.slice(1).replace(/^block-/i, '').toUpperCase();
    const target = cards.find(card => card.id.toUpperCase() === id);
    if (!target) return;
    reveal(target.card);
    focusCard(target.card);
  }

  const channel = window.BroadcastChannel && new BroadcastChannel(state + '/ratings');
  const pending = new Map();
  let queue = Promise.resolve();
  function message(text) {
    notice.firstElementChild.textContent = text;
    notice.hidden = !text;
  }

  function displayRatings() {
    for (const {id, select} of cards) {
      select.disabled = !ratings;
      select.value = pending.get(id)?.[id] ?? ratings?.[id] ?? '';
    }
    for (const id of ['reset', 'import', 'export']) el(id).disabled = !ratings || pending.size > 0;
    render();
  }

  function sync(patch) {
    if (patch) {
      message('');
      for (const id of Object.keys(patch)) pending.set(id, patch);
      displayRatings();
    }
    queue = queue.then(async () => {
      try {
        ratings = await send('/ratings', patch, patch ? 'POST' : 'GET');
        if (patch) channel?.postMessage('updated');
      } catch {
        message(patch ? '保存失败，已恢复上次同步的进度。请检查连接后重试。' : '无法读取自测进度，请检查连接或重新登录。');
      }
      for (const [id, change] of pending) {
        if (change === patch) pending.delete(id);
      }
      displayRatings();
    });
  }

  for (const {id, select, details} of cards) {
    select.onchange = () => sync({[id]: select.value});
    if (details) details.ontoggle = updateExpand;
  }
  el('retry').onclick = () => {
    message('');
    sync();
  };
  el('reset').onclick = () => {
    if (confirm('清除本版报告在所有设备上的全部自测进度？')) {
      sync(Object.fromEntries(cards.map(({id}) => [id, ''])));
    }
  };
  el('export').onclick = () => {
    const values = Object.fromEntries(cards.map(({id, select}) => [id, select.value]));
    const snapshot = {deck, version, ratings: values};
    const file = new Blob([JSON.stringify(snapshot, null, 2)], {type: 'application/json'});
    const link = document.createElement('a');
    link.href = URL.createObjectURL(file);
    link.download = `${deck}-v${version}.json`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  el('import').onchange = async event => {
    const input = event.target;
    const file = input.files[0];
    if (!file) return;
    input.value = '';
    let data;
    try {
      data = JSON.parse(await file.text());
    } catch {
      data = null;
    }
    const backup = data?.ratings;
    if (data?.deck !== deck || data.version !== version ||
        !backup || typeof backup !== 'object' || Array.isArray(backup) ||
        Object.keys(backup).length !== cards.length ||
        !cards.every(({id}) => ['', 'yes', 'partial', 'no'].includes(backup[id]))) {
      message('无法导入，当前进度已保留。请选择本版题库导出的完整 JSON 备份。');
      return;
    }
    const done = Object.values(backup).filter(Boolean).length;
    if (confirm(`备份中已自测 ${done} 题。用这份备份替换本版报告在所有设备上的自测进度？`)) sync(backup);
  };

  render();
  sync();
  if (channel) channel.onmessage = () => sync();
  window.addEventListener('focus', () => sync());
  window.addEventListener('hashchange', followHash);
  followHash();
  return reveal;
}
