/* 機能投票ページ（vote/<製品>/）の共通スクリプト。製品は <body data-product="…"> で決める（このファイルは製品に依らない）
   API は gas/vote（README.md）。POST は Content-Type: text/plain だけ（application/json は事前確認が走り GAS が答えない）
   票は押した時点で画面に出し（楽観的に）、返事で数を合わせる。失敗したら戻して短く知らせる
   <body data-product-param> のページ（見本）だけ、?product=test… で製品を替えられる（test で始まる物だけ） */
(function () {
  'use strict';

  var API = 'https://script.google.com/macros/s/AKfycbxCZoNrBLHdfDWeXmSATeQPfXzLwYHEthB2yPlH83xMSDuRV9sWeHaCvzdj7kZ-Bj6qrg/exec';
  var VOTER_KEY = 'vote_voter_id';
  var UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
  var IDEA_MAX = 200;
  var TIMEOUT_MS = 25000;

  var body = document.body;
  var root = document.getElementById('vote');
  if (!root) return;
  var product = body.getAttribute('data-product') || '';
  if (body.hasAttribute('data-product-param')) {
    var qp = new URLSearchParams(location.search).get('product');
    if (qp && /^test(-[a-z0-9]+)?$/.test(qp)) product = qp;
  }

  /* ---------- 投票者 ID（端末に 1 つ。保存できなくても、開いている間は同じ ID） ---------- */
  var memVoter = null;
  function uuid4() {
    if (window.crypto && typeof crypto.randomUUID === 'function') {
      try { return crypto.randomUUID(); } catch (e) { /* 安全でない文脈 → 下へ */ }
    }
    var b = new Uint8Array(16), i;
    if (window.crypto && crypto.getRandomValues) crypto.getRandomValues(b);
    else for (i = 0; i < 16; i++) b[i] = Math.floor(Math.random() * 256);
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    var h = [];
    for (i = 0; i < 16; i++) h.push((b[i] + 0x100).toString(16).slice(1));
    return h.slice(0, 4).join('') + '-' + h.slice(4, 6).join('') + '-' + h.slice(6, 8).join('') + '-' +
      h.slice(8, 10).join('') + '-' + h.slice(10).join('');
  }
  function voterId() {
    if (memVoter) return memVoter;
    var id = null;
    try { id = localStorage.getItem(VOTER_KEY); } catch (e) { id = null; }
    if (!id || !UUID_RE.test(id)) {
      id = uuid4();
      try { localStorage.setItem(VOTER_KEY, id); } catch (e) { /* 開いている間だけ使う */ }
    }
    memVoter = id;
    return id;
  }

  /* ---------- 通信 ---------- */
  function request(url, opts) {
    var ctl = typeof AbortController === 'function' ? new AbortController() : null;
    var timer = ctl ? setTimeout(function () { ctl.abort(); }, TIMEOUT_MS) : null;
    if (ctl) opts.signal = ctl.signal;
    return fetch(url, opts).then(function (r) {
      if (timer) clearTimeout(timer);
      if (!r.ok) throw new Error('http ' + r.status);
      return r.json();
    }, function (e) {
      if (timer) clearTimeout(timer);
      throw e;
    });
  }
  function apiState() {
    return request(API + '?action=state&product=' + encodeURIComponent(product) +
      '&voter=' + encodeURIComponent(voterId()), { method: 'GET' });
  }
  function apiPost(payload) {
    return request(API, {
      method: 'POST',
      headers: { 'Content-Type': 'text/plain;charset=utf-8' },
      body: JSON.stringify(payload)
    });
  }

  /* ---------- 小さな道具 ---------- */
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function svg(path) {
    var s = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">' + path + '</svg>';
    var d = document.createElement('span');
    d.innerHTML = s;
    return d.firstChild;
  }
  var ICON_CHECK = '<path d="M5 12.5l4.2 4.2L19 7" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>';
  var ICON_INFO = '<circle cx="12" cy="12" r="9.2" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M12 10.8v6" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><circle cx="12" cy="7.6" r="1.25" fill="currentColor"/>';
  function numSpan(n) { return el('span', 'v-num', String(n)); }

  var toastEl = document.getElementById('v-toast');
  var toastTimer = null;
  function toast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toastEl.hidden = true; }, 4000);
  }

  // 見出しを言葉のまとまりで折る（空白で区切り、行頭に来る助詞は前のまとまりへ）
  function titleChunks(t) {
    var parts = String(t).split(/\s+/).filter(Boolean), out = [];
    parts.forEach(function (p) {
      var m = /^([はがをにでとのへもや])(.*)$/.exec(p);
      if (m && out.length) {
        out[out.length - 1] += ' ' + m[1];
        if (m[2]) out.push(m[2]);
      } else {
        out.push(p);
      }
    });
    return out;
  }

  // 締切（日本時間）
  var WD = '日月火水木金土';
  function jst(ms) {
    var t = new Date(ms + 9 * 3600000);
    return { y: t.getUTCFullYear(), m: t.getUTCMonth() + 1, d: t.getUTCDate(), w: WD.charAt(t.getUTCDay()),
      hh: t.getUTCHours(), mm: t.getUTCMinutes() };
  }
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function dueText(deadlineMs, nowMs) {
    var d = jst(deadlineMs), n = jst(nowMs);
    var date = (d.y !== n.y ? d.y + '/' : '') + d.m + '/' + d.d + '（' + d.w + '）' + d.hh + ':' + pad(d.mm);
    var left = deadlineMs - nowMs, rest = '';
    if (left > 0) {
      var days = Math.floor(left / 86400000), hours = Math.floor((left % 86400000) / 3600000);
      var mins = Math.floor((left % 3600000) / 60000);
      if (days > 0) rest = 'あと ' + days + '日 ' + hours + '時間';
      else if (hours > 0) rest = 'あと ' + hours + '時間';
      else rest = 'あと ' + Math.max(1, mins) + '分';
    }
    return { date: date, rest: rest };
  }

  /* ---------- 状態 ---------- */
  var S = null;          // { title, deadlineMs, closed, max, order:[id], byId:{id:{title,count}}, mine:[id] }
  var rows = {};         // id -> { li, btn, bar, count, tag }
  var pending = 0;       // 返事待ちの投票の数
  var chain = Promise.resolve();
  var dueTimer = null;
  var dueReloaded = false;
  var ui = {};

  function fromState(st, keepOrder) {
    var byId = {}, order;
    st.options.forEach(function (o, i) { byId[o.id] = { title: o.title, count: Number(o.count) || 0, i: i }; });
    if (keepOrder && S) {
      order = S.order.filter(function (id) { return byId[id]; });
      st.options.forEach(function (o) { if (order.indexOf(o.id) < 0) order.push(o.id); });
    } else {
      // 票の多い順（同じ数なら元の並び）。並べるのは読み込んだ時だけ（押した後は動かさない）
      order = st.options.map(function (o) { return o.id; }).sort(function (a, b) {
        return (byId[b].count - byId[a].count) || (byId[a].i - byId[b].i);
      });
    }
    return {
      title: st.title || '',
      deadlineMs: Date.parse(st.deadline),
      closed: !!st.closed,
      max: Number(st.maxVotes) || 3,
      order: order,
      byId: byId,
      mine: (st.mine || []).filter(function (id) { return byId[id]; })
    };
  }

  /* ---------- 描く ---------- */
  function renderLoading() {
    root.innerHTML = '';
    root.setAttribute('aria-busy', 'true');
    var head = el('div', 'v-head');
    head.appendChild(el('span', 'v-skel v-skel-title'));
    head.appendChild(el('span', 'v-skel v-skel-line'));
    head.appendChild(el('span', 'v-skel v-skel-line short'));
    root.appendChild(head);
    var list = el('div', 'v-list');
    for (var i = 0; i < 5; i++) list.appendChild(el('div', 'v-skel-row'));
    root.appendChild(list);
    root.appendChild(el('p', 'sr', '読み込んでいます'));
  }

  function renderError() {
    root.innerHTML = '';
    root.removeAttribute('aria-busy');
    var box = el('div', 'v-error');
    box.setAttribute('role', 'alert');
    box.appendChild(el('p', 'v-error-title', '読み込めませんでした'));
    box.appendChild(el('p', 'v-error-text', '電波の良い所で、もう一度お試しください。'));
    var b = el('button', 'v-retry', 'もう一度読み込む');
    b.type = 'button';
    b.addEventListener('click', load);
    box.appendChild(b);
    root.appendChild(box);
  }

  function renderHead() {
    var head = el('header', 'v-head');
    var h1 = el('h1', 'v-title');
    titleChunks(S.title).forEach(function (c, i, a) {
      h1.appendChild(el('span', null, c));
      if (i < a.length - 1) h1.appendChild(document.createTextNode(' '));
    });
    head.appendChild(h1);
    if (!S.closed) {
      var lead = el('p', 'v-lead');
      lead.appendChild(el('span', 'nw', '欲しい機能に投票してください。'));
      lead.appendChild(el('span', 'nw', '票が多いものから順に作ります。'));
      head.appendChild(lead);
    }
    ui.due = el('p', 'v-due');
    head.appendChild(ui.due);
    return head;
  }

  function updateDue() {
    if (!ui.due || !S) return;
    var now = Date.now();
    ui.due.innerHTML = '';
    var t = dueText(S.deadlineMs, now);
    if (S.closed) {
      ui.due.appendChild(el('span', null, '締切 ' + t.date));
      return;
    }
    ui.due.appendChild(el('span', null, '締切 ' + t.date + (t.rest ? '・' : '')));
    if (t.rest) ui.due.appendChild(el('span', 'v-due-left', t.rest));
    if (S.deadlineMs <= now && pending === 0 && !dueReloaded) { dueReloaded = true; load(); } // 締切を過ぎた → 締切後の画面へ（1 回だけ）
  }

  function buildRow(id, rank) {
    var o = S.byId[id];
    var li = el('li', S.closed ? 'v-row is-closed' : 'v-row');
    var main = li;
    var name = el('span', 'v-name');
    var nameId = 'v-name-' + id;
    name.id = nameId;
    if (rank) name.appendChild(el('span', 'v-rank', rank + '.'));
    name.appendChild(document.createTextNode(o.title));
    var tag = null;
    if (S.closed && S.mine.indexOf(id) >= 0) {
      tag = el('span', 'v-mine-tag', 'あなたの票');
      name.appendChild(tag);
    }
    main.appendChild(name);
    var meter = el('div', 'v-meter');
    var track = el('span', 'v-track');
    var bar = el('span', 'v-bar');
    track.appendChild(bar);
    meter.appendChild(track);
    var count = el('span', 'v-count');
    meter.appendChild(count);
    main.appendChild(meter);
    var r = { li: li, bar: bar, count: count, btn: null };
    if (!S.closed) {
      var btn = el('button', 'v-toggle');
      btn.type = 'button';
      btn.setAttribute('aria-describedby', nameId);
      btn.appendChild(svg(ICON_CHECK));
      btn.appendChild(el('span', 'v-toggle-t', '欲しい'));
      btn.addEventListener('click', function () { onToggle(id); });
      li.appendChild(btn);
      r.btn = btn;
    }
    rows[id] = r;
    return li;
  }

  function renderOpen() {
    root.innerHTML = '';
    root.removeAttribute('aria-busy');
    rows = {};
    root.appendChild(renderHead());

    var left = el('div', 'v-left');
    var lm = el('p', 'v-left-main');
    lm.appendChild(document.createTextNode('あと'));
    ui.leftNum = numSpan(0);
    lm.appendChild(ui.leftNum);
    lm.appendChild(document.createTextNode('票'));
    lm.setAttribute('aria-live', 'polite');
    left.appendChild(lm);
    ui.pips = el('div', 'v-pips');
    ui.pips.setAttribute('aria-hidden', 'true');
    for (var i = 0; i < S.max; i++) ui.pips.appendChild(el('span', 'v-pip'));
    left.appendChild(ui.pips);
    ui.leftNote = el('p', 'v-left-note');
    left.appendChild(ui.leftNote);
    ui.left = left;
    root.appendChild(left);

    var list = el('ol', 'v-list');
    list.setAttribute('aria-label', '機能の候補');
    S.order.forEach(function (id) { list.appendChild(buildRow(id, 0)); });
    root.appendChild(list);

    root.appendChild(renderInfo());
    root.appendChild(renderIdea());
    update();
    updateDue();
  }

  function renderClosed() {
    root.innerHTML = '';
    root.removeAttribute('aria-busy');
    rows = {};
    root.appendChild(renderHead());
    var note = el('p', 'v-closed-note', '投票は締め切りました');
    note.setAttribute('role', 'status');
    root.appendChild(note);
    // 締切後は、そのときの票の多い順で並べ直す（押す物が無いので動いても困らない）
    var order = S.order.slice().sort(function (a, b) {
      return (S.byId[b].count - S.byId[a].count) || (S.byId[a].i - S.byId[b].i);
    });
    var list = el('ol', 'v-list');
    list.setAttribute('aria-label', '結果');
    var rank = 0, prev = null;
    order.forEach(function (id, i) {
      var c = S.byId[id].count;
      if (c !== prev) { rank = i + 1; prev = c; }
      list.appendChild(buildRow(id, rank));
    });
    root.appendChild(list);
    root.appendChild(renderInfo());
    update();
    updateDue();
  }

  function renderInfo() {
    var wrap = el('div', 'v-info');
    var b = el('button', 'v-info-btn');
    b.type = 'button';
    b.setAttribute('aria-expanded', 'false');
    b.setAttribute('aria-controls', 'v-info-pop');
    b.appendChild(svg(ICON_INFO));
    b.appendChild(el('span', null, '作る順番について'));
    var pop = el('p', 'v-info-pop', 'Threads 側の許可が必要な機能は、作るまで少しお時間をいただきます。');
    pop.id = 'v-info-pop';
    pop.hidden = true;
    b.addEventListener('click', function () {
      var open = b.getAttribute('aria-expanded') !== 'true';
      b.setAttribute('aria-expanded', String(open));
      pop.hidden = !open;
    });
    ui.infoBtn = b;
    ui.infoPop = pop;
    wrap.appendChild(b);
    wrap.appendChild(pop);
    return wrap;
  }

  function renderIdea() {
    var form = el('form', 'v-idea');
    form.noValidate = true;
    var label = el('label', 'v-idea-label', '候補にない機能があれば');
    label.htmlFor = 'v-idea-text';
    form.appendChild(label);
    var sub = el('p', 'v-idea-sub');
    sub.appendChild(el('span', 'nw', '運営だけが読みます。'));
    sub.appendChild(el('span', 'nw', 'ほかの人には表示されません。'));
    form.appendChild(sub);
    var ta = el('textarea');
    ta.id = 'v-idea-text';
    ta.name = 'idea';
    ta.rows = 3;
    ta.maxLength = IDEA_MAX;
    form.appendChild(ta);
    var foot = el('div', 'v-idea-foot');
    var counter = el('span', 'v-idea-counter');
    counter.setAttribute('aria-live', 'off');
    foot.appendChild(counter);
    var send = el('button', 'v-send', '送る');
    send.type = 'submit';
    foot.appendChild(send);
    form.appendChild(foot);
    var msg = el('p', 'v-idea-msg');
    msg.setAttribute('role', 'status');
    form.appendChild(msg);

    var busy = false;
    function len() { return Array.from(ta.value.trim()).length; }
    function refresh() {
      var n = len();
      counter.textContent = Array.from(ta.value).length + ' / ' + IDEA_MAX;
      counter.classList.toggle('is-over', n > IDEA_MAX);
      send.disabled = busy || n === 0 || n > IDEA_MAX;
    }
    ta.addEventListener('input', function () {
      if (msg.classList.contains('is-ok')) { msg.textContent = ''; msg.className = 'v-idea-msg'; }
      refresh();
    });
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var text = ta.value.trim();
      if (busy || !text || Array.from(text).length > IDEA_MAX) return;
      busy = true;
      send.textContent = '送っています…';
      msg.textContent = '';
      msg.className = 'v-idea-msg';
      refresh();
      apiPost({ action: 'idea', product: product, voter: voterId(), text: text }).then(function (res) {
        if (res && res.ok) {
          ta.value = '';
          msg.textContent = '受け取りました！';
          msg.className = 'v-idea-msg is-ok';
        } else {
          var er = res && res.error;
          msg.textContent = er === 'too_many_ideas' ? '今日はここまでです（1 日 5 件まで）。また明日お送りください。'
            : er === 'bad_text' ? '1〜200 字で入れてください。'
            : er === 'closed' ? '投票は締め切りました。'
            : '送れませんでした。少し待ってから、もう一度お試しください。';
          msg.className = 'v-idea-msg is-err';
        }
      }, function () {
        msg.textContent = '通信できませんでした。電波の良い所で、もう一度お試しください。';
        msg.className = 'v-idea-msg is-err';
      }).then(function () {
        busy = false;
        send.textContent = '送る';
        refresh();
      });
    });
    refresh();
    return form;
  }

  // 数・押した状態・押せるかを、行を動かさずに描き直す
  function update() {
    if (!S) return;
    var maxCount = 0;
    S.order.forEach(function (id) { maxCount = Math.max(maxCount, S.byId[id].count); });
    var full = S.mine.length >= S.max;
    S.order.forEach(function (id) {
      var r = rows[id];
      if (!r) return;
      var c = S.byId[id].count, mine = S.mine.indexOf(id) >= 0;
      r.bar.style.width = (maxCount ? Math.round(c / maxCount * 100) : 0) + '%';
      r.count.innerHTML = '';
      r.count.appendChild(numSpan(c));
      r.count.appendChild(document.createTextNode('票'));
      r.li.classList.toggle('is-mine', mine);
      if (r.btn) {
        r.btn.setAttribute('aria-pressed', String(mine));
        r.btn.querySelector('.v-toggle-t').textContent = mine ? '選択中' : '欲しい';
        r.btn.disabled = !mine && full;
      }
    });
    if (ui.leftNum && !S.closed) {
      var rest = Math.max(0, S.max - S.mine.length);
      ui.leftNum.textContent = String(rest);
      var pips = ui.pips.children;
      for (var i = 0; i < pips.length; i++) pips[i].classList.toggle('is-used', i < S.mine.length);
      ui.left.classList.toggle('is-full', full);
      ui.leftNote.textContent = full ? 'どれかを外すと選び直せます'
        : '押すとすぐ投票。もう一度押すと外せます';
    }
  }

  /* ---------- 投票 ---------- */
  function applyLocal(id, on) {
    var o = S.byId[id];
    if (!o) return;
    var at = S.mine.indexOf(id);
    if (on && at < 0) { S.mine.push(id); o.count += 1; }
    if (!on && at >= 0) { S.mine.splice(at, 1); o.count = Math.max(0, o.count - 1); }
  }

  function reconcile(st) {
    if (st.closed) { S = fromState(st, false); renderClosed(); return; }
    S = fromState(st, true);
    update();
  }

  function onToggle(id) {
    if (!S || S.closed) return;
    var on = S.mine.indexOf(id) < 0;
    if (on && S.mine.length >= S.max) return;
    applyLocal(id, on);
    update();
    pending += 1;
    // 順番に送る（返事の順が入れ替わって、新しい押し方が古い返事で戻らないように）
    chain = chain.then(function () {
      return apiPost({ action: 'vote', product: product, voter: voterId(), option: id, on: on }).then(function (res) {
        pending -= 1;
        if (res && res.ok) {
          if (pending === 0) reconcile(res);
          return;
        }
        applyLocal(id, !on);
        update();
        var er = res && res.error;
        if (er === 'closed') { toast('投票は締め切りました'); if (pending === 0) load(); return; }
        if (er === 'limit') toast('選べるのは ' + S.max + ' つまでです');
        else if (er === 'bad_option') toast('この候補は今は選べません');
        else toast('投票できませんでした。もう一度押してください');
        if (pending === 0) apiState().then(function (st) { if (st && st.ok && pending === 0) reconcile(st); }, function () {});
      }, function () {
        pending -= 1;
        applyLocal(id, !on);
        update();
        toast('通信できませんでした。もう一度押してください');
      });
    });
  }

  /* ---------- 読み込み ---------- */
  var loading = false;
  function load() {
    if (loading) return;
    loading = true;
    clearInterval(dueTimer);
    renderLoading();
    apiState().then(function (st) {
      loading = false;
      if (!st || !st.ok) { renderError(); return; }
      S = fromState(st, false);
      if (S.closed) renderClosed(); else renderOpen();
      dueTimer = setInterval(updateDue, 30000);
    }, function () {
      loading = false;
      renderError();
    });
  }

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && ui.infoPop && !ui.infoPop.hidden) {
      ui.infoPop.hidden = true;
      ui.infoBtn.setAttribute('aria-expanded', 'false');
      ui.infoBtn.focus();
    }
  });

  load();
})();

/*
Version History
- ver1.0 (2026-12-07): 新規。投票者 ID（localStorage の vote_voter_id・保存できなければ開いている間だけ）、状態の読み込み（読み込み中・読み込めない→もう一度）、
                       票の多い順に 1 回だけ並べる、押した時点で数を変えて返事で合わせる（順番に送る・失敗は戻して知らせる）、3 票で他を押せなくする、
                       締切の表示（日本時間・あと N日 N時間）、ⓘ の補足、追加の案（200 字・文字数・受け取りました！）、締切後の結果
*/
