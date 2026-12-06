/*
 * 機能投票 — pure logic (no Google services). Tested by tests/vote.test.js with node:vm.
 * Rows passed in are sheet rows WITHOUT the header (index i = sheet row i + 2).
 *   設定:     [製品, 題名, 締切, 1人の票数]
 *   候補:     [製品, ID, 機能名, 補足, 並び順, 表示]
 *   票:       [製品, 投票者ID, 候補ID, 日時]
 *   追加の案: [日時, 製品, 投票者ID, 本文]
 */

var VOTER_RE_ = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
var IDEA_MAX_CHARS_ = 200;
var IDEA_DAILY_CAP_ = 5;
var DEFAULT_MAX_VOTES_ = 3;

function err_(code) { return { ok: false, error: code }; }

function isValidVoter_(v) { return typeof v === 'string' && VOTER_RE_.test(v); }

/** Prefix ' so Sheets never parses user text as a formula (= + - @, also after whitespace) and keeps a leading '. */
function escapeFormula_(v) {
  if (typeof v !== 'string') return v;
  if (/^\s*[=+\-@]/.test(v) || v.charAt(0) === "'") return "'" + v;
  return v;
}

/** Row ready for appendRow: strings escaped; columns in textCols always forced to text (no number/date/formula parsing). */
function toSheetRow_(row, textCols) {
  return row.map(function (v, i) {
    if (typeof v !== 'string') return v;
    if (textCols && textCols.indexOf(i) >= 0) return "'" + v;
    return escapeFormula_(v);
  });
}

function isDate_(v) { return Object.prototype.toString.call(v) === '[object Date]' && !isNaN(v.getTime()); }

function toDate_(v) {
  if (isDate_(v)) return v;
  if (typeof v === 'string' && v) { var d = new Date(v); return isNaN(d.getTime()) ? null : d; }
  return null;
}

function toBool_(v) { return v === true || String(v).trim().toUpperCase() === 'TRUE'; }

function cellStr_(v) { return v === null || v === undefined ? '' : String(v).trim(); }

function pad2_(n) { return (n < 10 ? '0' : '') + n; }

/** Date -> 'YYYY-MM-DDTHH:mm:ss+09:00' (independent of the host time zone). */
function toJstIso_(d) {
  var j = new Date(d.getTime() + 9 * 3600 * 1000);
  return j.getUTCFullYear() + '-' + pad2_(j.getUTCMonth() + 1) + '-' + pad2_(j.getUTCDate()) +
    'T' + pad2_(j.getUTCHours()) + ':' + pad2_(j.getUTCMinutes()) + ':' + pad2_(j.getUTCSeconds()) + '+09:00';
}

function jstDayKey_(d) { return toJstIso_(d).slice(0, 10); }

function deadlineString_(v) {
  if (isDate_(v)) return toJstIso_(v);
  var s = cellStr_(v);
  return s.charAt(0) === "'" ? s.slice(1) : s;
}

/** Closed once now is past the deadline. An unreadable deadline counts as closed (fail safe). */
function isClosed_(deadline, now) {
  var t = Date.parse(deadline);
  if (isNaN(t)) return true;
  return now.getTime() > t;
}

function findConfig_(settingsRows, product) {
  if (typeof product !== 'string' || !product) return null;
  for (var i = 0; i < settingsRows.length; i++) {
    var r = settingsRows[i];
    if (cellStr_(r[0]) !== product) continue;
    var max = parseInt(r[3], 10);
    return {
      product: product,
      title: cellStr_(r[1]),
      deadline: deadlineString_(r[2]),
      maxVotes: max > 0 ? max : DEFAULT_MAX_VOTES_
    };
  }
  return null;
}

/** Options of a product with 表示=TRUE, sorted by 並び順 (blank last, then sheet order). */
function visibleOptions_(optionRows, product) {
  var list = [];
  var seen = {};
  for (var i = 0; i < optionRows.length; i++) {
    var r = optionRows[i];
    if (cellStr_(r[0]) !== product) continue;
    var id = cellStr_(r[1]);
    if (!id || seen[id] || !toBool_(r[5])) continue;
    seen[id] = true;
    var order = (r[4] === '' || r[4] === null || r[4] === undefined) ? NaN : Number(r[4]);
    list.push({ id: id, title: cellStr_(r[2]), note: cellStr_(r[3]), order: isFinite(order) ? order : Infinity, idx: i });
  }
  list.sort(function (a, b) {
    if (a.order !== b.order) return a.order < b.order ? -1 : 1;
    return a.idx - b.idx;
  });
  return list.map(function (o) { return { id: o.id, title: o.title, note: o.note }; });
}

function idSet_(options) {
  var s = {};
  options.forEach(function (o) { s[o.id] = true; });
  return s;
}

/** Response for state / vote. Counts unique (voter, option) pairs on visible options only. */
function buildState_(cfg, options, voteRows, voter, now) {
  var visible = idSet_(options);
  var me = isValidVoter_(voter) ? voter.toLowerCase() : null;
  var seen = {};
  var counts = {};
  var mineSet = {};
  voteRows.forEach(function (r) {
    if (cellStr_(r[0]) !== cfg.product) return;
    var v = cellStr_(r[1]).toLowerCase();
    var o = cellStr_(r[2]);
    if (!visible[o]) return;
    var key = v + '|' + o;
    if (seen[key]) return;
    seen[key] = true;
    counts[o] = (counts[o] || 0) + 1;
    if (me && v === me) mineSet[o] = true;
  });
  return {
    ok: true,
    product: cfg.product,
    title: cfg.title,
    deadline: cfg.deadline,
    closed: isClosed_(cfg.deadline, now),
    maxVotes: cfg.maxVotes,
    options: options.map(function (o) { return { id: o.id, title: o.title, note: o.note, count: counts[o.id] || 0 }; }),
    mine: options.filter(function (o) { return mineSet[o.id]; }).map(function (o) { return o.id; })
  };
}

/**
 * Decide what a vote request changes.
 * -> {ok:false,error} | {ok:true, add: row|null, remove: [rowIndex...]}
 */
function planVote_(cfg, options, voteRows, req, now) {
  if (!cfg) return err_('bad_product');
  if (!isValidVoter_(req.voter)) return err_('bad_voter');
  if (typeof req.on !== 'boolean') return err_('bad_request');
  if (isClosed_(cfg.deadline, now)) return err_('closed');
  var visible = idSet_(options);
  var optionId = typeof req.option === 'string' ? req.option : '';
  if (!optionId || !visible[optionId]) return err_('bad_option');
  var voter = req.voter.toLowerCase();
  var match = [];
  var myVisible = {};
  voteRows.forEach(function (r, i) {
    if (cellStr_(r[0]) !== cfg.product || cellStr_(r[1]).toLowerCase() !== voter) return;
    var o = cellStr_(r[2]);
    if (o === optionId) match.push(i);
    if (visible[o]) myVisible[o] = true;
  });
  if (!req.on) return { ok: true, add: null, remove: match };
  if (match.length) return { ok: true, add: null, remove: [] };
  if (Object.keys(myVisible).length >= cfg.maxVotes) return err_('limit');
  return { ok: true, add: [cfg.product, voter, optionId, now], remove: [] };
}

/** Decide whether an idea can be stored. -> {ok:false,error} | {ok:true, row} */
function planIdea_(cfg, ideaRows, req, now) {
  if (!cfg) return err_('bad_product');
  if (!isValidVoter_(req.voter)) return err_('bad_voter');
  if (isClosed_(cfg.deadline, now)) return err_('closed');
  if (typeof req.text !== 'string') return err_('bad_text');
  var text = req.text.trim();
  var len = Array.from(text).length;
  if (len < 1 || len > IDEA_MAX_CHARS_) return err_('bad_text');
  var voter = req.voter.toLowerCase();
  var today = jstDayKey_(now);
  var n = 0;
  ideaRows.forEach(function (r) {
    if (cellStr_(r[2]).toLowerCase() !== voter) return;
    var d = toDate_(r[0]);
    if (d && jstDayKey_(d) === today) n++;
  });
  if (n >= IDEA_DAILY_CAP_) return err_('too_many_ideas');
  return { ok: true, row: [now, cfg.product, voter, text] };
}

/*
 * Version History
 * ver1.0 2026-12-06 新規: 投票者 ID（UUID v4）・締切・候補の表示と並び・票の数え方・4 票目の拒否・冪等・追加の案（1〜200 字・1 日 5 件）・数式エスケープ
 */
