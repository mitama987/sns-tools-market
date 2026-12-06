/*
 * 機能投票 — web app entry points (container-bound to the spreadsheet 「機能投票」).
 *   GET  ?action=state&product=<p>&voter=<uuid>
 *   POST (text/plain JSON) {action:'vote', product, voter, option, on} | {action:'idea', product, voter, text}
 * All responses are JSON: {ok:true,...} or {ok:false, error:'<code>'}.
 * Pure rules live in logic.js.
 *
 * @OnlyCurrentDoc  (scope limited to the bound spreadsheet)
 */

var SHEETS_ = { settings: '設定', options: '候補', votes: '票', ideas: '追加の案' };

var HEADERS_ = {
  '設定': ['製品', '題名', '締切', '1人の票数'],
  '候補': ['製品', 'ID', '機能名', '補足', '並び順', '表示'],
  '票': ['製品', '投票者ID', '候補ID', '日時'],
  '追加の案': ['日時', '製品', '投票者ID', '本文']
};

/** Rows written when 設定 / 候補 are created or completely empty. */
var SEED = {
  '設定': [
    ['ttp2', 'ThreadsToolsPro2 に欲しい機能', '2026-12-13T23:59:59+09:00', 3],
    ['test', 'テスト用', '2027-12-31T23:59:59+09:00', 3],
    ['test-closed', 'テスト用（締切済み）', '2026-01-01T00:00:00+09:00', 3]
  ],
  '候補': [
    ['ttp2', 'f01', '投稿の分析（閲覧数・いいね）', '', 1, true],
    ['ttp2', 'f02', '自分の投稿のコメントに自動返信', '', 2, true],
    ['ttp2', 'f03', '投稿を時間がたったら自動で削除', '', 3, true],
    ['ttp2', 'f04', '古い投稿をまとめて削除', '', 4, true],
    ['ttp2', 'f05', '昔の投稿を自動でリポスト', '', 5, true],
    ['ttp2', 'f06', '引用投稿の予約', '', 6, true],
    ['ttp2', 'f07', '投票つき投稿の予約', '', 7, true],
    ['ttp2', 'f08', 'トピックタグを付けて投稿', '', 8, true],
    ['ttp2', 'f09', '長文の添付・ネタバレ表示', '', 9, true],
    ['ttp2', 'f10', '返信できる人を絞って投稿', '', 10, true],
    ['ttp2', 'f11', 'メンションされたらお知らせ', '', 11, true],
    ['ttp2', 'f12', '投稿の失敗をメールでお知らせ', '', 12, true],
    ['ttp2', 'f13', 'AIで投稿文の案を作る', '', 13, true],
    ['ttp2', 'f14', '別アカウントへ投稿をまとめてコピー', '', 14, true],
    ['ttp2', 'f15', 'インスタのストーリーズにシェア', '', 15, true],
    ['test', 't01', 'テスト候補1', '', 1, true],
    ['test', 't02', 'テスト候補2', '', 2, true],
    ['test', 't03', 'テスト候補3', '', 3, true],
    ['test', 't04', 'テスト候補4', '', 4, true],
    ['test', 't05', 'テスト候補5', '', 5, true],
    ['test-closed', 'c01', '締切済みの候補1', '', 1, true],
    ['test-closed', 'c02', '締切済みの候補2', '', 2, true],
    ['test-closed', 'c03', '締切済みの候補3', '', 3, true]
  ]
};

var LOCK_WAIT_MS_ = 10000;

// ------------------------------------------------------------------ entry points

function doGet(e) {
  return respond_(function () { return handleGet_((e && e.parameter) || {}); });
}

function doPost(e) {
  return respond_(function () {
    var raw = e && e.postData && typeof e.postData.contents === 'string' ? e.postData.contents : null;
    if (raw === null) return err_('bad_request');
    var req;
    try { req = JSON.parse(raw); } catch (x) { return err_('bad_request'); }
    if (!req || typeof req !== 'object' || Array.isArray(req)) return err_('bad_request');
    if (req.action === 'vote') return postVote_(req);
    if (req.action === 'idea') return postIdea_(req);
    return err_('bad_action');
  });
}

// ------------------------------------------------------------------ handlers

function handleGet_(p) {
  if (p.action !== 'state') return err_('bad_action');
  var sh = ensureSheets_(ss_());
  var cfg = findConfig_(readBody_(sh[SHEETS_.settings]), p.product);
  if (!cfg) return err_('bad_product');
  var options = visibleOptions_(readBody_(sh[SHEETS_.options]), cfg.product);
  return buildState_(cfg, options, readBody_(sh[SHEETS_.votes]), p.voter, now_());
}

function postVote_(req) {
  var sh = ensureSheets_(ss_());
  return withLock_(function () {
    var now = now_();
    var cfg = findConfig_(readBody_(sh[SHEETS_.settings]), req.product);
    var options = cfg ? visibleOptions_(readBody_(sh[SHEETS_.options]), cfg.product) : [];
    var votesSheet = sh[SHEETS_.votes];
    var votes = readBody_(votesSheet);
    var plan = planVote_(cfg, options, votes, req, now);
    if (!plan.ok) return plan;
    if (plan.add) {
      votesSheet.appendRow(toSheetRow_(plan.add));
      votes.push(plan.add);
    }
    plan.remove.slice().sort(function (a, b) { return b - a; }).forEach(function (i) {
      votesSheet.deleteRow(i + 2);
      votes.splice(i, 1);
    });
    return buildState_(cfg, options, votes, req.voter, now);
  });
}

function postIdea_(req) {
  var sh = ensureSheets_(ss_());
  return withLock_(function () {
    var now = now_();
    var cfg = findConfig_(readBody_(sh[SHEETS_.settings]), req.product);
    var ideasSheet = sh[SHEETS_.ideas];
    var plan = planIdea_(cfg, cfg ? readBody_(ideasSheet) : [], req, now);
    if (!plan.ok) return plan;
    ideasSheet.appendRow(toSheetRow_(plan.row, [3])); // 本文 always stored as text
    return { ok: true };
  });
}

// ------------------------------------------------------------------ sheets

function ss_() { return SpreadsheetApp.getActiveSpreadsheet(); }

function now_() { return new Date(); }

/** Returns {name: Sheet}. Creates missing tabs; writes header (+SEED) only into a completely empty tab. */
function ensureSheets_(ss) {
  var names = [SHEETS_.settings, SHEETS_.options, SHEETS_.votes, SHEETS_.ideas];
  var out = {};
  var ready = true;
  names.forEach(function (n) {
    var s = ss.getSheetByName(n);
    if (!s || s.getLastRow() === 0) ready = false;
    out[n] = s;
  });
  if (ready) return out;
  withLock_(function () {
    names.forEach(function (n) {
      var s = ss.getSheetByName(n) || ss.insertSheet(n);
      if (s.getLastRow() === 0) initSheet_(s, n);
      out[n] = s;
    });
    removeEmptyDefaultSheet_(ss, names);
    ss.setSpreadsheetTimeZone('Asia/Tokyo');
  });
  return out;
}

function initSheet_(sheet, name) {
  var header = HEADERS_[name];
  sheet.getRange(1, 1, 1, header.length).setValues([header]).setFontWeight('bold');
  sheet.setFrozenRows(1);
  if (name === SHEETS_.settings) {
    // 締切 stays a plain string (no automatic date conversion)
    sheet.getRange(1, 3, sheet.getMaxRows(), 1).setNumberFormat('@');
  }
  var seed = SEED[name];
  if (seed && seed.length) sheet.getRange(2, 1, seed.length, seed[0].length).setValues(seed);
}

function removeEmptyDefaultSheet_(ss, keep) {
  ss.getSheets().forEach(function (s) {
    var n = s.getName();
    if (keep.indexOf(n) >= 0) return;
    if ((n === 'シート1' || n === 'Sheet1') && s.getLastRow() === 0) ss.deleteSheet(s);
  });
}

/** Body rows (without header), fixed width from HEADERS_. */
function readBody_(sheet) {
  var last = sheet.getLastRow();
  if (last < 2) return [];
  return sheet.getRange(2, 1, last - 1, HEADERS_[sheet.getName()].length).getValues();
}

// ------------------------------------------------------------------ plumbing

function withLock_(fn) {
  var lock = LockService.getScriptLock();
  try {
    lock.waitLock(LOCK_WAIT_MS_);
  } catch (x) {
    var busy = new Error('busy');
    busy.voteCode = 'busy';
    throw busy;
  }
  try {
    return fn();
  } finally {
    lock.releaseLock();
  }
}

function respond_(fn) {
  var out;
  try {
    out = fn();
  } catch (x) {
    if (x && x.voteCode) {
      out = err_(x.voteCode);
    } else {
      console.error(x && x.stack ? x.stack : String(x));
      out = err_('server_error');
    }
  }
  return ContentService.createTextOutput(JSON.stringify(out)).setMimeType(ContentService.MimeType.JSON);
}

/*
 * Version History
 * ver1.0 2026-12-06 新規: doGet(state)・doPost(vote / idea)・ensureSheets_（4 タブと SEED）・スクリプトロック・JSON 応答
 */
