// Numbers only, no DOM. Exposes one global, Calc.
var Calc = (function () {
  'use strict';
  function stratum(equipment, sex, lift) {
    return DATA.curves.strata.find(function (s) {
      return s.equipment === equipment && s.sex === sex && s.lift === lift;
    });
  }
  // Grid runs 0.80..1.10 in 0.01 steps. Returns a value per 1,000, or null where there is no support.
  function at(s, r, key) {
    var x = (r - 0.80) * 100;
    if (!(x >= -1e-6 && x <= 30 + 1e-6)) return null;
    var i = Math.floor(x + 1e-6), f = x - i;
    var cells = Math.abs(f) < 1e-6 ? [s.grid[i]] : [s.grid[i], s.grid[i + 1]];
    if (cells.some(function (c) { return !c.support || c[key] === null; })) return null;
    var v = cells.length === 1 ? cells[0][key] : cells[0][key] + f * (cells[1][key] - cells[0][key]);
    return 1000 * v;
  }
  function r1(x) { return Math.floor(x * 10 + 0.5 + 1e-6) / 10; }
  function headcount(x) { return Math.round(x); }
  function kgDown(x, best) { return Math.floor(x * best / 2.5 + 1e-6) * 2.5; }
  function lineKg(s, best) {
    return s.line.value === null ? null : kgDown(s.line.value, best);
  }
  // Heaviest ratio before expected total (1 - p_same_day)(1 + share * share_of_total * gain) drops more than 0.0025 below its peak; null = no line.
  function upper(s, share) {
    var c = s.grid.filter(function (x) { return x.support; });
    var V = c.map(function (x) { return (1 - x.p_same_day) * (1 + share * s.share_of_total * x.gain); });
    var top = V.indexOf(Math.max.apply(null, V)), hi = top;
    while (hi < V.length - 1 && V[hi + 1] >= V[top] - 0.0025) hi++;
    return hi === V.length - 1 ? null : c[hi].r;
  }
  // 2025-26 band holding ratio r, with the model's n_train-weighted mean for the same band. Risks per 1,000.
  function later(s, r) {
    var b = DATA.holdout.bands.find(function (x) {
      return x.equipment === s.equipment && x.sex === s.sex && x.lift === s.lift && x.r_from - 1e-9 <= r && r < x.r_to - 1e-9;
    });
    if (!b || b.bomb_rate === null) return null;
    var w = 0, sum = 0;
    s.grid.forEach(function (c) {
      if (c.r >= b.r_from - 1e-9 && c.r < b.r_to - 1e-9 && c.support && c.p !== null) { w += c.n_train; sum += c.n_train * c.p; }
    });
    if (!w) return null;
    return { from: b.r_from, to: b.r_to, n: b.n, seen: 1000 * b.bomb_rate, lo: 1000 * b.lo, hi: 1000 * b.hi, model: 1000 * sum / w };
  }
  // Heaviest 2.5 kg step from 80% to 110% of best whose shown count is at or below cap.
  function heaviest(s, best, cap) {
    var found = null, last = null, low = null;
    var i = Math.ceil(0.80 * best / 2.5 - 1e-6), end = Math.floor(1.10 * best / 2.5 + 1e-6);
    for (; i <= end; i++) {
      var kg = i * 2.5, p = at(s, kg / best, 'p');
      if (p === null) continue;
      var v = r1(p);
      last = kg;
      if (!low || v < low.min) low = { minKg: kg, min: v };
      if (v <= cap) found = { kg: kg, pct: r1(100 * kg / best), per1000: v };
    }
    if (!found) return { kg: null, minKg: low && low.minKg, min: low && low.min };
    found.top = found.kg === last;
    return found;
  }
  // kg lower or higher in the final lift than with the plan: [half, all, sign]; null where either point is unsupported.
  function gainKg(s, best, plan, kg) {
    var a = at(s, kg / best, 'gain'), b = at(s, plan / best, 'gain');
    if (a === null || b === null) return null;
    var d = best * (a - b) / 1000, R = function (x) { return Math.floor(x + 0.5 + 1e-6); };
    return [R(Math.abs(d) / 2), R(Math.abs(d)), Math.sign(d)];
  }
  function ladder(s, best, plan) {
    return [-10, -5, -2.5, 0, 2.5, 5].map(function (d) {
      var kg = plan + d, p = at(s, kg / best, 'p'), per = p === null ? null : r1(p);
      return { kg: kg, offset: d, pct: r1(100 * kg / best), per1000: per,
        final: gainKg(s, best, plan, kg) };
    });
  }
  // What the answer area shows: best | empty | step | low | high | gap | ok
  function answer(s, best, plan) {
    if (!(best >= 20 && best <= 600)) return { kind: 'best' };
    if (!(plan > 0)) return { kind: 'empty' };
    var steps = plan / 2.5;
    if (Math.abs(steps - Math.round(steps)) > 1e-6) {
      return { kind: 'step', below: Math.floor(steps) * 2.5, above: Math.ceil(steps) * 2.5 };
    }
    var r = plan / best, pct = r1(100 * r);
    if (r < 0.80 - 1e-8) return { kind: 'low', pct: pct };
    if (r > 1.10 + 1e-8) return { kind: 'high', pct: pct };
    var p = at(s, r, 'p');
    if (p === null) return { kind: 'gap', pct: pct };
    return { kind: 'ok', pct: pct, p: p, per1000: r1(p), lo: at(s, r, 'p_lo'), hi: at(s, r, 'p_hi'), head: headcount(p) };
  }
  return { stratum: stratum, at: at, r1: r1, headcount: headcount, lineKg: lineKg, kgDown: kgDown, upper: upper, later: later, heaviest: heaviest, gainKg: gainKg, ladder: ladder, answer: answer };
})();
