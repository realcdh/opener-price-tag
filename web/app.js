(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var narrowQuery = window.matchMedia('(max-width: 639px)');
  var ORANGE = '#B4460F', BLUE = '#1F5FA8', INK = '#16202A', GREY = '#55636F', GRID = '#E6EAEE';
  var LIFT = { Squat: 'squat', Bench: 'bench press', Deadlift: 'deadlift' };
  var WHO = { M: 'men', F: 'women' };
  var GROUPS = [['F', 'Squat'], ['F', 'Bench'], ['F', 'Deadlift'], ['M', 'Squat'], ['M', 'Bench'], ['M', 'Deadlift']];
  var r1 = Calc.r1;

  function num(x) { return x.toLocaleString('en-US'); }
  function one(x) { return r1(x).toFixed(1); }
  function kg(x) { return String(r1(x)); }
  function minus(x, digits) { return (x < 0 ? '−' : '') + Math.abs(x).toFixed(digits); }
  function groupName(sex, lift) { return (sex === 'F' ? 'Women' : 'Men') + ', ' + LIFT[lift]; }

  // ---- SVG helpers ----
  function line(x1, y1, x2, y2, color, width, extra) {
    return '<line x1="' + x1 + '" y1="' + y1 + '" x2="' + x2 + '" y2="' + y2 + '" stroke="' + color + '" stroke-width="' + (width || 1) + '" ' + (extra || '') + '/>';
  }
  function dot(x, y, r, fill, stroke) {
    return '<circle cx="' + x + '" cy="' + y + '" r="' + r + '" fill="' + fill + '"' + (stroke ? ' stroke="' + stroke + '" stroke-width="2"' : '') + '/>';
  }
  function text(x, y, s, anchor, color, extra) {
    return '<text x="' + x + '" y="' + y + '" text-anchor="' + (anchor || 'start') + '"' + (color ? ' fill="' + color + '"' : '') + ' ' + (extra || '') + '>' + s + '</text>';
  }
  // Fixed viewBox; the font size (in viewBox units) is raised when the box is shrunk so text stays at 13px or more.
  function put(id, w, h, label, draw) {
    var el = $(id);
    var width = el.clientWidth || el.parentElement.clientWidth || w;
    var fs = Math.max(14, Math.ceil(13.2 * w / Math.min(width, id === 'dots' ? 520 : width)));
    el.innerHTML = '<svg viewBox="0 0 ' + w + ' ' + h + '" role="img" aria-label="' + label + '" font-size="' + fs + '">' + draw(fs) + '</svg>';
  }

  // ---- 6-1 dots ----
  function drawDots(head) {
    var cols = 40, rows = 1000 / cols;
    put('dots', cols * 13, rows * 13, head + ' of 1,000 dots filled', function () {
      var out = '';
      for (var i = 0; i < 1000; i++) {
        out += dot(i % cols * 13 + 6.5, Math.floor(i / cols) * 13 + 6.5, 4.5, i < head ? ORANGE : '#D5DBE1');
      }
      return out;
    });
  }

  // ---- 6-2 curve ----
  function drawCurve(s, best, plan, ans) {
    var narrow = narrowQuery.matches;
    var W = narrow ? 360 : 720, H = narrow ? 440 : 380, L = narrow ? 40 : 56, R = 20, T = narrow ? 40 : 34;
    var top = s.equipment === 'Raw' ? 40 : 100, step = s.equipment === 'Raw' ? 10 : 25;
    // bottom margin follows the font size, which grows when the box is shrunk
    var fsAt = Math.max(14, Math.ceil(13.2 * W / ($('curve').clientWidth || W))), B = 3 * fsAt + 24;
    var X = function (r) { return L + (r - 0.80) / 0.30 * (W - L - R); };
    var Y = function (v) { return H - B - v / top * (H - T - B); };
    var hasBest = best >= 20 && best <= 600;
    var label = 'Missed all three per 1,000 by opener, ' + groupName(s.sex, s.lift) + ', ' + s.equipment +
      (ans.kind === 'ok' ? '. Your plan ' + kg(plan) + ' kg: ' + one(ans.p) : '');
    put('curve', W, H, label, function (fs) {
      var out = '<defs><clipPath id="plot"><rect x="' + (L - 6) + '" y="' + T + '" width="' + (W - L - R + 12) + '" height="' + (H - T - B + 6) + '"/></clipPath></defs>';
      out += text(0, fs, 'Missed all three, per 1,000', 'start', GREY);
      for (var v = 0; v <= top; v += step) {
        out += line(L, Y(v), W - R, Y(v), GRID) + text(L - 8, Y(v) + fs * 0.35, v, 'end', GREY);
      }
      for (var i = 0; i <= 6; i++) {
        var r = 0.80 + i * 0.05, x = X(r), anchor = i === 6 ? 'end' : 'middle', xx = i === 6 ? x + R - 2 : x;
        out += text(xx, H - B + fs + 9, Math.round(r * 100) + '%', anchor, GREY);
        if (hasBest && (!narrow || i % 2 === 0)) out += text(xx, H - B + 2 * fs + 12, kg(best * r) + ' kg', anchor, GREY);
      }
      out += text((L + W - R) / 2, H - 6, 'Opener as % of best', 'middle', GREY);
      var segs = [], seg = [];
      s.grid.forEach(function (c) {
        if (c.support && c.p !== null) seg.push(c);
        else if (seg.length) { segs.push(seg); seg = []; }
      });
      if (seg.length) segs.push(seg);
      out += '<g clip-path="url(#plot)">';
      segs.forEach(function (g) {
        var pts = function (key, list) { return list.map(function (c) { return X(c.r).toFixed(1) + ',' + Y(1000 * c[key]).toFixed(1); }).join(' '); };
        out += '<polygon fill="' + BLUE + '" fill-opacity=".15" points="' + pts('p_hi', g) + ' ' + pts('p_lo', g.slice().reverse()) + '"/>';
        out += '<polyline fill="none" stroke="' + BLUE + '" stroke-width="2.5" points="' + pts('p', g) + '"/>';
      });
      DATA.holdout.bands.forEach(function (b) {
        if (b.equipment !== s.equipment || b.sex !== s.sex || b.lift !== s.lift || b.bomb_rate === null) return;
        var x = X((b.r_from + b.r_to) / 2);
        out += line(x, Y(1000 * b.lo), x, Y(1000 * b.hi), INK) + dot(x, Y(1000 * b.bomb_rate), 4.5, '#FFFFFF', INK);
      });
      out += '</g>';
      var raw = s.equipment === 'Raw', lv = raw ? Calc.upper(s, 0) : s.line.value;
      if (lv !== null) {
        var lx = X(lv), low = ans.kind === 'ok' && plan / best < lv;
        out += line(lx, T, lx, H - B, GREY, 1.5, 'stroke-dasharray="5 4"') + text(lx + (low ? 6 : -6), T + fs, (raw ? (narrow ? 'total only: ' : 'line if you only need a total: ') : 'model line: ') + Math.round(100 * lv) + '%', low ? 'start' : 'end', GREY);
      }
      if (ans.kind === 'ok') {
        var px = X(plan / best), py = Y(ans.p), left = px > L + (W - L - R) * 0.62 || (low && lx - px < 95 && px - L > 95);
        out += line(px, T, px, H - B, ORANGE, 1.5) + dot(px, py, 5, ORANGE);
        // the label sits on a second row so it does not collide with "model line"
        out += text(px + (left ? -8 : 8), T + 2 * fs + 6, kg(plan) + ' kg: ' + one(ans.p), left ? 'end' : 'start', ORANGE,
          'font-weight="700" stroke="#FFFFFF" stroke-width="4" paint-order="stroke"');
      }
      return out;
    });
  }

  // ---- decision screen ----
  var form = $('inputs'), best = $('best'), plan = $('plan'), slider = $('slider');
  function pick(name) { return form.querySelector('input[name="' + name + '"]:checked').value; }

  function message(ans, lift, planKg) {
    var tail = ' This page covers 80% to 110%.';
    if (ans.kind === 'best') {
      var eq = pick('equipment'), h = DATA.flow.train_bomb_rate_with_vs_without_history[eq];
      return 'Enter your best ' + LIFT[lift] + ' from a meet in the last two years. With no meet that recent, this page can\'t compare weights for you. In 2012–2024, ' +
        eq.toLowerCase() + ' lifters without a recent best missed all three on ' + one(1000 * h.without) + ' of every 1,000 lifts, against ' + one(1000 * h.with) + ' for lifters with one.';
    }
    if (ans.kind === 'step') return 'Meet weights go up in 2.5 kg steps. Try ' + kg(ans.below) + ' or ' + kg(ans.above) + ' kg.';
    if (ans.kind === 'low') return kg(planKg) + ' kg is ' + ans.pct + '% of your best. Past meets have too few openers that light to give a number.' + tail;
    if (ans.kind === 'high') return kg(planKg) + ' kg is ' + ans.pct + '% of your best. Past meets have too few openers that heavy to give a number.' + tail;
    if (ans.kind === 'gap') return 'Too few past cases right at ' + ans.pct + '% for this group, so there is no number to show. Try 2.5 kg up or down.';
    return '';
  }

  function verdict(s, b, p) {
    if (s.equipment === 'Raw') {
      var u = Calc.upper(s, 0), k = Calc.kgDown(u, b), at = Calc.at(s, k / b, 'p'), d = finalDiff(s, b, k, p);
      var row = function (label, share) {
        var x = Calc.upper(s, share);
        var y = x === null ? null : Calc.kgDown(x, b);
        return '<tr><td>' + label + '</td><td>' + (y === null ? 'no line up to 110%' : Math.round(100 * x) + '% (' + kg(y) + ' kg)') + '</td></tr>';
      };
      return '<p id="v-lead">Go above ' + Math.round(100 * u) + '% of your best only if you need the kilograms. The heaviest 2.5 kg step at or under that is ' + kg(k) + ' kg.</p>' +
        '<p id="v-why">Up to there, lost totals stay within 2.5 in 1,000 of the lowest for ' + WHO[s.sex] + '\'s raw ' + PLURAL[s.lift] + '. If all you need is a total, ' + Math.round(100 * u) + '% is your line. ' +
        (p <= k ? 'Your plan is at or below it.' : at === null || d === null ? '' : 'Your ' + kg(p) + ' kg shows ' + one(Calc.at(s, p / b, 'p')) + ' in 1,000 against ' + one(at) + ' at ' + kg(k) + ' kg, with final lifts about ' + d + '.') + '</p>' +
        '<table id="v-lines"><caption>Where the line moves if you need the kilograms</caption><tbody>' +
        row('If the heavier opener adds half of the extra finish', 0.5) + row('If it adds all of it', 1) + '</tbody></table>' +
        '<p class="note" id="v-line">The line is the heaviest opener before the expected meet total drops more than 0.25% below its peak. Past meets can\'t settle how much a heavier opener adds.</p>';
    }
    if (s.lift === 'Deadlift') return '<p>No line here. Past meets have too few heavy single-ply deadlift openers to place one.</p>';
    return '<p>Model line: ' + Math.round(100 * s.line.value) + '% of your best. The heaviest 2.5 kg step at or under that is ' + kg(Calc.lineKg(s, b)) + ' kg. Above the line, the extra lost totals outweigh the heavier finishes in my model. If only half of that gain is real, the line sits lower, at 91–92%.</p>';
  }

  var PLURAL = { Squat: 'squats', Bench: 'bench presses', Deadlift: 'deadlifts' };
  function fillLater(s, r) {
    var l = Calc.later(s, r), el = $('later');
    el.hidden = !l;
    if (!l) return;
    var who = WHO[s.sex] + '\'s ' + s.equipment.toLowerCase() + ' ' + PLURAL[s.lift], band = Math.round(100 * l.from) + '–' + Math.round(100 * l.to) + '%';
    el.textContent = 'What happened in 2025–26: ' + (l.seen === 0 ?
      'none of the ' + num(l.n) + ' ' + who + ' opened at ' + band + ' of best ended in three misses. The model averages ' + one(l.model) + ' per 1,000 for that band.' :
      who + ' opened at ' + band + ' of best ended in three misses ' + one(l.seen) + ' times per 1,000 (95% range ' + one(l.lo) + ' to ' + one(l.hi) + '). The model averages ' + one(l.model) + ' for that band.');
  }

  // "2–4 kg lower": final lift from weight w against the plan; null where unsupported.
  function finalDiff(s, best, plan, w) {
    var f = Calc.gainKg(s, best, plan, w);
    return f === null ? null : (f[0] === f[1] ? f[1] : f[0] + '–' + f[1]) + ' kg ' + (f[2] < 0 ? 'lower' : 'higher');
  }

  // Cap line and ladder table; redrawn alone when only the cap changes.
  var cur;
  function drawLimit() {
    var s = cur[0], b = cur[1], p = cur[2], c = parseFloat($('cap').value), lim = null, out;
    if (!(c > 0)) out = 'Type a number above 0.';
    else {
      lim = Calc.heaviest(s, b, c);
      if (lim.kg === null) out = 'No opener this page covers is that low for this group. The lowest is ' + one(lim.min) + ' in 1,000, at ' + kg(lim.minKg) + ' kg.';
      else {
        var d = finalDiff(s, b, p, lim.kg);
        out = 'Heaviest opener at or under that: ' + kg(lim.kg) + ' kg, ' + lim.pct + '% of your best, at ' + one(lim.per1000) + ' in 1,000.' +
          (lim.top ? ' This page has no numbers above that weight.' : '') +
          (Math.abs(lim.kg - p) < 1e-6 ? ' That is your plan.' : d === null ? '' : ' Final lifts from there were about ' + d + ' than from your plan.');
      }
    }
    $('capline').textContent = out;
    $('ladder').tBodies[0].innerHTML = Calc.ladder(s, b, p).map(function (row) {
      var mine = row.offset === 0, limit = lim !== null && lim.kg !== null && Math.abs(row.kg - lim.kg) < 1e-6;
      var final = mine ? '—' : finalDiff(s, b, p, row.kg) || 'too few cases';
      return '<tr' + (mine ? ' class="mine"' : '') + '><td>' + kg(row.kg) + ' kg' + (mine ? '<span class="tag">your plan</span>' : '') +
        (limit ? '<span class="tag limit">your limit</span>' : '') + '</td><td>' + row.pct + '%</td><td>' +
        (row.per1000 === null ? 'too few cases' : row.per1000.toFixed(1)) + '</td><td>' + final + '</td></tr>';
    }).join('');
  }

  function render() {
    var sex = pick('sex'), eq = pick('equipment'), lift = pick('lift');
    var b = parseFloat(best.value), p = parseFloat(plan.value);
    var s = Calc.stratum(eq, sex, lift), ans = Calc.answer(s, b, p);
    $('best-label').textContent = 'Best ' + LIFT[lift] + ' at a meet, last 2 years (kg)';
    if (b >= 20 && b <= 600) {
      slider.min = Math.ceil(0.80 * b / 2.5 - 1e-6) * 2.5;
      slider.max = Math.floor(1.10 * b / 2.5 + 1e-6) * 2.5;
      if (p > 0) slider.value = p;
      slider.disabled = false;
    } else slider.disabled = true;

    var ok = ans.kind === 'ok';
    $('result').hidden = $('more').hidden = !ok;
    $('message').hidden = ok || ans.kind === 'empty';
    $('message').textContent = ok ? '' : message(ans, lift, p);
    if (ok) {
      $('head').textContent = one(ans.per1000);
      $('sentence').textContent = 'Of 1,000 ' + WHO[sex] + ' who open their ' + eq.toLowerCase() + ' ' + LIFT[lift] + ' at about ' + ans.pct + '% of their best, the model expects about ' + one(ans.per1000) + ' to miss all three attempts.';
      fillLater(s, p / b);
      $('range').textContent = 'Model\'s 95% range: ' + one(ans.lo) + ' to ' + one(ans.hi) + ' in 1,000. This is a group average, not a forecast for one person.';
      $('shirt').hidden = !(eq === 'Single-ply' && lift === 'Bench');
      drawDots(ans.head);
      cur = [s, b, p];
      drawLimit();
      $('verdict').innerHTML = verdict(s, b, p);
    }
    drawCurve(s, b, p, ans);
  }

  // ---- evidence charts ----
  function bands(eq, from, sex, lift) {
    return DATA.holdout.bands.filter(function (x) {
      return x.equipment === eq && x.r_from === from && (!sex || (x.sex === sex && x.lift === lift));
    });
  }

  function drawBars() { // 6-3
    var narrow = narrowQuery.matches, W = narrow ? 360 : 720, H = narrow ? 400 : 320, T = 28, B = narrow ? 100 : 66, M = narrow ? 10 : 4;
    var vals = [0.8, 0.85, 0.9, 0.95, 1, 1.05].map(function (from) {
      var rows = bands('Raw', from).filter(function (x) { return x.bomb_rate !== null; });
      var n = rows.reduce(function (a, x) { return a + x.n; }, 0);
      return { from: from, n: n, v: 1000 * rows.reduce(function (a, x) { return a + x.n * x.bomb_rate; }, 0) / n };
    });
    var max = Math.max.apply(null, vals.map(function (d) { return d.v; }));
    var slot = (W - 2 * M) / 6;
    var label = 'Three misses per 1,000: ' + vals.map(function (d) { return Math.round(d.from * 100) + ' to ' + Math.round(d.from * 100 + 5) + ' percent ' + one(d.v); }).join(', ');
    put('bars', W, H, label, function (fs) {
      var out = line(M, H - B, W - M, H - B, '#CBD3DA');
      vals.forEach(function (d, i) {
        var h = d.v / max * (H - T - B), cx = M + slot * (i + 0.5);
        out += '<rect x="' + (cx - slot * 0.32) + '" y="' + (H - B - h) + '" width="' + slot * 0.64 + '" height="' + h + '" fill="' + BLUE + '"/>';
        out += text(cx, H - B - h - 6, one(d.v), 'middle');
        // narrow: every other column drops by two rows so neighbours do not overlap
        var low = narrow && i % 2 ? 2 * fs + 10 : 0;
        out += text(cx, H - B + fs + 4 + low, Math.round(d.from * 100) + '–' + Math.round(d.from * 100 + 5) + '%', 'middle');
        out += text(cx, H - B + 2 * fs + 8 + low, 'n = ' + num(d.n), 'middle', GREY);
      });
      return out;
    });
  }

  function axis(X, ticks, y0, y1, fmt, fs) {
    return ticks.map(function (v) {
      return line(X(v), y0, X(v), y1, GRID) + text(X(v), y1 + fs + 2, fmt(v), 'middle', GREY);
    }).join('');
  }

  function drawPairs() { // 6-4
    var narrow = narrowQuery.matches, W = narrow ? 360 : 720, row = narrow ? 58 : 44, L = narrow ? 12 : 190, R = 56;
    var H = row * 6 + 30;
    var X = function (v) { return L + v / 20 * (W - L - R); };
    var rows = GROUPS.map(function (g) {
      return { name: groupName(g[0], g[1]), lo: bands('Raw', 0.9, g[0], g[1])[0], hi: bands('Raw', 1, g[0], g[1])[0] };
    });
    var label = 'Three misses per 1,000 at 90 to 95 and 100 to 105 percent: ' + rows.map(function (d) { return d.name + ' ' + one(1000 * d.lo.bomb_rate) + ' and ' + one(1000 * d.hi.bomb_rate); }).join('; ');
    put('pairs', W, H, label, function (fs) {
      var out = axis(X, [0, 5, 10, 15, 20], 0, row * 6, String, fs);
      rows.forEach(function (d, i) {
        var mid = row * i + (narrow ? 38 : row / 2);
        out += narrow ? text(L, row * i + fs + 1, d.name) : text(0, mid + fs * 0.35, d.name);
        [[d.lo, mid - 7, '#FFFFFF'], [d.hi, mid + 7, BLUE]].forEach(function (q) {
          out += line(X(1000 * q[0].lo), q[1], X(1000 * q[0].hi), q[1], BLUE, 2) + dot(X(1000 * q[0].bomb_rate), q[1], 5, q[2], BLUE);
        });
        out += text(W, mid + fs * 0.35, one(d.hi.bomb_rate / d.lo.bomb_rate) + '×', 'end');
      });
      return out;
    });
  }

  function drawRescue() { // 6-5
    var narrow = narrowQuery.matches, W = narrow ? 360 : 720, row = 76, L = narrow ? 12 : 120, R = 28, H = row * 3 + 30;
    var X = function (v) { return L + v / 20 * (W - L - R); };
    var names = { Squat: 'Squat', Bench: 'Bench press', Deadlift: 'Deadlift' };
    var label = 'Missed both remaining attempts: ' + DATA.rescue.map(function (d) { return names[d.lift] + ' same weight ' + one(100 * d.fail_repeat) + ' percent, heavier ' + one(100 * d.fail_increase) + ' percent'; }).join('; ');
    put('rescue', W, H, label, function (fs) {
      var out = axis(X, [0, 5, 10, 15, 20], 0, row * 3, function (v) { return v + '%'; }, fs);
      DATA.rescue.forEach(function (d, i) {
        var top = row * i;
        out += text(narrow ? L : 0, narrow ? top + fs + 2 : top + row / 2 + fs * 0.35, names[d.lift]);
        [['same weight', d.fail_repeat, '#FFFFFF', 34], ['heavier', d.fail_increase, BLUE, 58]].forEach(function (q) {
          var x = X(100 * q[1]), y = top + q[3];
          out += dot(x, y, 6, q[2], BLUE) + text(x - 12, y + fs * 0.35, q[0] + ' ' + one(100 * q[1]) + '%', 'end');
        });
      });
      return out;
    });
  }

  function drawCalibration() { // 6-6
    var W = narrowQuery.matches ? 360 : 420, L = 44, R = 12, T = 28, B = 48;
    var X = function (v) { return L + v / 25 * (W - L - R); }, Y = function (v) { return W - B - v / 25 * (W - T - B); };
    var cal = DATA.holdout.calibration;
    var label = 'Predicted against actual per 1,000, ten groups: ' + cal.map(function (c) { return one(1000 * c.pred) + ' and ' + one(1000 * c.obs); }).join('; ');
    put('calibration', W, W, label, function (fs) {
      var out = text(0, fs, 'Actual per 1,000', 'start', GREY);
      for (var v = 0; v <= 25; v += 5) {
        out += line(L, Y(v), W - R, Y(v), GRID) + text(L - 8, Y(v) + fs * 0.35, v, 'end', GREY);
        out += text(X(v), W - B + fs + 2, v, v === 25 ? 'end' : 'middle', GREY);
      }
      out += text((L + W - R) / 2, W - 6, 'Predicted per 1,000', 'middle', GREY);
      out += line(X(0), Y(0), X(25), Y(25), '#CBD3DA', 1.5) + text(X(23), Y(24.2), 'perfect match', 'end', GREY);
      cal.forEach(function (c) {
        var x = X(1000 * c.pred);
        out += line(x, Y(1000 * c.lo), x, Y(1000 * c.hi), BLUE, 2) + dot(x, Y(1000 * c.obs), 4.5, BLUE);
      });
      return out;
    });
  }

  function drawSensitivity() { // 6-7
    var NAMES = { base: 'Main result', pb_365_days: 'Best from the last 1 year', pb_all_time: 'Best from any time',
      pb_age_at_most_180_days: 'Best set within 180 days', bomb_means_no_successful_attempt: 'Counting any lift with no good attempt',
      bench_deadlift_only: 'Bench and deadlift only', '2022_to_2024': '2022–2024 only', without_usapl: 'Without USAPL meets',
      single_ply: 'Single-ply', all_three_openers_recorded_filter: 'Only entries with all three openers on record' };
    var narrow = narrowQuery.matches, W = narrow ? 360 : 720, row = narrow ? 44 : 30, L = narrow ? 16 : 360, R = 16;
    var list = DATA.sensitivity, H = 26 + row * list.length + 30;
    var X = function (v) { return L + (v - 1) * (W - L - R); };
    var label = 'Odds ratios: ' + list.map(function (d) { return NAMES[d.name] + ' ' + d.or.toFixed(2); }).join('; ');
    put('sensitivity', W, H, label, function (fs) {
      var out = axis(X, [1, 1.2, 1.4, 1.6, 1.8, 2], 26, H - 30, function (v) { return v.toFixed(1); }, fs);
      out += line(X(1), 22, X(1), H - 30, INK, 1.5) + text(X(1) + (narrow ? -4 : 0), fs, 'no difference', narrow ? 'start' : 'middle');
      list.forEach(function (d, i) {
        var y = 26 + row * i + (narrow ? 33 : row / 2);
        out += narrow ? text(L + 8, y - 13, NAMES[d.name]) : text(0, y + fs * 0.35, NAMES[d.name]);
        out += line(X(d.lo), y, X(d.hi), y, BLUE, 2) + dot(X(d.or), y, 5, BLUE);
      });
      return out;
    });
  }

  // ---- fixed tables and filled numbers ----
  function fillStatic() {
    var h = DATA.holdout, m = {};
    h.metrics.forEach(function (x) { m[x.model] = x; });
    $('methods').tBodies[0].innerHTML = [['Average for the lift and sex', 'B0'], ['Plus the lifter\'s history', 'B1'],
      ['Plus a 91%-of-best cut-off (my version of the rule of thumb)', 'B2'], ['Plus the exact opener percentage (this page)', 'M'],
      ['A machine-learning model with the same inputs, for reference', 'C']]
      .map(function (q) { return '<tr><td>' + q[0] + '</td><td>' + m[q[1]].auc.toFixed(2) + '</td></tr>'; }).join('');
    $('sameday').tBodies[0].innerHTML = GROUPS.map(function (g) {
      var p = Calc.stratum('Raw', g[0], g[1]).price_95_to_100;
      return '<tr><td>' + groupName(g[0], g[1]) + '</td><td>' + one(p.extra_bombs_per_1000) + '</td><td>' + one(p.lo) + ' to ' + one(p.hi) + '</td></tr>';
    }).join('');
    $('lines').tBodies[0].innerHTML = GROUPS.map(function (g) {
      return '<tr><td>' + groupName(g[0], g[1]) + '</td>' + [0, 0.5, 1].map(function (q) {
        var x = Calc.upper(Calc.stratum('Raw', g[0], g[1]), q);
        return '<td>' + (x === null ? 'no line up to 110%' : Math.round(100 * x) + '%') + '</td>';
      }).join('') + '</tr>';
    }).join('');
    var low = h.calibration.find(function (c) { return c.decile === 1; }), w = h.within_day, d = h.delta_M_vs_B2;
    var c = h.change_check.holdout;
    var values = {
      cor: c.or.toFixed(2), clo: c.lo.toFixed(2), chi: c.hi.toFixed(2),
      llM: m.M.logloss_per_1000.toFixed(2), llB2: m.B2.logloss_per_1000.toFixed(2),
      delta: minus(d.value, 2), dlo: minus(d.lo, 2), dhi: minus(d.hi, 2),
      obs: one(1000 * low.obs), pred: one(1000 * low.pred),
      hor: w.holdout.or.toFixed(2), hlo: w.holdout.lo.toFixed(2), hhi: w.holdout.hi.toFixed(2),
      tor: w.train.or.toFixed(2), tlo: w.train.lo.toFixed(2), thi: w.train.hi.toFixed(2),
      trainEntries: num(DATA.meta.train.entries), trainLifters: num(DATA.meta.train.lifters), holdEntries: num(DATA.meta.holdout.entries)
    };
    document.querySelectorAll('[data-fill]').forEach(function (el) { el.textContent = values[el.dataset.fill]; });
    var hist = DATA.flow.train_bomb_rate_with_vs_without_history;
    $('cap-help').textContent = 'For scale, lifters with a recent best missed all three on ' + one(1000 * hist.Raw.with) + ' in 1,000 raw lifts and ' + one(1000 * hist['Single-ply'].with) + ' in 1,000 single-ply lifts in 2012–2024.';
    $('attribution').innerHTML = DATA.meta.attribution.replace(/https:\/\/\S+?(?=[.,]?(\s|$))/g, '<a href="$&">$&</a>');
  }

  function drawAll() {
    render();
    drawBars(); drawPairs(); drawRescue(); drawCalibration(); drawSensitivity();
  }

  function touched() { $('example').style.visibility = 'hidden'; render(); }
  form.addEventListener('input', function (e) {
    if (e.target === slider) plan.value = slider.value;
    touched();
  });
  form.addEventListener('submit', function (e) { e.preventDefault(); });
  [['minus', -2.5], ['plus', 2.5]].forEach(function (q) {
    $(q[0]).addEventListener('click', function () {
      var p = parseFloat(plan.value);
      if (!(p > 0)) return;
      var v = Math.max(0, p + q[1]);
      plan.value = kg(v);
      touched();
    });
  });
  $('cap').addEventListener('input', function () { if (!$('result').hidden) drawLimit(); });
  $('more-checks').addEventListener('toggle', drawSensitivity);
  var timer;
  window.addEventListener('resize', function () { clearTimeout(timer); timer = setTimeout(drawAll, 100); });
  fillStatic();
  drawAll();
})();
