'use strict';

const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;')
    .replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
const clip = (n, length) => Math.max(0, Math.min(n, length - 1));
const nameOf = path => path.split('/').at(-1) || path;
const dirOf = path => path.slice(0, path.lastIndexOf('/') + 1);
const amount = (a,b) => '<i class="up">+' + a + '</i><i class="down">−' + b + '</i>';
const pageSize = 500;
const drafts = new Map();
let threads = [], active, turns = [], t = 0, panel = 'code';
let files = [], f = 0, rows = [], hunks = [], line = 0, chunk = 0, page = 0;
let request = 0;
const current = () => turns[t];
const file = () => files[f];

function stamp(unix, full = false) {
    if (!unix) return '—';
    const date = new Date(unix * 1000);
    const padded = n => String(n).padStart(2, '0');
    const clock = padded(date.getHours()) + ':' + padded(date.getMinutes());
    return full ? padded(date.getMonth()+1) + '/' + padded(date.getDate()) + ' ' + clock : clock;
}

function parsePatch(change) {
    const lines = change.diff ? change.diff.split(/\r?\n/) : [];
    if (lines.at(-1) === '') lines.pop();
    if (change.kind === 'add' || change.kind === 'delete') {
        const add = change.kind === 'add';
        return [{head:add ? '新增文件' : '删除文件', list:lines.map((src,i) => ({
            sign:add ? '+' : '-', src, a:add ? '' : i+1, b:add ? i+1 : ''
        }))}];
    }
    const blocks = [];
    let a, b, block;
    for (const raw of lines) {
        const m = raw.match(/^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/);
        if (m) {
            a = Number(m[1]);
            b = Number(m[2]);
            block = {head:raw, list:[]};
            blocks.push(block);
        } else if (block && /^[ +-]/.test(raw)) {
            const sign = raw[0];
            block.list.push({sign, src:raw.slice(1), a:sign==='+' ? '' : a++, b:sign==='-' ? '' : b++});
        } else if (block && raw.startsWith('\\ ')) {
            block.list.push({sign:' ',src:raw,a:'',b:''});
        }
    }
    if (!blocks.length) {
        blocks.push({head:change.move_path ? '文件重命名' : '原始补丁',
            list:lines.map(src => ({sign:' ',src,a:'',b:''}))});
    }
    return blocks;
}

// Each patch has its own line numbers. Never coalesce two edits into a fictitious net diff.
function groupFiles(changes) {
    const grouped = new Map();
    for (const change of changes) {
        const path = change.move_path || change.path;
        let item = grouped.get(path);
        if (!item) {
            item = {path, patches:[], plus:0, minus:0};
            grouped.set(path, item);
        }
        const blocks = parsePatch(change);
        for (const {list} of blocks) {
            for (const {sign} of list) {
                if (sign === '+') item.plus++;
                if (sign === '-') item.minus++;
            }
        }
        item.patches.push({...change, blocks});
    }
    const folders = new Map();
    for (const item of grouped.values()) {
        const dir = dirOf(item.path);
        if (!folders.has(dir)) folders.set(dir, []);
        folders.get(dir).push(item);
    }
    return [...folders.values()].flat();
}

function highlight(s){
 const token=/(\/\/.*|"(?:\\.|[^"\\])*"|\b(?:for|fn|def|let|async|await|const|import|from|export|function|func|return|if|else|continue|break|switch|struct|type|package|import|var|range|CREATE|TABLE|DEFAULT|KEY|PRIMARY|NOT|NULL)\b|\b(?:true|false|nil|\d+)\b|\b\w+(?=\()|\b(?:[A-Z]\w*|string|bool|int64|map|error)\b)/g;
 let a=0,html='';
 for(const m of s.matchAll(token)){
  const w=m[0];let c='kw';
  if(w.startsWith('//'))c='com';
  else if(w.startsWith('"'))c='str';
  else if(/^(true|false|nil|\d+)$/.test(w))c='lit';
  else if(s[m.index+w.length]==='(')c='fn';
  else if(/^(?:[A-Z]\w*[a-z]\w*|string|bool|int64|map|error)$/.test(w))c='tp';
  html+=esc(s.slice(a,m.index))+'<span class="'+c+'">'+esc(w)+'</span>';a=m.index+w.length;
 }
 return html+esc(s.slice(a));
}

function setPanel(name) {
    if (name !== 'draft' && document.activeElement === $('draft')) $('draft').blur();
    panel = name;
    for (const s of ['turns','files','code','draft']) $(s+'Panel').toggleAttribute('data-active',s===name);
}

function summary() {
    const turn = current();
    $('threadName').textContent = '▾ ' + (active.title || active.id);
    $('threadName').title = (active.title || '') + '\n' + active.cwd + '\n' + active.id;
    $('turn').textContent = '第 ' + turn.no + ' 轮';
    $('title').textContent = turn.title;
    $('title').title = turn.title;
    $('time').textContent = '· ' + stamp(turn.time,true);
    $('stats').innerHTML = '<span><b class="gold">'+files.length+'</b> 个文件</span>'+
        '<span>' + turn.changes.length + ' 次补丁</span>' +
        amount(files.reduce((n,x)=>n+x.plus,0),files.reduce((n,x)=>n+x.minus,0))+
        '<span class="comments"><span class="sep">│</span> <span class="aqua">'+turn.notes.length+'</span> 条评论</span>';
    $('filecount').textContent = '· '+files.length;
    $('noteCount').textContent = '· '+turn.notes.length;
}

function renderLists() {
    $('total').textContent = '· '+turns.length;
    $('turns').innerHTML = turns.map((x,i) =>
        '<button data-t="'+i+'" aria-current="'+(i===t)+'" title="'+esc(x.title)+' · '+stamp(x.time,true)+'">'+
        '<span class="num">'+esc(String(x.no).padStart(2,'0'))+'</span><span class="cut">'+esc(x.title)+'</span>'+
        '<time>'+stamp(x.time)+'</time></button>').join('');
    let previous;
    $('files').innerHTML = files.map((x,i) => {
        const dir = dirOf(x.path);
        const heading = dir !== previous && dir ? '<div class="path"><i>▾</i><span class="cut" title="'+esc(dir)+'"><bdi>'+esc(dir)+'</bdi></span></div>' : '';
        previous = dir;
        const patch = x.patches[0];
        let badge = '<i class="blue">M</i>';
        if (x.patches.length === 1) {
            if (patch.kind === 'add') badge = '<i class="up">A</i>';
            if (patch.kind === 'delete') badge = '<i class="down">D</i>';
            if (patch.move_path) badge = '<i class="aqua">R</i>';
        }
        return heading+'<button class="'+(dir ? 'child' : '')+'" title="'+esc(x.path)+'" data-f="'+i+
            '" aria-current="'+(i===f)+'">'+badge+'<span class="cut"><bdi>'+esc(nameOf(x.path))+
            '</bdi></span><span class="count">'+amount(x.plus,x.minus)+'</span></button>';
    }).join('');
    for (const list of ['turns','files']) {
        $(list).querySelector('[aria-current=true]')?.scrollIntoView({block:'nearest'});
    }
}

function prepareRows() {
    const {path,patches} = file();
    $('dir').textContent = dirOf(path);
    $('filename').textContent = nameOf(path);
    $('codePanel').querySelector('h2').title = path;
    rows = [];
    hunks = [];
    patches.forEach((patch,index) => {
        const context = [
            patches.length > 1 ? '补丁 '+(index+1)+'/'+patches.length : '',
            patch.source, patch.move_path ? patch.path+' → '+patch.move_path : ''
        ].filter(Boolean).join(' · ');
        for (const block of patch.blocks) {
            const start = rows.length;
            const h = hunks.length;
            hunks.push({start, head:block.head, context});
            if (!block.list.length) rows.push({src:patch.move_path ? patch.path+' → '+path : '没有文本行',a:'',b:'',sign:' ',h,index});
            for (const r of block.list) rows.push({...r,h,index});
        }
    });
}

function renderPage() {
    const more = (to,label) => '<button class="more" data-page="'+to+'">'+label+'</button>';
    let html = page ? more(page-1,'↑ 前 '+pageSize+' 行') : '';
    const start = page * pageSize;
    const end = Math.min(rows.length,start+pageSize);
    for (let i = start; i < end; i++) {
        const r = rows[i];
        const h = hunks[r.h];
        if (h.start === i || i === start) {
            html += '<div class="hunk" data-line="'+i+'"><span>'+esc(h.head)+'</span><i>'+esc(h.context)+'</i></div>';
        }
        const style = r.sign==='+' ? 'add' : r.sign==='-' ? 'del' : '';
        html += '<div class="row '+style+'" data-line="'+i+'"><span class="gutter"><i></i><span>'+r.a+
            '</span><span>'+r.b+'</span><b>'+r.sign+'</b></span><span class="src">'+
            (r.src.length > 3000 ? esc(r.src) : highlight(r.src))+'</span></div>';
    }
    if (end < rows.length) html += more(page+1,'↓ 后 '+Math.min(rows.length-end,pageSize)+' 行 · 共 '+rows.length+' 行');
    $('lines').innerHTML = html;
    $('code').scrollTo(0,0);
    markNotes();
}

function locationLabel() {
    const r = rows[line];
    return file().path + (r.b ? ':'+r.b : r.a ? ':旧 '+r.a : '') +
        (file().patches.length > 1 ? ' · 补丁 '+(r.index+1) : '');
}

function select(index,scroll=false) {
    line = clip(index,rows.length);
    chunk = rows[line].h;
    if (Math.floor(line/pageSize) !== page) {
        page = Math.floor(line/pageSize);
        renderPage();
    }
    $('lines').querySelector('.selected')?.classList.remove('selected');
    const row = $('lines').querySelector('.row[data-line="'+line+'"]');
    row.classList.add('selected');
    if (scroll) row.scrollIntoView({block:'nearest',inline:'nearest'});
    $('anchor').textContent = locationLabel();
    $('anchor').title = locationLabel();
    $('chunk').textContent = (chunk+1)+'/'+hunks.length;
    for (const b of document.querySelectorAll('.patch .legend button')) b.hidden = hunks.length===1;
}

function markNotes() {
    const marked = new Set(current().notes.filter(x => x.path === file().path).map(x => x.line));
    for (const row of $('lines').querySelectorAll('.row')) {
        row.querySelector('.gutter i').textContent = marked.has(+row.dataset.line) ? '◆' : '';
    }
}

function renderNotes() {
    $('notes').innerHTML = current().notes.map((x,i) =>
        '<div><button class="note" data-note="'+i+'" title="'+esc(x.at+' '+x.text)+'"><i>◆</i>'+
        '<span class="loc">'+esc(x.at)+'</span><span class="cut">'+esc(x.text)+'</span></button>'+
        '<button class="remove" data-remove="'+i+'" aria-label="删除评论">×</button></div>').join('');
    $('copy').disabled = !current().notes.length;
    $('copy').textContent = '复制反馈';
    markNotes();
    summary();
}

function chooseFile(index,at) {
    f = clip(index,files.length);
    current().review.path = file().path;
    renderLists();
    prepareRows();
    page = -1;
    const first = rows.findIndex(r => r.sign!==' ');
    select(at ?? (first>=0 && first<pageSize ? first : 0), at!=null);
    setPanel(panel);
}

function chooseTurn(index,at) {
    t = clip(index,turns.length);
    const entry = current();
    const url = '/diff/'+encodeURIComponent(active.id)+'?'+new URLSearchParams({turn:entry.id});
    history.replaceState(null,'',url);
    files = groupFiles(entry.changes);
    $('draft').value = entry.review.draft || '';
    $('save').disabled = !$('draft').value.trim();
    chooseFile(files.findIndex(item => entry.review.path===item.path),at);
    renderNotes();
}

function updateDraft() {
    current().review.draft = $('draft').value;
    $('save').disabled = !current().review.draft.trim();
}

async function copyNotes() {
    const entry = current();
    const message = '第 '+entry.no+' 轮 · '+entry.title+'\n'+location.href+'\n'+entry.notes.map(n => '- '+n.at+'  '+n.text).join('\n');
    try {
        await navigator.clipboard.writeText(message);
        if (current() === entry) $('copy').textContent = '已复制';
    } catch {
        $('selection').value = message;
        $('manual').showModal();
        $('selection').select();
    }
}

function action(a) {
    if (a === 'close') { location.href = '/'; return; }
    if (a === 'refresh') { load(true); return; }
    if (a === 'picker') {
        $('search').value = '';
        listSessions();
        $('picker').showModal();
        $('search').focus();
        return;
    }
    if (!$('popup').classList.contains('ready')) return;
    const order = $('popup').classList.contains('zoom') ? ['code'] : ['turns','files','code'];
    switch (a) {
        case 'tab': setPanel(order[(order.indexOf(panel)+1)%order.length]); break;
        case 'up':
        case 'down': {
            const delta = a === 'up' ? -1 : 1;
            if (panel==='turns') chooseTurn(t+delta);
            else if (panel==='files') chooseFile(f+delta);
            else select(line+delta,true);
            break;
        }
        case 'older': chooseTurn(t+1); break;
        case 'newer': chooseTurn(t-1); break;
        case 'prev':
        case 'next': {
            if (hunks.length<2) break;
            const h = (chunk+(a==='next' ? 1 : -1)+hunks.length)%hunks.length;
            const at = rows.findIndex(x=>x.h===h && x.sign!==' ');
            setPanel('code');
            select(at<0 ? hunks[h].start : at,true);
            break;
        }
        case 'copy': copyNotes(); break;
        case 'comment': $('draft').focus(); break;
        case 'zoom': {
            const zoom = $('popup').classList.toggle('zoom');
            $('zoom').innerHTML = '<u>z</u> '+(zoom?'还原':'放大');
            setPanel('code');
            select(line,true);
            break;
        }
    }
}

$('popup').onclick = e => {
    const el = e.target.closest('[data-t],[data-f],[data-act],[data-line],[data-note],[data-remove],[data-page]');
    if (!el) return;
    const d = el.dataset;
    if ('act' in d) action(d.act);
    if ('t' in d) { setPanel('turns'); chooseTurn(+d.t); }
    if ('f' in d) { setPanel('files'); chooseFile(+d.f); }
    if ('line' in d) { setPanel('code'); select(+d.line); }
    if ('page' in d) { setPanel('code'); select(+d.page*pageSize); }
    if ('note' in d) {
        const note = current().notes[+d.note];
        const index = files.findIndex(x => x.path === note.path);
        if (index >= 0) { setPanel('code'); chooseFile(index,note.line); }
    }
    if ('remove' in d) { current().notes.splice(+d.remove,1); renderNotes(); }
};
$('draft').onfocus = () => setPanel('draft');
$('draft').onblur = () => { if (panel==='draft') setPanel('code'); };
$('draft').oninput = updateDraft;
$('compose').onsubmit = e => {
    e.preventDefault();
    const text = $('draft').value.trim();
    if (!text) return;
    current().notes.push({path:file().path,line,at:locationLabel(),text});
    $('draft').value = '';
    updateDraft();
    setPanel('code');
    renderNotes();
    $('notes').scrollTop = $('notes').scrollHeight;
};
window.onkeydown = e => {
    if (e.altKey || e.metaKey || e.ctrlKey || e.isComposing || $('manual').open) return;
    if ($('picker').open) {
        if (e.key==='Enter' && e.target===$('search')) {
            e.preventDefault();
            $('sessions').querySelector('button')?.click();
        } else if (e.key==='ArrowDown' || e.key==='ArrowUp') {
            e.preventDefault();
            const buttons = [$('search'),...$('sessions').querySelectorAll('button')];
            buttons[clip(buttons.indexOf(e.target)+(e.key==='ArrowDown'?1:-1),buttons.length)].focus();
        }
        return;
    }
    if (e.target===$('draft')) {
        if (e.key==='Escape') { e.preventDefault(); setPanel('code'); }
        return;
    }
    const map = {Tab:'tab',j:'down',k:'up',ArrowDown:'down',ArrowUp:'up','[':'older',']':'newer',
        n:'next',p:'prev',c:'comment',z:'zoom',q:'close','/':'picker',r:'refresh',
        Escape:$('popup').classList.contains('zoom')?'zoom':'close'};
    if (Object.hasOwn(map,e.key)) { e.preventDefault(); action(map[e.key]); }
};

function listSessions() {
    const query = $('search').value.toLowerCase().trim();
    $('sessions').innerHTML = threads.map((item,i) => {
        if (![item.title,item.cwd,item.id].join(' ').toLowerCase().includes(query)) return '';
        return '<button data-session="'+i+'" aria-current="'+(active?.id===item.id)+'" title="'+esc(item.title)+'">'+
           '<span class="name cut">'+esc(item.title || item.id)+'</span><span class="cwd cut">'+esc(item.cwd)+
           ' · '+esc(item.id.slice(-8))+'</span><time>'+stamp(item.updated_at,true)+'</time></button>';
    }).join('') || (threads.length ? '没有匹配的会话' : '未找到记录了补丁的会话');
}
$('search').oninput = listSessions;
$('dismiss').onclick = () => $('picker').close();
$('done').onclick = () => $('manual').close();
$('sessions').onclick = e => {
    const el = e.target.closest('button');
    if (!el) return;
    $('picker').close();
    openThread(threads[+el.dataset.session].id);
};

async function get(url) {
    const response = await fetch(url,{cache:'no-store'});
    if (!response.ok) {
        const body = await response.json().catch(()=>({}));
        throw new Error(body.detail || '读取失败，HTTP '+response.status);
    }
    return response.json();
}

function openThread(id) {
    history.replaceState(null,'','/diff/'+encodeURIComponent(id));
    load();
}

async function load(refresh=false) {
    let id = location.pathname.split('/')[2];
    const turnId = new URLSearchParams(location.search).get('turn');
    const sequence = ++request;
    const keepLine = refresh && active?.id===id && current()?.id===turnId;
    $('popup').classList.remove('ready');
    $('notice').hidden = false;
    $('notice').textContent = '正在读取 Codex 补丁…';
    $('refresh').disabled = true;
    try {
        if (!threads.length || refresh) {
            const index = await get('/api/diff/threads');
            if (sequence !== request) return;
            threads = index.threads;
            if ($('picker').open) listSessions();
        }
        if (!id && turnId!==null) {
            $('notice').textContent = '轮次链接缺少会话 ID。按 / 切换会话。';
            return;
        }
        id ||= threads[0]?.id;
        if (!id) {
            $('notice').textContent = '没有找到已记录的文件补丁。命令行写入可能不会留下补丁记录。';
            return;
        }
        const data = await get('/api/diff/threads/'+encodeURIComponent(id));
        if (sequence !== request) return;
        active = data;
        document.title = 'Outtray · Turn Diff · ' + (data.title || data.id);
        turns = data.turns.filter(turn=>turn.changes.length).map(turn => {
            const key = data.id+'/'+turn.id;
            if (!drafts.has(key)) drafts.set(key, {notes:[],draft:'',path:''});
            const review = drafts.get(key);
            return {...turn, review, notes:review.notes};
        });
        if (!turns.length) {
            $('notice').textContent = '此会话没有已记录的文件补丁。按 / 切换会话。';
            return;
        }
        const index = turnId===null ? 0 : turns.findIndex(turn => turn.id===turnId);
        if (index < 0) {
            $('notice').textContent = '找不到指定轮次的补丁。';
            const latest = document.createElement('button');
            latest.textContent = '查看最新一轮';
            latest.onclick = () => openThread(id);
            $('notice').append(latest);
            return;
        }
        $('notice').hidden = true;
        $('popup').classList.add('ready');
        chooseTurn(index,keepLine ? line : undefined);
    } catch (err) {
        if (sequence === request) {
            $('notice').textContent = '无法打开补丁。'+err.message+'。可按 r 刷新或按 / 切换会话。';
        }
    } finally {
        if (sequence === request) $('refresh').disabled = false;
    }
}
load();
