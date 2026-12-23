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

// ---- TrackMan session report (PDF). lines = text lines of the report, top to bottom; meta = {name, date} if found ----
function nbSessionsFromReport(lines, fileName, meta) {
  meta = meta || {};
  const MON = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12 };
  const ftin = t => { const m = String(t).match(/^(-?)(\d+)'(?:(\d+(?:\.\d+)?)")?$/); return m ? (m[1] ? -1 : 1) * (+m[2] + (m[3] ? +m[3] / 12 : 0)) : null; };
  const FI = `-?\\d+'(?:\\d+(?:\\.\\d+)?")?`;
  const rowRe = new RegExp(`^#(\\d+)\\s+([\\d.]+)\\s+(\\d+)\\s+(\\d{1,2}):(\\d{2})\\s+(-?[\\d.]+)\\s+(-?[\\d.]+)\\s+(${FI})\\s+(${FI})\\s+(${FI})`);
  const typeRe = /^([A-Za-z][A-Za-z\- ]*?)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s/;
  const rows = [], types = []; let date = meta.date || null, name = meta.name || null;
  for (const raw of lines) { const l = raw.replace(/\s+/g, ' ').trim(); let m;
    if ((m = l.match(rowRe))) rows.push({ no: +m[1], velo: +m[2], spin: +m[3], axis: ((+m[4] % 12) * 30 + +m[5] * 0.5 + 180) % 360, ivb: +m[6], hb: +m[7], ext: ftin(m[8]), relz: ftin(m[9]), relx: ftin(m[10]) });
    else if ((m = l.match(typeRe))) types.push({ name: m[1].trim(), q: +m[2], v0: +m[3], v1: +m[4], s0: +m[6], s1: +m[7] });
    if (!date && (m = l.match(/(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* (\d{4})/i))) {
      date = `${m[3]}-${String(MON[m[2].toLowerCase()]).padStart(2, '0')}-${m[1].padStart(2, '0')}`;
      if (!name) { const n = l.slice(0, m.index).replace(/\b(Pitching practice|Batting practice|Bullpen|Practice|Scrimmage|Live|Game)\b.*$/i, '').trim(); if (n) name = n; } }
  }
  if (!rows.length) return { sessions: [], error: 'No pitch table was found in this PDF. It needs the TrackMan session report with the "Pitches in session" page.' };
  // The report marks pitch type with a colored dot only. Recover it from the "Stats by pitch type" table:
  // each type's count, velocity range and spin range.
  const tot = types.reduce((a, t) => a + t.q, 0);
  if (!types.length || tot !== rows.length) return { sessions: [], error: 'The pitch-type table on page 1 could not be matched to the pitches on page 2, so the fastballs cannot be picked out.' };
  const fits = (r, t) => r.velo >= t.v0 - 0.06 && r.velo <= t.v1 + 0.06 && r.spin >= t.s0 - 1.01 && r.spin <= t.s1 + 1.01;
  const left = types.map(t => t.q), pick = new Array(rows.length).fill(-1); let sol = null, nsol = 0;
  const order = rows.map((r, i) => i).sort((a, b) => types.filter(t => fits(rows[a], t)).length - types.filter(t => fits(rows[b], t)).length);
  (function go(k) { if (nsol > 1) return; if (k === order.length) { nsol++; if (!sol) sol = pick.slice(); return; }
    const i = order[k]; for (let t = 0; t < types.length; t++) if (left[t] && fits(rows[i], types[t])) { left[t]--; pick[i] = t; go(k + 1); left[t]++; pick[i] = -1; } })(0);
  if (!sol) return { sessions: [], error: 'The pitch types in this report could not be worked out from its tables.' };
  const key = n => NB_PT[n.toLowerCase().replace(/[^a-z0-9]/g, '')] || null;
  const fb = rows.map((r, i) => ({ r, t: key(types[sol[i]].name) })).filter(o => o.t);
  const cnt = t => fb.filter(o => o.t === t).length;
  const lhp = rows.reduce((a, r) => a + (r.relx || 0), 0) < 0, sg = lhp ? -1 : 1;
  const feat = o => [o.r.velo, o.r.ivb, o.r.hb * sg, o.r.spin, o.r.axis, o.r.ext, o.r.relz, o.r.relx == null ? null : o.r.relx * sg, null, null].map(x => x == null ? null : +x.toFixed(3));
  const prim = cnt('FF') || cnt('SI') ? (cnt('FF') >= cnt('SI') ? 'FF' : 'SI') : 'FC';
  const Pm = fb.filter(o => o.t === prim).map(feat), mean = i => Pm.reduce((a, f) => a + f[i], 0) / (Pm.length || 1);
  return { error: null, sessions: [{ pitcher: name || 'Unknown pitcher', date: date || '', file: fileName || '', lhp, total: rows.length, prim, src: 'report',
    typed: nsol > 1 ? 'ambiguous' : 'ok', fb: [mean(0), mean(1), mean(2)].map(x => +x.toFixed(3)), ff: fb.filter(o => o.t === 'FF').map(feat) }] };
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
  let havaa = hv.length ? hv.reduce((a, b) => a + b, 0) / hv.length : null, havaaSrc = 'measured';
  // no approach angle in the file (session report PDF): work it out from release height, extension, velocity and ride
  if (havaa == null && G.hfit) { const c = G.hfit; havaa = c[0] + c[1] * m.relz + c[2] * ext + c[3] * m.velo + c[4] * m.ivb; havaaSrc = 'estimated'; }
  const hz = havaa == null ? null : (havaa - G.hv_mu) / G.hv_sd;
  const ivbExp = G.ivb_a + G.ivb_b * arm, az = (m.ivb - ivbExp) / G.ivb_sd;
  const fdi = hz == null ? null : stuff * (1 + 0.15 * hz + 0.10 * az);
  const up = ok.filter(f => f[9] != null);
  return { n: ok.length, total: s.total, ...m, arm, armSrc, armSd, stuff, havaa, havaaSrc, hz, az, ivbExp, ride: m.ivb - ivbExp, fdi,
    hpts: hz == null ? null : stuff * 0.15 * hz, apts: stuff * 0.10 * az, up: up.length ? up.filter(f => f[9] >= 2.9).length / up.length : null,
    armSwing: armSd ? stuff * 0.10 * (G.ivb_b * armSd / G.ivb_sd) : 0 };
}
if (typeof module !== 'undefined') module.exports = { nbParseCsv, nbSessions, nbSessionsFromReport, nbGrade, nbPredict };
