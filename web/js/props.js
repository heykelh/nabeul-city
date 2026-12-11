// Nabeul City — objets répétés (arbres, voitures garées, lampadaires) affichés par instanciation, avec deux niveaux
// de détail ; circulation (voitures qui roulent) et passants sur les trottoirs.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { say, horn, thud } from "./audio.js";
import { BAVARDAGE, INSULTES, KLAXON, MARCHANDS } from "./repliques.js";
import { MeshoptDecoder } from "three/addons/libs/meshopt_decoder.module.js";
import * as SkeletonUtils from "three/addons/utils/SkeletonUtils.js";
import { U } from "./materials.js";

const KINDS = ["eucalyptus", "palm", "washingtonia", "phoenix", "ficus", "tree", "bush", "araucaria", "car", "lamp2", "olive", "cypress", "pylone", "panneau",
  "car_citadine", "car_berline", "car_suv", "car_pickup", "car_utilitaire", "car_louage", "car_r4", "car_camion", "car_bus",
  "balcon_fer", "balcon_blanc", "grille_fer", "grille_simple", "garde_corps"];
// couleurs du fer forgé (même ordre que FER_POIDS dans build.py) : noir, vert sombre, blanc, bleu, brun, gris
const FER = [0x1e1f22, 0x1f4634, 0xebe9e3, 0x2a5c9e, 0x4f3828, 0x6e6f74];
const FACADE_KINDS = new Set(["balcon_fer", "balcon_blanc", "grille_fer", "grille_simple", "garde_corps"]);
// parc automobile observé à Nabeul : beaucoup de petites citadines et de taxis jaunes, berlines, SUV coréens,
// pick-up Isuzu blancs, utilitaires, louages blancs à bande rouge
const CAR_MODELS = [["car_citadine", 0.32], ["car_berline", 0.23], ["car_suv", 0.12], ["car_utilitaire", 0.1], ["car_pickup", 0.1], ["car_louage", 0.06],
  ["car_r4", 0.04], ["car_camion", 0.03]];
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
  else if (role === "Fer") m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.5, metalness: 0.55, envMapIntensity: 0.8 });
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
      const s = kind.startsWith("car") || FACADE_KINDS.has(kind) || ["lamp2", "pylone", "panneau"].includes(kind) ? 1 : e;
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
        if (role === "Carrosserie" || role === "Fer") im.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(list.length * 3), 3);
        if (FACADE_KINDS.has(kind)) im.castShadow = lod === "hi";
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
      if (g.hidden && g.hidden.has(i)) continue;            // voiture prise par le joueur
      const d = Math.hypot(g.pos[i][0] - px, g.pos[i][1] - py);
      if (d > far || (FACADE_KINDS.has(g.kind) && d > (quality === 2 ? 260 : 170))) continue;   // ferronnerie : seulement assez près
      const lod = d < (FACADE_KINDS.has(g.kind) ? Math.min(near, 60) : near) ? "hi" : "lo";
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
          else if (role === "Fer") im.setColorAt(c, tmpC.setHex(FER[g.list[i][4]] ?? FER[0]));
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
  const o = outfit0(person);
  const man = person.startsWith("homme") || person === "ado" || person.startsWith("vieil_homme");
  const old = person.endsWith("age") || person.endsWith("agee") || person.startsWith("vieil");
  // accessoires : casquette, lunettes de soleil, chapeau de paille des anciens, sac
  if (man && !old && !o.Chechia && !o.Hijab && Math.random() < 0.3) { o.Casquette = pick([0x1d2a4a, 0xf2f2f0, 0x111114, 0xb3202a, 0x2f5d3a]); }
  if (man && old && !o.Chechia && Math.random() < 0.22) o.Mdhalla = 0xd6ba80;
  if (!old && Math.random() < 0.22) o.Lunettes = 0x101012;
  if (!man && Math.random() < 0.5) o.Sac = pick([0x5a3424, 0x1a1a1e, 0xb08a5a, 0x7a2030, 0xd8cfc0]);
  for (const k of Object.keys(o)) if (o[k] === undefined) delete o[k];
  return o;
}
function outfit0(person) {
  const r = Math.random(), man = person.startsWith("homme") || person === "ado" || person.startsWith("vieil_homme"), old = person.endsWith("age") || person.endsWith("agee") || person.startsWith("vieil");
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
  const hijabP = person === "femme_jeune" || person === "femme_mince" || person === "jeune_femme_sportive" ? 0.5 : 0.8;
  if (old && r < 0.4) return { Sefsari: pick([0xf1ebdc, 0xe8dfcc, 0xf4f1ea]), Robe: pick([0xe9e1d0, 0xd8cfbd]), Haut_long: 0xe9e1d0, ...shoes };   // sefsari
  const veil = Math.random() < hijabP ? { Hijab: pick(HIJAB) } : { Cheveux_longs: hairC };
  if (r < 0.45) return { Robe: pick(LONGDRESS), Haut_long: pick(WOMEN_TOP), ...veil, ...shoes };          // tunique et jupe ou robe longue
  if (r < 0.8) return { Pantalon: pick(JEANS), Haut_long: pick(WOMEN_TOP), ...veil, ...shoes };
  return { Pantalon: pick(Math.random() < 0.5 ? JEANS : CHINO), Blouson: pick(JACKET), ...veil, ...shoes };
}

export async function initLife(heroGltf) {
  // voitures qui roulent : un jeu d'instances par modèle
  const N = 24;
  for (const k of ["car_citadine", "car_berline", "car_suv", "car_pickup", "car_utilitaire", "car_louage", "car_r4", "car_camion", "car_bus", "car"]) {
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
    const wts = { homme_jeune: 3, homme_sportif: 1.5, homme_mur: 2.5, homme_age: 1.6, ado: 1.5, femme_jeune: 2.5, femme_mure: 2.2, femme_agee: 1.4, femme_mince: 1.5,
      homme_grand: 1.5, homme_rond: 1.8, vieil_homme_mince: 1.2, femme_ronde: 1.8, jeune_femme_sportive: 1.2 };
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
    return { obj, mixer, walk, idle, stride: 1.35, old: P.name.endsWith("age") || P.name.endsWith("agee") || P.name.startsWith("vieil") };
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

// ---------------------------------------------------------------- ce que le reste du jeu peut demander
export function propModel(kind) { return M[kind]; }
export function propMaterial(role) { return material(role); }
export { CAR_COLS, carColor, carModel };
let blockedFn = () => false;
export function setBlocked(fn) { blockedFn = fn; }
const player = { x: 0, y: 0, vx: 0, vy: 0, ang: 0, driving: false, speed: 0 };
export function setPlayer(p) { Object.assign(player, p); }
export function trafficCars() { return traffic.cars; }
export function walkersList() { return traffic.walkers; }
export function lanesList() { return traffic.lanes; }

// prendre la voiture la plus proche (garée ou en circulation) : renvoie son modèle, sa couleur et sa position
export function takeNearestCar(px, py, maxD, tiles) {
  let best = null, bd = maxD;
  for (const c of traffic.cars) if (c.px != null) { const d = Math.hypot(c.px - px, c.py - py); if (d < bd) { bd = d; best = { src: "trafic", c }; } }
  for (const t of tiles) for (const g of t.props || []) {
    if (!g.kind.startsWith("car")) continue;
    for (let i = 0; i < g.list.length; i++) {
      if (g.hidden && g.hidden.has(i)) continue;
      const v = g.list[i], d = Math.hypot(v[0] - px, v[1] - py);
      if (d < bd) { bd = d; best = { src: "garee", g, i, v }; }
    }
  }
  if (!best) return null;
  if (best.src === "trafic") {
    traffic.cars.splice(traffic.cars.indexOf(best.c), 1);
    return { kind: best.c.model, color: best.c.col, x: best.c.px, y: best.c.py, ang: best.c.ang };
  }
  (best.g.hidden ||= new Set()).add(best.i);
  const v = best.v;
  return { kind: best.g.kind, color: carColor(best.g.kind, v[4]), x: v[0], y: v[1], ang: v[3] };
}

// un véhicule fonce sur les passants : ils tombent (et se relèvent en râlant), ou sautent de côté
export function hitWalkers(x, y, ang, speed, radius = 1.9, ko = true) {
  let n = 0;
  const fx = Math.cos(ang), fy = Math.sin(ang);
  for (const w of traffic.walkers) {
    if (!w.obj || w.ko) continue;
    const px = w.obj.position.x, py = -w.obj.position.z;
    const dx = px - x, dy = py - y, d = Math.hypot(dx, dy);
    if (ko && d < radius && Math.abs(speed) > 1.5) {
      w.ko = { t: 0, vx: fx * speed * 0.8 + dx / (d || 1) * 2, vy: fy * speed * 0.8 + dy / (d || 1) * 2, tilt: 0, dur: 4 + Math.random() * 4, x: px, y: py };
      w.mixer.stopAllAction(); n++; thud(px, py);
    } else if (d < 9 && Math.abs(speed) > (ko ? 6 : 2) && (dx * fx + dy * fy) > 0 && !w.esquive) {
      w.esquive = 1.2; w.side = Math.sign(dx * -fy + dy * fx) || 1;     // saute sur le côté
      if (ko && Math.random() < 0.5) say(pick(INSULTES), px, py);
    }
  }
  return n;
}

const m4b = new THREE.Matrix4(), qb = new THREE.Quaternion(), upb = new THREE.Vector3(0, 1, 0), one = new THREE.Vector3(1, 1, 1);
export function updateLife(dt, px, py) {
  const nCars = [0, 26, 50][quality], nWalk = [0, 14, 28][quality];
  if (!traffic.lanes.length) return;
  // voitures qui roulent, côté droit de la chaussée ; elles freinent devant le joueur et klaxonnent
  if (Object.keys(traffic.ims).length) {
    while (traffic.cars.length < nCars) {
      const sp = spawn(px, py, 40, 260); if (!sp) break;
      sp.vmax = 8 + Math.random() * 7; sp.v = sp.vmax; const ci = Math.floor(Math.random() * CAR_COLS.length);
      sp.model = sp.lane.w >= 10 && Math.random() < 0.06 ? "car_bus" : carModel(Math.floor(Math.random() * 1e6), CAR_COLS[ci]);
      if (!traffic.ims[sp.model]) sp.model = Object.keys(traffic.ims)[0];
      sp.col = sp.model === "car_bus" ? 0xf4f4f2 : carColor(sp.model, ci);
      sp.stop = 0;
      traffic.cars.push(sp);
    }
    traffic.cars.length = Math.min(traffic.cars.length, nCars);
    const cnt = {};
    traffic.cars = traffic.cars.filter(c => {
      // obstacle devant (le joueur à pied ou en voiture) : on freine
      if (c.px != null) {
        const fx = Math.cos(c.ang), fy = Math.sin(c.ang);
        const dx = player.x - c.px, dy = player.y - c.py, ahead = dx * fx + dy * fy, lat = Math.abs(-dx * fy + dy * fx);
        if (ahead > 0 && ahead < 14 && lat < 2.4) {
          c.v = Math.max(0, c.v - 14 * dt);
          if ((c.honk = (c.honk || 0) - dt) < 0) { c.honk = 3 + Math.random() * 4; horn(0.18, Math.random() < 0.5); if (Math.random() < 0.4) say(pick(KLAXON), c.px, c.py); }
        } else if (c.stop > 0) { c.stop -= dt; c.v = 0; }
        else c.v = Math.min(c.vmax, c.v + 4 * dt);
      }
      c.s += c.v * dt * c.dir;
      if (c.s < 0 || c.s > c.lane.L) return false;
      const p = at(c.lane, c.s, c.dir * Math.min(c.lane.w / 4, c.model === "car_bus" ? 2.2 : 1.8));
      if (Math.hypot(p.x - px, p.y - py) > 320) return false;
      const ang = c.dir > 0 ? p.ang : p.ang + Math.PI;
      c.px = p.x; c.py = p.y; c.ang = ang;
      m4b.compose(new THREE.Vector3(p.x, groundH(p.x, p.y), -p.y), qb.setFromAxisAngle(upb, ang), one);
      const set = traffic.ims[c.model], n = cnt[c.model] || 0;
      for (const { im, role } of set) {
        if (role === "Taxi") { if (c.col === TAXI) { const k = cnt[c.model + "T"] || 0; im.setMatrixAt(k, m4b); cnt[c.model + "T"] = k + 1; } continue; }
        im.setMatrixAt(n, m4b);
        if (role === "Carrosserie") im.setColorAt(n, tmpC.setHex(c.col));
      }
      cnt[c.model] = n + 1;
      if (c.v > 3) hitWalkers(p.x, p.y, ang, c.v, 1.6, false);       // les voitures ne renversent pas : les passants s'écartent
      return true;
    });
    for (const [k, set] of Object.entries(traffic.ims)) for (const { im, role } of set) {
      im.count = role === "Taxi" ? (cnt[k + "T"] || 0) : (cnt[k] || 0);
      im.instanceMatrix.needsUpdate = true; if (im.instanceColor) im.instanceColor.needsUpdate = true;
    }
  }

  // passants sur les trottoirs (certains s'arrêtent : discussion, vitrine) ; marchands ambulants avec leur charrette
  while (traffic.walkers.length < nWalk) {
    const sp = spawn(px, py, 15, 120); if (!sp) break;
    const w = makeWalker(); if (!w) break;
    scene.add(w.obj);
    w.walk.play(); w.walk.time = Math.random() * w.walk.getClip().duration;
    Object.assign(sp, w, { v: (w.old ? 0.85 : 1.1) + Math.random() * 0.45, side: Math.random() < 0.5 ? 1 : -1, pause: 0, next: 8 + Math.random() * 25 });
    if (!w.hero && traffic.walkers.filter(x => x.cart).length < [0, 2, 3][quality] && Math.random() < 0.18) addCart(sp);
    traffic.walkers.push(sp);
  }
  traffic.walkers = traffic.walkers.filter((w, i) => {
    let p;
    if (w.ko) {                                    // renversé : il glisse, tombe, reste au sol, puis se relève en râlant
      const k = w.ko; k.t += dt;
      const fr = Math.max(0, 1 - k.t * 1.8);
      k.x += k.vx * dt * fr; k.y += k.vy * dt * fr;
      if (blockedFn(k.x, k.y)) { k.vx = -k.vx * 0.3; k.vy = -k.vy * 0.3; }
      k.tilt = k.t < k.dur ? Math.min(1.5, k.tilt + dt * 6) : Math.max(0, k.tilt - dt * 2.5);
      w.obj.rotation.order = "YXZ"; w.obj.rotation.x = -k.tilt;
      w.obj.position.set(k.x, groundH(k.x, k.y) + 0.05 + (k.t < 0.35 ? Math.sin(k.t / 0.35 * Math.PI) * 0.6 : 0), -k.y);
      if (k.t > k.dur + 0.7) {
        w.ko = null; w.obj.rotation.x = 0; w.walk.reset().play(); w.v = 2.2; w.next = 20;   // il repart vite
        say(pick(INSULTES), k.x, k.y, { force: true });
        // reprend sa marche depuis le point de la rue le plus proche
        let bs = w.s, bd = 1e9;
        for (let s = 0; s < w.lane.L; s += 3) { const q = at(w.lane, s, 0); const d = Math.hypot(q.x - k.x, q.y - k.y); if (d < bd) { bd = d; bs = s; } }
        w.s = bs;
      }
      if (w.cart) updateCart(w, dt, null);
      return true;
    }
    if (w.idle && !w.cart) {                       // petites pauses
      w.next -= dt;
      if (w.pause <= 0 && w.next <= 0) {
        w.pause = 3 + Math.random() * 7; w.walk.fadeOut(0.4); w.idle.reset().fadeIn(0.4).play();
        const d = Math.hypot(w.obj.position.x - player.x, -w.obj.position.z - player.y);
        if (d < 14 && Math.random() < 0.5) say(pick(BAVARDAGE), w.obj.position.x, -w.obj.position.z, { portee: 16 });
      }
      if (w.pause > 0) { w.pause -= dt; if (w.pause <= 0) { w.next = 10 + Math.random() * 30; w.idle.fadeOut(0.4); w.walk.reset().fadeIn(0.4).play(); } }
    }
    const moving = !(w.pause > 0);
    if (moving) w.s += w.v * dt * w.dir;
    if (w.v > 1.6) w.v = Math.max(1.2, w.v - dt * 0.1);
    w.walk.timeScale = w.v / w.stride;
    let off = w.side * (w.lane.w / 2 + 1.5);
    if (w.esquive > 0) { w.esquive -= dt; off = w.side * (w.lane.w / 2 + 3.5); }
    p = at(w.lane, w.s, off);
    for (let k = 0; k < 3 && blockedFn(p.x, p.y); k++) { off *= 0.75; p = at(w.lane, w.s, off); }   // pas dans les murs
    if (i >= nWalk || w.s < 0 || w.s > w.lane.L || Math.hypot(p.x - px, p.y - py) > 160) {
      scene.remove(w.obj); if (w.cart) scene.remove(w.cart.obj); w.mixer.stopAllAction(); w.obj.traverse(o => { if (o.isMesh) o.material.dispose(); }); return false;
    }
    w.obj.position.set(p.x, groundH(p.x, p.y) + (w.hero ? 0.12 : 0.02), -p.y);
    w.obj.rotation.y = (w.dir > 0 ? p.ang : p.ang + Math.PI) + Math.PI / 2;
    w.mixer.update(dt);
    if (w.cart) updateCart(w, dt, p);
    return true;
  });
}

// ---------------------------------------------------------------- marchands ambulants et leur charrette à bras
const CART_GOODS = {
  hendi: [0xd9772b, 0x8fae3a, 0xe8a03a], dellaa: [0x2f6b2a, 0x3d7d35], hdid: [0x8a8d92, 0x5b5e63, 0xa3a6aa],
  glibet: [0xc9a46a, 0x8a5a2b], bambalouni: [0xe0b070, 0xf2d7a0], machmoum: [0xf7f4ea, 0xffffff],
};
function cartMesh(kind) {
  const g = new THREE.Group();
  const wood = new THREE.MeshStandardMaterial({ color: 0x8a6440, roughness: 0.9 });
  const box = new THREE.Mesh(new THREE.BoxGeometry(1.6, 0.35, 0.9), wood); box.position.y = 0.85; g.add(box);
  for (const sx of [-1, 1]) {
    const wheel = new THREE.Mesh(new THREE.CylinderGeometry(0.33, 0.33, 0.06, 14), new THREE.MeshStandardMaterial({ color: 0x2a2a2a }));
    wheel.rotation.x = Math.PI / 2; wheel.position.set(0, 0.33, sx * 0.48); g.add(wheel);
  }
  for (const sz of [-0.38, 0.38]) { const h = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 1.2), wood); h.rotation.z = Math.PI / 2 - 0.2; h.position.set(-1.25, 0.95, sz); g.add(h); }
  const cols = CART_GOODS[kind] || [0xcccccc];
  const big = kind === "dellaa";
  for (let k = 0; k < (big ? 7 : 26); k++) {
    const r = big ? 0.22 : kind === "hdid" ? 0.12 : 0.08;
    const m = new THREE.Mesh(kind === "hdid" ? new THREE.BoxGeometry(r * 2, r, r * 1.5) : new THREE.SphereGeometry(r, 8, 6),
      new THREE.MeshStandardMaterial({ color: cols[k % cols.length], roughness: 0.7 }));
    if (big) m.scale.set(1.3, 1, 1);
    m.position.set((Math.random() - 0.5) * 1.3, 1.05 + Math.random() * (big ? 0.25 : 0.15), (Math.random() - 0.5) * 0.7); g.add(m);
  }
  if (kind !== "hdid") {                          // parasol
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 1.6), wood); pole.position.set(0.6, 1.8, 0); g.add(pole);
    const um = new THREE.Mesh(new THREE.ConeGeometry(0.9, 0.35, 10), new THREE.MeshStandardMaterial({ color: [0xd83a2e, 0x2a6fbd, 0xf2c230][Math.floor(Math.random() * 3)], side: THREE.DoubleSide }));
    um.position.set(0.6, 2.65, 0); g.add(um);
  }
  g.traverse(o => { if (o.isMesh) o.castShadow = true; });
  return g;
}
function addCart(w) {
  const kinds = Object.keys(MARCHANDS), kind = kinds[Math.floor(Math.random() * kinds.length)];
  w.cart = { kind, obj: cartMesh(kind), callT: 2 + Math.random() * 5 };
  w.v = 0.6 + Math.random() * 0.2; w.next = 1e9;
  scene.add(w.cart.obj);
}
function updateCart(w, dt, p) {
  const c = w.cart, o = w.obj;
  const ang = o.rotation.y - Math.PI / 2;            // direction de marche (repère carte)
  const fx = Math.cos(ang), fy = Math.sin(ang);
  const x = o.position.x + fx * 1.5, y = -o.position.z + fy * 1.5;
  c.obj.position.set(x, groundH(x, y), -y);
  c.obj.rotation.y = ang;
  if ((c.callT -= dt) < 0) {
    c.callT = 6 + Math.random() * 6;
    say(pick(MARCHANDS[c.kind]), x, y, { portee: 35, rate: 0.9, pitch: 0.8 });
  }
}
