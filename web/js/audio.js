// Nabeul City — sons de la ville, fabriqués en direct par le navigateur (Web Audio) : rumeur de la circulation,
// klaxons, mobylettes, moineaux, moteur de la voiture conduite, chocs, chats qui miaulent et se battent, train,
// sonnerie des passages à niveau ; voix des passants et des marchands ambulants en arabe tunisien (voix de synthèse
// du système si une voix arabe est installée) avec sous-titres arabe + français.
// De vrais enregistrements peuvent remplacer les sons fabriqués : mets-les dans web/assets/sons/ (voir sons/LISEZMOI.txt).

let ctx = null, master = null, bed = null, engine = null, ready = false;
const files = {};                         // vrais enregistrements trouvés dans assets/sons
let listener = { x: 0, y: 0 };
const VOL = { ville: 0.5, voix: 1 };

export function audioReady() { return ready; }

// le son ne peut démarrer qu'après un geste du joueur (règle des navigateurs)
export function initAudio() {
  if (ctx) return;
  try { ctx = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) { return; }
  master = ctx.createGain(); master.gain.value = 0.8; master.connect(ctx.destination);
  ready = true;
  startBed();
  loadFiles();
  setInterval(randomEvents, 900);
}
addEventListener("keydown", initAudio, { once: false });
addEventListener("pointerdown", initAudio, { once: false });

async function loadFiles() {
  for (const n of ["adhan", "klaxon", "vendeur_hendi", "vendeur_dellaa", "vendeur_hdid", "train", "mobylette", "chat_bagarre", "radio"]) {
    for (const ext of ["mp3", "ogg", "wav"]) {
      try {
        const r = await fetch(`assets/sons/${n}.${ext}`); if (!r.ok) continue;
        files[n] = await ctx.decodeAudioData(await r.arrayBuffer()); break;
      } catch (e) {}
    }
  }
}
function playFile(n, gain = 1) {
  if (!files[n]) return false;
  const s = ctx.createBufferSource(); s.buffer = files[n];
  const g = ctx.createGain(); g.gain.value = gain; s.connect(g); g.connect(master); s.start(); return true;
}

// ---------------------------------------------------------------- briques de base
function noiseBuffer(sec = 2) {
  const b = ctx.createBuffer(1, ctx.sampleRate * sec, ctx.sampleRate), d = b.getChannelData(0);
  let last = 0;
  for (let i = 0; i < d.length; i++) { const w = Math.random() * 2 - 1; last = (last + 0.02 * w) / 1.02; d[i] = last * 3.5; }   // bruit brun
  return b;
}
let NB = null;
function noise(gain, f, q = 0.7, type = "lowpass") {
  NB = NB || noiseBuffer();
  const s = ctx.createBufferSource(); s.buffer = NB; s.loop = true;
  const fl = ctx.createBiquadFilter(); fl.type = type; fl.frequency.value = f; fl.Q.value = q;
  const g = ctx.createGain(); g.gain.value = gain;
  s.connect(fl); fl.connect(g); g.connect(master); s.start();
  return { s, fl, g };
}
function env(g, t0, a, peak, d) {
  g.gain.cancelScheduledValues(t0); g.gain.setValueAtTime(0.0001, t0);
  g.gain.exponentialRampToValueAtTime(peak, t0 + a); g.gain.exponentialRampToValueAtTime(0.0001, t0 + a + d);
}
function tone(type, f, t0, dur, peak, dest = master) {
  const o = ctx.createOscillator(); o.type = type; o.frequency.setValueAtTime(f, t0);
  const g = ctx.createGain(); o.connect(g); g.connect(dest); env(g, t0, 0.01, peak, dur); o.start(t0); o.stop(t0 + dur + 0.05);
  return o;
}
const atten = (x, y, r = 60) => { const d = Math.hypot(x - listener.x, y - listener.y); return Math.max(0, 1 - d / r) ** 1.5; };

// ---------------------------------------------------------------- ambiance de fond
function startBed() {
  bed = {
    rumeur: noise(0.0, 380, 0.5),                 // circulation lointaine
    vent: noise(0.0, 900, 0.3, "bandpass"),
    foule: noise(0.0, 1200, 1.2, "bandpass"),      // brouhaha de rue
  };
}
let density = 0.5;
export function setAmbience(x, y, roadsNear, people, night) {
  if (!ready) return;
  listener = { x, y };
  density = roadsNear;
  const t = ctx.currentTime;
  bed.rumeur.g.gain.setTargetAtTime(VOL.ville * (0.05 + 0.12 * roadsNear) * (night ? 0.5 : 1), t, 1.5);
  bed.vent.g.gain.setTargetAtTime(VOL.ville * 0.03, t, 2);
  bed.foule.g.gain.setTargetAtTime(VOL.ville * Math.min(0.06, people * 0.006) * (night ? 0.3 : 1), t, 1.5);
}

// ---------------------------------------------------------------- événements au hasard : klaxons, mobylettes, moineaux, chiens
function randomEvents() {
  if (!ready) return;
  const r = Math.random();
  if (r < 0.10 * (0.4 + density)) horn(0.06 + Math.random() * 0.08, Math.random() < 0.3);
  else if (r < 0.16 * (0.4 + density)) mobylette(0.05);
  else if (r < 0.26) sparrows(0.04);
  else if (r < 0.28) dog(0.03);
}
export function horn(gain = 0.25, double = false) {
  if (!ready) return;
  if (playFile("klaxon", gain * 2)) return;
  const t = ctx.currentTime, f = 380 + Math.random() * 120;
  for (let k = 0; k < (double ? 2 : 1); k++) {
    const t0 = t + k * 0.22, d = double ? 0.15 : 0.35 + Math.random() * 0.4;
    tone("square", f, t0, d, gain * 0.5); tone("square", f * 1.26, t0, d, gain * 0.4);
  }
}
function mobylette(gain) {
  if (playFile("mobylette", gain * 3)) return;
  const t = ctx.currentTime, o = ctx.createOscillator(); o.type = "sawtooth";
  o.frequency.setValueAtTime(70, t); o.frequency.linearRampToValueAtTime(140, t + 1.5); o.frequency.linearRampToValueAtTime(90, t + 3.5);
  const fl = ctx.createBiquadFilter(); fl.type = "lowpass"; fl.frequency.value = 900;
  const g = ctx.createGain(); o.connect(fl); fl.connect(g); g.connect(master);
  g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(gain, t + 1.2); g.gain.exponentialRampToValueAtTime(0.0001, t + 4);
  o.start(t); o.stop(t + 4.1);
}
function sparrows(gain) {
  const t = ctx.currentTime;
  for (let k = 0; k < 4 + Math.random() * 6; k++) {
    const t0 = t + k * (0.08 + Math.random() * 0.12), o = ctx.createOscillator(); o.type = "sine";
    o.frequency.setValueAtTime(3600 + Math.random() * 1500, t0); o.frequency.exponentialRampToValueAtTime(2400, t0 + 0.06);
    const g = ctx.createGain(); o.connect(g); g.connect(master); env(g, t0, 0.005, gain, 0.07); o.start(t0); o.stop(t0 + 0.1);
  }
}
function dog(gain) {
  const t = ctx.currentTime;
  for (let k = 0; k < 2 + Math.floor(Math.random() * 3); k++) {
    const t0 = t + k * 0.35, o = ctx.createOscillator(); o.type = "sawtooth";
    o.frequency.setValueAtTime(520, t0); o.frequency.exponentialRampToValueAtTime(260, t0 + 0.12);
    const fl = ctx.createBiquadFilter(); fl.type = "bandpass"; fl.frequency.value = 800; fl.Q.value = 2;
    const g = ctx.createGain(); o.connect(fl); fl.connect(g); g.connect(master); env(g, t0, 0.01, gain, 0.14); o.start(t0); o.stop(t0 + 0.2);
  }
}

// ---------------------------------------------------------------- voiture conduite : moteur selon le régime
export function engineSet(on, rpm = 0, throttle = 0) {
  if (!ready) return;
  if (on && !engine) {
    const o1 = ctx.createOscillator(); o1.type = "sawtooth";
    const o2 = ctx.createOscillator(); o2.type = "square";
    const fl = ctx.createBiquadFilter(); fl.type = "lowpass"; fl.frequency.value = 600;
    const g = ctx.createGain(); g.gain.value = 0;
    o1.connect(fl); o2.connect(fl); fl.connect(g); g.connect(master); o1.start(); o2.start();
    engine = { o1, o2, fl, g };
  }
  if (!engine) return;
  const t = ctx.currentTime;
  if (!on) { engine.g.gain.setTargetAtTime(0, t, 0.2); setTimeout(() => { if (engine) { engine.o1.stop(); engine.o2.stop(); engine = null; } }, 600); return; }
  const f = 28 + rpm * 120;
  engine.o1.frequency.setTargetAtTime(f, t, 0.05); engine.o2.frequency.setTargetAtTime(f * 0.5, t, 0.05);
  engine.fl.frequency.setTargetAtTime(350 + rpm * 900 + throttle * 600, t, 0.08);
  engine.g.gain.setTargetAtTime(0.05 + throttle * 0.07, t, 0.1);
}
export function crash(intensity = 1, x = listener.x, y = listener.y) {
  if (!ready) return;
  const a = atten(x, y, 80) * Math.min(1, intensity); if (a < 0.01) return;
  const t = ctx.currentTime, n = noise(0, 1800, 0.6, "lowpass");
  env(n.g, t, 0.005, 0.5 * a, 0.5); setTimeout(() => n.s.stop(), 800);
  tone("triangle", 90, t, 0.3, 0.3 * a);
  for (let k = 0; k < 3; k++) tone("square", 1800 + Math.random() * 2000, t + 0.05 + k * 0.07, 0.08, 0.05 * a);   // tôle et verre
}
export function skid(on) {
  if (!ready) return;
  if (on && !skid.n) { skid.n = noise(0, 2500, 4, "bandpass"); skid.n.g.gain.setTargetAtTime(0.06, ctx.currentTime, 0.05); }
  if (!on && skid.n) { const n = skid.n; skid.n = null; n.g.gain.setTargetAtTime(0, ctx.currentTime, 0.1); setTimeout(() => n.s.stop(), 400); }
}
export function thud(x, y) {
  if (!ready) return;
  const a = atten(x, y, 50); const t = ctx.currentTime;
  tone("sine", 70, t, 0.25, 0.5 * a); const n = noise(0, 600); env(n.g, t, 0.005, 0.25 * a, 0.2); setTimeout(() => n.s.stop(), 400);
}

// ---------------------------------------------------------------- chats
export function meow(x, y, angry = false) {
  if (!ready) return;
  const a = atten(x, y, 35); if (a < 0.02) return;
  const t = ctx.currentTime, o = ctx.createOscillator(); o.type = "sawtooth";
  const f0 = angry ? 500 : 650 + Math.random() * 250, d = angry ? 0.9 : 0.45 + Math.random() * 0.3;
  o.frequency.setValueAtTime(f0 * 0.7, t); o.frequency.linearRampToValueAtTime(f0 * 1.3, t + d * 0.35); o.frequency.linearRampToValueAtTime(f0 * 0.6, t + d);
  const f1 = ctx.createBiquadFilter(); f1.type = "bandpass"; f1.frequency.setValueAtTime(900, t); f1.frequency.linearRampToValueAtTime(1800, t + d * 0.4); f1.Q.value = 3;
  const g = ctx.createGain(); o.connect(f1); f1.connect(g); g.connect(master); env(g, t, 0.04, 0.12 * a, d); o.start(t); o.stop(t + d + 0.1);
}
export function catFight(x, y) {
  if (!ready) return;
  if (playFile("chat_bagarre", atten(x, y, 40))) return;
  const a = atten(x, y, 45); if (a < 0.02) return;
  for (let k = 0; k < 7; k++) setTimeout(() => {
    meow(x, y, true);
    const t = ctx.currentTime, n = noise(0, 3000, 1.5, "bandpass"); env(n.g, t, 0.01, 0.1 * a, 0.35); setTimeout(() => n.s.stop(), 500);   // feulements
  }, k * 380 + Math.random() * 200);
}

// ---------------------------------------------------------------- train et passages à niveau
export function trainHorn(x, y) {
  if (!ready) return;
  if (playFile("train", atten(x, y, 400))) return;
  const a = atten(x, y, 500); const t = ctx.currentTime;
  for (const [f, k] of [[311, 0], [370, 0], [466, 0], [311, 1.4], [370, 1.4], [466, 1.4]]) tone("sawtooth", f, t + k, 1.1, 0.06 * a);
}
let bell = null;
export function crossingBell(on, x, y) {
  if (!ready) return;
  if (on && !bell) bell = setInterval(() => { const a = atten(x, y, 120); tone("triangle", 1250, ctx.currentTime, 0.18, 0.12 * a); tone("sine", 2500, ctx.currentTime, 0.12, 0.03 * a); }, 520);
  if (!on && bell) { clearInterval(bell); bell = null; }
}
export function trainRumble(gain) {
  if (!ready) return;
  if (!trainRumble.n) trainRumble.n = noise(0, 160, 0.8);
  trainRumble.n.g.gain.setTargetAtTime(gain, ctx.currentTime, 0.3);
}

// ---------------------------------------------------------------- voix : passants et marchands (arabe tunisien)
let voices = [];
function loadVoices() { voices = (speechSynthesis.getVoices() || []).filter(v => /^ar/i.test(v.lang)); }
if ("speechSynthesis" in window) { loadVoices(); speechSynthesis.onvoiceschanged = loadVoices; }
let subT = null, lastSay = 0;
export function say(line, x, y, opts = {}) {
  const d = Math.hypot(x - listener.x, y - listener.y);
  if (d > (opts.portee || 30) || performance.now() - lastSay < (opts.force ? 0 : 2500)) return false;
  lastSay = performance.now();
  const el = document.getElementById("sousTitre");
  if (el) {
    el.innerHTML = `<b dir="rtl">${line.ar}</b><span>${line.fr}</span>`;
    el.style.opacity = 1; clearTimeout(subT); subT = setTimeout(() => (el.style.opacity = 0), 3500);
  }
  if (ready && voices.length && "speechSynthesis" in window) {
    const u = new SpeechSynthesisUtterance(line.ar);
    u.voice = voices[Math.floor(Math.random() * voices.length)]; u.lang = u.voice.lang;
    u.rate = opts.rate || (0.95 + Math.random() * 0.25); u.pitch = opts.pitch ?? (0.7 + Math.random() * 0.8);
    u.volume = Math.max(0.15, 1 - d / (opts.portee || 30)) * VOL.voix;
    speechSynthesis.cancel(); speechSynthesis.speak(u);
  }
  return true;
}
export function hasArabicVoice() { return voices.length > 0; }
export function playVendorFile(kind, x, y) { return ready && playFile("vendeur_" + kind, atten(x, y, 40)); }
export function adhan() { return ready && playFile("adhan", 0.8); }
