/*
 * In-memory stubs of the Google services used by gas/vote (evaluated INSIDE the vm context,
 * so every object/array/date lives in the same realm as the code under test).
 *
 * Sheets behaviour mimicked on write (setValues / appendRow):
 *  - a string starting with ' is stored as text without the apostrophe
 *  - a string starting with = + - @ (after optional whitespace) is stored as a "formula"
 *    marker { __formula: '...' } so tests can detect an unescaped write
 */
var __lock = { waits: 0, releases: 0, held: false, failNext: false };

var __ss = (function () {
  function parseCell(v) {
    if (typeof v === 'string') {
      if (v.charAt(0) === "'") return v.slice(1);
      if (/^\s*[=+\-@]/.test(v)) return { __formula: v };
    }
    return v;
  }

  function Range(sheet, r, c, nr, nc) {
    this.sheet = sheet; this.r = r; this.c = c; this.nr = nr; this.nc = nc;
  }
  Range.prototype.getValues = function () {
    var out = [];
    for (var i = 0; i < this.nr; i++) {
      var src = this.sheet._data[this.r - 1 + i] || [];
      var row = [];
      for (var j = 0; j < this.nc; j++) {
        var v = src[this.c - 1 + j];
        row.push(v === undefined || v === null ? '' : v);
      }
      out.push(row);
    }
    return out;
  };
  Range.prototype.setValues = function (vals) {
    if (vals.length !== this.nr) throw new Error('row count mismatch');
    for (var i = 0; i < this.nr; i++) {
      if (vals[i].length !== this.nc) throw new Error('column count mismatch');
      var idx = this.r - 1 + i;
      while (this.sheet._data.length <= idx) this.sheet._data.push([]);
      for (var j = 0; j < this.nc; j++) this.sheet._data[idx][this.c - 1 + j] = parseCell(vals[i][j]);
    }
    return this;
  };
  Range.prototype.setNumberFormat = function (f) { this.sheet._formats.push([this.c, f]); return this; };
  Range.prototype.setFontWeight = function () { return this; };

  function Sheet(name) { this._name = name; this._data = []; this._formats = []; }
  Sheet.prototype.getName = function () { return this._name; };
  Sheet.prototype.getLastRow = function () { return this._data.length; };
  Sheet.prototype.getLastColumn = function () {
    return this._data.reduce(function (m, r) { return Math.max(m, r.length); }, 0);
  };
  Sheet.prototype.getMaxRows = function () { return 1000; };
  Sheet.prototype.getRange = function (r, c, nr, nc) { return new Range(this, r, c, nr || 1, nc || 1); };
  Sheet.prototype.appendRow = function (row) { this._data.push(row.map(parseCell)); return this; };
  Sheet.prototype.deleteRow = function (i) { this._data.splice(i - 1, 1); return this; };
  Sheet.prototype.setFrozenRows = function () { return this; };
  Sheet.prototype._dump = function () { return this._data; };

  function Spreadsheet() { this._sheets = [new Sheet('シート1')]; this._tz = 'America/Los_Angeles'; }
  Spreadsheet.prototype.getSheetByName = function (n) {
    for (var i = 0; i < this._sheets.length; i++) if (this._sheets[i]._name === n) return this._sheets[i];
    return null;
  };
  Spreadsheet.prototype.getSheets = function () { return this._sheets.slice(); };
  Spreadsheet.prototype.insertSheet = function (n) {
    if (this.getSheetByName(n)) throw new Error('exists: ' + n);
    var s = new Sheet(n); this._sheets.push(s); return s;
  };
  Spreadsheet.prototype.deleteSheet = function (s) {
    if (this._sheets.length === 1) throw new Error('cannot delete the only sheet');
    this._sheets = this._sheets.filter(function (x) { return x !== s; });
  };
  Spreadsheet.prototype.setSpreadsheetTimeZone = function (tz) { this._tz = tz; };
  Spreadsheet.prototype.getSpreadsheetTimeZone = function () { return this._tz; };
  return new Spreadsheet();
})();

var SpreadsheetApp = { getActiveSpreadsheet: function () { return __ss; } };

var LockService = {
  getScriptLock: function () {
    return {
      waitLock: function () {
        if (__lock.failNext) { __lock.failNext = false; throw new Error('Lock timeout'); }
        __lock.waits++; __lock.held = true;
      },
      releaseLock: function () { __lock.releases++; __lock.held = false; }
    };
  }
};

var ContentService = {
  MimeType: { JSON: 'application/json' },
  createTextOutput: function (s) {
    return {
      _c: s, _m: null,
      setMimeType: function (m) { this._m = m; return this; },
      getContent: function () { return this._c; },
      getMimeType: function () { return this._m; }
    };
  }
};

/*
 * Version History
 * ver1.0 2026-12-06 新規: SpreadsheetApp / LockService / ContentService のインメモリ版（数式セルを検出できる）
 */
