// Nabeul City — objets répétés (arbres, voitures garées, lampadaires) affichés par instanciation, avec deux niveaux
// de détail ; circulation (voitures qui roulent) et passants sur les trottoirs.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import * as SkeletonUtils from "three/addons/utils/SkeletonUtils.js";
import { U } from "./materials.js";

const KINDS = ["palm", "ficus", "tree", "bush", "araucaria", "car", "lamp2"];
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
  if (role === "Carrosserie") m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.32, metalness: 0.35, envMapIntensity: 1.0 });
  else if (role === "Lampe") m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.4, emissive: 0xffd49a, emissiveIntensity: 0 });
  else if (role === "Details") m = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.25, metalness: 0.3, envMapIntensity: 1.0 });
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
  const L = new GLTFLoader();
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
  for (const [kind, list] of Object.entries(objets)) {
    if (!M[kind] || !list.length) continue;
    const mats = list.map(([x, y, z, r, e]) => {
      const s = kind === "car" || kind === "lamp2" ? 1 : e;
      return m4.compose(new THREE.Vector3(x, z, -y), q4.setFromAxisAngle(up, r), new THREE.Vector3(s, s, s)).clone();
    });
    const pos = list.map(([x, y]) => [x, y]);
    const group = { kind, mats, pos, list, sets: {} };
    for (const lod of ["hi", "lo"]) {
      group.sets[lod] = (M[kind][lod] || M[kind].hi).map(({ geo, role }) => {
        if (role === "Taxi" && kind === "car" && !list.some(v => CAR_COLS[v[4]] === TAXI)) return null;
        const im = new THREE.InstancedMesh(geo, material(role), list.length);
        im.count = 0; im.frustumCulled = false; im.name = role;
        im.castShadow = kind !== "car" || lod === "hi"; im.receiveShadow = true;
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
          if (role === "Carrosserie") im.setColorAt(c, tmpC.setHex(CAR_COLS[g.list[i][4]] ?? 0xffffff));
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

export function updatePropMaterials() {
  if (MAT.Lampe) MAT.Lampe.emissiveIntensity = 3.5 * U.uNight.value;
}

// ---------------------------------------------------------------- circulation et passants
const traffic = { cars: [], walkers: [], imBody: null, imDet: null, imTaxi: null, lanes: [], walkerModel: null, clips: null };

export async function initLife(heroGltf) {
  if (!M.car) return;
  const N = 60;
  const body = M.car.hi.find(p => p.role === "Carrosserie"), det = M.car.hi.find(p => p.role === "Details"), taxi = M.car.hi.find(p => p.role === "Taxi");
  traffic.imBody = new THREE.InstancedMesh(body.geo, material("Carrosserie"), N);
  traffic.imBody.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(N * 3), 3);
  traffic.imDet = new THREE.InstancedMesh(det.geo, material("Details"), N);
  traffic.imTaxi = new THREE.InstancedMesh(taxi.geo, material("Taxi"), N);
  for (const im of [traffic.imBody, traffic.imDet, traffic.imTaxi]) { im.count = 0; im.frustumCulled = false; im.castShadow = true; scene.add(im); }
  if (heroGltf) { traffic.walkerModel = heroGltf.scene; traffic.clips = heroGltf.animations; }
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

const m4b = new THREE.Matrix4(), qb = new THREE.Quaternion(), upb = new THREE.Vector3(0, 1, 0), one = new THREE.Vector3(1, 1, 1);
export function updateLife(dt, px, py) {
  const nCars = [0, 24, 48][quality], nWalk = [0, 10, 22][quality];
  if (!traffic.imBody || !traffic.lanes.length) return;
  // voitures qui roulent, côté droit de la chaussée
  while (traffic.cars.length < nCars) {
    const sp = spawn(px, py, 40, 260); if (!sp) break;
    sp.v = 7 + Math.random() * 7; sp.col = CAR_COLS[Math.floor(Math.random() * CAR_COLS.length)];
    traffic.cars.push(sp);
  }
  traffic.cars.length = Math.min(traffic.cars.length, nCars);
  let ct = 0, cb = 0;
  traffic.cars = traffic.cars.filter(c => {
    c.s += c.v * dt * c.dir;
    if (c.s < 0 || c.s > c.lane.L) return false;
    const p = at(c.lane, c.s, c.dir * Math.min(c.lane.w / 4, 1.8));
    if (Math.hypot(p.x - px, p.y - py) > 320) return false;
    const ang = c.dir > 0 ? p.ang : p.ang + Math.PI;
    m4b.compose(new THREE.Vector3(p.x, groundH(p.x, p.y), -p.y), qb.setFromAxisAngle(upb, ang), one);
    traffic.imBody.setMatrixAt(cb, m4b); traffic.imDet.setMatrixAt(cb, m4b);
    traffic.imBody.setColorAt(cb, tmpC.setHex(c.col)); cb++;
    if (c.col === TAXI) traffic.imTaxi.setMatrixAt(ct++, m4b);
    return true;
  });
  for (const im of [traffic.imBody, traffic.imDet]) { im.count = cb; im.instanceMatrix.needsUpdate = true; }
  traffic.imBody.instanceColor.needsUpdate = true;
  traffic.imTaxi.count = ct; traffic.imTaxi.instanceMatrix.needsUpdate = true;

  // passants sur les trottoirs
  if (traffic.walkerModel) {
    while (traffic.walkers.length < nWalk) {
      const sp = spawn(px, py, 15, 120); if (!sp) break;
      const obj = SkeletonUtils.clone(traffic.walkerModel);
      const tint = new THREE.Color().setHSL(Math.random(), 0.45, 0.5);
      obj.traverse(o => { if (o.isMesh) { o.material = o.material.clone(); o.material.color.lerp(tint, 0.55); o.castShadow = true; } });
      const mixer = new THREE.AnimationMixer(obj);
      const clip = traffic.clips.find(c => c.name === "Walking_A") || traffic.clips[0];
      const a = mixer.clipAction(clip); a.play(); a.time = Math.random() * clip.duration;
      scene.add(obj);
      Object.assign(sp, { obj, mixer, v: 1.1 + Math.random() * 0.5, side: Math.random() < 0.5 ? 1 : -1 });
      traffic.walkers.push(sp);
    }
    traffic.walkers = traffic.walkers.filter((w, i) => {
      w.s += w.v * dt * w.dir;
      const p = at(w.lane, w.s, w.side * (w.lane.w / 2 + 1.5));
      if (i >= nWalk || w.s < 0 || w.s > w.lane.L || Math.hypot(p.x - px, p.y - py) > 160) {
        scene.remove(w.obj); w.mixer.stopAllAction(); w.obj.traverse(o => { if (o.isMesh) o.material.dispose(); }); return false;
      }
      w.obj.position.set(p.x, groundH(p.x, p.y) + 0.12, -p.y);
      w.obj.rotation.y = (w.dir > 0 ? p.ang : p.ang + Math.PI) + Math.PI / 2;
      w.mixer.update(dt);
      return true;
    });
  }
}
