// Nabeul City — trains de la SNCFT sur les vraies voies ferrées, et passages à niveau (barrières qui s'abaissent,
// feux rouges clignotants, sonnerie) là où une rue croise la voie.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { trainHorn, crossingBell, trainRumble } from "./audio.js";

const TEST = new URLSearchParams(location.search).has("train");      // ?train : un train tout de suite (pour essayer)
let scene, groundH, rails = [], crossings = [], models = {}, train = null, nextT = TEST ? 2 : 25;
const SPEED = 17;

export async function initTrains(sc, gh, world) {
  scene = sc; groundH = gh;
  rails = (world.rails || []).map(pts => { const acc = [0]; for (let i = 1; i < pts.length; i++) acc.push(acc[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])); return { pts, acc, L: acc[acc.length - 1] }; });
  const L = new GLTFLoader();
  for (const k of ["train_loco", "train_voiture"]) {
    try {
      const g = await L.loadAsync(`assets/props/${k}.glb`);
      g.scene.traverse(o => {
        if (!o.isMesh) return;
        o.castShadow = true;
        const n = o.name || "";
        if (/Carrosserie/.test(n)) o.material = new THREE.MeshStandardMaterial({ color: k === "train_loco" ? 0xd9dde2 : 0xe9ecef, roughness: 0.45, metalness: 0.3, vertexColors: true });
        else if (/Vitres/.test(n)) o.material = new THREE.MeshStandardMaterial({ color: 0x14191e, roughness: 0.1, metalness: 0.3 });
        else o.material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.6 });
      });
      models[k] = g.scene;
    } catch (e) { console.warn("train : modèle absent", k); }
  }
  for (const [x, y, ang] of world.passages || []) crossings.push(makeCrossing(x, y, ang));
}

function makeCrossing(x, y, ang) {
  const g = new THREE.Group(), z = groundH(x, y);
  g.position.set(x, z, -y); g.rotation.y = ang;          // repère : x le long de la voie
  const white = new THREE.MeshStandardMaterial({ color: 0xf2f2f2, roughness: 0.6 }), red = new THREE.MeshStandardMaterial({ color: 0xd42a22, roughness: 0.6 });
  const booms = [], lights = [];
  for (const side of [-1, 1]) {
    // repère du passage : x le long de la voie, z le long de la route ; une barrière de chaque côté de la voie
    const post = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 1.3), white); post.position.set(-side * 4.2, 0.65, side * 4.5); g.add(post);
    const pivot = new THREE.Group(); pivot.position.set(-side * 4.2, 1.15, side * 4.5); g.add(pivot);
    const arm = new THREE.Group(); pivot.add(arm);
    for (let k = 0; k < 7; k++) { const seg = new THREE.Mesh(new THREE.BoxGeometry(1.0, 0.1, 0.1), k % 2 ? red : white); seg.position.x = side * (0.5 + k); arm.add(seg); }
    booms.push({ arm, side });
    const sign = new THREE.Group(); sign.position.set(-side * 4.9, 0, side * 5.2); g.add(sign);
    const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 2.6), white); mast.position.y = 1.3; sign.add(mast);
    for (const dx of [-0.25, 0.25]) {
      const l = new THREE.Mesh(new THREE.SphereGeometry(0.11, 10, 8), new THREE.MeshStandardMaterial({ color: 0x5a1010, emissive: 0xff2010, emissiveIntensity: 0 }));
      l.position.set(dx, 2.2, 0); sign.add(l); lights.push(l);
    }
    const cross = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.12, 0.03), red); cross.position.set(0, 2.6, 0); cross.rotation.z = 0.6; sign.add(cross);
    const cross2 = cross.clone(); cross2.rotation.z = -0.6; sign.add(cross2);
  }
  scene.add(g);
  return { x, y, g, booms, lights, down: 0, active: false };
}

function at(r, s) {
  s = Math.max(0, Math.min(r.L - 1e-3, s));
  let i = 1; while (i < r.acc.length - 1 && r.acc[i] < s) i++;
  const a = r.pts[i - 1], b = r.pts[i], t = (s - r.acc[i - 1]) / ((r.acc[i] - r.acc[i - 1]) || 1);
  return { x: a[0] + (b[0] - a[0]) * t, y: a[1] + (b[1] - a[1]) * t, ang: Math.atan2(b[1] - a[1], b[0] - a[0]) };
}

function startTrain(px, py) {
  // la voie la plus proche du joueur ; le train part de 900 m avant le point le plus proche
  let best = null, bd = 1500, bs = 0;
  for (const r of rails) for (let s = 0; s < r.L; s += 20) { const p = at(r, s); const d = Math.hypot(p.x - px, p.y - py); if (d < bd) { bd = d; best = r; bs = s; } }
  if (!best || !models.train_loco) return;
  const dir = Math.random() < 0.5 ? 1 : -1;
  const cars = [models.train_loco.clone(), models.train_voiture.clone(), models.train_voiture.clone(), models.train_voiture.clone()];
  if (dir < 0) cars.reverse();
  cars.forEach(c => scene.add(c));
  train = { r: best, s: bs - dir * (TEST ? 350 : 900), dir, cars, lens: dir > 0 ? [15, 19, 19, 19] : [19, 19, 19, 15], honked: new Set() };
}

const qt = new THREE.Quaternion(), upt = new THREE.Vector3(0, 1, 0);
export function updateTrains(dt, px, py) {
  if (!rails.length) return;
  if (!train && (nextT -= dt) < 0) { nextT = 120 + Math.random() * 150; startTrain(px, py); }
  let near = 1e9;
  if (train) {
    const T = train; T.s += SPEED * dt * T.dir;
    let off = 0;
    T.cars.forEach((c, i) => {
      const L = T.lens[i];
      const p = at(T.r, T.s - T.dir * (off + L / 2));
      off += L + 0.8;
      c.position.set(p.x, groundH(p.x, p.y) + 0.15, -p.y);
      c.quaternion.setFromAxisAngle(upt, T.dir > 0 ? p.ang : p.ang + Math.PI);
      near = Math.min(near, Math.hypot(p.x - px, p.y - py));
    });
    const head = at(T.r, T.s);
    for (const cr of crossings) {                       // coup de klaxon avant chaque passage à niveau
      const d = Math.hypot(cr.x - head.x, cr.y - head.y);
      if (d < 320 && !T.honked.has(cr)) { T.honked.add(cr); trainHorn(head.x, head.y); }
    }
    if ((T.s < -200 || T.s > T.r.L + 200) && near > 400) { T.cars.forEach(c => scene.remove(c)); train = null; }
  }
  trainRumble(near < 300 ? 0.12 * (1 - near / 300) : 0);
  // barrières : baissées quand le train est à moins de 260 m du passage (ou le franchit)
  let ring = null;
  for (const cr of crossings) {
    let active = false;
    if (train) {
      const head = at(train.r, train.s), tail = at(train.r, train.s - train.dir * 80);
      active = Math.hypot(cr.x - head.x, cr.y - head.y) < 260 || Math.hypot(cr.x - tail.x, cr.y - tail.y) < 40;
    }
    cr.down += ((active ? 1 : 0) - cr.down) * Math.min(1, dt * 1.2);
    cr.booms.forEach(b => { b.arm.parent.rotation.z = b.side * (1 - cr.down) * Math.PI / 2 * 0.95; });   // levée : à la verticale
    const blink = active && Math.floor(performance.now() / 500) % 2;
    cr.lights.forEach((l, i) => { l.material.emissiveIntensity = active ? ((i % 2) === blink ? 3 : 0) : 0; });
    if (active && Math.hypot(cr.x - px, cr.y - py) < 150) ring = cr;
  }
  crossingBell(!!ring, ring ? ring.x : 0, ring ? ring.y : 0);
}
export function trainActive() { return !!train; }
