// Nabeul City — explorateur jouable : charge les tuiles du monde autour du joueur.
// Monde : web/world/<zone>/ (produit par pipeline/build.py). Choix de la zone : index.html?monde=nabeul
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const $ = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
const ZONES = params.get("monde") ? [params.get("monde")] : ["nabeul_city", "nabeul", "hammamet"];
const LOAD_R = 700, DROP_R = 1100, CELL = 20;

// ---------- monde ----------
let world = null, base = "";
for (const z of ZONES) {
  try { const r = await fetch(`world/${z}/world.json`); if (r.ok) { world = await r.json(); base = `world/${z}/`; break; } } catch (e) {}
}
if (!world) {
  $("lmsg").textContent = "Aucun monde trouvé. Lance d'abord : python pipeline/collect.py puis python pipeline/build.py";
  throw new Error("monde introuvable");
}
const S = world.taille_tuile_m, TILESET = new Map(world.tuiles.map(t => [t.id, t]));
$("sub").textContent = `${world.label} · ${world.stats.batiments.toLocaleString("fr")} bâtiments réels · ${world.stats.lieux.toLocaleString("fr")} lieux`;
for (const [k, p] of Object.entries(world.points_de_depart)) {
  if (!TILESET.has(`t_${Math.floor(p.x / S)}_${Math.floor(p.y / S)}`)) continue;  // zone pas (encore) construite
  const o = document.createElement("option"); o.value = k; o.textContent = (k === "heros" ? "★ " : "") + p.label; $("tp").append(o);
}

// ---------- rendu ----------
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.15;
$("stage").appendChild(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x9fc9e8);
scene.fog = new THREE.Fog(0xbcdcf0, 200, 750);
const camera = new THREE.PerspectiveCamera(60, 1, 0.1, 3000);
scene.add(new THREE.HemisphereLight(0xeef7ff, 0xd8c49c, 1.25));
const sun = new THREE.DirectionalLight(0xfff1d6, 1.9);
sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -80, right: 80, top: 80, bottom: -80, near: 1, far: 400 });
sun.shadow.bias = -0.0005;
scene.add(sun, sun.target);
const sea = new THREE.Mesh(new THREE.PlaneGeometry(60000, 60000), new THREE.MeshStandardMaterial({ color: 0x2878aa, roughness: 0.35 }));
sea.rotation.x = -Math.PI / 2; sea.position.y = -0.7; scene.add(sea);

// ---------- héros ----------
const hero = new THREE.Group();
const mat = c => new THREE.MeshStandardMaterial({ color: c, roughness: .8 });
const body = new THREE.Mesh(new THREE.CapsuleGeometry(0.28, 0.6, 4, 10), mat(0xc0392b)); body.position.y = 1.05;
const head = new THREE.Mesh(new THREE.SphereGeometry(0.2, 16, 12), mat(0xc98d5e)); head.position.y = 1.62;
const cap = new THREE.Mesh(new THREE.CylinderGeometry(0.21, 0.21, 0.1, 16), mat(0x1f5ea8)); cap.position.y = 1.76;
const legL = new THREE.Mesh(new THREE.CapsuleGeometry(0.1, 0.45, 4, 8), mat(0x24476e)); legL.position.set(-0.12, 0.38, 0);
const legR = legL.clone(); legR.position.x = 0.12;
const nose = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.08, 0.1), mat(0xb07a50)); nose.position.set(0, 1.62, 0.2);
[body, head, cap, legL, legR, nose].forEach(m => { m.castShadow = true; hero.add(m); });
scene.add(hero);

// ---------- tuiles ----------
const loader = new GLTFLoader();
const tiles = new Map();   // id -> {state, group, data, grid, ground[]}
let inflight = 0;
const tileOf = (x, y) => `t_${Math.floor(x / S)}_${Math.floor(y / S)}`;

function inside(px, py, poly) {
  let c = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > py) !== (yj > py) && px < (xj - xi) * (py - yi) / (yj - yi) + xi) c = !c;
  }
  return c;
}
async function loadTile(id) {
  const meta = TILESET.get(id);
  if (!meta || tiles.has(id)) return;
  const t = { state: "chargement", ground: [] };
  tiles.set(id, t); inflight++;
  try {
    const [data, gltf] = await Promise.all([
      fetch(`${base}tiles/${id}.json`).then(r => r.json()),
      world.format === "gltf.json" ? fetchGltfJson(`${base}tiles/${id}.gltf.json`) : loader.loadAsync(`${base}tiles/${id}.glb`)]);
    if (!tiles.has(id)) return;
    t.data = data; t.grid = new Map();
    for (const p of data.collisions) {
      let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
      for (const [x, y] of p) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
      for (let i = Math.floor(x0 / CELL); i <= Math.floor(x1 / CELL); i++)
        for (let j = Math.floor(y0 / CELL); j <= Math.floor(y1 / CELL); j++) { const k = i + "," + j; if (!t.grid.has(k)) t.grid.set(k, []); t.grid.get(k).push(p); }
    }
    gltf.scene.traverse(o => {
      if (!o.isMesh) return;
      o.material.roughness = 0.95; o.material.metalness = 0;
      const n = o.name || "";
      if (/^(Batiments|Vegetation|Villas|Murs|Portes)/.test(n)) { o.castShadow = true; o.receiveShadow = true; }
      else { o.receiveShadow = true; t.ground.push(o); }
      if (n === "Piscines") { o.material.roughness = 0.2; }
    });
    t.group = gltf.scene; scene.add(gltf.scene); t.state = "ok";
  } catch (e) { t.state = "erreur"; console.warn("tuile", id, e); }
  finally { inflight--; }
}
function dropTile(id) {
  const t = tiles.get(id); if (!t) return;
  if (t.group) { scene.remove(t.group); t.group.traverse(o => { if (o.isMesh) { o.geometry.dispose(); o.material.dispose(); } }); }
  tiles.delete(id);
}
function stream(px, py, max = 3) {
  const need = [];
  const r = Math.ceil(LOAD_R / S);
  const ci = Math.floor(px / S), cj = Math.floor(py / S);
  for (let i = ci - r; i <= ci + r; i++) for (let j = cj - r; j <= cj + r; j++) {
    const id = `t_${i}_${j}`; if (!TILESET.has(id) || tiles.has(id)) continue;
    const d = Math.hypot(Math.max(i * S - px, 0, px - (i + 1) * S), Math.max(j * S - py, 0, py - (j + 1) * S));
    if (d <= LOAD_R) need.push([d, id]);
  }
  need.sort((a, b) => a[0] - b[0]);
  for (const [, id] of need) { if (inflight >= max) break; loadTile(id); }
  for (const [id, t] of tiles) {
    const m = TILESET.get(id), d = Math.hypot(Math.max(m.i * S - px, 0, px - (m.i + 1) * S), Math.max(m.j * S - py, 0, py - (m.j + 1) * S));
    if (d > DROP_R && t.state !== "chargement") dropTile(id);
  }
}
// Variante pour les hébergeurs qui refusent les .glb : glTF JSON (tampon en base64) reconverti en .glb en mémoire
async function fetchGltfJson(url) {
  const g = await (await fetch(url)).json();
  const raw = atob(g.buffers[0].uri.split(",")[1]), bin = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) bin[i] = raw.charCodeAt(i);
  delete g.buffers[0].uri;
  const js = new TextEncoder().encode(JSON.stringify(g)), jl = Math.ceil(js.length / 4) * 4, bl = Math.ceil(bin.length / 4) * 4;
  const glb = new Uint8Array(28 + jl + bl), dv = new DataView(glb.buffer);
  dv.setUint32(0, 0x46546C67, true); dv.setUint32(4, 2, true); dv.setUint32(8, glb.length, true);
  dv.setUint32(12, jl, true); dv.setUint32(16, 0x4E4F534A, true); glb.fill(0x20, 20, 20 + jl); glb.set(js, 20);
  dv.setUint32(20 + jl, bl, true); dv.setUint32(24 + jl, 0x004E4942, true); glb.set(bin, 28 + jl);
  return loader.parseAsync(glb.buffer, "");
}

// ---------- sol, collisions ----------
function groundH(x, y) {
  const t = tiles.get(tileOf(x, y)); if (!t || !t.data) return 0;
  const d = t.data, n = d.n, fx = Math.min(Math.max((x - d.x0) / d.pas_relief, 0), n - 1.001), fy = Math.min(Math.max((y - d.y0) / d.pas_relief, 0), n - 1.001);
  const i = Math.floor(fx), j = Math.floor(fy), u = fx - i, v = fy - j, h = (a, b) => d.relief_dm[b * n + a] / 10;
  return h(i, j) * (1 - u) * (1 - v) + h(i + 1, j) * u * (1 - v) + h(i, j + 1) * (1 - u) * v + h(i + 1, j + 1) * u * v;
}
function inBuilding(x, y) {
  const ti = Math.floor(x / S), tj = Math.floor(y / S), k = Math.floor(x / CELL) + "," + Math.floor(y / CELL);
  for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) {
    const t = tiles.get(`t_${ti + a}_${tj + b}`); const l = t && t.grid && t.grid.get(k);
    if (l) for (const p of l) if (inside(x, y, p)) return true;
  }
  return false;
}
const ray = new THREE.Raycaster(), down = new THREE.Vector3(0, -1, 0);
function onLand(x, y) {   // la mer n'est couverte par aucune tuile : pas de sol touché = mer (ou tuile pas encore chargée)
  const t = tiles.get(tileOf(x, y)); if (!t || t.state !== "ok") return false;
  ray.set(new THREE.Vector3(x, 200, -y), down); ray.far = 400;
  return ray.intersectObjects(t.ground, false).length > 0;
}
function blocked(x, y) {
  const e = world.emprise;
  if (x < e[0] + 2 || x > e[2] - 2 || y < e[1] + 2 || y > e[3] - 2) return true;
  for (const [dx, dy] of [[0, 0], [.35, 0], [-.35, 0], [0, .35], [0, -.35]]) if (inBuilding(x + dx, y + dy)) return true;
  return !onLand(x, y);
}

// ---------- lieux ----------
const pgrid = new Map(); const PC = 100;
for (const p of world.lieux) { const k = Math.floor(p.x / PC) + "," + Math.floor(p.y / PC); if (!pgrid.has(k)) pgrid.set(k, []); pgrid.get(k).push(p); }
function nearest(x, y) {
  let best = null, bd = 45;
  for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) for (const p of pgrid.get((Math.floor(x / PC) + a) + "," + (Math.floor(y / PC) + b)) || []) {
    const d = Math.hypot(p.x - x, p.y - y); if (d < bd) { bd = d; best = p; }
  }
  return best && { p: best, d: bd };
}

// ---------- mini-carte ----------
const mini = $("mini"), mctx = mini.getContext("2d"), mimg = new Image();
mimg.src = base + world.minimap.fichier;
let mzoom = 600;
function drawMini() {
  const W = mini.width, e = world.minimap.emprise, iw = mimg.naturalWidth, ih = mimg.naturalHeight;
  mctx.fillStyle = "#2878aa"; mctx.fillRect(0, 0, W, W);
  if (iw) {
    const sx = iw / (e[2] - e[0]), sy = ih / (e[3] - e[1]);
    mctx.drawImage(mimg, (pos.x - mzoom - e[0]) * sx, (e[3] - pos.y - mzoom) * sy, 2 * mzoom * sx, 2 * mzoom * sy, 0, 0, W, W);
  }
  mctx.save(); mctx.translate(W / 2, W / 2); mctx.rotate(-heading + Math.PI);
  mctx.fillStyle = "#1f5ea8"; mctx.strokeStyle = "#fff"; mctx.lineWidth = 3;
  mctx.beginPath(); mctx.moveTo(0, -14); mctx.lineTo(9, 9); mctx.lineTo(0, 4); mctx.lineTo(-9, 9); mctx.closePath(); mctx.stroke(); mctx.fill();
  mctx.restore();
}

// ---------- contrôles ----------
const pos = new THREE.Vector2(), keys = new Set();
let yaw = 2.4, pitch = 0.42, dist = 9, camD = 9, heading = 0, walkT = 0, explore = false;
function teleport(k) {
  const p = world.points_de_depart[k]; pos.set(p.x, p.y);
  for (const [id] of tiles) dropTile(id);
}
$("tp").addEventListener("change", e => { teleport(e.target.value); e.target.blur(); });
addEventListener("keydown", e => {
  if (e.target.tagName === "SELECT") return;
  keys.add(e.code);
  if (e.code === "KeyR") teleport($("tp").value);
  if (e.code === "KeyV") explore = !explore;
  if (e.code === "KeyM") mzoom = mzoom === 600 ? 2500 : mzoom === 2500 ? 150 : 600;
  if (e.code.startsWith("Arrow")) e.preventDefault();
});
addEventListener("keyup", e => keys.delete(e.code));
addEventListener("blur", () => keys.clear());
const cv = renderer.domElement;
let drag = null, stick = null;
cv.addEventListener("pointerdown", e => {
  cv.setPointerCapture(e.pointerId);
  if (e.pointerType === "touch" && e.clientX < innerWidth / 2) stick = { id: e.pointerId, x: e.clientX, y: e.clientY, dx: 0, dy: 0 };
  else drag = { id: e.pointerId, x: e.clientX, y: e.clientY };
});
cv.addEventListener("pointermove", e => {
  if (stick && e.pointerId === stick.id) { stick.dx = (e.clientX - stick.x) / 50; stick.dy = (e.clientY - stick.y) / 50; }
  else if (drag && e.pointerId === drag.id) {
    yaw -= (e.clientX - drag.x) * 0.006; pitch = Math.min(1.35, Math.max(0.1, pitch + (e.clientY - drag.y) * 0.004));
    drag.x = e.clientX; drag.y = e.clientY;
  }
});
const up = e => { if (stick && e.pointerId === stick.id) stick = null; if (drag && e.pointerId === drag.id) drag = null; };
cv.addEventListener("pointerup", up); cv.addEventListener("pointercancel", up);
cv.addEventListener("wheel", e => { dist = Math.min(120, Math.max(4, dist * (1 + Math.sign(e.deltaY) * 0.1))); e.preventDefault(); }, { passive: false });

// ---------- démarrage : attendre la tuile du héros ----------
teleport("heros");
stream(pos.x, pos.y, 6);
await new Promise(res => {
  const tick = () => {
    const t = tiles.get(tileOf(pos.x, pos.y)), n = [...tiles.values()].filter(t => t.state === "ok").length;
    $("bar").firstElementChild.style.width = Math.min(100, n / 9 * 100) + "%";
    $("pct").textContent = `${n} tuile(s) chargée(s)`;
    if (t && t.state !== "chargement" && n >= Math.min(4, TILESET.size)) res(); else setTimeout(tick, 150);
  };
  tick();
});
$("load").style.opacity = 0; setTimeout(() => $("load").remove(), 650);

// ---------- boucle ----------
function resize() { renderer.setSize(innerWidth, innerHeight, false); camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); }
addEventListener("resize", resize); resize();
let last = performance.now(), slow = 0, near = 0;
function loop(t) {
  const dt = Math.min(0.05, (t - last) / 1000); last = t;
  let f = 0, s = 0;
  if (keys.has("KeyW") || keys.has("KeyZ") || keys.has("ArrowUp")) f += 1;
  if (keys.has("KeyS") || keys.has("ArrowDown")) f -= 1;
  if (keys.has("KeyA") || keys.has("KeyQ") || keys.has("ArrowLeft")) s -= 1;
  if (keys.has("KeyD") || keys.has("ArrowRight")) s += 1;
  if (stick) { f -= Math.max(-1, Math.min(1, stick.dy)); s += Math.max(-1, Math.min(1, stick.dx)); }
  const moving = Math.hypot(f, s) > 0.1;
  if (moving) {
    const speed = (explore ? 28 : keys.has("ShiftLeft") || keys.has("ShiftRight") ? 9 : 4.2) * dt;
    const fx = -Math.sin(yaw), fy = Math.cos(yaw), rx = Math.cos(yaw), ry = Math.sin(yaw);
    let mx = fx * f + rx * s, my = fy * f + ry * s; const L = Math.hypot(mx, my); mx /= L; my /= L;
    const nx = pos.x + mx * speed, ny = pos.y + my * speed;
    if (!blocked(nx, ny)) pos.set(nx, ny); else if (!blocked(nx, pos.y)) pos.x = nx; else if (!blocked(pos.x, ny)) pos.y = ny;
    const target = Math.atan2(mx, -my); let d = target - heading; d = Math.atan2(Math.sin(d), Math.cos(d)); heading += d * Math.min(1, dt * 12);
    walkT += speed * 1.6;
  }
  const sw = moving ? Math.sin(walkT) * 0.5 : 0;
  legL.rotation.x = sw; legR.rotation.x = -sw; body.position.y = 1.05 + (moving ? Math.abs(Math.cos(walkT)) * 0.05 : 0);
  const gz = groundH(pos.x, pos.y);
  hero.position.set(pos.x, gz + 0.3, -pos.y); hero.rotation.y = heading;
  let dd = dist;
  for (let k = 1; k <= 24; k++) {
    const tt = k / 24; if (1.6 + Math.sin(pitch) * dist * tt > 16) break;
    if (inBuilding(pos.x + Math.sin(yaw) * Math.cos(pitch) * dist * tt, pos.y - Math.cos(yaw) * Math.cos(pitch) * dist * tt)) { dd = Math.max(2.2, dist * (k - 1) / 24 - 0.4); break; }
  }
  camD += (dd - camD) * Math.min(1, dt * (dd < camD ? 20 : 4));
  const cx = pos.x + Math.sin(yaw) * Math.cos(pitch) * camD, cy = pos.y - Math.cos(yaw) * Math.cos(pitch) * camD;
  camera.position.set(cx, Math.max(gz, groundH(cx, cy)) + 1.6 + Math.sin(pitch) * camD + (dist - camD) * 0.12, -cy);
  camera.lookAt(pos.x, gz + 1.5, -pos.y);
  sun.position.set(pos.x + 60, gz + 130, -pos.y + 40); sun.target.position.set(pos.x, gz, -pos.y);
  if ((slow += dt) > 0.3) {
    slow = 0; stream(pos.x, pos.y);
    const n = nearest(pos.x, pos.y), el = $("near");
    if (n) { el.style.display = "block"; el.textContent = ""; const b = document.createElement("b"); b.textContent = n.p.type_fr || "Lieu"; el.append("À proximité · ", b, " " + n.p.nom + " · " + Math.round(n.d) + " m"); }
    else el.style.display = "none";
    const ok = [...tiles.values()].filter(t => t.state === "ok").length;
    $("status").textContent = `${explore ? "Mode exploration · " : ""}x ${Math.round(pos.x)} · y ${Math.round(pos.y)} · alt. ${gz.toFixed(1)} m · ${ok} tuiles`;
  }
  drawMini();
  renderer.render(scene, camera);
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
