// Golden values for the page: node checks/check_app.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const read = p => readFileSync(new URL('../web/' + p, import.meta.url), 'utf8');
const box = { window: {} };
vm.createContext(box);
vm.runInContext(read('data.js') + 'var DATA = window.DATA;' + read('calc.js'), box);
const { DATA, Calc } = box;
const { r1 } = Calc;
let count = 0;
const eq = (got, want, what) => { count++; assert.deepEqual(got, want, what); };
const near = (got, want, what) => { count++; assert.ok(Math.abs(got - want) <= 0.05 + 1e-9, `${what}: ${got} vs ${want}`); };
const plain = x => JSON.parse(JSON.stringify(x)); // arrays from the vm context have other prototypes

// equipment, sex, lift, best, plan, ladder, range, [per1000, head], extra
const GOLD = [
  ['Raw', 'M', 'Squat', 200, 195, [5.0, 7.3, 8.9, 10.5, 12.1, 13.5], [9.8, 11.2], [10.5, 10], { pct: 97.5 }],
  ['Raw', 'F', 'Bench', 60, 60, [1.5, 2.8, 6.8, 12.9, 18.0, 21.3], [11.7, 14.3], [12.9, 13], {}],
  ['Raw', 'F', 'Squat', 120, 115, [3.5, 5.0, 6.9, 9.5, 12.5, 15.3], [8.7, 10.3], [9.5, 9], {}],
  ['Single-ply', 'M', 'Bench', 200, 190, [11.3, 17.3, 21.8, 27.3, 33.9, 40.6], [24.6, 29.4], null, { line: 0.93, kg: 185 }],
  ['Single-ply', 'F', 'Squat', 150, 142.5, [12.2, 17.5, 22.2, 28.3, 35.4, 42.3], [25.4, 31.3], null, { line: 0.94, kg: 140 }],
  ['Single-ply', 'M', 'Deadlift', 250, 245, [5.6, 9.6, 12.0, 14.6, 17.1, 19.4], [12.3, 17.3], null, { line: null, kg: null }],
];
for (const [e, sex, lift, best, plan, rungs, range, head, extra] of GOLD) {
  const s = Calc.stratum(e, sex, lift), name = [e, sex, lift, best, plan].join(' '), a = Calc.answer(s, best, plan);
  eq(a.kind, 'ok', name);
  eq(plain(Calc.ladder(s, best, plan).map(x => x.per1000)), rungs, name + ' ladder');
  near(a.lo, range[0], name + ' lo');
  near(a.hi, range[1], name + ' hi');
  if (head !== null) eq([a.per1000, a.head], head, name + ' per1000 and head');
  if ('pct' in extra) eq(a.pct, extra.pct, name + ' pct');
  if ('line' in extra) { eq(s.line.value, extra.line, name + ' line'); eq(Calc.lineKg(s, best), extra.kg, name + ' line kg'); }
}
// ladder kg column, [half, all] for -10, -5, -2.5 (lower) and +2.5, +5 (higher)
const KG = [
  ['Raw', 'M', 'Squat', 200, 195, [[4, 7], [2, 4], [1, 2], [1, 2], [2, 4]]],
  ['Raw', 'F', 'Bench', 60, 60, [[4, 8], [2, 4], [1, 2], [1, 2], [2, 5]]],
  ['Raw', 'F', 'Squat', 120, 115, [[4, 7], [2, 4], [1, 2], [1, 2], [2, 4]]],
  ['Single-ply', 'M', 'Bench', 200, 190, [[4, 7], [2, 4], [1, 2], [1, 2], [2, 4]]],
  ['Single-ply', 'F', 'Squat', 150, 142.5, [[4, 7], [2, 4], [1, 2], [1, 2], [2, 4]]],
];
for (const [e, sex, lift, best, plan, want] of KG) {
  const rows = plain(Calc.ladder(Calc.stratum(e, sex, lift), best, plan).filter(x => x.offset !== 0));
  eq(rows.map(x => x.final.slice(0, 2)), want, [e, sex, lift, 'kg'].join(' '));
  eq(rows.map(x => x.final[2]), [-1, -1, -1, 1, 1], [e, sex, lift, 'kg sign'].join(' '));
}
eq(Calc.gainKg(Calc.stratum('Raw', 'F', 'Bench'), 50, 50, 51), null, 'no gain number on an unsupported cell');

eq(Calc.answer(Calc.stratum('Raw', 'M', 'Squat'), 200, 150).kind, 'low', 'below 80%');
const fb = Calc.stratum('Raw', 'F', 'Bench');
eq(Calc.answer(fb, 50, 51).kind, 'step', 'not a 2.5 step');
eq(Calc.at(fb, 1.02, 'p'), null, 'unsupported cell');
eq(plain(Calc.answer(fb, 125, 127.5)), { kind: 'gap', pct: 102 }, 'gap at 102%');
eq(Calc.answer(fb, 19, 20).kind, 'best', 'best too small');
eq(Calc.answer(fb, 601, 600).kind, 'best', 'best too large');
eq(Calc.answer(fb, 100, 112.5).kind, 'high', 'above 110%');

// numbers written into the fixed text, recomputed from the same data and matched against the page
const page = read('index.html') + read('app.js');
const says = s => { count++; assert.ok(page.includes(s), 'page does not say: ' + s); };
const raw = DATA.holdout.bands.filter(b => b.equipment === 'Raw');
const pooled = from => {
  const x = raw.filter(b => b.r_from === from);
  return r1(1000 * x.reduce((a, b) => a + b.n * b.bomb_rate, 0) / x.reduce((a, b) => a + b.n, 0)).toFixed(1);
};
says(`three misses ${pooled(0.9)} times per 1,000. At 100–105% it was ${pooled(1)} times`);
says(`${pooled(0.85)} per 1,000 at 85–90%, against ${pooled(0.9)} at 90–95%`);
const ratios = raw.filter(b => b.r_from === 1).map(h => h.bomb_rate / raw.find(l => l.r_from === 0.9 && l.sex === h.sex && l.lift === h.lift).bomb_rate);
eq(ratios.length, 6, 'six raw groups');
says(`was ${r1(Math.min(...ratios)).toFixed(1)} to ${r1(Math.max(...ratios)).toFixed(1)} times the rate`);
const sum = k => DATA.rescue.reduce((a, x) => a + x[k], 0).toLocaleString('en-US');
says(`${sum('n_repeat')} lifts stayed at the same weight and ${sum('n_increase')} went up`);
const gaps = DATA.rescue.map(x => -100 * x.risk_diff);
says(`the gap was ${r1(Math.min(...gaps)).toFixed(1)} to ${r1(Math.max(...gaps)).toFixed(1)} percentage points`);
says(`about ${r1(100 * DATA.meta.verdict.H3.gain_per_5pt).toFixed(1)}% of the lifter's best higher`);
says(`In ${DATA.holdout.within_day.holdout.n.toLocaleString('en-US')} raw entries`);
says(`the same ${DATA.meta.holdout.lift_rows.toLocaleString('en-US')} raw lifts`);
says(`A score of ${DATA.holdout.metrics.find(m => m.model === 'M').auc.toFixed(2)} is useful`);
const span = v => `${Math.round(100 * Math.min(...v))}–${Math.round(100 * Math.max(...v))}%`;
says(`do get a line, at ${span(DATA.curves.strata.map(s => s.line.value).filter(v => v !== null))} of best`);

// "only half of the gain is real": Calc.upper is the rule checks/check_results.py uses
const half = e => DATA.curves.strata.filter(s => s.equipment === e).map(s => Calc.upper(s, 0.5)).filter(v => v !== null);
const rawHalf = half('Raw');
eq(rawHalf.length, 3, 'three raw groups get a line at half gain');
says(`a line shows up at ${span(rawHalf)} for three of the six raw groups`);
const sp = DATA.curves.strata.filter(s => s.equipment === 'Single-ply' && s.line.value !== null).map(s => Calc.upper(s, 0.5));
says(`the line sits lower, at ${span(sp)}`);

// "if none of the gain is real"
const rawNone = DATA.curves.strata.filter(s => s.equipment === 'Raw').map(s => Calc.upper(s, 0)).filter(v => v !== null);
eq(rawNone.length, 6, 'six raw groups get a line at zero gain');
says(`all six get a line, at ${span(rawNone)}`);
const pct = v => Math.round(100 * v);
const [n1, n2] = ['N1', 'N2'].map(k => pct(DATA.meta.controls[k].ratio));
says(`showed links ${n1}% and ${n2}% the size`);
// bench shirts at 95-100% of best, same computation as by_band in check_results.py
const shirt = ['F', 'M'].map(sex => {
  const s = Calc.stratum('Single-ply', sex, 'Bench');
  const c = s.grid.filter(x => x.support && x.r >= 0.95 - 1e-9 && x.r < 1 - 1e-9);
  const model = 1000 * c.reduce((a, x) => a + x.n_train * x.p, 0) / c.reduce((a, x) => a + x.n_train, 0);
  const obs = DATA.holdout.bands.find(b => b.equipment === 'Single-ply' && b.sex === sex && b.lift === 'Bench' && b.r_from === 0.95);
  return { model: Math.round(model), obs: Math.round(1000 * obs.bomb_rate) };
});
says(`model expects ${shirt[0].model} (women) and ${shirt[1].model} (men) per 1,000, and ${shirt[0].obs} and ${shirt[1].obs} happened`);
const times = ['F', 'M'].flatMap(sex => ['Squat', 'Bench'].map(lift => {
  const at = side => DATA.holdout.line_split.find(x => x.sex === sex && x.lift === lift && x.side === side).bomb_rate;
  return at('above_line') / at('at_or_below_line');
}));
eq([Math.round(Math.min(...times)), Math.round(Math.max(...times))], [2, 4], 'line split ratio');
says('about two to four times as often');

// verdict under the dots: total-only line at best 200 [kg, % of best, per 1,000], screen design section 10
for (const [sex, lift, want] of [['M', 'Squat', [182.5, 92, 4.2]], ['M', 'Bench', [182.5, 92, 2.9]], ['M', 'Deadlift', [185, 93, 3.1]],
  ['F', 'Squat', [180, 91, 4.1]], ['F', 'Bench', [185, 93, 3.4]], ['F', 'Deadlift', [190, 95, 3.2]]]) {
  const s = Calc.stratum('Raw', sex, lift), u = Calc.upper(s, 0), k = Calc.kgDown(u, 200);
  eq([k, Math.round(100 * u), r1(Calc.at(s, k / 200, 'p'))], want, ['total-only line', sex, lift].join(' '));
  const cells = s.grid.filter(x => x.support);
  const spread = 1000 * (Math.max(...cells.filter(x => x.r <= u + 1e-9).map(x => x.p)) - Math.min(...cells.map(x => x.p)));
  eq(spread <= 2.5, true, ['within 2.5 up to the line', sex, lift, spread.toFixed(2)].join(' '));
}
says('within 2.5 in 1,000');

// later / heaviest / upper goldens (screen design section 10)
const st = (e, sex, lift) => Calc.stratum(e, sex, lift);
const later = (e, sex, lift, r) => { const l = Calc.later(st(e, sex, lift), r); return l && [Math.round(100 * l.from), Math.round(100 * l.to), r1(l.seen), r1(l.lo), r1(l.hi), r1(l.model)]; };
eq(plain(later('Raw', 'M', 'Squat', 0.975)), [95, 100, 8.2, 6.2, 10, 9.6], 'later M squat');
eq(plain(later('Raw', 'F', 'Bench', 1)), [100, 105, 11.9, 8.7, 14.8, 14.3], 'later F bench');
eq(plain(later('Raw', 'M', 'Deadlift', 0.975).slice(2)), [7.5, 5.9, 9.3, 7.1], 'later M deadlift');
eq(plain(later('Single-ply', 'M', 'Bench', 0.95)), [95, 100, 57.6, 39.4, 74.8, 37.2], 'later SP M bench');
const fd = Calc.later(st('Single-ply', 'F', 'Deadlift'), 0.975);
eq([fd.n, fd.seen, r1(fd.model)], [300, 0, 8.6], 'later SP F deadlift, none of 300');
eq(Calc.later(st('Raw', 'M', 'Squat'), 1.10), null, 'no band at exactly 110%');
const ms = st('Raw', 'M', 'Squat');
for (const [cap, kg, per] of [[5, 185, 5.0], [8, 190, 7.3], [10, 192.5, 8.9], [12, 195, 10.5], [15, 202.5, 14.8]]) {
  const h = Calc.heaviest(ms, 200, cap);
  eq([h.kg, h.per1000, h.top], [kg, per, false], 'heaviest ' + cap);
}
const top = Calc.heaviest(ms, 200, 1000);
eq([top.kg, top.pct, top.top], [220, 110, true], 'heaviest 1000');
eq(Calc.heaviest(ms, 200, 0.1).kg, null, 'heaviest 0.1');
const ups = (e, sex, lift) => [1, 0.5, 0].map(x => Calc.upper(st(e, sex, lift), x));
eq(plain(ups('Raw', 'M', 'Squat')), [null, null, 0.92], 'upper M squat');
eq(plain(ups('Raw', 'F', 'Bench')), [null, 0.98, 0.93], 'upper F bench');
eq(plain(ups('Raw', 'M', 'Deadlift')), [null, null, 0.93], 'upper M deadlift');
eq(plain(ups('Single-ply', 'M', 'Bench')), [0.93, 0.91, 0.87], 'upper SP M bench');
eq([Calc.kgDown(0.92, 200), Calc.kgDown(0.98, 60), Calc.kgDown(0.93, 60)], [182.5, 57.5, 55], 'kgDown');
says('5 percentage points of best heavier');
says('drops more than 0.25% below its peak');
says('The heaviest 2.5 kg step at or under that is');
for (const old of ['No cut-off for raw lifters', 'safe percentage', 'price keeps rising', 'stops growing', '5 points', 'All of it', 'Half of it', 'None of it', 'Go heavier than', 'that\\\'s your line', 'Line and band']) eq(page.includes(old), false, 'old wording left: ' + old);

console.log(`check_app: ${count} assertions passed`);
