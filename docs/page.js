const NAMES = { ecmwf_ifs025: 'ECMWF, Europe', gfs_seamless: 'GFS, USA', icon_seamless: 'ICON, Germany', jma_seamless: 'JMA, Japan',
  gem_seamless: 'GEM, Canada', meteofrance_seamless: 'Météo-France', ukmo_seamless: 'Met Office, UK', cma_grapes_global: 'CMA, China' };
const $ = id => document.getElementById(id);
const deg = x => `${x.toFixed(1)}°`;
const long = d => new Date(d + 'T00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
const AHEAD = { 1: 'One day before', 2: 'Two days before', 3: 'Three days before' };
let data, today, target = 'tmax', city = 'VOVZ';

function drawMap() {
  const p = today.places, lat = p.map(c => c.lat), lon = p.map(c => c.lon);
  const [n, s, e, w] = [Math.max(...lat), Math.min(...lat), Math.max(...lon), Math.min(...lon)];
  $('map').replaceChildren(...p.map(c => {
    const b = document.createElement('button');
    b.type = 'button';
    b.style.left = `${(c.lon - w) / (e - w) * 100}%`;
    b.style.top = `${(n - c.lat) / (n - s) * 100}%`;
    b.setAttribute('aria-pressed', c.id === city);
    const small = document.createElement('small');
    small.textContent = c.name;
    b.append(String(Math.round(c[target].forecast)), small);
    b.onclick = () => { city = c.id; draw(); };
    return b;
  }));
  spread([...$('map').children]);
}

// Cities sit where they are in India, then move just enough that no two labels overlap.
function spread(labels) {
  const W = $('map').clientWidth, H = $('map').clientHeight;
  const box = labels.map(b => ({ b, x: b.offsetLeft, y: b.offsetTop, w: b.offsetWidth + 2, h: b.offsetHeight - 4 }));
  const inside = o => { o.x = Math.min(W - o.w / 2, Math.max(o.w / 2, o.x)); o.y = Math.min(H, Math.max(0, o.y)); };
  box.forEach(inside);
  for (let round = 0; round < 200; round++) {
    let moved = false;
    for (let i = 0; i < box.length; i++) for (let j = i + 1; j < box.length; j++) {
      const p = box[i], q = box[j], dx = q.x - p.x, dy = q.y - p.y;
      const ox = (p.w + q.w) / 2 - Math.abs(dx), oy = (p.h + q.h) / 2 - Math.abs(dy);
      if (ox <= 0 || oy <= 0) continue;
      moved = true;
      if (ox < oy) { const s = (dx < 0 ? -1 : 1) * ox / 2; p.x -= s; q.x += s; } else { const s = (dy < 0 ? -1 : 1) * oy / 2; p.y -= s; q.y += s; }
      inside(p); inside(q);
    }
    if (!moved) break;
  }
  for (const o of box) { o.b.style.left = `${o.x}px`; o.b.style.top = `${o.y}px`; }
}

function drawCity() {
  const c = today.places.find(x => x.id === city) || today.places[0], f = c[target];
  const said = Object.entries(f.models).sort((a, b) => a[1] - b[1]);
  $('name').textContent = c.name;
  $('big').textContent = deg(f.forecast);
  $('said').textContent = `Eight in ten times it should land between ${deg(f.low)} and ${deg(f.high)}. ` +
    `The ${said.length} weather models say anything from ${deg(said[0][1])} to ${deg(said.at(-1)[1])}.`;
  $('missed').textContent = `${AHEAD[today.ahead]}, DayAhead missed ${c.name}’s ${target === 'tmax' ? 'high' : 'low'} by ${f.test.dayahead.toFixed(2)}° on average in 2026. The best weather model here, ${NAMES[f.test.best_model]}, missed by ${f.test.best.toFixed(2)}°.`;
  const values = [...said.map(x => x[1]), f.low, f.high], lo = Math.floor(Math.min(...values)) - .5, hi = Math.ceil(Math.max(...values)) + .5;
  const W = $('strip').parentElement.clientWidth < 600 ? 343 : 720, left = W < 600 ? 130 : 190;
  const x = v => left + (v - lo) / (hi - lo) * (W - left - 20), step = Math.ceil((hi - lo) / (W < 600 ? 4 : 9));
  const bottom = 34 + said.length * 30;
  let svg = '';
  for (let v = Math.ceil(lo); v <= hi; v += step) svg += `<line class="axis" x1="${x(v)}" x2="${x(v)}" y1="30" y2="${bottom}"/><text x="${x(v)}" y="${bottom + 22}" text-anchor="middle">${v}°</text>`;
  svg += `<rect class="range" x="${x(f.low)}" y="30" width="${x(f.high) - x(f.low)}" height="${bottom - 30}"/><line class="mark" x1="${x(f.forecast)}" x2="${x(f.forecast)}" y1="22" y2="${bottom}"/><text class="us" x="${x(f.forecast)}" y="14" text-anchor="middle">DayAhead ${deg(f.forecast)}</text>`;
  said.forEach(([m, v], i) => { const y = 50 + i * 30; svg += `<text class="name" x="0" y="${y + 5}">${NAMES[m]}</text><circle class="dot" cx="${x(v)}" cy="${y}" r="6"><title>${NAMES[m]}: ${deg(v)}</title></circle>`; });
  $('strip').setAttribute('viewBox', `0 0 ${W} ${bottom + 30}`);
  $('strip').innerHTML = svg;
}

function drawScore() {
  const h = data.test.highest, l = data.test.lowest;
  const label = { dayahead: 'DayAhead', average_corrected: 'Average of the models, minus its recent error', average: 'Average of the models', last_known_day: 'Same as the last known day', ...NAMES };
  $('rows').innerHTML = Object.keys(h.error).sort((a, b) => h.error[a] - h.error[b]).map(k =>
    `<tr${k === 'dayahead' ? ' class="us"' : ''}><th scope="row">${label[k]}</th><td class="num">${h.error[k].toFixed(2)}°</td><td class="num">${l.error[k].toFixed(2)}°</td></tr>`).join('');
  $('verdict').textContent = data.verdict;
  const near = { 1: Object.fromEntries(['highest', 'lowest'].map(t => [t, { error: data.test[t].error }])), ...data.further };
  $('further').innerHTML = Object.entries(near).map(([a, x]) => `<tr><th scope="row">${AHEAD[a]}</th>` +
    ['highest', 'lowest'].flatMap(t => ['dayahead', 'average_corrected'].map(k => `<td class="num">${x[t].error[k].toFixed(2)}°</td>`)).join('') + '</tr>').join('');
  const r = data.record[1]?.tmax;
  $('live').textContent = r ? `Live since ${long(data.live_since)}: ${r.forecasts} forecasts of the next day’s high checked over ${r.days} ${r.days === 1 ? 'day' : 'days'}. DayAhead missed by ${r.error.forecast.toFixed(2)}° on average, the plain average by ${r.error.average.toFixed(2)}°.`
    : `The live record starts with the forecast for ${long(data.live_since)}. The first score appears once the airports have measured that day.`;
}

const dayName = (d, weekday, month) => new Date(d + 'T00:00').toLocaleDateString('en-GB', { weekday, day: 'numeric', month });

function drawDays() {
  $('day').textContent = `${dayName(today.day, 'long', 'long')}, °C`;
  $('days').replaceChildren(...data.days.map(d => {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = dayName(d.day, 'short');
    b.setAttribute('aria-pressed', d === today);
    b.onclick = () => { today = d; draw(); $('days').querySelector('[aria-pressed="true"]').focus(); };
    return b;
  }));
}

function draw() {
  drawDays();
  document.querySelectorAll('[data-t]').forEach(b => b.setAttribute('aria-pressed', b.dataset.t === target));
  drawMap(); drawCity();
}

let width = innerWidth;
addEventListener('resize', () => { if (data && innerWidth !== width) { width = innerWidth; draw(); } });
document.fonts?.ready.then(() => data && draw());
document.querySelectorAll('[data-t]').forEach(b => b.onclick = () => { target = b.dataset.t; draw(); });
fetch('data.json', { cache: 'no-cache' }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(d => {
  data = d;
  today = d.days[0];
  draw(); drawScore();
}).catch(() => { $('day').textContent = 'The forecast could not be loaded. Please reload the page.'; });
