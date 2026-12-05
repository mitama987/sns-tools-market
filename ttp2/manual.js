/* ThreadsToolsPro2 手順書（ttp2/**）の動き。組み立ては scripts/ttp2_manual/build.py
   部品ごとに閉じた (function(){ … })(); で、相手の部品が無いページでも自分の分だけ動く */

// 左メニュー（狭い幅）: 「メニュー」で開く・リンク／外側／Esc で閉じる
(function () {
  var btn = document.querySelector('.m-menu-btn');
  var side = document.getElementById('m-side');
  var backdrop = document.querySelector('.m-backdrop');
  if (!btn || !side) return;
  var label = btn.querySelector('.m-menu-t');

  function set(open) {
    side.classList.toggle('is-open', open);
    btn.setAttribute('aria-expanded', String(open));
    if (label) label.textContent = open ? '閉じる' : 'メニュー';
    if (backdrop) backdrop.hidden = !open;
  }
  btn.addEventListener('click', function () { set(!side.classList.contains('is-open')); });
  if (backdrop) backdrop.addEventListener('click', function () { set(false); });
  side.addEventListener('click', function (e) { if (e.target.closest('a')) set(false); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && side.classList.contains('is-open')) { set(false); btn.focus(); }
  });
  window.addEventListener('resize', function () { if (window.innerWidth > 960) set(false); });
})();

// タブ: 押した分だけ出す・矢印キーで移る・#パネルの id で開いたらそのタブ
(function () {
  var groups = document.querySelectorAll('[data-tabs]');
  if (!groups.length) return;

  function select(tab, focus) {
    var list = tab.closest('[role=tablist]');
    list.querySelectorAll('[role=tab]').forEach(function (t) {
      var on = t === tab;
      t.setAttribute('aria-selected', String(on));
      t.tabIndex = on ? 0 : -1;
      var panel = document.getElementById(t.getAttribute('aria-controls'));
      if (panel) panel.hidden = !on;
    });
    if (focus) tab.focus();
  }

  groups.forEach(function (g) {
    var tabs = Array.prototype.slice.call(g.querySelectorAll('[role=tab]'));
    tabs.forEach(function (t, i) {
      t.addEventListener('click', function () { select(t, false); });
      t.addEventListener('keydown', function (e) {
        var j = null;
        if (e.key === 'ArrowRight' || e.key === 'ArrowDown') j = (i + 1) % tabs.length;
        if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') j = (i - 1 + tabs.length) % tabs.length;
        if (e.key === 'Home') j = 0;
        if (e.key === 'End') j = tabs.length - 1;
        if (j === null) return;
        e.preventDefault();
        select(tabs[j], true);
      });
    });
  });

  function fromHash() {
    var id = decodeURIComponent(location.hash.slice(1));
    if (!id) return;
    var el = document.getElementById(id);
    var panel = el && el.closest('[role=tabpanel]');
    if (!panel) return;
    var tab = document.getElementById('tab-' + panel.id);
    if (tab) {
      select(tab, false);
      el.scrollIntoView();
    }
  }
  fromHash();
  window.addEventListener('hashchange', fromHash);
})();

// ⓘ: タップ／クリックで開閉、外側を押すか Esc で閉じる、開くのは 1 つだけ（旧版 script.js と同じ）
(function () {
  if (!document.querySelector('.info')) return;

  function place(wrap) {
    var pop = wrap.querySelector('.info-pop');
    if (!pop) return;
    pop.style.left = '';
    pop.style.right = '';
    var anchor = wrap.getBoundingClientRect();
    var rect = pop.getBoundingClientRect();
    if (!rect.width) return;
    var minX = 8;
    var maxX = document.documentElement.clientWidth - 8 - rect.width;
    var x = Math.min(Math.max(rect.left, minX), Math.max(minX, maxX));
    if (x !== rect.left) {
      pop.style.left = (x - anchor.left) + 'px';
      pop.style.right = 'auto';
    }
  }

  function closeAll(except) {
    document.querySelectorAll('.info.open').forEach(function (wrap) {
      if (wrap === except) return;
      wrap.classList.remove('open');
      var b = wrap.querySelector('.info-btn');
      if (b) b.setAttribute('aria-expanded', 'false');
    });
  }

  document.addEventListener('mouseover', function (e) {
    var wrap = e.target.closest && e.target.closest('.info');
    if (wrap) place(wrap);
  });
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('.info-btn');
    if (!btn) {
      var wrap = e.target.closest('.info');
      if (!wrap || e.target.closest('.info-pop')) closeAll(null);
      return;
    }
    e.preventDefault();
    var w = btn.closest('.info');
    var open = !w.classList.contains('open');
    closeAll(w);
    w.classList.toggle('open', open);
    btn.setAttribute('aria-expanded', String(open));
    if (open) place(w);
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeAll(null); });
})();

// スクショを押すと大きく見る（Esc・外側・「閉じる」で戻る）
(function () {
  if (!document.querySelector('.m-shot img')) return;
  var box, img, closeBtn, last;

  function ensure() {
    if (box) return;
    box = document.createElement('div');
    box.className = 'm-lightbox';
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.setAttribute('aria-label', '絵を大きく見る');
    box.innerHTML = '<button type="button">閉じる</button><img alt="">';
    document.body.appendChild(box);
    img = box.querySelector('img');
    closeBtn = box.querySelector('button');
    box.addEventListener('click', close);
  }
  function open(src, alt) {
    ensure();
    last = document.activeElement;
    img.src = src;
    img.alt = alt || '';
    box.classList.add('is-open');
    document.body.style.overflow = 'hidden';
    closeBtn.focus();
  }
  function close() {
    if (!box || !box.classList.contains('is-open')) return;
    box.classList.remove('is-open');
    document.body.style.overflow = '';
    img.removeAttribute('src');
    if (last && last.focus) last.focus();
  }
  document.addEventListener('click', function (e) {
    var t = e.target.closest('.m-shot img');
    if (t) open(t.currentSrc || t.src, t.alt);
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });
})();

/*
  Version History
  ver1.0 (2026-12-05) - 初版（P1a）。左メニューの開閉（狭い幅）・タブ（矢印キー・#パネルで開く）・ⓘ（旧 script.js から）・絵の拡大
*/
