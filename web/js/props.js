// Nabeul City — objets répétés (arbres, voitures garées, lampadaires) affichés par instanciation, avec deux niveaux
// de détail ; circulation (voitures qui roulent) et passants sur les trottoirs.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/addons/libs/meshopt_decoder.module.js";
import * as SkeletonUtils from "three/addons/utils/SkeletonUtils.js";
import { U } from "./materials.js";

const KINDS = ["palm", "washingtonia", "phoenix", "ficus", "tree", "bush", "araucaria", "car", "lamp2", "olive", "cypress", "pylone", "panneau",
  "car_citadine", "car_berline", "car_suv", "car_pickup", "car_utilitaire", "car_louage"];
// parc automobile observé à Nabeul : beaucoup de petites citadines et de taxis jaunes, berlines, SUV coréens,
// pick-up Isuzu blancs, utilitaires, louages blancs à bande rouge
const CAR_MODELS = [["car_citadine", 0.34], ["car_berline", 0.24], ["car_suv", 0.14], ["car_utilitaire", 0.1], ["car_pickup", 0.11], ["car_louage", 0.07]];
function carModel(seed, color) {
  if (color === 0xeec428) return seed % 10 < 7 ? "car_citadine" : "car_berline";       // taxis
  let u = ((seed * 2654435761) >>> 0) / 4294967296, acc = 0;
  for (const [k, w] of CAR_MODELS) { acc += w; if (u < acc) return M[k] ? k : "car"; }
  return M.car_citadine ? "car_citadine" : "car";
}
const NEAR = 90, FAR = 650;           // détaillé jusqu'à 90 m, simplifié jusqu'à 650 m, rien au-delà
const CAR_COLS = [...Array(5).fill(0xeec428), ...Array(6).fill(0xf0f0ee), ...Array(3).fill(0xaaacb0), 0x6e7076, 0x6e7076,
  0x1e1e22, 0x1e1e22, 0x961e1e, 0x28468c];
const TAXI = 0xeec428;
const M = {};                         // modèles : M[kind][lod] = [{geo, role}]
const MAT = {};
let scene = null, groundH = null, quality = 1;

function material(role) {
  if (MAT[role]) return MAT[role];
  let m;
  if (role === "Carrosserie") m = new THREE.MeshPhysicalMaterial({ vertexColors: true, roughness: 0.38, metalness: 0.3, clearcoat: 0.9, clearcoatRoughness: 0.12, envMapIntensity: 1.1 });
  else if (role === "Lampe") m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.4, emissive: 0xffd49a, emissiveIntensity: 0 });
  else if (role === "Details") m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.45, metalness: 0.2, envMapIntensity: 1.0 });
  else if (role === "Vitres") m = new THREE.MeshPhysicalMaterial({ color: 0x0f1317, roughness: 0.04, metalness: 0.1, envMapIntensity: 1.8, clearcoat: 1 });
  else if (role === "Feux") m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.2, emissive: 0xffffff, emissiveIntensity: 0.05 });
  else m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: role === "Feuilles" ? 0.82 : 0.9, metalness: 0 });
  if (role === "Feuilles") {          // le vent fait bouger le feuillage, plus fort en haut
    m.onBeforeCompile = sh => {
      sh.uniforms.uTime = U.uTime;
      sh.vertexShader = "uniform float uTime;\n" + sh.vertexShader.replace("#include <begin_vertex>", `#include <begin_vertex>
  #ifdef USE_INSTANCING
  vec3 ip = vec3(instanceMatrix[3][0], instanceMatrix[3][1], instanceMatrix[3][2]);
  #else
  vec3 ip = vec3(0.0);
  #endif
  float sway = max(transformed.y - 2.0, 0.0) * 0.018;
  transformed.x += sin(uTime * 1.3 + ip.x * 0.11 + ip.z * 0.07) * sway;
  transformed.z += cos(uTime * 1.1 + ip.x * 0.05 + ip.z * 0.13) * sway * 0.7;`);
    };
  }
  return (MAT[role] = m);
}

export async function loadProps(sc, gh, q) {
  scene = sc; groundH = gh; quality = q;
  const L = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  await Promise.all(KINDS.flatMap(k => ["", "_lo"].map(async lod => {
    try {
      const g = await L.loadAsync(`assets/props/${k}${lod}.glb`);
      const parts = [];
      g.scene.updateMatrixWorld(true);
      g.scene.traverse(o => {
        if (!o.isMesh) return;
        const geo = o.geometry.clone(); geo.applyMatrix4(o.matrixWorld);
        const c = geo.attributes.color;                    // couleurs des modèles écrites en sRGB : passage en linéaire
        if (c) { const tmp = new THREE.Color(); for (let i = 0; i < c.count; i++) { tmp.setRGB(c.getX(i), c.getY(i), c.getZ(i), THREE.SRGBColorSpace); c.setXYZ(i, tmp.r, tmp.g, tmp.b); } c.needsUpdate = true; }
        parts.push({ geo, role: o.name.replace(/_\d+$/, "") });
      });
      (M[k] ||= {})[lod || "hi"] = parts;
    } catch (e) { console.warn("modèle absent", k + lod, e); }
  })));
}

export function setPropsQuality(q) { quality = q; }

// ---------------------------------------------------------------- objets d'une tuile
export function addTileProps(t, objets) {
  if (!objets) return;
  t.props = [];
  const m4 = new THREE.Matrix4(), q4 = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0);
  const ob = { ...objets };
  if (ob.car && M.car_citadine) {                 // voitures garées : un modèle par voiture, stable d'une visite à l'autre
    for (const v of ob.car) { const k = carModel(Math.round(v[0] * 7 + v[1] * 13), CAR_COLS[v[4]]); (ob[k] ||= []).push(v); }
    delete ob.car;
  }
  for (const [kind, list] of Object.entries(ob)) {
    if (!M[kind] || !list.length) continue;
    const mats = list.map(([x, y, z, r, e]) => {
      const s = kind.startsWith("car") || ["lamp2", "pylone", "panneau"].includes(kind) ? 1 : e;
      return m4.compose(new THREE.Vector3(x, z, -y), q4.setFromAxisAngle(up, r), new THREE.Vector3(s, s, s)).clone();
    });
    const pos = list.map(([x, y]) => [x, y]);
    const group = { kind, mats, pos, list, sets: {} };
    for (const lod of ["hi", "lo"]) {
      group.sets[lod] = (M[kind][lod] || M[kind].hi).map(({ geo, role }) => {
        if (role === "Taxi" && kind.startsWith("car") && !list.some(v => CAR_COLS[v[4]] === TAXI)) return null;
        const im = new THREE.InstancedMesh(geo, material(role), list.length);
        im.count = 0; im.frustumCulled = false; im.name = role;
        im.castShadow = !kind.startsWith("car") || lod === "hi"; im.receiveShadow = true;
        if (role === "Carrosserie") im.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(list.length * 3), 3);
        scene.add(im);
        return { im, role };
      }).filter(Boolean);
    }
    t.props.push(group);
  }
}

export function dropTileProps(t) {
  for (const g of t.props || []) for (const lod of ["hi", "lo"]) for (const { im } of g.sets[lod]) { scene.remove(im); im.dispose(); }
  t.props = null;
}

const tmpC = new THREE.Color();
// redistribue chaque instance entre « détaillé », « simplifié » et « caché » selon la distance au joueur
export function updateLod(tiles, px, py) {
  const far = quality === 0 ? 350 : FAR, near = quality === 0 ? 40 : quality === 2 ? 140 : NEAR;
  const lamps = [];
  for (const t of tiles) for (const g of t.props || []) {
    const n = { hi: 0, lo: 0 };
    const ids = { hi: [], lo: [] };
    for (let i = 0; i < g.pos.length; i++) {
      const d = Math.hypot(g.pos[i][0] - px, g.pos[i][1] - py);
      if (d > far) continue;
      const lod = d < near ? "hi" : "lo";
      ids[lod].push(i);
      if (g.kind === "lamp2" && d < 120) lamps.push([d, g.list[i]]);
    }
    for (const lod of ["hi", "lo"]) {
      for (const { im, role } of g.sets[lod]) {
        let c = 0;
        for (const i of ids[lod]) {
          if (role === "Taxi" && CAR_COLS[g.list[i][4]] !== TAXI) continue;
          im.setMatrixAt(c, g.mats[i]);
          if (role === "Carrosserie") im.setColorAt(c, tmpC.setHex(carColor(g.kind, g.list[i][4])));
          c++;
        }
        im.count = c; im.instanceMatrix.needsUpdate = true;
        if (im.instanceColor) im.instanceColor.needsUpdate = true;
      }
    }
  }
  lamps.sort((a, b) => a[0] - b[0]);
  return lamps.slice(0, 4).map(([, v]) => v);
}

function carColor(kind, idx) {
  const c = CAR_COLS[idx] ?? 0xffffff;
  if (kind === "car_louage") return 0xf2f2f0;                                  // louages toujours blancs
  if (kind === "car_pickup" && c === TAXI) return 0xf0f0ee;
  return c;
}

export function updatePropMaterials() {
  if (MAT.Lampe) MAT.Lampe.emissiveIntensity = 3.5 * U.uNight.value;
  if (MAT.Feux) MAT.Feux.emissiveIntensity = 0.05 + 1.6 * U.uNight.value;
}

// ---------------------------------------------------------------- circulation et passants
const traffic = { cars: [], walkers: [], ims: {}, lanes: [], people: [], heroModel: null, heroClips: null };
window.__nc_traffic = traffic;           // pour le débogage (console)

// teints observés à Nabeul et Hammamet (du plus clair au plus mat) et palettes de vêtements
const SKIN = [[0.93, 0.76, 0.64, 1], [0.86, 0.66, 0.52, 3], [0.78, 0.57, 0.43, 4], [0.68, 0.48, 0.35, 3], [0.55, 0.38, 0.27, 1.5], [0.42, 0.28, 0.2, 0.6]];
const HAIR = [0x16110e, 0x1c1410, 0x2a1d15, 0x3b2a1e, 0x151515];
const GREY_HAIR = [0x9a948e, 0xbdb8b2, 0x6e6862, 0xd8d4ce];
const JEANS = [0x2e4a72, 0x3d5d8a, 0x22324a, 0x5d7799, 0x1c1c22, 0x37475f];
const CHINO = [0x2b2b30, 0x5a5047, 0xb9a78a, 0x3f4a3a, 0x6b6560, 0x1f2633];
const TSHIRT = [0xf2f2f0, 0x18181b, 0x7a7d84, 0x22345c, 0x8e1c24, 0x2f5d3a, 0xd9c7a0, 0x3d6ea8, 0xc85a2a, 0x5b2a4e];
const SHIRT = [0xf4f4f2, 0xd6e2f0, 0xa9c2dc, 0xe8e0d0, 0x7d8a99, 0xc9b49a, 0x6c7a5a, 0xf0d8d8];
const JACKET = [0x1a1a1d, 0x2b2420, 0x3a2b20, 0x1f2a40, 0x4a4f55, 0x5a4a3a, 0x24342a, 0x6b1e22];
const TRACK = [0x111114, 0x1a2550, 0x5a0f18, 0x2a2a2e, 0x0f3d2e];
const HIJAB = [0x1d1d22, 0x6a1f3a, 0xc9a98a, 0x2c3e66, 0x8a5a78, 0xe9e1d3, 0x4f6b5a, 0xb46b5d, 0x8b7b6b, 0x3b2a4a, 0xd8b4a0, 0x23465a];
const LONGDRESS = [0x1a1a1e, 0x2a2f3d, 0x4d4339, 0x6b5c4c, 0x3b4a3a, 0x5d3a48, 0x8a7a68, 0x23303e];
const WOMEN_TOP = [0xf0ebe3, 0xd9c4b0, 0x2b2b30, 0x7a3b4b, 0x5a6b8a, 0xc79a8a, 0x8fa39a, 0xe6d8c3];
const JEBBA = [0xf3efe6, 0xe5dccb, 0xc9bfae, 0xb0a99c, 0x8a8278];
const KACHABIA = [0x6b5137, 0x7d6a55, 0x4e4238, 0x9a8a72, 0x5a5550, 0x3f342a];
const SHOES = [0x161616, 0x2a1e16, 0xf0f0f0, 0x4a3a2c, 0x1f2633, 0xd8d0c0];
const pick = a => a[Math.floor(Math.random() * a.length)];
const pickW = a => { let t = a.reduce((s, x) => s + x[3], 0) * Math.random(); for (const x of a) { t -= x[3]; if (t <= 0) return x; } return a[0]; };

// tenues : morceaux visibles + couleurs ; « cache » = zones de peau recouvertes
const COVER = { Pantalon: ["Bassin", "Cuisses", "Mollets"], Robe: ["Bassin", "Cuisses", "Mollets"], Kachabia_bas: ["Bassin", "Cuisses", "Mollets"],
  Haut_court: ["Torse"], Haut_long: ["Torse", "BrasHaut", "AvantBras"], Blouson: ["Torse", "BrasHaut", "AvantBras"],
  Kachabia_haut: ["Torse", "BrasHaut", "AvantBras"], Chaussures: ["Pieds"], Sefsari: [] };
function outfit(person) {
  const r = Math.random(), man = person.startsWith("homme") || person === "ado", old = person.endsWith("age") || person.endsWith("agee");
  const hairC = old ? pick(GREY_HAIR) : pick(HAIR);
  const shoes = { Chaussures: pick(SHOES) };
  if (man) {
    const beard = Math.random() < (old ? 0.7 : 0.35) ? { Barbe: old ? pick(GREY_HAIR) : pick(HAIR) } : {};
    const hair = { Cheveux_courts: hairC };
    if (old && r < 0.38) return { Robe: pick(JEBBA), Haut_long: pick(JEBBA), Chechia: 0xb01c20, ...beard, ...shoes };           // jebba et chéchia
    if ((old || person === "homme_mur") && r < 0.6) return { Kachabia_haut: pick(KACHABIA), Kachabia_bas: null, Pantalon: pick(CHINO),
      ...(Math.random() < 0.5 ? { Chechia: 0xa8181c } : hair), ...beard, ...shoes };                                              // kachabia de laine
    if (r < 0.62) return { Pantalon: pick(JEANS), Haut_court: pick(TSHIRT), ...hair, ...beard, Chaussures: pick([0xf0f0f0, 0x161616, 0xf0f0f0, 0x2a2a2a]) };
    if (r < 0.75 && !old) { const t = pick(TRACK); return { Pantalon: t, Blouson: t, ...hair, ...beard, Chaussures: 0xf0f0f0 }; }   // survêtement
    if (r < 0.88) return { Pantalon: pick(Math.random() < 0.5 ? JEANS : CHINO), Blouson: pick(JACKET), ...hair, ...beard, ...shoes };
    return { Pantalon: pick(CHINO), Haut_long: pick(SHIRT), ...hair, ...beard, ...shoes };
  }
  const hijabP = person === "femme_jeune" || person === "femme_mince" ? 0.55 : 0.8;
  if (old && r < 0.4) return { Sefsari: pick([0xf1ebdc, 0xe8dfcc, 0xf4f1ea]), Robe: pick([0xe9e1d0, 0xd8cfbd]), Haut_long: 0xe9e1d0, ...shoes };   // sefsari
  const veil = Math.random() < hijabP ? { Hijab: pick(HIJAB) } : { Cheveux_longs: hairC };
  if (r < 0.45) return { Robe: pick(LONGDRESS), Haut_long: pick(WOMEN_TOP), ...veil, ...shoes };          // tunique et jupe ou robe longue
  if (r < 0.8) return { Pantalon: pick(JEANS), Haut_long: pick(WOMEN_TOP), ...veil, ...shoes };
  return { Pantalon: pick(Math.random() < 0.5 ? JEANS : CHINO), Blouson: pick(JACKET), ...veil, ...shoes };
}

export async function initLife(heroGltf) {
  // voitures qui roulent : un jeu d'instances par modèle
  const N = 24;
  for (const k of ["car_citadine", "car_berline", "car_suv", "car_pickup", "car_utilitaire", "car_louage", "car"]) {
    if (!M[k]) continue;
    traffic.ims[k] = M[k].hi.map(({ geo, role }) => {
      const im = new THREE.InstancedMesh(geo, material(role), N);
      im.count = 0; im.frustumCulled = false; im.castShadow = true; im.name = role;
      if (role === "Carrosserie") im.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(N * 3), 3);
      scene.add(im); return { im, role };
    });
  }
  if (heroGltf) { traffic.heroModel = heroGltf.scene; traffic.heroClips = heroGltf.animations; }
  // passants MakeHuman (tools/make_people.py) ; sinon le modèle du héros, teinté
  try {
    const L = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
    const idx = await (await fetch("assets/people/index.json")).json();
    traffic.people = (await Promise.all(idx.personnes.map(async n => {
      try { const g = await L.loadAsync(`assets/people/${n}.glb`); return { name: n, scene: g.scene, clips: g.animations }; } catch (e) { return null; }
    }))).filter(Boolean);
  } catch (e) { console.warn("passants : modèles absents, on garde le personnage KayKit", e); }
}

export function setLanes(tiles) {
  traffic.lanes = [];
  for (const t of tiles) for (const [w, pts] of (t.data && t.data.voies) || []) if (pts.length > 1) {
    let L = 0; const acc = [0];
    for (let i = 1; i < pts.length; i++) { L += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); acc.push(L); }
    traffic.lanes.push({ w, pts, acc, L });
  }
}

function at(lane, s, off) {
  s = Math.max(0, Math.min(lane.L - 1e-3, s));
  let i = 1; while (i < lane.acc.length - 1 && lane.acc[i] < s) i++;
  const a = lane.pts[i - 1], b = lane.pts[i], segL = (lane.acc[i] - lane.acc[i - 1]) || 1, t = (s - lane.acc[i - 1]) / segL;
  const dx = (b[0] - a[0]) / segL, dy = (b[1] - a[1]) / segL;
  return { x: a[0] + (b[0] - a[0]) * t + dy * off, y: a[1] + (b[1] - a[1]) * t - dx * off, ang: Math.atan2(dy, dx) };
}

function spawn(px, py, minD, maxD) {
  const near = traffic.lanes.filter(l => { const p = l.pts[Math.floor(l.pts.length / 2)]; const d = Math.hypot(p[0] - px, p[1] - py); return d < maxD; });
  if (!near.length) return null;
  const lane = near[Math.floor(Math.random() * near.length)];
  const s = Math.random() * lane.L, p = at(lane, s, 0);
  if (Math.hypot(p.x - px, p.y - py) < minD) return null;
  return { lane, s, dir: Math.random() < 0.5 ? 1 : -1 };
}

// un passant : clone du corps, tenue tirée au sort, couleurs, teint
function makeWalker() {
  if (traffic.people.length) {
    const wts = { homme_jeune: 3, homme_sportif: 1.5, homme_mur: 2.5, homme_age: 1.6, ado: 1.5, femme_jeune: 2.5, femme_mure: 2.2, femme_agee: 1.4, femme_mince: 1.5 };
    let t = traffic.people.reduce((s, p) => s + (wts[p.name] || 1), 0) * Math.random(), P = traffic.people[0];
    for (const p of traffic.people) { t -= wts[p.name] || 1; if (t <= 0) { P = p; break; } }
    const obj = SkeletonUtils.clone(P.scene);
    const out = outfit(P.name), hidden = new Set();
    for (const k of Object.keys(out)) for (const z of COVER[k] || []) hidden.add("Peau_" + z);
    if (out.Kachabia_haut !== undefined) out.Kachabia_bas = out.Kachabia_haut;
    const sk = pickW(SKIN), skin = new THREE.Color().setRGB(sk[0], sk[1], sk[2], THREE.SRGBColorSpace);
    obj.traverse(o => {
      if (!o.isMesh) return;
      const n = o.material.name;
      o.frustumCulled = false; o.castShadow = true;
      if (n.startsWith("Peau")) { o.visible = !hidden.has(n); o.material = o.material.clone(); o.material.color.copy(skin); o.material.roughness = 0.55; return; }
      if (n.startsWith("Yeux")) return;
      if (out[n] === undefined || out[n] === null && n !== "Kachabia_bas") { o.visible = false; return; }
      o.material = o.material.clone();
      o.material.color.setHex(out[n]).convertSRGBToLinear();
      o.material.roughness = n === "Chaussures" ? 0.45 : n.startsWith("Blouson") && Math.random() < 0.4 ? 0.35 : 0.88;
      o.material.vertexColors = false;
    });
    const mixer = new THREE.AnimationMixer(obj);
    const walk = mixer.clipAction(P.clips.find(c => c.name === "Walk") || P.clips[0]);
    const idle = mixer.clipAction(P.clips.find(c => c.name === "Idle") || P.clips[0]);
    return { obj, mixer, walk, idle, stride: 1.35, old: P.name.endsWith("age") || P.name.endsWith("agee") };
  }
  if (!traffic.heroModel) return null;
  const obj = SkeletonUtils.clone(traffic.heroModel);
  const tint = new THREE.Color().setHSL(Math.random(), 0.45, 0.5);
  obj.traverse(o => { if (o.isMesh) { o.material = o.material.clone(); o.material.color.lerp(tint, 0.55); o.castShadow = true; } });
  const mixer = new THREE.AnimationMixer(obj);
  const clip = traffic.heroClips.find(c => c.name === "Walking_A") || traffic.heroClips[0];
  const walk = mixer.clipAction(clip);
  return { obj, mixer, walk, idle: null, stride: 1.3, hero: true };
}

const m4b = new THREE.Matrix4(), qb = new THREE.Quaternion(), upb = new THREE.Vector3(0, 1, 0), one = new THREE.Vector3(1, 1, 1);
export function updateLife(dt, px, py) {
  const nCars = [0, 24, 48][quality], nWalk = [0, 12, 26][quality];
  if (!traffic.lanes.length) return;
  // voitures qui roulent, côté droit de la chaussée
  if (Object.keys(traffic.ims).length) {
    while (traffic.cars.length < nCars) {
      const sp = spawn(px, py, 40, 260); if (!sp) break;
      sp.v = 7 + Math.random() * 7; const ci = Math.floor(Math.random() * CAR_COLS.length);
      sp.model = carModel(Math.floor(Math.random() * 1e6), CAR_COLS[ci]);
      if (!traffic.ims[sp.model]) sp.model = Object.keys(traffic.ims)[0];
      sp.col = carColor(sp.model, ci);
      traffic.cars.push(sp);
    }
    traffic.cars.length = Math.min(traffic.cars.length, nCars);
    const cnt = {};
    traffic.cars = traffic.cars.filter(c => {
      c.s += c.v * dt * c.dir;
      if (c.s < 0 || c.s > c.lane.L) return false;
      const p = at(c.lane, c.s, c.dir * Math.min(c.lane.w / 4, 1.8));
      if (Math.hypot(p.x - px, p.y - py) > 320) return false;
      const ang = c.dir > 0 ? p.ang : p.ang + Math.PI;
      m4b.compose(new THREE.Vector3(p.x, groundH(p.x, p.y), -p.y), qb.setFromAxisAngle(upb, ang), one);
      const set = traffic.ims[c.model], n = cnt[c.model] || 0;
      for (const { im, role } of set) {
        if (role === "Taxi") { if (c.col === TAXI) { const k = cnt[c.model + "T"] || 0; im.setMatrixAt(k, m4b); cnt[c.model + "T"] = k + 1; } continue; }
        im.setMatrixAt(n, m4b);
        if (role === "Carrosserie") im.setColorAt(n, tmpC.setHex(c.col));
      }
      cnt[c.model] = n + 1;
      return true;
    });
    for (const [k, set] of Object.entries(traffic.ims)) for (const { im, role } of set) {
      im.count = role === "Taxi" ? (cnt[k + "T"] || 0) : (cnt[k] || 0);
      im.instanceMatrix.needsUpdate = true; if (im.instanceColor) im.instanceColor.needsUpdate = true;
    }
  }

  // passants sur les trottoirs (certains s'arrêtent un moment : discussion, vitrine, attente)
  while (traffic.walkers.length < nWalk) {
    const sp = spawn(px, py, 15, 120); if (!sp) break;
    const w = makeWalker(); if (!w) break;
    scene.add(w.obj);
    w.walk.play(); w.walk.time = Math.random() * w.walk.getClip().duration;
    Object.assign(sp, w, { v: (w.old ? 0.85 : 1.1) + Math.random() * 0.45, side: Math.random() < 0.5 ? 1 : -1, pause: 0, next: 8 + Math.random() * 25 });
    traffic.walkers.push(sp);
  }
  traffic.walkers = traffic.walkers.filter((w, i) => {
    if (w.idle) {                                  // petites pauses
      w.next -= dt;
      if (w.pause <= 0 && w.next <= 0) { w.pause = 3 + Math.random() * 7; w.walk.fadeOut(0.4); w.idle.reset().fadeIn(0.4).play(); }
      if (w.pause > 0) { w.pause -= dt; if (w.pause <= 0) { w.next = 10 + Math.random() * 30; w.idle.fadeOut(0.4); w.walk.reset().fadeIn(0.4).play(); } }
    }
    const moving = !(w.pause > 0);
    if (moving) w.s += w.v * dt * w.dir;
    w.walk.timeScale = w.v / w.stride;
    const p = at(w.lane, w.s, w.side * (w.lane.w / 2 + 1.5));
    if (i >= nWalk || w.s < 0 || w.s > w.lane.L || Math.hypot(p.x - px, p.y - py) > 160) {
      scene.remove(w.obj); w.mixer.stopAllAction(); w.obj.traverse(o => { if (o.isMesh) o.material.dispose(); }); return false;
    }
    w.obj.position.set(p.x, groundH(p.x, p.y) + (w.hero ? 0.12 : 0.02), -p.y);
    w.obj.rotation.y = (w.dir > 0 ? p.ang : p.ang + Math.PI) + Math.PI / 2;
    w.mixer.update(dt);
    return true;
  });
}
