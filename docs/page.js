const NAMES = { ecmwf_ifs025: 'ECMWF, Europe', gfs_seamless: 'GFS, USA', icon_seamless: 'ICON, Germany', jma_seamless: 'JMA, Japan',
  gem_seamless: 'GEM, Canada', meteofrance_seamless: 'Météo-France', ukmo_seamless: 'Met Office, UK', cma_grapes_global: 'CMA, China' };
const $ = id => document.getElementById(id);
const deg = x => `${x.toFixed(1)}°`;
let data, target = 'tmax', city = 'VOVZ';

function drawMap() {
  const p = data.places, lat = p.map(c => c.lat), lon = p.map(c => c.lon);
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
}

function drawCity() {
  const c = data.places.find(x => x.id === city) || data.places[0], f = c[target];
  const said = Object.entries(f.models).sort((a, b) => a[1] - b[1]);
  $('name').textContent = c.name;
  $('big').textContent = deg(f.forecast);
  $('said').textContent = `Eight in ten times it should land between ${deg(f.low)} and ${deg(f.high)}. ` +
    `The ${said.length} weather models say anything from ${deg(said[0][1])} to ${deg(said.at(-1)[1])}.`;
  const values = [...said.map(x => x[1]), f.low, f.high], lo = Math.floor(Math.min(...values)) - .5, hi = Math.ceil(Math.max(...values)) + .5;
  const x = v => 190 + (v - lo) / (hi - lo) * 510, step = hi - lo > 9 ? 2 : 1;
  const bottom = 34 + said.length * 30;
  let svg = '';
  for (let v = Math.ceil(lo); v <= hi; v += step) svg += `<line class="axis" x1="${x(v)}" x2="${x(v)}" y1="30" y2="${bottom}"/><text x="${x(v)}" y="${bottom + 22}" text-anchor="middle">${v}°</text>`;
  svg += `<rect class="range" x="${x(f.low)}" y="30" width="${x(f.high) - x(f.low)}" height="${bottom - 30}"/><line class="mark" x1="${x(f.forecast)}" x2="${x(f.forecast)}" y1="22" y2="${bottom}"/><text class="us" x="${x(f.forecast)}" y="14" text-anchor="middle">Repu ${deg(f.forecast)}</text>`;
  said.forEach(([m, v], i) => { const y = 50 + i * 30; svg += `<text class="name" x="0" y="${y + 5}">${NAMES[m]}</text><circle class="dot" cx="${x(v)}" cy="${y}" r="6"><title>${NAMES[m]}: ${deg(v)}</title></circle>`; });
  $('strip').setAttribute('viewBox', `0 0 720 ${bottom + 30}`);
  $('strip').innerHTML = svg;
}

function drawScore() {
  const h = data.test.highest, l = data.test.lowest;
  const label = { repu: 'Repu', average_corrected: 'Average of the models, minus its recent error', average: 'Average of the models', last_known_day: 'Same as the last known day', ...NAMES };
  $('rows').innerHTML = Object.keys(h.error).sort((a, b) => h.error[a] - h.error[b]).map(k =>
    `<tr${k === 'repu' ? ' class="us"' : ''}><th scope="row">${label[k]}</th><td class="num">${h.error[k].toFixed(2)}°</td><td class="num">${l.error[k].toFixed(2)}°</td></tr>`).join('');
  $('verdict').textContent = data.verdict;
  const r = data.record.tmax;
  $('live').textContent = r ? `Live since ${data.live_since}: ${r.forecasts} forecasts of the high checked over ${r.days} ${r.days === 1 ? 'day' : 'days'}. Repu missed by ${r.error.forecast.toFixed(2)}° on average, the plain average by ${r.error.average.toFixed(2)}°.`
    : `The live record starts with the forecast for ${data.live_since}. The first score appears once the airports have measured that day.`;
}

function draw() {
  document.querySelectorAll('[data-t]').forEach(b => b.setAttribute('aria-pressed', b.dataset.t === target));
  drawMap(); drawCity();
}

document.querySelectorAll('[data-t]').forEach(b => b.onclick = () => { target = b.dataset.t; draw(); });
fetch('data.json').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(d => {
  data = d;
  const day = new Date(d.day + 'T00:00').toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' });
  $('day').textContent = `${day}, °C`;
  draw(); drawScore();
}).catch(() => { $('day').textContent = 'The forecast could not be loaded. Please reload the page.'; });
