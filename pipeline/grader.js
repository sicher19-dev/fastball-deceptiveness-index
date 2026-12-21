// Pen-file grader. Runs the No Brand fastball Stuff+ trees in the browser and applies the FDI formula.
// G = grader_<season>.json (+ armfit). Used by the page and by test_grader.mjs.
const NB_PT = { fastball: 'FF', fourseamfastball: 'FF', fourseam: 'FF', '4seam': 'FF', ff: 'FF', fourseamer: 'FF',
  sinker: 'SI', twoseamfastball: 'SI', twoseam: 'SI', '2seam': 'SI', si: 'SI', cutter: 'FC', fc: 'FC' };
const nbNum = v => { if (v == null) return null; const s = String(v).trim(); if (s === '') return null; const n = Number(s); return Number.isFinite(n) ? n : null; };

function nbParseCsv(text) {
  text = text.replace(/^\uFEFF/, '');
  const rows = []; let row = [], cur = '', q = false;
  for (let i = 0; i < text.length; i++) { const c = text[i];
    if (q) { if (c === '"') { if (text[i + 1] === '"') { cur += '"'; i++; } else q = false; } else cur += c; }
    else if (c === '"') q = true;
    else if (c === ',') { row.push(cur); cur = ''; }
    else if (c === '\n' || c === '\r') { if (c === '\r' && text[i + 1] === '\n') i++; row.push(cur); cur = ''; if (row.length > 1 || row[0] !== '') rows.push(row); row = []; }
    else cur += c; }
  if (cur !== '' || row.length) { row.push(cur); rows.push(row); }
  if (!rows.length) return [];
  const head = rows[0].map(h => h.trim());
  return rows.slice(1).map(r => Object.fromEntries(head.map((h, i) => [h, r[i]])));
}

// CSV rows -> one stored session per pitcher and date. Keeps only what the grade needs.
function nbSessions(rows, fileName) {
  const need = ['RelSpeed', 'InducedVertBreak', 'HorzBreak', 'RelHeight', 'RelSide'];
  if (!rows.length) return { sessions: [], error: 'The file has no rows.' };
  const miss = need.filter(k => !(k in rows[0]));
  if (miss.length) return { sessions: [], error: 'This does not look like a TrackMan pitch file. Missing columns: ' + miss.join(', ') + '.' };
  const by = {};
  for (const r of rows) {
    if (nbNum(r.RelSpeed) == null) continue;
    const name = (r.Pitcher || 'Unknown pitcher').trim().replace(/^(.+?),\s*(.+)$/, '$2 $1');
    const date = nbDate(r.Date) || '';
    (by[name + '|' + date] = by[name + '|' + date] || { pitcher: name, date, file: fileName || '', raw: [] }).raw.push(r);
  }
  const out = [];
  for (const s of Object.values(by)) {
    const type = r => { const t = x => NB_PT[String(x || '').toLowerCase().replace(/[^a-z0-9]/g, '')];
      return t(r.TaggedPitchType) || t(r.AutoPitchType) || null; };
    const fb = s.raw.map(r => ({ r, t: type(r) })).filter(o => o.t);
    const cnt = t => fb.filter(o => o.t === t).length;
    const thr = String(s.raw.find(r => r.PitcherThrows)?.PitcherThrows || '').trim().toUpperCase()[0];
    const side = fb.reduce((a, o) => a + (nbNum(o.r.RelSide) || 0), 0);
    const lhp = thr === 'L' ? true : thr === 'R' ? false : side < 0;         // TrackMan: RHP releases on the positive side
    const sg = lhp ? -1 : 1;
    const feat = o => { const r = o.r, v = k => nbNum(r[k]);
      return [v('RelSpeed'), v('InducedVertBreak'), v('HorzBreak') == null ? null : v('HorzBreak') * sg, v('SpinRate'), v('SpinAxis'),
        v('Extension'), v('RelHeight'), v('RelSide') == null ? null : v('RelSide') * sg, v('VertApprAngle'), v('PlateLocHeight')].map(x => x == null ? null : +x.toFixed(3)); };
    const prim = cnt('FF') || cnt('SI') ? (cnt('FF') >= cnt('SI') ? 'FF' : 'SI') : 'FC';
    const P = fb.filter(o => o.t === prim).map(feat).filter(f => f[0] != null && f[1] != null && f[2] != null);
    const mean = i => P.reduce((a, f) => a + f[i], 0) / (P.length || 1);
    out.push({ pitcher: s.pitcher, date: s.date, file: s.file, lhp, total: s.raw.length, prim,
      fb: [mean(0), mean(1), mean(2)].map(x => +x.toFixed(3)), ff: fb.filter(o => o.t === 'FF').map(feat) });
  }
  return { sessions: out, error: out.length ? null : 'No pitches with a velocity reading were found.' };
}
function nbDate(s) {
  if (!s) return null; s = String(s).trim(); let m;
  if ((m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})/))) return `${m[1]}-${m[2].padStart(2, '0')}-${m[3].padStart(2, '0')}`;
  if ((m = s.match(/^(\d{1,2})\/(\d{1,2})\/(\d{2,4})/))) return `${m[3].length === 2 ? '20' + m[3] : m[3]}-${m[1].padStart(2, '0')}-${m[2].padStart(2, '0')}`;
  return null;
}

function nbPredict(G, x) { let s = 0;
  for (const T of G.trees) { let i = 0; if (!T.f.length) { s += T.v[0]; continue; }
    while (i >= 0) i = x[T.f[i]] <= T.t[i] ? T.l[i] : T.r[i];
    s += T.v[-i - 1]; }
  return s; }

// session + settings {arm, height} -> grade. arm and height are optional.
function nbGrade(G, s, set) {
  set = set || {};
  const wrap = a => ((a + 180) % 360 + 360) % 360 - 180;
  const ok = s.ff.filter(f => [0, 1, 2, 6, 7].every(i => f[i] != null));
  if (!ok.length) return { n: 0, error: 'No four-seam fastballs in this session.' };
  const avg = (arr, i) => { const v = arr.map(f => f[i]).filter(x => x != null); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; };
  const m = { velo: avg(ok, 0), ivb: avg(ok, 1), hb: avg(ok, 2), spin: avg(ok, 3), axis: avg(ok, 4), ext: avg(ok, 5), relz: avg(ok, 6), relx: avg(ok, 7), vaa: avg(ok, 8), pz: avg(ok, 9) };
  // arm angle: typed in, or estimated from the release point
  const ext = m.ext == null ? 6.4 : m.ext; let arm, armSrc, armSd = 0;
  if (set.arm != null) { arm = set.arm; armSrc = 'entered'; }
  else if (set.height != null) { const b = G.armfit.h.b; arm = b[0] + b[1] * m.relz + b[2] * Math.abs(m.relx) + b[3] * ext + b[4] * set.height; armSrc = 'estimated'; armSd = G.armfit.h.sd; }
  else { const b = G.armfit.noh.b; arm = b[0] + b[1] * m.relz + b[2] * Math.abs(m.relx) + b[3] * ext; armSrc = 'estimated'; armSd = G.armfit.noh.sd; }
  arm = Math.max(-20, Math.min(80, arm));
  // Stuff+: same features as the season model; no hitter in a pen, so average the two matchups
  const F = G.feats, ix = Object.fromEntries(F.map((k, i) => [k, i])); let tot = 0;
  for (const f of ok) {
    const spin = f[3] == null ? (m.spin == null ? 2300 : m.spin) : f[3];
    const inferred = ((180 + Math.atan2(f[2] * (s.lhp ? -1 : 1), f[1]) * 180 / Math.PI) % 360 + 360) % 360;   // 180 = pure backspin
    const axis = f[4] == null ? inferred : f[4], dev = wrap(axis - inferred);
    const x = new Array(F.length).fill(0);
    x[ix.velo] = f[0]; x[ix.ivb] = f[1]; x[ix.hb] = f[2]; x[ix.spin] = spin; x[ix.spin_ax] = s.lhp ? 360 - axis : axis; x[ix.ssw] = s.lhp ? dev : -dev;
    x[ix.velo_diff] = f[0] - s.fb[0]; x[ix.ivb_diff] = f[1] - s.fb[1]; x[ix.hb_diff] = f[2] - s.fb[2];
    x[ix.ext] = f[5] == null ? ext : f[5]; x[ix.rel_z] = f[6]; x[ix.rel_x] = f[7]; x[ix.arm_angle] = arm; x[ix.is_lhp] = s.lhp ? 1 : 0;
    x[ix.same_hand] = 0; const a = nbPredict(G, x); x[ix.same_hand] = 1; tot += (a + nbPredict(G, x)) / 2;
  }
  const stuff = 100 + 10 * (G.mu - tot / ok.length) / G.sd;
  // HAVAA: approach angle against the league average at the same height
  const hv = ok.filter(f => f[8] != null && f[9] != null).map(f => f[8] - G.vaa[Math.max(0.8, Math.min(4.6, f[9])).toFixed(1)]);
  const havaa = hv.length ? hv.reduce((a, b) => a + b, 0) / hv.length : null;
  const hz = havaa == null ? null : (havaa - G.hv_mu) / G.hv_sd;
  const ivbExp = G.ivb_a + G.ivb_b * arm, az = (m.ivb - ivbExp) / G.ivb_sd;
  const fdi = hz == null ? null : stuff * (1 + 0.15 * hz + 0.10 * az);
  const up = ok.filter(f => f[9] != null);
  return { n: ok.length, total: s.total, ...m, arm, armSrc, armSd, stuff, havaa, hz, az, ivbExp, ride: m.ivb - ivbExp, fdi,
    hpts: hz == null ? null : stuff * 0.15 * hz, apts: stuff * 0.10 * az, up: up.length ? up.filter(f => f[9] >= 2.9).length / up.length : null,
    armSwing: armSd ? stuff * 0.10 * (G.ivb_b * armSd / G.ivb_sd) : 0 };
}
if (typeof module !== 'undefined') module.exports = { nbParseCsv, nbSessions, nbGrade, nbPredict };
