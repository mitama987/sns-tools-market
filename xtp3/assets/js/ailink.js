// XToolsPro3 LP — AI 連携パック（#ai-link）の動く見本
// 頼む文が打たれて、ストックに 5 件が入るまで。画面に入ったら 1 回だけ動く・「もう一度見る」で繰り返し。
// 動きを切っている端末（prefers-reduced-motion: reduce）では動かさず、入り終わった状態を出す。
(function () {
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var demo = document.querySelector('[data-demo]');
  if (!demo) return;

  /* 文面は作り物の例 */
  var ASK = 'メイン垢の定期投稿に、朝向けの文面を 5\u00A0件入れて'; // 5 と件の間は NBSP（「件入れて」だけで折らない）
  var POSTS = [
    'おはようございます。今日やることを 1 つだけ決めて、始めます。',
    '朝の 10 分で、昨日の数字を見直す。続けると効いてきます。',
    '迷ったら、小さいほうから手を付ける。今日もそれでいきます。',
    '朝いちばんの投稿は短く。伝えたいことは 1 つに絞る。',
    'コーヒーを淹れて、まず 1 件。今日も積み上げます。'
  ];
  var elAsk = demo.querySelector('[data-demo-ask]');
  var elCaret = demo.querySelector('[data-demo-caret]');
  var elReply = demo.querySelector('[data-demo-reply]');
  var elList = demo.querySelector('[data-demo-list]');
  var elEmpty = demo.querySelector('[data-demo-empty]');
  var elCount = demo.querySelector('[data-demo-count]');
  var elPlay = demo.querySelector('[data-demo-play]');
  var timers = [];
  var played = false;
  var observer = null;

  function clearTimers() { timers.forEach(clearTimeout); timers = []; }
  function later(fn, ms) { timers.push(setTimeout(fn, ms)); }
  function addRow(text) {
    var li = document.createElement('li');
    li.textContent = text;
    elList.appendChild(li);
    elCount.textContent = elList.children.length + ' 件';
  }
  function renderFinal() {
    clearTimers();
    elAsk.textContent = ASK;
    elCaret.hidden = true;
    elReply.hidden = false;
    elList.textContent = '';
    POSTS.forEach(addRow);
    elEmpty.hidden = true;
    elPlay.disabled = false;
  }
  function play() {
    if (reduce) { renderFinal(); return; }
    clearTimers();
    elPlay.disabled = true;
    elAsk.textContent = '';
    elCaret.hidden = false;
    elReply.hidden = true;
    elList.textContent = '';
    elEmpty.hidden = false;
    elCount.textContent = '0 件';
    var t = 350;
    ASK.split('').forEach(function (ch) {
      later(function () { elAsk.textContent += ch; }, t);
      t += 42;
    });
    later(function () { elCaret.hidden = true; }, t + 150);
    later(function () { elReply.hidden = false; }, t + 650);
    t += 1150;
    POSTS.forEach(function (p) {
      later(function () { elEmpty.hidden = true; addRow(p); }, t);
      t += 300;
    });
    later(function () { elPlay.disabled = false; }, t);
  }
  function watch() {
    if (reduce || !('IntersectionObserver' in window)) return;
    if (observer) observer.disconnect();
    observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting && !played) {
          played = true;
          play();
          observer.disconnect();
        }
      });
    }, { threshold: 0.6 });
    observer.observe(demo);
  }
  elPlay.addEventListener('click', play);
  renderFinal();
  watch();
})();

/*
Version History
- ver1.0 (2026-12-20): 初版。販売ページのアドオンの節の下「AI 連携パック」（#ai-link）の動く見本（案 B）。見本（ClaudeCompany outputs/20_xtp3/2026-12-20_ai_link_addon_launch/market_block_mock.html）の JS から、動く見本の所だけを写した（見本の切り替え・購入ボタンのトーストは外した）
- ver1.1 (2026-12-20): 頼む文の「5」と「件」の間を NBSP（\u00A0）に。CSS の `[data-demo-ask]{word-break:keep-all}` と合わせて、「メイン垢の定期投稿に、」「朝向けの文面を」「5 件入れて」の切れ目でだけ折る（1〜2 字の行を出さない）
*/
