// Nabeul City — chats errants : tigrés roux, noirs, blancs, gris, calicots… Ils se promènent, s'assoient, se lèchent,
// fuient quand on arrive, et de temps en temps deux matous se battent (dos ronds, poils hérissés, nuage de poussière
// façon dessin animé, miaulements furieux) avant de détaler chacun de son côté.
import * as THREE from "three";
import { meow, catFight } from "./audio.js";

const COATS = [
  { base: 0xd9822b, stripe: 0xa85a18 }, { base: 0x1b1b1d }, { base: 0xf2f0ea }, { base: 0x8a8c90, stripe: 0x5c5e62 },
  { base: 0xf2f0ea, patch: 0xd9822b, patch2: 0x1b1b1d }, { base: 0x6b5644, stripe: 0x3d3026 }, { base: 0xf2f0ea, patch: 0x1b1b1d },
  { base: 0xc9a06a, stripe: 0x8a6a40 },
];
let scene, groundH, blocked;
const cats = [];
let lanes = () => [];
export function initCats(sc, gh, blk, lanesFn) { scene = sc; groundH = gh; blocked = blk; lanes = lanesFn; }

function mat(c) { return new THREE.MeshStandardMaterial({ color: c, roughness: 0.85 }); }
function catMesh() {
  const coat = COATS[Math.floor(Math.random() * COATS.length)];
  const g = new THREE.Group(), body = new THREE.Group(); g.add(body);
  const mBase = mat(coat.base);
  const torso = new THREE.Mesh(new THREE.SphereGeometry(0.13, 10, 8), mBase); torso.scale.set(1.9, 1, 1); torso.position.y = 0.24; body.add(torso);
  if (coat.stripe) for (let k = -2; k <= 2; k++) {
    const s = new THREE.Mesh(new THREE.TorusGeometry(0.125, 0.012, 4, 12, Math.PI), mat(coat.stripe));
    s.rotation.y = Math.PI / 2; s.position.set(k * 0.07, 0.25, 0); s.scale.set(1, 1.05, 1); body.add(s);
  }
  if (coat.patch) { const p = new THREE.Mesh(new THREE.SphereGeometry(0.09, 8, 6), mat(coat.patch)); p.position.set(0.05, 0.31, 0.04); p.scale.set(1.4, 0.6, 1); body.add(p); }
  if (coat.patch2) { const p = new THREE.Mesh(new THREE.SphereGeometry(0.07, 8, 6), mat(coat.patch2)); p.position.set(-0.1, 0.3, -0.05); p.scale.set(1.3, 0.6, 1); body.add(p); }
  const head = new THREE.Group(); head.position.set(0.27, 0.33, 0); body.add(head);
  head.add(new THREE.Mesh(new THREE.SphereGeometry(0.085, 10, 8), mBase));
  for (const sz of [-1, 1]) {
    const ear = new THREE.Mesh(new THREE.ConeGeometry(0.03, 0.07, 4), mBase); ear.position.set(-0.01, 0.08, sz * 0.045); head.add(ear);
    const eye = new THREE.Mesh(new THREE.SphereGeometry(0.014, 6, 4), new THREE.MeshStandardMaterial({ color: 0x9acb3a, emissive: 0x334411 })); eye.position.set(0.07, 0.02, sz * 0.032); head.add(eye);
  }
  const legs = [];
  for (const [lx, lz] of [[0.16, 0.06], [0.16, -0.06], [-0.16, 0.06], [-0.16, -0.06]]) {
    const pv = new THREE.Group(); pv.position.set(lx, 0.2, lz); body.add(pv);
    const l = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.018, 0.2, 5), mBase); l.position.y = -0.1; pv.add(l); legs.push(pv);
  }
  const tail = new THREE.Group(); tail.position.set(-0.24, 0.27, 0); body.add(tail);
  const tm = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.012, 0.3, 5), mBase); tm.position.y = 0.15; tail.add(tm); tail.rotation.z = 0.6;
  g.traverse(o => { if (o.isMesh) o.castShadow = true; });
  return { g, body, head, legs, tail };
}

function spawnCat(px, py) {
  const L = lanes(); if (!L.length) return;
  for (let tries = 0; tries < 8; tries++) {
    const lane = L[Math.floor(Math.random() * L.length)], i = Math.floor(Math.random() * (lane.pts.length - 1));
    const a = lane.pts[i], b = lane.pts[i + 1], t = Math.random();
    const dx = b[0] - a[0], dy = b[1] - a[1], d = Math.hypot(dx, dy) || 1, side = Math.random() < 0.5 ? 1 : -1;
    const x = a[0] + dx * t + (-dy / d) * side * (lane.w / 2 + 1.0), y = a[1] + dy * t + (dx / d) * side * (lane.w / 2 + 1.0);
    const dd = Math.hypot(x - px, y - py);
    if (dd < 12 || dd > 70 || blocked(x, y)) continue;
    const m = catMesh();
    scene.add(m.g);
    cats.push({ ...m, x, y, ang: Math.random() * 6.28, state: "marche", t: 2 + Math.random() * 6, v: 0.6, phase: Math.random() * 6, meowT: 4 + Math.random() * 15 });
    return;
  }
}

function setState(c, s, t) { c.state = s; c.t = t; }
export function updateCats(dt, px, py, quality, hero) {
  const N = [0, 6, 10][quality];
  while (cats.length < N) { const n = cats.length; spawnCat(px, py); if (cats.length === n) break; }
  // bagarre : deux chats proches, de temps en temps
  if (Math.random() < dt * 0.02) {
    const free = cats.filter(c => c.state === "marche" || c.state === "assis");
    for (let i = 0; i < free.length; i++) for (let j = i + 1; j < free.length; j++) {
      const a = free[i], b = free[j];
      if (Math.hypot(a.x - b.x, a.y - b.y) < 18 && Math.hypot(a.x - px, a.y - py) < 45) {
        a.foe = b; b.foe = a; setState(a, "approche", 6); setState(b, "approche", 6); i = j = 1e9;
      }
    }
  }
  for (let k = cats.length - 1; k >= 0; k--) {
    const c = cats[k];
    c.t -= dt; c.phase += dt;
    const dh = Math.hypot(c.x - hero.x, c.y - hero.y);
    if (dh > 110) { scene.remove(c.g); cats.splice(k, 1); continue; }
    // le joueur (ou sa voiture) arrive vite : fuite
    if (c.state !== "bagarre" && c.state !== "fuite" && dh < (hero.driving ? 9 : 2.6) && (hero.speed > 1 || dh < 1.5)) {
      c.ang = Math.atan2(c.y - hero.y, c.x - hero.x); setState(c, "fuite", 2.5); if (Math.random() < 0.5) meow(c.x, c.y, true);
    }
    let speed = 0;
    if (c.state === "marche") {
      speed = 0.55; c.ang += Math.sin(c.phase * 0.7) * dt * 0.6;
      if (c.t < 0) setState(c, Math.random() < 0.6 ? "assis" : "marche", 3 + Math.random() * 8);
    } else if (c.state === "assis") {
      if (c.t < 0) setState(c, "marche", 4 + Math.random() * 6);
    } else if (c.state === "fuite") {
      speed = 4.2; if (c.t < 0) setState(c, "marche", 5);
    } else if (c.state === "approche" && c.foe) {
      const f = c.foe, d = Math.hypot(f.x - c.x, f.y - c.y);
      c.ang = Math.atan2(f.y - c.y, f.x - c.x); speed = d > 0.7 ? 1.2 : 0;
      if (d < 0.8 && f.state === "approche") { setState(c, "bagarre", 3.5); setState(f, "bagarre", 3.5); catFight(c.x, c.y); c.cloud = makeCloud(c, f); }
      if (c.t < 0) { setState(c, "marche", 4); c.foe = null; }
    } else if (c.state === "bagarre") {
      if (c.t < 0 && c.foe) {                    // chacun détale de son côté
        const f = c.foe; c.ang = Math.atan2(c.y - f.y, c.x - f.x); f.ang = c.ang + Math.PI;
        setState(c, "fuite", 3); setState(f, "fuite", 3); if (c.cloud) { scene.remove(c.cloud); c.cloud = null; } if (f.cloud) { scene.remove(f.cloud); f.cloud = null; }
        c.foe = f.foe = null;
      }
    }
    const nx = c.x + Math.cos(c.ang) * speed * dt, ny = c.y + Math.sin(c.ang) * speed * dt;
    if (!blocked(nx, ny)) { c.x = nx; c.y = ny; } else c.ang += Math.PI * (0.5 + Math.random());
    // pose
    const z = groundH(c.x, c.y);
    c.g.position.set(c.x, z, -c.y); c.g.rotation.y = c.ang;
    const gait = speed > 2 ? 14 : 7;
    c.legs.forEach((l, i) => { l.rotation.z = speed > 0 ? Math.sin(c.phase * gait + (i % 2 ? Math.PI : 0) + (i > 1 ? Math.PI / 2 : 0)) * (speed > 2 ? 0.8 : 0.45) : 0; });
    c.body.position.y = 0; c.body.rotation.set(0, 0, 0); c.body.scale.set(1, 1, 1);
    c.tail.rotation.z = 0.6 + Math.sin(c.phase * 2) * 0.25;
    if (c.state === "assis") { c.body.rotation.z = 0.35; c.body.position.y = -0.04; c.legs[2].rotation.z = 1.2; c.legs[3].rotation.z = 1.2; c.head.rotation.z = Math.sin(c.phase * 1.5) * 0.15; }
    if (c.state === "approche" && c.foe && Math.hypot(c.foe.x - c.x, c.foe.y - c.y) < 2) { c.body.scale.set(1, 1.25, 1.15); c.tail.rotation.z = 0.05; }   // dos rond, poils hérissés
    if (c.state === "bagarre") {                 // roulé-boulé comique
      c.body.position.y = Math.abs(Math.sin(c.phase * 12)) * 0.35;
      c.g.rotation.y = c.ang + c.phase * 9; c.body.rotation.x = Math.sin(c.phase * 15) * 0.8;
      if (c.cloud) { c.cloud.position.set((c.x + c.foe.x) / 2, z + 0.3, -(c.y + c.foe.y) / 2); c.cloud.rotation.y += dt * 6; c.cloud.children.forEach((p, i) => p.scale.setScalar(0.8 + 0.3 * Math.sin(c.phase * 10 + i))); }
    }
    if ((c.meowT -= dt) < 0) { c.meowT = 8 + Math.random() * 20; if (dh < 25) meow(c.x, c.y); }
  }
}

function makeCloud() {
  const g = new THREE.Group(), m = new THREE.MeshStandardMaterial({ color: 0xe8dcc4, roughness: 1, transparent: true, opacity: 0.85 });
  for (let k = 0; k < 9; k++) {
    const p = new THREE.Mesh(new THREE.SphereGeometry(0.18 + Math.random() * 0.12, 8, 6), m);
    const a = k / 9 * 6.28; p.position.set(Math.cos(a) * 0.35, (Math.random() - 0.3) * 0.25, Math.sin(a) * 0.35); g.add(p);
  }
  for (let k = 0; k < 4; k++) {                    // petites étoiles et touffes de poils qui volent
    const s = new THREE.Mesh(new THREE.OctahedronGeometry(0.05), new THREE.MeshStandardMaterial({ color: 0xffe04a, emissive: 0x665500 }));
    s.position.set((Math.random() - 0.5) * 0.9, 0.35 + Math.random() * 0.3, (Math.random() - 0.5) * 0.9); g.add(s);
  }
  scene.add(g);
  return g;
}
