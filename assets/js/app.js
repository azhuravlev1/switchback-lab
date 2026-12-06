/* Switchback Lab: interactive figures. D3 v7 (pinned CDN), vanilla JS otherwise. */
(() => {
"use strict";
const C = { ink: "#1d1d1f", ink2: "#424245", graphite: "#6e6e73", mist: "#d2d2d7", haze: "#f5f5f7",
  amber: "#c2410c", amber2: "#f97316", amber3: "#fdba74", amber4: "#ffedd5", slate: "#3a5a7a" };
const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const pct = (v, d = 1, sign = true) => v == null ? "n/a" : `${sign && v > 0 ? "+" : ""}${(100 * v).toFixed(d)}%`.replace("-", "\u2212");
const pp = (v, d = 2) => `${(100 * v).toFixed(d)} pp`;
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const WIN = [15, 30, 60, 120, 240, 480, 1440];
const winLabel = L => L < 60 ? `${L} min` : (L === 1440 ? "24 h" : `${L / 60} h`);
const DESIGN_NAME = d => {
  if (d === "ab") return "User-level A/B";
  if (d.startsWith("sb")) return `Switchback, ${winLabel(+d.slice(2))}`;
  if (d === "geo_zone") return "Geo, 262 zones";
  if (d.startsWith("geo_leiden")) return `Geo, ${d.slice(10)} clusters`;
  if (d.startsWith("rsb_")) { const [, g, L] = d.split("_"); return `Regional switchback, ${g.slice(6)} clusters x ${winLabel(+L)}`; }
  return d;
};

/* ---------- shared tooltip ---------- */
function tooltip(host) {
  const t = document.createElement("div"); t.className = "tip"; t.setAttribute("role", "status"); host.appendChild(t);
  return {
    show(html, x, y) {
      t.innerHTML = html; t.classList.add("on");
      const hw = host.clientWidth, tw = t.offsetWidth;
      t.style.left = `${Math.max(0, Math.min(hw - tw, x - tw / 2))}px`; t.style.top = `${y - t.offsetHeight - 12}px`;
    },
    hide() { t.classList.remove("on"); }
  };
}

/* ---------- number tickers ---------- */
function ticker(el) {
  const to = +el.dataset.to, d = +(el.dataset.dec || 0), pre = el.dataset.pre || "", suf = el.dataset.suf || "";
  const fmt = v => pre + v.toFixed(d) + suf;
  if (reduce) { el.textContent = fmt(to); return; }
  const t0 = performance.now(), dur = 1400;
  const step = now => { const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 4); el.textContent = fmt(to * e); if (k < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}
function onVisible(el, fn, margin = "0px 0px -15% 0px") {
  if (!("IntersectionObserver" in window)) return fn();
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { fn(); io.disconnect(); } }), { rootMargin: margin });
  io.observe(el);
}

/* ---------- chart scaffold ---------- */
function frame(sel, { h = 340, m = { t: 16, r: 120, b: 36, l: 48 } } = {}) {
  const host = $(sel); host.innerHTML = "";
  const w = Math.max(320, host.clientWidth);
  const mob = w < 560;
  const mm = { ...m, r: mob ? Math.min(m.r, 64) : m.r, l: m.l };
  const svg = d3.select(host).append("svg").attr("class", "chart").attr("viewBox", `0 0 ${w} ${h}`).attr("role", "img");
  const g = svg.append("g").attr("transform", `translate(${mm.l},${mm.t})`);
  return { host, svg, g, w: w - mm.l - mm.r, h: h - mm.t - mm.b, mob };
}
function axes(f, x, y, { xt, yt, xf, yf, ylab } = {}) {
  f.g.append("g").attr("class", "grid").call(d3.axisLeft(y).ticks(yt || 5).tickSize(-f.w).tickFormat(""));
  f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.h})`).call(d3.axisBottom(x).ticks(xt || 6).tickFormat(xf || null).tickSizeOuter(0)).call(g => g.select(".domain").attr("stroke", C.mist));
  f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(yt || 5).tickFormat(yf || null).tickSize(0)).call(g => g.select(".domain").remove()).selectAll("text").attr("dx", -6);
  if (ylab) f.g.append("text").attr("x", 0).attr("y", -6).attr("class", "val").text(ylab).attr("fill", C.graphite);
}

let D, Z;

/* ---------- hero: switchback complication + bias needle ---------- */
function hero() {
  const host = $("#dial"); const S = 340, R = 150, cx = S / 2, cy = S / 2;
  const svg = d3.select(host).append("svg").attr("viewBox", `0 0 ${S} ${S}`).attr("role", "img")
    .attr("aria-label", "A 24-hour dial split into 48 half-hour windows, each assigned at random to treatment (amber) or control (grey).");
  const rng = d3.randomLcg(7); const n = 48;
  const arms = d3.range(n).map(() => rng() < 0.5 ? 1 : 0);
  const arc = d3.arc().innerRadius(R - 22).outerRadius(R).padAngle(0.012).cornerRadius(2);
  const g = svg.append("g").attr("transform", `translate(${cx},${cy})`);
  g.selectAll("path.w").data(arms).join("path").attr("class", "w")
    .attr("d", (a, i) => arc({ startAngle: i / n * 2 * Math.PI, endAngle: (i + 1) / n * 2 * Math.PI }))
    .attr("fill", a => a ? C.amber : "#e8e8ed");
  for (let hr = 0; hr < 24; hr++) {
    const a = hr / 24 * 2 * Math.PI, r1 = R - 30, r2 = R - (hr % 6 ? 34 : 40);
    g.append("line").attr("x1", Math.sin(a) * r1).attr("y1", -Math.cos(a) * r1).attr("x2", Math.sin(a) * r2).attr("y2", -Math.cos(a) * r2)
      .attr("stroke", hr % 6 ? C.mist : C.graphite).attr("stroke-width", hr % 6 ? 1 : 1.5);
    if (hr % 6 === 0) g.append("text").attr("x", Math.sin(a) * (R - 60)).attr("y", -Math.cos(a) * (R - 60) + 4).attr("text-anchor", "middle")
      .attr("font-family", "JetBrains Mono, monospace").attr("font-size", 11).attr("fill", C.graphite).text(String(hr).padStart(2, "0"));
  }
  const hand = g.append("g");
  hand.append("line").attr("y1", 12).attr("y2", -(R - 8)).attr("stroke", C.ink).attr("stroke-width", 1.6).attr("stroke-linecap", "round");
  hand.append("circle").attr("r", 4.5).attr("fill", C.ink);
  hand.append("circle").attr("r", 1.8).attr("fill", "#fff");
  const label = g.append("text").attr("y", 44).attr("text-anchor", "middle").attr("font-family", "Inter Tight, sans-serif").attr("font-size", 13).attr("font-weight", 600);
  const sub = g.append("text").attr("y", 62).attr("text-anchor", "middle").attr("font-family", "Inter Tight, sans-serif").attr("font-size", 11.5).attr("fill", C.graphite);
  let t0 = performance.now();
  const tick = now => {
    const day = ((now - t0) / 24000) % 1; // one simulated day per 24 seconds
    hand.attr("transform", `rotate(${day * 360})`);
    const i = Math.floor(day * n), a = arms[i];
    const mins = Math.floor(day * 1440), hh = String(Math.floor(mins / 60)).padStart(2, "0"), mm = String(mins % 60).padStart(2, "0");
    label.text(a ? "Discount on" : "Discount off").attr("fill", a ? C.amber : C.ink2);
    sub.text(`${hh}:${mm}, window ${i + 1} of 48`);
    if (!reduce) requestAnimationFrame(tick);
  };
  if (reduce) { hand.attr("transform", "rotate(130)"); label.text("Discount on").attr("fill", C.amber); sub.text("30-minute windows"); }
  else requestAnimationFrame(tick);
  needle("#needle", [
    { key: "ab", label: "User A/B", rel: D.results.test.ab_trips.rel_bias },
    { key: "best", label: "30-min switchback + CUPED", rel: D.results.test.best.rel_bias }]);
}

/* bias meter: a gauge from -25% to +75% of the true effect; the needle settles with a damped spring */
function needle(sel, options, { size = 340, interactive = true } = {}) {
  const host = $(sel); host.innerHTML = "";
  const S = size, cx = S / 2, cy = S * 0.62, R = S * 0.42;
  const lo = -0.25, hi = 0.75;
  const ang = v => (-120 + 240 * (Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo)) * Math.PI / 180;
  const svg = d3.select(host).append("svg").attr("viewBox", `0 0 ${S} ${S * 0.86}`).attr("role", "img").attr("aria-label", "Bias meter");
  const g = svg.append("g").attr("transform", `translate(${cx},${cy})`);
  const arcG = d3.arc().innerRadius(R - 8).outerRadius(R);
  g.append("path").attr("d", arcG({ startAngle: ang(lo), endAngle: ang(hi) })).attr("fill", "#ededf0");
  g.append("path").attr("d", arcG({ startAngle: ang(-0.05), endAngle: ang(0.05) })).attr("fill", C.ink);
  g.append("path").attr("d", arcG({ startAngle: ang(0.05), endAngle: ang(hi) })).attr("fill", C.amber4);
  for (let k = Math.round(lo * 20); k <= Math.round(hi * 20); k++) {
    const v = k / 20, a = ang(v), major = k % 5 === 0;
    g.append("line").attr("x1", Math.sin(a) * (R - 14)).attr("y1", -Math.cos(a) * (R - 14)).attr("x2", Math.sin(a) * (R - (major ? 24 : 18))).attr("y2", -Math.cos(a) * (R - (major ? 24 : 18)))
      .attr("stroke", major ? C.graphite : C.mist).attr("stroke-width", major ? 1.4 : 1);
    if (major) g.append("text").attr("x", Math.sin(a) * (R - 40)).attr("y", -Math.cos(a) * (R - 40) + 4).attr("text-anchor", "middle")
      .attr("font-family", "JetBrains Mono, monospace").attr("font-size", 10.5).attr("fill", C.graphite).text(v === 0 ? "truth" : `${v > 0 ? "+" : "\u2212"}${Math.abs(Math.round(v * 100))}%`);
  }
  const hand = g.append("g");
  hand.append("path").attr("d", `M-2.2,10 L0,${-(R - 20)} L2.2,10 Z`).attr("fill", C.amber);
  hand.append("circle").attr("r", 6).attr("fill", C.ink);
  const val = g.append("text").attr("y", 40).attr("text-anchor", "middle").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 30).attr("font-weight", 500).attr("letter-spacing", "-0.03em");
  const cap = g.append("text").attr("y", 60).attr("text-anchor", "middle").attr("font-family", "Inter Tight, sans-serif").attr("font-size", 12).attr("fill", C.graphite).text("bias, % of the true effect");
  let cur = 0, vel = 0, target = 0, raf;
  const draw = () => { hand.attr("transform", `rotate(${ang(cur) * 180 / Math.PI})`); val.text(pct(target, 0)).attr("fill", Math.abs(target) > 0.05 ? C.amber : C.ink); };
  const spring = () => {
    const k = 0.06, damp = 0.82; vel = (vel + (target - cur) * k) * damp; cur += vel;
    draw(); if (Math.abs(vel) > 1e-5 || Math.abs(target - cur) > 1e-4) raf = requestAnimationFrame(spring); else { cur = target; draw(); }
  };
  const set = v => { target = v; if (reduce) { cur = v; draw(); return; } cancelAnimationFrame(raf); raf = requestAnimationFrame(spring); };
  draw();
  if (interactive && options) {
    const bar = d3.select(host).append("div").attr("class", "seg").attr("role", "group").attr("aria-label", "Choose a design").style("display", "flex").style("justify-content", "center").style("margin", "8px auto 0").style("width", "fit-content");
    options.forEach((o, i) => bar.append("button").attr("type", "button").attr("aria-pressed", i === 0).text(o.label).on("click", function () {
      bar.selectAll("button").attr("aria-pressed", false); d3.select(this).attr("aria-pressed", true); set(o.rel);
    }));
    onVisible(host, () => set(options[0].rel));
  }
  return { set };
}

/* ---------- Figure 1: held-out validation week ---------- */
function fig1() {
  const v = D.validation; const n = v.obs.length;
  const f = frame("#fig1", { h: 320, m: { t: 20, r: 96, b: 34, l: 40 } });
  const x = d3.scaleLinear([0, n], [0, f.w]), y = d3.scaleLinear([0, d3.max([...v.obs, ...v.sim]) * 1.1], [f.h, 0]).nice();
  const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  f.g.selectAll("rect.rain").data(v.precip.map((p, i) => [p, i]).filter(d => d[0] >= 1)).join("rect").attr("x", d => x(d[1])).attr("width", Math.max(1, x(1) - x(0))).attr("y", 0).attr("height", f.h).attr("fill", C.amber4);
  axes(f, x, y, { xt: 7, xf: d => days[d / 24] || "", ylab: "minutes" });
  f.g.select(".axis").call(d3.axisBottom(x).tickValues(d3.range(0, 168, 24)).tickFormat(d => days[d / 24]).tickSizeOuter(0));
  const line = d3.line().x((d, i) => x(i + 0.5)).y(d => y(d)).curve(d3.curveMonotoneX);
  f.g.append("path").attr("d", line(v.obs)).attr("fill", "none").attr("stroke", C.graphite).attr("stroke-width", 1.6);
  f.g.append("path").attr("d", line(v.sim)).attr("fill", "none").attr("stroke", C.amber).attr("stroke-width", 1.8);
  f.g.append("text").attr("x", f.w + 6).attr("y", y(v.obs[n - 1]) - 6).attr("class", "lbl").text("TLC records");
  f.g.append("text").attr("x", f.w + 6).attr("y", y(v.sim[n - 1]) + 12).attr("class", "lbl lbl-amber").text("Simulator");
  hover(f, x, n, i => `<b>${days[Math.floor(i / 24)]} ${String(i % 24).padStart(2, "0")}:00</b><br>Real ETA <span class="m">${v.obs[i].toFixed(2)} min</span><br>Simulated <span class="m">${v.sim[i].toFixed(2)} min</span>${v.precip[i] >= 1 ? `<br>Rain <span class="m">${v.precip[i].toFixed(1)} mm</span>` : ""}`, i => [v.obs[i], v.sim[i]].map(y));
}
function hover(f, x, n, html, ys) {
  const tip = tooltip(f.host);
  const rule = f.g.append("line").attr("y1", 0).attr("y2", f.h).attr("stroke", C.ink).attr("stroke-width", 1).attr("opacity", 0);
  const dots = f.g.append("g");
  f.g.append("rect").attr("width", f.w).attr("height", f.h).attr("fill", "transparent").style("cursor", "crosshair")
    .on("pointermove", ev => {
      const [mx] = d3.pointer(ev); const i = Math.max(0, Math.min(n - 1, Math.floor(x.invert(mx))));
      rule.attr("x1", x(i + 0.5)).attr("x2", x(i + 0.5)).attr("opacity", 0.25);
      dots.selectAll("circle").data(ys(i)).join("circle").attr("cx", x(i + 0.5)).attr("cy", d => d).attr("r", 3.5).attr("fill", (d, k) => k ? C.amber : C.graphite);
      const sc = f.host.clientWidth / (f.w + 1e-9) * 0 + (f.host.getBoundingClientRect().width / f.svg.attr("viewBox").split(" ")[2]);
      tip.show(html(i), (x(i + 0.5) + 40) * sc, d3.min(ys(i)) * sc + 20);
    })
    .on("pointerleave", () => { tip.hide(); rule.attr("opacity", 0); dots.selectAll("circle").remove(); });
}

/* ---------- Figure 2: A/B vs truth, every week ---------- */
function fig2(split = "test") {
  const rows = D.ab_weeks[split];
  const f = frame("#fig2", { h: 330, m: { t: 20, r: 150, b: 34, l: 40 } });
  const x = d3.scaleBand(rows.map(d => d.week), [0, f.w]).padding(0.3);
  const y = d3.scaleLinear([0, d3.max(rows, d => d.ab) * 1.15], [f.h, 0]).nice();
  axes(f, d3.scaleLinear([0, 1], [0, f.w]), y, { yf: d => `${(d * 100).toFixed(0)}%`, ylab: "effect on trips" });
  f.g.selectAll(".axis").filter((d, i) => i === 0).remove();
  f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.h})`).call(d3.axisBottom(x).tickValues(rows.filter((d, i) => i % (f.mob ? 8 : 4) === 0).map(d => d.week))
    .tickFormat(w => d3.timeFormat("%b %d")(new Date(w + "T00:00"))).tickSizeOuter(0)).call(g => g.select(".domain").attr("stroke", C.mist));
  const cx = d => x(d.week) + x.bandwidth() / 2;
  const gg = f.g.append("g");
  const seg = gg.selectAll("line").data(rows).join("line").attr("x1", cx).attr("x2", cx).attr("y1", d => y(d.gte)).attr("y2", d => y(d.gte)).attr("stroke", C.amber3).attr("stroke-width", 2);
  gg.selectAll("circle.t").data(rows).join("circle").attr("class", "t").attr("cx", cx).attr("cy", d => y(d.gte)).attr("r", 4).attr("fill", C.ink);
  const ab = gg.selectAll("circle.a").data(rows).join("circle").attr("class", "a").attr("cx", cx).attr("cy", d => y(d.gte)).attr("r", 4).attr("fill", C.amber);
  const last = rows[rows.length - 1];
  const la = f.g.append("text").attr("x", f.w + 8).attr("y", y(last.ab) + 4).attr("class", "lbl lbl-amber").text("A/B estimate").attr("opacity", 0);
  f.g.append("text").attr("x", f.w + 8).attr("y", y(last.gte) + 4).attr("class", "lbl lbl-ink").text("True effect");
  const go = () => {
    const t = d3.transition().duration(reduce ? 0 : 1100).ease(d3.easeCubicOut);
    seg.transition(t).delay((d, i) => reduce ? 0 : i * 18).attr("y2", d => y(d.ab));
    ab.transition(t).delay((d, i) => reduce ? 0 : i * 18).attr("cy", d => y(d.ab));
    la.transition(t).delay(reduce ? 0 : 600).attr("opacity", 1);
  };
  onVisible(f.host, go);
  const tip = tooltip(f.host);
  f.g.selectAll("rect.hit").data(rows).join("rect").attr("class", "hit").attr("x", d => x(d.week) - x.step() * 0.15).attr("width", x.step()).attr("y", 0).attr("height", f.h).attr("fill", "transparent")
    .on("pointermove", (ev, d) => {
      const sc = f.host.getBoundingClientRect().width / +f.svg.attr("viewBox").split(" ")[2];
      tip.show(`<b>Week of ${d3.timeFormat("%b %d, %Y")(new Date(d.week + "T00:00"))}</b><br>True effect <span class="m">${pct(d.gte, 2)}</span><br>A/B estimate <span class="m">${pct(d.ab, 2)}</span><br>Overstated by <span class="m">${pct(d.ab / d.gte - 1, 0, false)}</span>`, (cx(d) + 40) * sc, y(d.ab) * sc + 20);
    }).on("pointerleave", () => tip.hide());
}

/* ---------- Figure 3: by hour of day ---------- */
function fig3() {
  const d = D.diagnostics.hour;
  const f = frame("#fig3", { h: 300, m: { t: 20, r: 70, b: 34, l: 40 } });
  const x = d3.scaleLinear([0, 23], [0, f.w]), y = d3.scaleLinear([Math.min(0, d3.min(d.gte)), d3.max(d.ab) * 1.1], [f.h, 0]).nice();
  axes(f, x, y, { xt: 8, xf: h => `${String(h).padStart(2, "0")}:00`, yf: v => `${(v * 100).toFixed(0)}%`, ylab: "effect on trips" });
  const area = d3.area().x((v, i) => x(i)).y0((v, i) => y(d.gte[i])).y1(v => y(v)).curve(d3.curveMonotoneX);
  f.g.append("path").attr("d", area(d.ab)).attr("fill", C.amber4);
  const line = d3.line().x((v, i) => x(i)).y(v => y(v)).curve(d3.curveMonotoneX);
  f.g.append("path").attr("d", line(d.gte)).attr("fill", "none").attr("stroke", C.ink).attr("stroke-width", 2);
  f.g.append("path").attr("d", line(d.ab)).attr("fill", "none").attr("stroke", C.amber).attr("stroke-width", 2);
  f.g.append("text").attr("x", f.w + 6).attr("y", y(d.ab[23]) + 4).attr("class", "lbl lbl-amber").text("A/B");
  f.g.append("text").attr("x", f.w + 6).attr("y", y(d.gte[23]) + 4).attr("class", "lbl lbl-ink").text("Truth");
  const xb = d3.scaleLinear([0, 24], [0, f.w * 24 / 23]);
  hover(f, xb, 24, i => `<b>${String(i).padStart(2, "0")}:00</b><br>A/B <span class="m">${pct(d.ab[i], 2)}</span><br>Truth <span class="m">${pct(d.gte[i], 2)}</span><br>Trips per hour <span class="m">${Math.round(d.trips_c[i]).toLocaleString()}</span>`, i => [y(d.gte[i]), y(d.ab[i])]);
  f.g.selectAll("line[y1='0']").filter(function () { return this.getAttribute("x1") == null; });
}

/* ---------- Figure 4: carryover ---------- */
function fig4() {
  const c = D.diagnostics.carry, n = c.CT.mean.length;
  const xs = d3.range(n).map(i => (i - n / 2) * 15 + 7.5);
  const f = frame("#fig4", { h: 330, m: { t: 20, r: 170, b: 46, l: 44 } });
  const all = [...c.CT.mean, ...c.TC.mean];
  const x = d3.scaleLinear([xs[0] - 7.5, xs[n - 1] + 7.5], [0, f.w]), y = d3.scaleLinear([Math.min(-0.01, d3.min(all)) * 1.2, d3.max(all) * 1.2], [f.h, 0]).nice();
  axes(f, x, y, { xt: 8, xf: v => `${v > 0 ? "+" : ""}${v}`, yf: v => `${(v * 100).toFixed(0)}%`, ylab: "trips vs all-control run" });
  f.g.append("rect").attr("x", x(0)).attr("width", x(15) - x(0)).attr("y", 0).attr("height", f.h).attr("fill", C.haze);
  f.g.append("line").attr("x1", x(0)).attr("x2", x(0)).attr("y1", 0).attr("y2", f.h).attr("stroke", C.ink).attr("stroke-width", 1);
  f.g.append("text").attr("x", x(0) + 6).attr("y", 12).attr("class", "val").text("switch");
  [D.diagnostics.gte, 0].forEach(v => f.g.append("line").attr("x1", 0).attr("x2", f.w).attr("y1", y(v)).attr("y2", y(v)).attr("stroke", C.graphite).attr("stroke-dasharray", "3 4").attr("stroke-width", 1));
  f.g.append("text").attr("x", f.w).attr("y", f.h + 34).attr("text-anchor", "end").attr("class", "val").text("minutes since the switch");
  const line = d3.line().x((v, i) => x(xs[i])).y(v => y(v)).curve(d3.curveMonotoneX);
  const series = [["CT", C.amber, "Control to treatment"], ["TC", C.slate, "Treatment to control"]];
  series.forEach(([k, col, lab]) => {
    const p = f.g.append("path").attr("d", line(c[k].mean)).attr("fill", "none").attr("stroke", col).attr("stroke-width", 2.2);
    const L = p.node().getTotalLength();
    if (!reduce) { p.attr("stroke-dasharray", `${L} ${L}`).attr("stroke-dashoffset", L); onVisible(f.host, () => p.transition().duration(1600).ease(d3.easeCubicInOut).attr("stroke-dashoffset", 0)); }
    f.g.selectAll(null).data(c[k].mean).join("circle").attr("cx", (v, i) => x(xs[i])).attr("cy", v => y(v)).attr("r", 2.8).attr("fill", col);
    f.g.append("text").attr("x", f.w + 8).attr("y", y(c[k].mean[n - 1]) + 4).attr("class", "lbl").attr("fill", col).text(f.mob ? (k === "CT" ? "to T" : "to C") : lab);
  });
  const xb = d3.scaleLinear([0, n], [0, f.w]);
  hover(f, xb, n, i => `<b>${xs[i] - 7.5 >= 0 ? "+" : ""}${xs[i] - 7.5} to ${xs[i] + 7.5 > 0 ? "+" : ""}${xs[i] + 7.5} min</b><br>C to T <span class="m">${pct(c.CT.mean[i], 2)}</span><br>T to C <span class="m">${pct(c.TC.mean[i], 2)}</span>`, i => [y(c.TC.mean[i]), y(c.CT.mean[i])]);
}

/* ---------- Figure 5: window sweet spot (slider recomputes) ---------- */
function fig5() {
  const W = D.windows.test;
  const state = { L: 30, est: "cuped", burn: 15 };
  const slider = $("#win-slider"), out = $("#win-out");
  const get = (L, est, burn) => { const r = W[L][est]; return r[String(Math.min(burn, L === 15 ? 0 : burn))] || r["0"]; };
  const draw = () => {
    const stack = $("#fig5").clientWidth < 640;
    $("#fig5").style.aspectRatio = stack ? "1040 / 1300" : "1040 / 330";
    const f = frame("#fig5", { h: stack ? 650 : 340, m: { t: 34, r: 24, b: 44, l: 52 } });
    const gap = stack ? 70 : 48, half = stack ? f.w : (f.w - gap) / 2, ph = stack ? (f.h - gap) / 2 : f.h;
    const panels = [["rel_bias", "Bias, % of the true effect", v => `${(v * 100).toFixed(0)}%`], ["sd", "Noise: SD of a one-week estimate", v => `${(v * 100).toFixed(0)} pp`]];
    panels.forEach(([key, title, fmt], pi) => {
      const g = f.g.append("g").attr("transform", stack ? `translate(0,${pi * (ph + gap)})` : `translate(${pi * (half + gap)},0)`);
      const fh = ph;
      const x = d3.scalePoint(WIN.map(String), [0, half]).padding(0.3);
      const vals = WIN.flatMap(L => ["dm", "cuped"].flatMap(e => { const r = get(L, e, state.burn); return key === "rel_bias" ? [r.rel_bias - 2 * r.mcse, r.rel_bias + 2 * r.mcse] : [r[key]]; }));
      const y = d3.scaleLinear([Math.min(0, d3.min(vals)), d3.max(vals) * 1.12], [fh, 0]).nice();
      g.append("g").attr("class", "grid").call(d3.axisLeft(y).ticks(5).tickSize(-half).tickFormat(""));
      g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(5).tickFormat(fmt).tickSize(0)).call(a => a.select(".domain").remove()).selectAll("text").attr("dx", -6);
      g.append("g").attr("class", "axis").attr("transform", `translate(0,${fh})`).call(d3.axisBottom(x).tickFormat(L => ({ 15: "15m", 30: "30m", 60: "1h", 120: "2h", 240: "4h", 480: "8h", 1440: "24h" })[L]).tickSizeOuter(0)).call(a => a.select(".domain").attr("stroke", C.mist));
      g.append("text").attr("y", -10).attr("class", "lbl lbl-ink").text(title);
      if (key === "rel_bias") g.append("line").attr("x1", 0).attr("x2", half).attr("y1", y(0)).attr("y2", y(0)).attr("stroke", C.ink);
      ["dm", "cuped"].forEach(e => {
        const pts = WIN.map(L => [x(String(L)), y(get(L, e, state.burn)[key])]);
        const col = e === "cuped" ? C.amber : C.graphite;
        if (key === "rel_bias") g.selectAll(null).data(WIN).join("line").attr("x1", L => x(String(L))).attr("x2", L => x(String(L)))
          .attr("y1", L => y(get(L, e, state.burn).rel_bias - 2 * get(L, e, state.burn).mcse)).attr("y2", L => y(get(L, e, state.burn).rel_bias + 2 * get(L, e, state.burn).mcse))
          .attr("stroke", col).attr("stroke-width", 1).attr("opacity", e === state.est ? 0.6 : 0.25);
        g.append("path").attr("d", d3.line().curve(d3.curveMonotoneX)(pts)).attr("fill", "none").attr("stroke", col).attr("stroke-width", e === state.est ? 2.4 : 1.4).attr("opacity", e === state.est ? 1 : 0.45);
        g.selectAll(null).data(pts).join("circle").attr("cx", p => p[0]).attr("cy", p => p[1]).attr("r", 3).attr("fill", col).attr("opacity", e === state.est ? 1 : 0.45);
        if (pi === 1) g.append("text").attr("x", pts[pts.length - 1][0] - 4).attr("y", pts[pts.length - 1][1] - 10).attr("text-anchor", "end").attr("class", "lbl").attr("fill", col).text(e === "cuped" ? "CUPED" : "Plain");
      });
      const cur = get(state.L, state.est, state.burn);
      const px = x(String(state.L)), py = y(cur[key]);
      g.append("line").attr("x1", px).attr("x2", px).attr("y1", 0).attr("y2", fh).attr("stroke", C.amber).attr("stroke-opacity", 0.25).attr("stroke-width", 10);
      g.append("circle").attr("cx", px).attr("cy", py).attr("r", 6.5).attr("fill", "#fff").attr("stroke", state.est === "cuped" ? C.amber : C.graphite).attr("stroke-width", 2.5);
      g.append("text").attr("x", px + (px > half * 0.7 ? -10 : 10)).attr("y", py - 10).attr("text-anchor", px > half * 0.7 ? "end" : "start").attr("class", "val halo").attr("fill", C.ink)
        .text(key === "rel_bias" ? pct(cur.rel_bias, 1) : pp(cur.sd, 2));
    });
    const cur = get(state.L, state.est, state.burn);
    out.textContent = winLabel(state.L);
    $("#win-read").innerHTML = `${winLabel(state.L)} windows, ${state.est === "cuped" ? "CUPED" : "plain difference in means"}, ${state.L === 15 ? "no" : state.burn + "-minute"} burn-in: bias <b class="mono">${pct(cur.rel_bias, 1)}</b> of the true effect, SD <b class="mono">${pp(cur.sd, 2)}</b>, 95% CI coverage <b class="mono">${(cur.coverage * 100).toFixed(1)}%</b>. Vertical bars on the bias panel: &plusmn;2 Monte Carlo standard errors.`;
    miniDial(state.L);
  };
  slider.addEventListener("input", () => { state.L = WIN[+slider.value]; draw(); });
  $$("#est-seg button").forEach(b => b.addEventListener("click", () => { $$("#est-seg button").forEach(x => x.setAttribute("aria-pressed", x === b)); state.est = b.dataset.v; draw(); }));
  $$("#burn-seg button").forEach(b => b.addEventListener("click", () => { $$("#burn-seg button").forEach(x => x.setAttribute("aria-pressed", x === b)); state.burn = +b.dataset.v; draw(); }));
  draw();
  window.addEventListener("resize", debounce(draw, 200));
}
function miniDial(L) {
  const host = $("#mini-dial"); host.innerHTML = "";
  const S = 120, R = 54, n = Math.round(1440 / L);
  const svg = d3.select(host).append("svg").attr("viewBox", `0 0 ${S} ${S}`).attr("aria-hidden", "true");
  const g = svg.append("g").attr("transform", `translate(${S / 2},${S / 2})`);
  const rng = d3.randomLcg(11);
  const arc = d3.arc().innerRadius(R - 12).outerRadius(R).padAngle(n > 60 ? 0 : 0.02);
  g.selectAll("path").data(d3.range(n)).join("path").attr("d", i => arc({ startAngle: i / n * 2 * Math.PI, endAngle: (i + 1) / n * 2 * Math.PI }))
    .attr("fill", () => rng() < 0.5 ? C.amber : "#e8e8ed");
  g.append("text").attr("text-anchor", "middle").attr("y", 5).attr("font-family", "JetBrains Mono, monospace").attr("font-size", 13).attr("fill", C.ink).text(n);
  g.append("text").attr("text-anchor", "middle").attr("y", 20).attr("font-family", "Inter Tight, sans-serif").attr("font-size", 9).attr("fill", C.graphite).text("per day");
}

/* ---------- Figure 6: CUPED distributions ---------- */
function fig6() {
  const dev = D.cuped_dev; let mode = "dm";
  const f = frame("#fig6", { h: 300, m: { t: 20, r: 24, b: 40, l: 24 } });
  const lim = 0.16;
  const x = d3.scaleLinear([-lim, lim], [0, f.w]);
  const bins = d3.bin().domain([-lim, lim]).thresholds(d3.range(-lim, lim + 1e-9, 0.005));
  const hist = k => bins(dev[k].map(v => Math.max(-lim + 1e-6, Math.min(lim - 1e-6, v))));
  const H = { dm: hist("dm"), cuped: hist("cuped") };
  const y = d3.scaleLinear([0, d3.max(H.cuped, b => b.length) * 1.08], [f.h, 0]);
  f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.h})`).call(d3.axisBottom(x).ticks(8).tickFormat(v => `${v > 0 ? "+" : ""}${(v * 100).toFixed(0)}`).tickSizeOuter(0)).call(a => a.select(".domain").attr("stroke", C.mist));
  f.g.append("text").attr("x", f.w / 2).attr("y", f.h + 34).attr("text-anchor", "middle").attr("class", "val").text("estimate minus true effect, percentage points");
  const bars = f.g.append("g").selectAll("rect").data(H.dm).join("rect").attr("x", b => x(b.x0) + 0.5).attr("width", b => Math.max(0, x(b.x1) - x(b.x0) - 1)).attr("y", f.h).attr("height", 0).attr("rx", 1.5);
  f.g.append("line").attr("x1", x(0)).attr("x2", x(0)).attr("y1", -6).attr("y2", f.h).attr("stroke", C.ink);
  f.g.append("text").attr("x", x(0)).attr("y", -10).attr("text-anchor", "middle").attr("class", "lbl lbl-ink").text("truth");
  const sdl = f.g.append("text").attr("x", f.w).attr("y", 10).attr("text-anchor", "end").attr("class", "val");
  const sd = a => Math.sqrt(d3.variance(a));
  const update = () => {
    bars.data(H[mode]).transition().duration(reduce ? 0 : 700).ease(d3.easeCubicInOut).attr("y", b => y(b.length)).attr("height", b => f.h - y(b.length)).attr("fill", mode === "cuped" ? C.amber : C.graphite);
    sdl.text(`RMS error ${pp(Math.sqrt(d3.mean(dev[mode], v => v * v)), 2)}, ${dev[mode].length} runs`).attr("fill", mode === "cuped" ? C.amber : C.ink2);
  };
  $$("#cuped-seg button").forEach(b => b.addEventListener("click", () => { $$("#cuped-seg button").forEach(x => x.setAttribute("aria-pressed", x === b)); mode = b.dataset.v; update(); }));
  onVisible(f.host, update);
}

/* ---------- Figure 7: geo clusters map (toggle recolours, numbers update) ---------- */
function fig7() {
  const host = $("#fig7-map"); const w = host.clientWidth, h = Math.round(w * 1.02);
  const svg = d3.select(host).append("svg").attr("viewBox", `0 0 ${w} ${h}`).attr("role", "img").attr("aria-label", "Map of New York taxi zones coloured by geographic cluster");
  const proj = d3.geoIdentity().reflectY(true).fitSize([w, h], Z);
  const path = d3.geoPath(proj);
  const pal = ["#c2410c", "#f97316", "#fdba74", "#9a3412", "#fed7aa", "#6e6e73", "#a1a1a6", "#48484a", "#3a5a7a", "#8aa4bf", "#ea580c", "#d6d6db"];
  const feats = Z.features.filter(f => D.geo.zone.map[String(f.id)] != null);
  const zones = svg.append("g").selectAll("path").data(feats).join("path").attr("d", path).attr("stroke", "#fff").attr("stroke-width", 0.5);
  const tip = tooltip(host);
  zones.on("pointermove", (ev, f) => { const [mx, my] = d3.pointer(ev, host); tip.show(`<b>${f.properties.name}</b><br>${f.properties.borough}<br>Cluster <span class="m">${D.geo[cur].map[String(f.id)] + 1}</span> of ${D.geo[cur].k}`, mx, my); })
    .on("pointerleave", () => tip.hide());
  let cur = "leiden15";
  const set = g => {
    cur = g; const m = D.geo[g].map;
    const colour = c => g === "zone" ? d3.interpolateRgb("#fde7d6", "#c2410c")((c * 0.618) % 1) : pal[c % pal.length];
    zones.transition().duration(reduce ? 0 : 600).attr("fill", f => colour(m[String(f.id)]));
    const r = D.geo[g];
    $("#geo-k").textContent = r.k; $("#geo-within").textContent = `${(r.within_share * 100).toFixed(0)}%`;
    $("#geo-bias").textContent = pct(r.cuped.rel_bias, 0); $("#geo-sd").textContent = pp(r.cuped.sd, 1);
  };
  $$("#geo-seg button").forEach(b => b.addEventListener("click", () => { $$("#geo-seg button").forEach(x => x.setAttribute("aria-pressed", x === b)); set(b.dataset.v); }));
  set(cur);
}

/* ---------- Figure 8: frontier of all designs, linked to the table ---------- */
function fig8() {
  const rows = D.designs.test.filter(d => d.estimator !== "cuped1w");
  const best = {};
  rows.forEach(r => { const k = r.design; if (!best[k] || r.rmse < best[k].rmse) best[k] = r; });
  best[D.chosen.design] = rows.find(r => r.design === D.chosen.design && r.estimator === D.chosen.estimator && r.burn === D.chosen.burn);
  const pts = Object.values(best).filter(d => d.sd != null);
  const f = frame("#fig8", { h: 360, m: { t: 20, r: 24, b: 44, l: 56 } });
  const x = d3.scaleLinear([0, d3.max(pts, d => Math.abs(d.rel_bias)) * 1.1], [0, f.w]).nice();
  const y = d3.scaleLog([d3.min(pts, d => d.sd) * 0.7, d3.max(pts, d => d.sd) * 1.4], [f.h, 0]);
  const yt = [0.0005, 0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1].filter(v => v >= y.domain()[0] && v <= y.domain()[1]);
  f.g.append("g").attr("class", "grid").call(d3.axisLeft(y).tickValues(yt).tickSize(-f.w).tickFormat(""));
  f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.h})`).call(d3.axisBottom(x).ticks(6).tickFormat(v => `${(v * 100).toFixed(0)}%`).tickSizeOuter(0)).call(g => g.select(".domain").attr("stroke", C.mist));
  f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).tickValues(yt).tickFormat(v => `${+(v * 100).toFixed(2)} pp`).tickSize(0)).call(g => g.select(".domain").remove()).selectAll("text").attr("dx", -6);
  f.g.append("text").attr("x", 0).attr("y", -6).attr("class", "val").text("noise (SD, log scale)");
  f.g.append("text").attr("x", f.w).attr("y", f.h + 36).attr("text-anchor", "end").attr("class", "val").text("|bias|, % of the true effect");
  f.g.append("rect").attr("x", 0).attr("y", 0).attr("width", x(0.05)).attr("height", f.h).attr("fill", C.haze);
  f.g.append("text").attr("x", 6).attr("y", f.h - 8).attr("class", "val").text("within 5%");
  const tip = tooltip(f.host);
  const dots = f.g.selectAll("circle.p").data(pts).join("circle").attr("class", "p").attr("cx", d => x(Math.abs(d.rel_bias))).attr("cy", d => y(d.sd)).attr("r", 6)
    .attr("fill", d => d.design === D.chosen.design ? C.amber : (d.design === "ab" ? C.ink : "#fff")).attr("stroke", d => d.design === "ab" ? C.ink : C.amber).attr("stroke-width", 1.8)
    .attr("tabindex", 0).attr("role", "button").attr("aria-label", d => `${DESIGN_NAME(d.design)}: bias ${pct(d.rel_bias, 0)}, SD ${pp(d.sd)}`);
  const sc = () => f.host.getBoundingClientRect().width / +f.svg.attr("viewBox").split(" ")[2];
  const focus = d => {
    dots.attr("r", p => p === d ? 9 : 6);
    $$("#design-table tbody tr").forEach(tr => tr.classList.toggle("hl", tr.dataset.d === d.design));
    tip.show(`<b>${DESIGN_NAME(d.design)}</b>${d.estimator === "cuped" ? ", CUPED" : ""}${d.burn ? `, ${d.burn}-min burn-in` : ""}<br>Bias <span class="m">${pct(d.rel_bias, 1)}</span> &middot; SD <span class="m">${pp(d.sd)}</span><br>CI coverage <span class="m">${(d.coverage * 100).toFixed(1)}%</span>`,
      (x(Math.abs(d.rel_bias)) + 56) * sc(), y(d.sd) * sc() + 20);
  };
  const blur = () => { dots.attr("r", 6); $$("#design-table tbody tr").forEach(tr => tr.classList.remove("hl")); tip.hide(); };
  dots.on("pointerenter focus", (ev, d) => focus(d)).on("pointerleave blur", blur);
  const lab = pts.filter(d => ["ab", D.chosen.design, "geo_zone", "geo_leiden5"].includes(d.design));
  const right = d => x(Math.abs(d.rel_bias)) > f.w * 0.62;
  f.g.selectAll("text.pl").data(lab).join("text").attr("class", "val halo").attr("x", d => x(Math.abs(d.rel_bias)) + (right(d) ? -10 : 10)).attr("y", d => y(d.sd) + 4)
    .attr("text-anchor", d => right(d) ? "end" : "start")
    .attr("fill", d => d.design === D.chosen.design ? C.amber : C.ink2).text(d => d.design === D.chosen.design ? "chosen design" : DESIGN_NAME(d.design));
  // table
  const order = pts.slice().sort((a, b) => a.rmse - b.rmse);
  const tb = d3.select("#design-table tbody");
  tb.selectAll("tr").data(order).join("tr").attr("data-d", d => d.design).html(d => `<td>${DESIGN_NAME(d.design)}</td><td>${d.estimator === "cuped" ? "CUPED" : "plain"}${d.burn ? `, ${d.burn}m burn` : ""}</td><td class="n">${pct(d.rel_bias, 1)}</td><td class="n">${pp(d.sd)}</td><td class="n">${pp(d.rmse)}</td><td class="n">${(d.coverage * 100).toFixed(0)}%</td>`)
    .on("pointerenter", (ev, d) => focus(d)).on("pointerleave", blur);
}

/* ---------- Design calculator ---------- */
function calculator() {
  const W = D.windows.test;
  const st = { eff: 3, days: 14, L: 30, cuped: true, design: "sb" };
  const m = needle("#calc-meter", null, { size: 360, interactive: false });
  const Phi = z => 0.5 * (1 + erf(z / Math.SQRT2));
  const upd = () => {
    let r;
    if (st.design === "ab") r = D.results.test.ab_trips;
    else { const e = W[st.L][st.cuped ? "cuped" : "dm"]; r = e[st.L === 15 ? "0" : "15"]; }
    const tau = st.eff / 100, mean = tau * (1 + r.rel_bias), se = r.sd * Math.sqrt(7 / st.days);
    const power = 1 - Phi(1.96 - mean / se) + Phi(-1.96 - mean / se);
    const mde = 2.8 * se / (1 + r.rel_bias);
    $("#c-eff-out").textContent = `${st.eff.toFixed(1)}%`; $("#c-days-out").textContent = `${st.days} days`; $("#c-win-out").textContent = winLabel(st.L);
    $("#c-est").textContent = pct(mean, 2); $("#c-se").textContent = pp(se, 2); $("#c-power").textContent = `${(power * 100).toFixed(0)}%`; $("#c-mde").textContent = pct(mde, 1, false);
    m.set(r.rel_bias);
    const v = $("#c-verdict");
    if (Math.abs(r.rel_bias) > 0.1) v.textContent = `Precise but wrong: this design reads ${pct(r.rel_bias, 0)} away from the true effect, and running longer does not fix bias.`;
    else if (power < 0.8) v.textContent = `Close to unbiased, but underpowered: ${(power * 100).toFixed(0)}% chance of detecting a ${st.eff.toFixed(1)}% effect. Run longer${st.cuped || st.design === "ab" ? "" : " or turn on CUPED"}.`;
    else v.textContent = `Unbiased within ${pct(Math.abs(r.rel_bias), 0, false)} and ${(power * 100).toFixed(0)}% power. A sound design for this effect size.`;
    $$(".calc .sb-only").forEach(e => e.style.opacity = st.design === "ab" ? 0.35 : 1);
    $$(".calc .sb-only input, .calc .sb-only button").forEach(e => e.disabled = st.design === "ab");
  };
  $("#c-eff").addEventListener("input", e => { st.eff = +e.target.value; upd(); });
  $("#c-days").addEventListener("input", e => { st.days = +e.target.value; upd(); });
  $("#c-win").addEventListener("input", e => { st.L = WIN[+e.target.value]; upd(); });
  $$("#c-design button").forEach(b => b.addEventListener("click", () => { $$("#c-design button").forEach(x => x.setAttribute("aria-pressed", x === b)); st.design = b.dataset.v; upd(); }));
  $$("#c-cuped button").forEach(b => b.addEventListener("click", () => { $$("#c-cuped button").forEach(x => x.setAttribute("aria-pressed", x === b)); st.cuped = b.dataset.v === "on"; upd(); }));
  onVisible($("#calc-meter"), upd);
  upd();
}
function erf(x) { const s = Math.sign(x); x = Math.abs(x); const t = 1 / (1 + 0.3275911 * x);
  const y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x); return s * y; }
function debounce(fn, ms) { let t; return () => { clearTimeout(t); t = setTimeout(fn, ms); }; }

/* ---------- boot ---------- */
async function boot() {
  [D, Z] = await Promise.all([fetch("data/site.json").then(r => r.json()), fetch("data/zones_stateplane.json").then(r => r.json())]);
  $$(".ticker").forEach(el => onVisible(el, () => ticker(el)));
  hero(); fig1(); fig2(); fig3(); fig4(); fig5(); fig6(); fig7(); fig8(); calculator();
  $$("#ab-seg button").forEach(b => b.addEventListener("click", () => { $$("#ab-seg button").forEach(x => x.setAttribute("aria-pressed", x === b)); fig2(b.dataset.v); }));
  const re = debounce(() => { fig1(); fig2($("#ab-seg [aria-pressed=true]").dataset.v); fig3(); fig4(); fig6(); fig8(); }, 250);
  let lastW = window.innerWidth; window.addEventListener("resize", () => { if (window.innerWidth !== lastW) { lastW = window.innerWidth; re(); } });
  $$(".reveal").forEach(el => onVisible(el, () => el.classList.add("in"), "0px 0px -8% 0px"));
}
boot();
})();
