// Stand-in receiver for testing: serves the page plus a simulated aircraft list in the same shape the readsb decoder writes.
const http = require('http'), fs = require('fs'), path = require('path'), zlib = require('zlib'), { execFileSync } = require('child_process');
const root = path.join(__dirname, '..'), PORT = +(process.argv[2] || 8090);
const D2R = Math.PI / 180, NM = 1.852;
const gc = (a, b) => { const p1 = a[0] * D2R, p2 = b[0] * D2R, dl = (b[1] - a[1]) * D2R; const h = Math.sin((p2 - p1) / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2; return 2 * 6371 * Math.asin(Math.sqrt(h)); };
const brg = (a, b) => { const p1 = a[0] * D2R, p2 = b[0] * D2R, dl = (b[1] - a[1]) * D2R; return (Math.atan2(Math.sin(dl) * Math.cos(p2), Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl)) / D2R + 360) % 360; };
const HOME = [41.16, -73.13];   // pretend receiver site for the simulation: Bridgeport airport, Connecticut

// [lat, lon, altitude ft, speed kt]
const FLOWS = [
  { name: 'JFK arr east', every: 170, cat: 'A3', to: 'KJFK', pts: [[41.25, -71.6, 17000, 310], [41.0, -72.3, 12000, 290], [40.86, -72.95, 7000, 250], [40.8, -73.35, 4000, 210], [40.75, -73.62, 2600, 180], [40.68, -73.74, 900, 150], [40.645, -73.775, 20, 135]],
    fl: [['DAL', 'KATL', 'B739'], ['JBU', 'KBOS', 'A320'], ['BAW', 'EGLL', 'B77W', 'A5'], ['AAL', 'KMIA', 'B738'], ['AFR', 'LFPG', 'A359', 'A5'], ['DAL', 'KDTW', 'A321'], ['EIN', 'EIDW', 'A21N'], ['JBU', 'KFLL', 'A321'], ['UAE', 'OMDB', 'A388', 'A5']] },
  { name: 'JFK arr south', every: 260, cat: 'A3', to: 'KJFK', pts: [[39.5, -73.95, 16000, 300], [40.1, -73.85, 9000, 270], [40.42, -73.62, 4500, 220], [40.6, -73.5, 2600, 190], [40.67, -73.62, 1800, 170], [40.66, -73.73, 700, 145], [40.645, -73.775, 20, 135]],
    fl: [['AAL', 'KCLT', 'A321'], ['JBU', 'MDPC', 'A320'], ['DAL', 'KMCO', 'B752'], ['AVA', 'SKBO', 'B788', 'A5'], ['JBU', 'KTPA', 'BCS3']] },
  { name: 'JFK dep', every: 200, cat: 'A3', from: 'KJFK', pts: [[40.63, -73.79, 100, 160], [40.6, -73.9, 2600, 210], [40.52, -73.82, 6000, 250], [40.58, -73.25, 13000, 300], [40.8, -72.2, 22000, 380], [41.1, -70.8, 31000, 450]],
    fl: [['DAL', 'EGLL', 'A333', 'A5'], ['VIR', 'EGLL', 'A35K', 'A5'], ['JBU', 'KBOS', 'E190'], ['DLH', 'EDDF', 'B748', 'A5'], ['AAL', 'LEMD', 'B772', 'A5'], ['KLM', 'EHAM', 'B789', 'A5']] },
  { name: 'LGA arr north', every: 150, cat: 'A3', to: 'KLGA', pts: [[41.75, -73.5, 15000, 300], [41.3, -73.62, 9000, 260], [41.02, -73.72, 5000, 220], [40.9, -73.8, 2800, 180], [40.82, -73.855, 900, 145], [40.782, -73.875, 20, 130]],
    fl: [['DAL', 'KBOS', 'BCS1'], ['RPA', 'KPIT', 'E75L'], ['AAL', 'KORD', 'B738'], ['EDV', 'KBUF', 'CRJ9'], ['SWA', 'KMDW', 'B38M'], ['UAL', 'KORD', 'A319'], ['JIA', 'KDCA', 'CRJ7'], ['ACA', 'CYYZ', 'BCS3']] },
  { name: 'LGA dep', every: 165, cat: 'A3', from: 'KLGA', pts: [[40.77, -73.86, 100, 150], [40.8, -73.75, 3200, 220], [40.98, -73.45, 9000, 270], [41.4, -72.9, 17000, 330], [41.95, -72.15, 25000, 400]],
    fl: [['DAL', 'KBOS', 'A220'], ['AAL', 'KBOS', 'E175'], ['JBU', 'KBOS', 'A320'], ['RPA', 'KPWM', 'E170'], ['ACA', 'CYUL', 'E75L']] },
  { name: 'EWR arr', every: 180, cat: 'A3', to: 'KEWR', pts: [[41.5, -74.45, 14000, 300], [41.1, -74.2, 7000, 250], [40.9, -74.12, 3500, 200], [40.78, -74.14, 1500, 160], [40.7, -74.165, 20, 135]],
    fl: [['UAL', 'KORD', 'B739'], ['UAL', 'KSFO', 'B77W', 'A5'], ['UAL', 'KDEN', 'A21N'], ['GJS', 'KROC', 'CRJ7'], ['UAL', 'EGLL', 'B764', 'A5'], ['NKS', 'KFLL', 'A20N']] },
  { name: 'EWR dep', every: 210, cat: 'A3', from: 'KEWR', pts: [[40.68, -74.175, 100, 160], [40.72, -74.3, 4000, 230], [40.82, -74.8, 12000, 300], [40.95, -75.7, 23000, 390], [41.1, -76.6, 32000, 440]],
    fl: [['UAL', 'KLAX', 'B752'], ['UAL', 'KIAH', 'B738'], ['FDX', 'KMEM', 'B763', 'A5'], ['UAL', 'KSFO', 'B789', 'A5']] },
  { name: 'cruise NE-SW', every: 240, cat: 'A3', pts: [[42.5, -70.9, 36000, 440], [41.5, -72.6, 36000, 440], [40.5, -74.4, 36000, 440], [39.4, -76.0, 36000, 440]],
    fl: [['JBU', 'KBOS', 'A321', 'A3', 'KDCA'], ['AAL', 'KBOS', 'A321', 'A3', 'KPHL'], ['DAL', 'KBOS', 'B739', 'A3', 'KATL'], ['SWA', 'KPVD', 'B737', 'A3', 'KBWI']] },
  { name: 'cruise SW-NE', every: 300, cat: 'A3', pts: [[39.2, -75.4, 37000, 470], [40.4, -73.6, 37000, 470], [41.3, -72.0, 37000, 470], [42.3, -70.2, 37000, 470]],
    fl: [['AAL', 'KDCA', 'A319', 'A3', 'KBOS'], ['UPS', 'KSDF', 'B748', 'A5', 'EDDK'], ['DAL', 'KATL', 'A339', 'A5', 'EHAM']] },
  { name: 'HPN bizjet', every: 420, cat: 'A2', to: 'KHPN', pts: [[41.6, -74.6, 11000, 280], [41.3, -74.0, 6000, 240], [41.15, -73.78, 2500, 170], [41.07, -73.71, 500, 125]],
    fl: [['EJA', 'KPBI', 'C68A', 'A2'], ['LXJ', 'KTEB', 'E55P', 'A2'], ['EJA', 'KMDW', 'CL35', 'A2']] },
  { name: 'GA sound', every: 500, cat: 'A1', pts: [[41.3, -72.7, 3500, 115], [41.2, -73.0, 3500, 115], [41.12, -73.3, 3000, 110], [41.0, -73.6, 2500, 110], [41.05, -73.9, 2500, 105]],
    fl: [['N', '', 'C172', 'A1'], ['N', '', 'SR22', 'A1'], ['N', '', 'P28A', 'A1']] },
  { name: 'heli', every: 380, cat: 'A7', pts: [[40.7, -74.01, 900, 95], [40.76, -73.96, 1100, 100], [40.83, -73.93, 1200, 100], [40.95, -73.75, 1500, 110], [41.06, -73.7, 600, 80]],
    fl: [['BTQ', '', 'B407', 'A7'], ['N', '', 'S76', 'A7']] },
];
for (const f of FLOWS) {
  f.cum = [0]; for (let i = 1; i < f.pts.length; i++) { const v = (f.pts[i - 1][3] + f.pts[i][3]) / 2 * NM / 3600; f.cum.push(f.cum[i - 1] + gc(f.pts[i - 1], f.pts[i]) / v); }
  f.dur = f.cum[f.cum.length - 1];
}
function hash(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
// smoothed position: blend headings near waypoints by sampling slightly ahead and behind
function at(f, u) {
  u = Math.max(0, Math.min(f.dur - 0.001, u)); let i = 1; while (f.cum[i] < u) i++;
  const a = f.pts[i - 1], b = f.pts[i], k = (u - f.cum[i - 1]) / (f.cum[i] - f.cum[i - 1]);
  return [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k, a[3] + (b[3] - a[3]) * k];
}
function smoothAt(f, u) {
  const w = 14, n = 7; let la = 0, lo = 0, al = 0, sp = 0;
  for (let j = 0; j < n; j++) { const p = at(f, u + (j / (n - 1) - 0.5) * 2 * w); la += p[0]; lo += p[1]; al += p[2]; sp += p[3]; }
  return [la / n, lo / n, al / n, sp / n];
}
function snapshot(T, opts = {}) {
  const out = [];
  FLOWS.forEach((f, fi) => {
    const off = (hash(f.name) % 1000) / 1000 * f.every;
    const k1 = Math.floor((T - off) / f.every), k0 = Math.ceil((T - off - f.dur) / f.every);
    for (let k = k0; k <= k1; k++) {
      let u = T - (off + k * f.every); if (u < 17 || u > f.dur - 16) continue;
      const spec = f.fl[((k % f.fl.length) + f.fl.length) % f.fl.length], id = hash(f.name + ':' + k);
      const id0 = hash(f.name + ':' + k), hex0 = 'a' + (id0 % 0xfffff).toString(16).padStart(5, '0');
      const seen = ((hash(hex0 + Math.floor(T)) % 100) / 100) * 0.9, ur = u; u = u - seen;
      const p = smoothAt(f, u), q = smoothAt(f, u + 2), p0 = smoothAt(f, u - 2);
      const dnm = gc(HOME, p) / NM, floor = Math.pow(dnm, 2) * 1.15;
      if (!opts.all && p[2] < floor) continue;
      const hex = 'a' + (id % 0xfffff).toString(16).padStart(5, '0');
      const num = spec[0] === 'N' ? String(100 + id % 899) + String.fromCharCode(65 + id % 26) + String.fromCharCode(65 + (id >> 5) % 26) : String(1 + id % 2800);
      const ac = { hex, type: 'adsb_icao', flight: (spec[0] + num).padEnd(8, ' '), alt_baro: Math.round(p[2] / 25) * 25, alt_geom: Math.round(p[2] / 25) * 25 + 150, gs: +p[3].toFixed(1), track: +brg(p0, q).toFixed(2),
        baro_rate: Math.round((q[2] - p0[2]) / 4 * 60 / 64) * 64, category: spec[3] || f.cat, lat: +p[0].toFixed(6), lon: +p[1].toFixed(6), seen_pos: +seen.toFixed(3), seen: +(seen * 0.5).toFixed(1), messages: 500 + Math.floor(u * 3), rssi: -12 - dnm / 6 };
      if (id % 3 === 0) { ac.t = spec[2]; ac.r = 'N' + (100 + id % 800) + 'XX'; }
      ac._route = [f.from || spec[1], f.to || spec[4] || spec[1]]; if (f.from) ac._route = [f.from, spec[1]]; else if (f.to) ac._route = [spec[1], f.to]; else ac._route = [spec[1], spec[4]];
      ac._type = spec[2];
      out.push(ac);
    }
  });
  return out;
}
const strip = (a) => { const o = Object.assign({}, a); delete o._route; delete o._type; return o; };
const AIRPORTS = JSON.parse(fs.readFileSync(path.join(root, 'build/airports.json'), 'utf8')); const AP = {}; for (const a of AIRPORTS) AP[a[0]] = a;
// a 16 by 16 green PNG, made here so the simulator needs no image files
let satAsked = 0, satSomeDown = true;
const routeAsks = { direct: 0, relay: 0 };
// version 3.11: a stand-in for Planespotters.net. eeeee0 has no photo; bad001 has one that points away from Planespotters and must be refused.
const photoAsks = { hex: 0, reg: 0, relay: 0 };
const photosFor = (key) => {
  if (/^eeee/.test(key) || /^N0000/.test(key)) return { photos: [] };   // aircraft with no photo, by hex or registration
  if (key === 'bad001') return { photos: [{ id: '1', thumbnail_large: { src: 'https://evil.example/x.jpg', size: { width: 420, height: 280 } }, link: 'https://evil.example/photo', photographer: 'Someone' }] };
  return { photos: [{ id: '1838383', thumbnail: { src: 'https://t.plnspttrs.net/40421/1838383_ab12cd34ef_t.jpg', size: { width: 200, height: 133 } }, thumbnail_large: { src: 'https://t.plnspttrs.net/40421/1838383_ab12cd34ef_280.jpg', size: { width: 420, height: 280 } },
    link: 'https://www.planespotters.net/photo/1838383/n12345-test-airline-boeing-737-800', photographer: 'Pat Spotter <img src=x onerror=alert(1)>' }] };
};   // how many flights the page asked about each way, for the checks (version 3.9)
const SAT_PNG = (() => {
  const crcT = []; for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; crcT[n] = c >>> 0; }
  const crc = (b) => { let c = 0xffffffff; for (const x of b) c = crcT[(c ^ x) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };
  const chunk = (type, data) => { const len = Buffer.alloc(4); len.writeUInt32BE(data.length); const td = Buffer.concat([Buffer.from(type), data]); const c = Buffer.alloc(4); c.writeUInt32BE(crc(td)); return Buffer.concat([len, td, c]); };
  const W = 16, ihdr = Buffer.alloc(13); ihdr.writeUInt32BE(W, 0); ihdr.writeUInt32BE(W, 4); ihdr[8] = 8; ihdr[9] = 2;
  const rows = []; for (let y = 0; y < W; y++) { rows.push(0); for (let x = 0; x < W; x++) rows.push(60, 140, 70); }
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', ihdr), chunk('IDAT', zlib.deflateSync(Buffer.from(rows))), chunk('IEND', Buffer.alloc(0))]);
})();
const apObj = (id) => { const a = AP[id]; return a ? { name: a[2], icao: a[0], iata: a[1], location: a[3], lat: a[4], lon: a[5], countryiso2: 'US' } : null; };
// one far flight for follow tests: Atlanta to Boston, somewhere over Virginia
function farFlight(T) {
  const f = { pts: [[33.64, -84.43, 34000, 455], [36.5, -79.5, 35000, 455], [39.0, -76.2, 35000, 455], [41.0, -73.3, 35000, 440], [42.36, -71.0, 3000, 250]] };
  f.cum = [0]; for (let i = 1; i < f.pts.length; i++) { const v = (f.pts[i - 1][3] + f.pts[i][3]) / 2 * NM / 3600; f.cum.push(f.cum[i - 1] + gc(f.pts[i - 1], f.pts[i]) / v); } f.dur = f.cum[f.cum.length - 1];
  const u = 2600 + (T % 3000), p = smoothAt(f, u), q = smoothAt(f, u + 2), p0 = smoothAt(f, u - 2);
  return { hex: 'a4d2c1', type: 'adsb_icao', flight: 'DAL2210 ', r: 'N301DV', t: 'BCS1', desc: 'AIRBUS A-220-100', alt_baro: Math.round(p[2] / 25) * 25, gs: +p[3].toFixed(1), track: +brg(p0, q).toFixed(2), baro_rate: 0, category: 'A3', lat: +p[0].toFixed(6), lon: +p[1].toFixed(6), seen_pos: 0.4, seen: 0.1, messages: 9000 };
}
// one aircraft on the watch list, far beyond the pretend antenna: N2RF, a Citation CJ4 over Pennsylvania (version 3.7 checks)
// a tail number that starts with a digit and broadcasts an airline callsign: Follow must find it by registration (version 3.7)
function maltaFlight(T) {
  return { hex: '4d2001', type: 'adsb_icao', flight: 'AMC123  ', r: '9H-ABC', t: 'A320', desc: 'AIRBUS A-320', alt_baro: 36000, gs: 450, track: 90, baro_rate: 0, category: 'A3', lat: 41.0, lon: -71.5, seen_pos: 0.5, seen: 0.2, messages: 3000 };
}
function watchFlight(T) {
  const k = (T % 3600) / 3600;
  return { hex: 'a1f2e3', type: 'adsb_icao', flight: 'N2RF    ', r: 'N2RF', t: 'C25C', desc: 'CESSNA 525C CITATION CJ4', alt_baro: 41000, gs: 420, track: 270, baro_rate: 0, category: 'A2', lat: 40.3, lon: +(-75.5 - k * 3).toFixed(4), seen_pos: 0.6, seen: 0.2, messages: 4000 };
}
// stand-in for the OpenStreetMap place finder (version 3.7). It answers in its own shape, with two entries a relay must drop:
// one with no usable position, and one whose name is markup, which the page must show as plain text.
const PLACES = [
  { place_id: 11, osm_type: 'relation', lat: '41.1414', lon: '-73.2637', display_name: 'Fairfield, Fairfield County, Connecticut, United States', type: 'town', importance: 0.6 },
  { place_id: 12, lat: '38.2494', lon: '-122.0400', display_name: 'Fairfield, Solano County, California, United States', type: 'city' },
  { place_id: 13, lat: 'NaN', lon: '1', display_name: 'Nowhere at all', type: 'bad' },
  { place_id: 14, lat: '41.2', lon: '-73.3', display_name: '<img src=x onerror=alert(1)> Fairfield Beach', type: 'beach' },
];
const placesFor = (q) => (/nowhere|zzzz/i.test(q) ? [] : PLACES);
let placeAsked = 0, placeLast = null;
const DBDIR = path.join(root, 'dl/db');
fs.mkdirSync(DBDIR, { recursive: true });   // dl/ is not kept in git, so a fresh copy has no folder to save the downloaded tables in
function dbFile(name) {
  const fp = path.join(DBDIR, path.basename(name));
  if (!fs.existsSync(fp)) { try { execFileSync('curl', ['-sS', '-f', '-m', '30', '-o', fp, 'https://raw.githubusercontent.com/wiedehopf/tar1090-db/master/db/' + path.basename(name)]); } catch (e) { return null; } }
  return fs.existsSync(fp) ? fs.readFileSync(fp) : null;
}
let stall = false, stallNet = false, hangNet = false, hung = [], netAsked = 0, watchShown = true, regAsked = 0;
// version 3.12.3: frozenT, a decoder that has stopped while the web server goes on serving its last aircraft.json (/ctl/freeze);
// hangAnt, aircraft.json questions that are never answered (/ctl/hangant); site and siteDelay, a receiver position that is set or not
// and held back until released (/ctl/site?hold=1, then ?release=1), to test a saved Home center
let frozenT = null, hangAnt = false, hungAnt = [], antAsked = 0, site = !!process.env.SIM_SITE, siteHold = false, heldSite = [];
http.createServer((req, res) => {
  const u = new URL(req.url, 'http://x'), T = u.searchParams.has('t') ? +u.searchParams.get('t') : Date.now() / 1000;
  const json = (o, extra) => { res.writeHead(200, Object.assign({ 'Content-Type': 'application/json', 'Cache-Control': 'no-cache' }, extra || {})); res.end(typeof o === 'string' || Buffer.isBuffer(o) ? o : JSON.stringify(o)); };
  if (u.pathname === '/sky/' || u.pathname === '/sky/index.html') { res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' }); return res.end(fs.readFileSync(path.join(root, 'build/sky3d.html'))); }
  if (u.pathname === '/net/') { res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' }); return res.end(fs.readFileSync(path.join(root, 'build/sky3d-network.html'))); }
  // stand-in for the flight network: every aircraft in the area, including the low ones the pretend antenna cannot hear
  if (u.pathname.startsWith('/mock/v2/point/')) { netAsked++; if (hangNet) { hung.push(res); return; } if (stallNet) { res.writeHead(503); return res.end(); } const all = snapshot(T, { all: true }).map(strip).map((a) => Object.assign({ t: 'B738', desc: 'BOEING 737-800' }, a)); if (all[0]) all[0].dbFlags = 13; if (all[1]) all[1].dbFlags = 8; /* version 3.12: record flags, military and others; the relay passes on only the military mark */ return json({ ac: all, msg: 'No error', now: Math.round(T * 1000), total: all.length }, { 'Access-Control-Allow-Origin': '*' }); }
  if (u.pathname === '/ctl/netasked') return json({ asked: netAsked });   // how many times the stand-in flight network has been asked about an area
  if (u.pathname === '/ctl/hangnet') { hangNet = u.searchParams.get('on') === '1'; if (!hangNet) { for (const r of hung.splice(0)) { try { r.writeHead(503); r.end(); } catch (e) { /* the page already gave up */ } } } return json({ hangNet, waiting: hung.length }); }   // questions that are never answered, as when a tunnel drops a connection
  if (u.pathname === '/ctl/stallnet') { stallNet = u.searchParams.get('on') === '1'; return json({ stallNet }); }
  if (u.pathname === '/ctl/stall') { stall = u.searchParams.get('on') === '1'; return json({ stall }); }
  if (u.pathname === '/ctl/freeze') { frozenT = u.searchParams.get('on') === '1' ? Date.now() / 1000 : null; return json({ frozen: frozenT !== null }); }
  if (u.pathname === '/ctl/hangant') { hangAnt = u.searchParams.get('on') === '1'; if (!hangAnt) { for (const r of hungAnt.splice(0)) { try { r.writeHead(503); r.end(); } catch (e) { /* the page already gave up */ } } } return json({ hangAnt, waiting: hungAnt.length, asked: antAsked }); }
  if (u.pathname === '/ctl/site') { if (u.searchParams.has('on')) site = u.searchParams.get('on') === '1'; if (u.searchParams.has('hold')) siteHold = u.searchParams.get('hold') === '1'; const n = heldSite.length; if (u.searchParams.get('release') === '1') { siteHold = false; for (const f of heldSite.splice(0)) f(); } return json({ site, siteHold, released: n }); }
  if (u.pathname === '/tar1090/data/aircraft.json' && hangAnt) { antAsked++; hungAnt.push(res); return; }
  if (u.pathname === '/tar1090/data/aircraft.json' && frozenT !== null && !u.searchParams.has('t')) { const F = frozenT; return json({ now: +F.toFixed(1), messages: 1234567, aircraft: snapshot(F).map(strip).map((x) => Object.assign(x, { rssi: -12.3 })) }); }
  if (u.pathname === '/tar1090/data/aircraft.json') { if (stall) { res.writeHead(503); return res.end(); } return json({ now: +T.toFixed(1), messages: 1234567, aircraft: snapshot(T).map(strip).map((x) => Object.assign(x, { rssi: -12.3, r_dst: +(gc(HOME, [x.lat, x.lon]) / NM).toFixed(1), r_dir: +brg(HOME, [x.lat, x.lon]).toFixed(1), rr_lat: +HOME[0].toFixed(1), rr_lon: +HOME[1].toFixed(1), mlat: [], nav_modes: ['autopilot'] })) }); }
  if (u.pathname === '/tar1090/data/receiver.json') { const send = () => { try { json(Object.assign({ version: 'sim', refresh: 1000, history: 0 }, site ? { lat: HOME[0], lon: HOME[1], site: { lat: HOME[0], lon: HOME[1] } } : {})); } catch (e) { /* the page gave up */ } }; if (siteHold) { heldSite.push(send); return; } return send(); }   // SIM_SITE=1 or /ctl/site?on=1: a receiver whose position is set
  if (u.pathname === '/tar1090/version.json') return json({ tar1090Version: 'sim', databaseVersion: 'sim' });
  if (u.pathname.startsWith('/tar1090/db-sim/')) { const b = dbFile(u.pathname.split('/').pop()); if (!b) { res.writeHead(404); return res.end(); } return json(b, { 'Content-Encoding': 'gzip', 'Cache-Control': 'public, max-age=1209600' }); }
  if (u.pathname === '/tar1090/chunks/chunks.json') return json({ chunks: ['chunk_1.gz', 'chunk_2.gz', 'current_large.gz', 'current_small.gz'], chunks_all: [] });
  if (u.pathname.startsWith('/tar1090/chunks/')) {
    const name = u.pathname.split('/').pop(), spans = { 'chunk_1.gz': [600, 320], 'chunk_2.gz': [320, 160], 'current_large.gz': [160, 24], 'current_small.gz': [24, 0] }[name] || [0, 0];
    const files = []; for (let back = spans[0]; back > spans[1]; back -= 8) { const t = T - back; files.push({ now: +t.toFixed(1), messages: 1, aircraft: snapshot(t).map((a) => [a.hex, a.alt_baro, a.gs, a.track, a.lat, a.lon, a.seen_pos, a.type, a.flight, a.messages]) }); }
    return json(zlib.gzipSync(JSON.stringify({ files })), { 'Content-Encoding': 'gzip' });
  }
  // satellite photo tiles for the page checks (version 3.8): a small green square for any tile, or nothing at all from satfail
  if (u.pathname.startsWith('/mock/sat/')) { satAsked++; res.writeHead(200, { 'Content-Type': 'image/png', 'Access-Control-Allow-Origin': '*' }); return res.end(SAT_PNG); }
  if (u.pathname.startsWith('/mock/satsome/')) {   // a photo service with a short outage: tiles with an odd x fail until /ctl/satsome?down=0
    satAsked++; const x = parseInt(u.pathname.split('/').pop(), 10);
    if (satSomeDown && x % 2) { res.writeHead(503, { 'Access-Control-Allow-Origin': '*' }); return res.end(); }
    res.writeHead(200, { 'Content-Type': 'image/png', 'Access-Control-Allow-Origin': '*' }); return res.end(SAT_PNG);
  }
  if (u.pathname === '/ctl/satsome') { satSomeDown = u.searchParams.get('down') !== '0'; return json({ satSomeDown }); }
  if (u.pathname.startsWith('/mock/satfail/')) { res.writeHead(404, { 'Access-Control-Allow-Origin': '*' }); return res.end(); }
  // a route service that knows no flights at all: the page must then ask the next service (version 3.7.1)
  if (u.pathname === '/mock/routeset-none') {
    let body = ''; req.on('data', (c) => body += c); req.on('end', () => {
      let planes = []; try { planes = JSON.parse(body).planes; } catch (e) { /* */ }
      json(planes.map((p) => ({ callsign: p.callsign, airport_codes: 'unknown', _airports: [] })), { 'Access-Control-Allow-Origin': '*' });
    }); return;
  }
  const routeFor = (cs) => {
    const ac = snapshot(T, { all: true }).find((x) => x.flight.trim() === cs); let codes = ac ? ac._route : null; if (cs === 'DAL2210') codes = ['KATL', 'KBOS'];
    const aps = codes ? codes.map(apObj).filter(Boolean) : [];
    return aps.length >= 2 ? { callsign: cs, number: cs.slice(3), airline_code: cs.slice(0, 3), airport_codes: codes.join('-'), _airports: aps, plausible: true } : { callsign: cs, airport_codes: 'unknown', _airports: [] };
  };
  if (u.pathname === '/mock/routeset') {
    let body = ''; req.on('data', (c) => body += c); req.on('end', () => {
      let planes = []; try { planes = JSON.parse(body).planes; } catch (e) { /* */ }
      routeAsks.direct += planes.length;
      json(planes.map((p) => routeFor(p.callsign)), { 'Access-Control-Allow-Origin': '*' });
    }); return;
  }
  // what the relay hands the page for routes (version 3.9): the same answers, asked with a plain address of up to ten flights
  if (u.pathname.startsWith('/mock/routes/')) {
    const items = decodeURIComponent(u.pathname.slice('/mock/routes/'.length)).split(';').map((x) => x.split(',')[0]).filter(Boolean).slice(0, 10);
    routeAsks.relay += items.length;
    return json(items.map(routeFor), { 'Access-Control-Allow-Origin': '*' });
  }
  if (u.pathname.startsWith('/mock/photos/hex/')) { photoAsks.hex++; return json(photosFor(u.pathname.split('/').pop()), { 'Access-Control-Allow-Origin': '*' }); }
  if (u.pathname.startsWith('/mock/photos/reg/')) { photoAsks.reg++; return json(photosFor(decodeURIComponent(u.pathname.split('/').pop())), { 'Access-Control-Allow-Origin': '*' }); }
  if (u.pathname.startsWith('/mock/photo/')) {   // what the relay hands the page for a photo (version 3.11)
    photoAsks.relay++; const ph = photosFor(u.pathname.split('/')[3]).photos[0], t = ph && ph.thumbnail_large;
    return json({ photo: ph ? { src: t.src, w: t.size.width, h: t.size.height, link: ph.link, by: ph.photographer } : null }, { 'Access-Control-Allow-Origin': '*' });
  }
  if (u.pathname === '/ctl/photoasks') { const out = Object.assign({}, photoAsks); if (u.searchParams.get('reset')) Object.assign(photoAsks, { hex: 0, reg: 0, relay: 0 }); return json(out); }
  if (u.pathname === '/ctl/routeasks') { const out = Object.assign({}, routeAsks); if (u.searchParams.get('reset')) { routeAsks.direct = 0; routeAsks.relay = 0; } return json(out); }
  // the route table itself, which the relay reads only when no route service answers
  const st = /^\/mock\/standing\/[A-Z0-9]{2}\/([A-Z0-9]{3,8})\.json$/.exec(u.pathname);
  if (st) { const r = routeFor(st[1]); if (!r._airports.length) { res.writeHead(404); return res.end(); } delete r.plausible; return json(r); }
  if (u.pathname === '/mock/wx') {   // stand-in for the weather service: steady rain with a west wind
    return json({ latitude: +u.searchParams.get('latitude'), longitude: +u.searchParams.get('longitude'), current: { time: '2026-10-10T12:00', temperature_2m: 52.4, weather_code: 63, cloud_cover: 100, wind_speed_10m: 14.2, wind_direction_10m: 262, wind_gusts_10m: 27.5, visibility: 9000, snow_depth: 0 } }, { 'Access-Control-Allow-Origin': '*' });
  }
  if (u.pathname === '/mock/v2/callsign/REDIR') { res.writeHead(302, { Location: 'http://127.0.0.1:' + PORT + '/tar1090/data/aircraft.json' }); return res.end(); }   // a flight network that tries to point the relay back at the receiver
  if (u.pathname.startsWith('/mock/v2/callsign/')) { const cs = decodeURIComponent(u.pathname.split('/').pop()); return json({ ac: cs === 'DAL2210' ? [farFlight(T)] : [], msg: 'No error', now: Math.round(T * 1000), total: cs === 'DAL2210' ? 1 : 0 }); }
  if (u.pathname === '/mock/search') { placeAsked++; placeLast = { q: u.searchParams.get('q'), agent: req.headers['user-agent'] || '', keys: [...u.searchParams.keys()].sort().join(',') }; return json(placesFor(placeLast.q)); }
  if (u.pathname.startsWith('/mock/place/')) {   // what the relay hands the page, for page checks run without a relay
    placeAsked++; const q = decodeURIComponent(u.pathname.slice('/mock/place/'.length));
    const out = placesFor(q).filter((p) => isFinite(+p.lat)).map((p) => ({ name: p.display_name, lat: +p.lat, lon: +p.lon, kind: p.type }));
    return json({ places: out }, { 'Access-Control-Allow-Origin': '*' });
  }
  if (u.pathname === '/ctl/placeasked') return json({ asked: placeAsked, last: placeLast });   // how often the place finder was asked, and the last question
  if (u.pathname.startsWith('/mock/v2/reg/')) { regAsked++; const r = decodeURIComponent(u.pathname.split('/').pop()); const ac = r === 'N2RF' && watchShown ? [watchFlight(T)] : r === '9H-ABC' ? [maltaFlight(T)] : []; return json({ ac, msg: 'No error', now: Math.round(T * 1000), total: ac.length }); }
  if (u.pathname === '/ctl/watch') { watchShown = u.searchParams.get('on') !== '0'; return json({ watchShown }); }   // N2RF in the air (on=1) or not (on=0)
  if (u.pathname === '/ctl/regasked') return json({ asked: regAsked });   // how many times the stand-in flight network has been asked about one registration
  if (u.pathname.startsWith('/mock/v2/')) return json({ ac: [], msg: 'No error', now: Math.round(T * 1000), total: 0 });
  res.writeHead(404); res.end('not found');
}).listen(PORT, () => console.log('sim on', PORT));
