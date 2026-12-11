// Nabeul City — conduire : monter dans une voiture garée ou en circulation (F), accélérer, freiner, marche arrière,
// frein à main (Espace), klaxon (K), compteur de vitesse. Chocs contre les murs et les autres voitures,
// passants renversés (ils se relèvent en râlant). Physique simple, façon GTA.
import * as THREE from "three";
import { propModel, propMaterial, takeNearestCar, trafficCars, hitWalkers, CAR_COLS } from "./props.js";
import { engineSet, crash, horn, skid, say } from "./audio.js";
import { INSULTES, pick } from "./repliques.js";

const NOMS = {
  car_citadine: ["Kia Picanto", "Hyundai i10", "Suzuki Celerio", "Peugeot 208", "Renault Clio"],
  car_berline: ["Renault Symbol", "Hyundai Accent", "Peugeot 301", "Kia Rio"], car_suv: ["Kia Sportage", "Hyundai Tucson", "Dacia Duster"],
  car_pickup: ["Isuzu D-Max"], car_utilitaire: ["Citroën Berlingo", "Peugeot Partner", "Renault Kangoo"], car_louage: ["Louage"],
  car_bus: ["Bus SRTG Nabeul"], car_camion: ["Isuzu NPR"], car_r4: ["Renault 4L"], car: ["Voiture"],
};
// accélération (m/s²), vitesse maxi (m/s), longueur, largeur, empattement
const PERF = {
  car_citadine: [4.2, 41, 3.6, 1.6, 2.4], car_berline: [4.6, 47, 4.4, 1.72, 2.65], car_suv: [5.0, 50, 4.5, 1.85, 2.7],
  car_pickup: [4.0, 44, 5.2, 1.85, 3.1], car_utilitaire: [3.6, 40, 4.3, 1.8, 2.7], car_louage: [3.2, 38, 4.95, 1.9, 3.1],
  car_bus: [1.8, 25, 11, 2.5, 6.0], car_camion: [2.2, 30, 6.2, 2.0, 3.6], car_r4: [2.6, 33, 3.66, 1.5, 2.45], car: [4, 40, 4.1, 1.7, 2.5],
};

let scene, groundH, blocked, getTiles;
const parkedMine = [];                 // voitures déjà conduites puis laissées par le joueur
export const V = { driving: false, car: null };

export function initVehicles(sc, gh, blk, tilesFn) { scene = sc; groundH = gh; blocked = blk; getTiles = tilesFn; addHud(); }

function addHud() {
  const st = document.createElement("style");
  st.textContent = `#compteur{position:fixed;right:300px;bottom:120px;color:#fff;font:700 46px/1 system-ui,sans-serif;text-shadow:0 3px 10px rgba(0,0,0,.7);
  text-align:right;display:none;z-index:6;pointer-events:none}#compteur small{display:block;font:600 15px system-ui,sans-serif;opacity:.9}
  #compteur i{font-style:normal;font-size:18px;margin-left:4px}
  #aide_voiture{position:fixed;left:50%;bottom:150px;transform:translateX(-50%);background:rgba(10,25,45,.75);color:#fff;padding:7px 12px;
  border-radius:9px;font:14px system-ui,sans-serif;display:none;z-index:6;pointer-events:none}
  #sousTitre{position:fixed;left:50%;bottom:110px;transform:translateX(-50%);text-align:center;color:#fff;opacity:0;transition:opacity .3s;
  text-shadow:0 2px 6px #000,0 0 2px #000;z-index:7;pointer-events:none;max-width:70vw}
  #sousTitre b{display:block;font:600 22px system-ui,sans-serif}#sousTitre span{font:15px system-ui,sans-serif;color:#ffe9a8}`;
  document.head.append(st);
  document.body.insertAdjacentHTML("beforeend", `<div id="compteur"></div><div id="aide_voiture"></div><div id="sousTitre"></div>`);
}

function buildCarMesh(kind, color) {
  const m = propModel(kind) || propModel("car"); if (!m) return null;
  const g = new THREE.Group();
  for (const { geo, role } of m.hi) {
    if (role === "Taxi" && color !== 0xeec428) continue;
    let mat = propMaterial(role);
    if (role === "Carrosserie") { mat = mat.clone(); mat.color = new THREE.Color(color); }
    const mesh = new THREE.Mesh(geo, mat); mesh.castShadow = true; mesh.receiveShadow = true; g.add(mesh);
  }
  scene.add(g);
  return g;
}

function makeCar(info) {
  const p = PERF[info.kind] || PERF.car;
  const noms = NOMS[info.kind] || NOMS.car;
  return { ...info, obj: buildCarMesh(info.kind, info.color), v: 0, steer: 0, slip: 0, acc: p[0], vmax: p[1], len: p[2], wid: p[3], wb: p[4],
    nom: (info.color === 0xeec428 ? "Taxi · " : "") + noms[Math.floor(Math.random() * noms.length)], shake: 0, bumpT: 0 };
}

// F : monter / descendre
export function toggleVehicle(pos, heading) {
  if (V.driving) {
    const c = V.car;
    const lx = -Math.sin(c.ang), ly = Math.cos(c.ang);                   // portière gauche
    let ox = c.x + lx * (c.wid / 2 + 0.8), oy = c.y + ly * (c.wid / 2 + 0.8);
    if (blocked(ox, oy)) { ox = c.x - lx * (c.wid / 2 + 0.8); oy = c.y - ly * (c.wid / 2 + 0.8); }
    V.driving = false; c.v = 0; engineSet(false); skid(false);
    parkedMine.push(c); V.car = null;
    document.getElementById("compteur").style.display = "none";
    return { x: ox, y: oy, heading: Math.atan2(Math.cos(c.ang), -Math.sin(c.ang)) };
  }
  // une voiture déjà à moi tout près ?
  let best = null, bd = 4.5;
  for (const c of parkedMine) { const d = Math.hypot(c.x - pos.x, c.y - pos.y); if (d < bd) { bd = d; best = c; } }
  if (best) parkedMine.splice(parkedMine.indexOf(best), 1);
  else {
    const info = takeNearestCar(pos.x, pos.y, 4.5, getTiles());
    if (!info) return null;
    best = makeCar(info);
    if (Math.random() < 0.3) say(pick(INSULTES), info.x, info.y, { force: true });   // le propriétaire n'est pas content
  }
  V.car = best; V.driving = true; engineSet(true, 0.1, 0);
  document.getElementById("compteur").style.display = "block";
  return { x: best.x, y: best.y };
}

export function nearCarHint(pos) {
  const el = document.getElementById("aide_voiture"); if (!el) return;
  if (V.driving) { el.style.display = "none"; return; }
  let near = parkedMine.some(c => Math.hypot(c.x - pos.x, c.y - pos.y) < 4.5);
  if (!near) for (const c of trafficCars()) if (c.px != null && Math.hypot(c.px - pos.x, c.py - pos.y) < 4.5) { near = true; break; }
  if (!near) for (const t of getTiles()) { for (const g of t.props || []) if (g.kind.startsWith("car")) { for (let i = 0; i < g.list.length; i++) { const v = g.list[i]; if ((!g.hidden || !g.hidden.has(i)) && Math.hypot(v[0] - pos.x, v[1] - pos.y) < 4.5) { near = true; break; } } if (near) break; } if (near) break; }
  el.style.display = near ? "block" : "none";
  el.innerHTML = "<b>F</b> : prendre la voiture";
}

// une image : physique, collisions, affichage
export function updateVehicle(dt, keys) {
  for (const c of parkedMine) place(c);
  if (!V.driving) return null;
  const c = V.car;
  const up = keys.has("KeyW") || keys.has("KeyZ") || keys.has("ArrowUp");
  const down = keys.has("KeyS") || keys.has("ArrowDown");
  const left = keys.has("KeyA") || keys.has("KeyQ") || keys.has("ArrowLeft");
  const right = keys.has("KeyD") || keys.has("ArrowRight");
  const hand = keys.has("Space");
  const boost = keys.has("ShiftLeft") || keys.has("ShiftRight") ? 1.35 : 1;
  // accélération, freinage, marche arrière
  if (up) c.v += (c.v < 0 ? 12 : c.acc * boost * (1 - Math.max(0, c.v) / (c.vmax * boost))) * dt;
  else if (down) c.v -= (c.v > 0.5 ? 12 : 4) * dt;
  else c.v -= Math.sign(c.v) * Math.min(Math.abs(c.v), (1.2 + Math.abs(c.v) * 0.04) * dt);   // frein moteur
  c.v = Math.max(-9, Math.min(c.vmax * boost, c.v));
  if (hand) c.v -= Math.sign(c.v) * Math.min(Math.abs(c.v), 9 * dt);
  // direction : moins de braquage à haute vitesse, dérapage au frein à main
  const st = (left ? 1 : 0) - (right ? 1 : 0);
  const maxSteer = 0.62 / (1 + Math.abs(c.v) / 14);
  c.steer += (st * maxSteer - c.steer) * Math.min(1, dt * 6);
  const yawRate = c.v / c.wb * Math.tan(c.steer) * (hand ? 1.6 : 1);
  c.ang += yawRate * dt;
  c.slip += ((hand && Math.abs(c.v) > 8 ? 0.35 * Math.sign(yawRate) : 0) - c.slip) * Math.min(1, dt * 3);
  skid((hand && Math.abs(c.v) > 8) || Math.abs(c.slip) > 0.15);
  const dir = c.ang - c.slip;
  const nx = c.x + Math.cos(dir) * c.v * dt, ny = c.y + Math.sin(dir) * c.v * dt;
  // murs : on teste les coins de la voiture
  const hit = corners(c, nx, ny).some(([x, y]) => blocked(x, y));
  if (hit) {
    if (Math.abs(c.v) > 4) { crash(Math.abs(c.v) / 20, c.x, c.y); c.shake = Math.min(1, Math.abs(c.v) / 25); }
    c.v = -c.v * 0.25;
  } else { c.x = nx; c.y = ny; }
  // autres voitures
  for (const o of trafficCars()) {
    if (o.px == null) continue;
    const d = Math.hypot(o.px - c.x, o.py - c.y), r = (c.len + 4) / 2 * 0.62;
    if (d < r) {
      const ux = (c.x - o.px) / (d || 1), uy = (c.y - o.py) / (d || 1);
      c.x += ux * (r - d); c.y += uy * (r - d);
      if (Math.abs(c.v) > 3 && c.bumpT <= 0) { crash(Math.abs(c.v) / 18, c.x, c.y); c.shake = 0.6; c.bumpT = 1; o.stop = 5; horn(0.3, true); say(pick(INSULTES), o.px, o.py, { force: true }); }
      c.v *= 0.4; o.v = 0;
    }
  }
  c.bumpT -= dt; c.shake = Math.max(0, c.shake - dt * 2.5);
  // passants
  hitWalkers(c.x + Math.cos(c.ang) * c.len * 0.35, c.y + Math.sin(c.ang) * c.len * 0.35, c.ang, c.v, Math.max(1.6, c.wid * 0.85));
  place(c);
  // moteur et compteur
  const kmh = Math.abs(c.v) * 3.6;
  const gear = Math.min(5, Math.floor(kmh / 32));
  const rpm = Math.min(1, (kmh - gear * 32) / 40 + 0.15 + (up ? 0.1 : 0));
  engineSet(true, rpm, up ? 1 : 0);
  document.getElementById("compteur").innerHTML = `${Math.round(kmh)}<i>km/h</i><small>${c.nom}${c.v < -0.3 ? " · marche arrière" : ""}</small>`;
  return { x: c.x, y: c.y, ang: c.ang, v: c.v, shake: c.shake };
}

export function honk() { if (V.driving) { horn(0.35, false); } }

function corners(c, x, y) {
  const fx = Math.cos(c.ang), fy = Math.sin(c.ang), lx = -fy, ly = fx, hl = c.len / 2 - 0.1, hw = c.wid / 2 - 0.05;
  return [[x + fx * hl + lx * hw, y + fy * hl + ly * hw], [x + fx * hl - lx * hw, y + fy * hl - ly * hw],
          [x - fx * hl + lx * hw, y - fy * hl + ly * hw], [x - fx * hl - lx * hw, y - fy * hl - ly * hw], [x + fx * (hl + 0.1), y + fy * (hl + 0.1)]];
}
const qv = new THREE.Quaternion(), upv = new THREE.Vector3(0, 1, 0);
function place(c) {
  if (!c.obj) return;
  const z = groundH(c.x, c.y);
  c.obj.position.set(c.x, z + (c.shake ? (Math.random() - 0.5) * 0.06 * c.shake : 0), -c.y);
  c.obj.quaternion.setFromAxisAngle(upv, c.ang);
  const roll = (c.steer || 0) * Math.min(1, Math.abs(c.v || 0) / 20) * 0.06;     // la caisse penche dans les virages
  c.obj.rotateX(roll);
}
