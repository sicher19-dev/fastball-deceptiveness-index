// Checks the browser grader against the Python model: season four-seamers written out as a TrackMan-style file.
import fs from 'node:fs'; import { createRequire } from 'node:module';
const { nbParseCsv, nbSessions, nbGrade } = createRequire(import.meta.url)('./grader.js');
const G = JSON.parse(fs.readFileSync('test/G.json')), E = JSON.parse(fs.readFileSync('test/expected.json'));
for (const [id, e] of Object.entries(E)) {
  const { sessions, error } = nbSessions(nbParseCsv(fs.readFileSync(`test/${id}.csv`, 'utf8')), id + '.csv');
  if (error) { console.log(error); continue; }
  const s = sessions[0], a = nbGrade(G, s, { arm: e.arm }), b = nbGrade(G, s, { height: e.h }), c = nbGrade(G, s, {});
  console.log(e.name.padEnd(18), `n=${a.n} lhp=${s.lhp}`, `| Stuff+ py ${e.stuff.toFixed(2)} js ${a.stuff.toFixed(2)}`, `| HAVAA py ${e.havaa.toFixed(3)} js ${a.havaa.toFixed(3)}`,
    `| FDI py ${e.fdi.toFixed(2)} js ${a.fdi.toFixed(2)}`, `| est arm w/ height ${b.arm.toFixed(1)} (true ${e.arm.toFixed(1)}) FDI ${b.fdi.toFixed(1)}`, `| no height ${c.arm.toFixed(1)} FDI ${c.fdi.toFixed(1)} ±${c.armSwing.toFixed(1)}`);
}
