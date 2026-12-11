// Nabeul City — interface : nom du quartier en entrant (grand titre), nom de la rue en bas, recherche d'adresse
// (touche T) pour s'y rendre, et fiche photo des lieux importants (photos libres de Wikimedia Commons / Mapillary).
const $ = id => document.getElementById(id);
let W = null, go = null, lon0 = 0, lat0 = 0, K = 1;
let adresses = null, photos = [], qActuel = null, rueActuelle = null, ficheActuelle = null, bannerT = null;

export const toXY = (lon, lat) => [(lon - lon0) * 111320 * K, (lat - lat0) * 110574];
export const toLL = (x, y) => [lon0 + x / (111320 * K), lat0 + y / 110574];

// recherche tolérante : minuscules, sans accents, arabe simplifié (alif, ta marbouta, ya)
const norm = s => (s || "").toLowerCase().normalize("NFD").replace(/[̀-ًͯ-ٟ]/g, "")
  .replace(/[أإآ]/g, "ا").replace(/ة/g, "ه").replace(/ى/g, "ي").replace(/[’'`\-_,.]/g, " ").replace(/\s+/g, " ").trim();

function css() {
  const st = document.createElement("style");
  st.textContent = `
#banner{position:fixed;top:18%;left:50%;transform:translateX(-50%);text-align:center;pointer-events:none;opacity:0;transition:opacity .8s;
  color:#fff;text-shadow:0 2px 12px rgba(0,0,0,.6),0 0 2px #000;z-index:5}
#banner b{display:block;font:700 44px/1.1 system-ui,sans-serif;letter-spacing:.5px}
#banner span{font:500 18px system-ui,sans-serif;opacity:.9}
#rue{position:fixed;left:16px;bottom:96px;color:#fff;font:600 17px system-ui,sans-serif;text-shadow:0 2px 6px rgba(0,0,0,.7);pointer-events:none;z-index:4}
#rue small{display:block;font-weight:500;font-size:13px;opacity:.85}
#cherche{margin-top:8px;position:relative}
#cherche input{width:100%;box-sizing:border-box;padding:7px 9px;border:2px solid var(--blue);border-radius:9px;font:14px system-ui,sans-serif}
#sugg{position:absolute;left:0;right:0;top:38px;background:#fff;border:2px solid var(--blue);border-radius:9px;max-height:260px;overflow:auto;display:none;z-index:9}
#sugg div{padding:6px 9px;cursor:pointer;font-size:13px;border-bottom:1px solid #e3ebf5}
#sugg div:hover,#sugg div.on{background:#e8f1fb}
#sugg i{color:#5a6b80;font-style:normal;font-size:11px;margin-left:6px}
#fiche{position:fixed;right:14px;bottom:calc(min(240px,40vw) + 46px);width:260px;display:none;padding:8px}
#fiche img{width:100%;border-radius:8px;display:block}
#fiche b{display:block;margin:6px 0 2px;font-size:14px}
#fiche small{font-size:10px;color:#556}
`;
  document.head.append(st);
}

export async function initHud(world, base, goTo) {
  W = world; go = goTo;
  [lon0, lat0] = world.origine_lon_lat; K = Math.cos(lat0 * Math.PI / 180);
  css();
  document.body.insertAdjacentHTML("beforeend", `<div id="banner"><b></b><span></span></div><div id="rue"></div>
    <div class="card" id="fiche"><img alt=""><b></b><small></small></div>`);
  $("title").insertAdjacentHTML("beforeend", `<div id="cherche"><input id="q" placeholder="Aller à… (adresse, rue, lieu, quartier, GPS) — touche T" autocomplete="off"><div id="sugg"></div></div>`);
  const q = $("q"), sugg = $("sugg");
  let items = [], sel = 0;
  const render = () => {
    sugg.innerHTML = items.map((it, i) => `<div class="${i === sel ? "on" : ""}" data-i="${i}">${it.nom}<i>${it.type}</i></div>`).join("");
    sugg.style.display = items.length ? "block" : "none";
  };
  q.addEventListener("input", async () => { items = await search(q.value); sel = 0; render(); });
  q.addEventListener("keydown", async e => {
    e.stopPropagation();
    if (e.key === "ArrowDown") { sel = Math.min(sel + 1, items.length - 1); render(); e.preventDefault(); }
    else if (e.key === "ArrowUp") { sel = Math.max(sel - 1, 0); render(); e.preventDefault(); }
    else if (e.key === "Escape") { q.blur(); sugg.style.display = "none"; }
    else if (e.key === "Enter") {
      let it = items[sel];
      if (!it) { it = await nominatim(q.value); }
      if (it) { go(it.x, it.y); q.value = it.nom; }
      else q.value = "Introuvable : " + q.value;
      sugg.style.display = "none"; q.blur();
    }
  });
  q.addEventListener("keyup", e => e.stopPropagation());
  sugg.addEventListener("mousedown", e => {
    const i = e.target.closest("div[data-i]")?.dataset.i;
    if (i != null) { const it = items[+i]; go(it.x, it.y); q.value = it.nom; sugg.style.display = "none"; q.blur(); }
  });
  addEventListener("keydown", e => {
    if (e.code === "KeyT" && document.activeElement !== q && e.target.tagName !== "SELECT") { e.preventDefault(); q.focus(); q.select(); }
  });
  try { const r = await fetch("assets/lieux/index.json"); if (r.ok) photos = await r.json(); } catch (e) {}
  base_ = base;
}
let base_ = "";

async function search(text) {
  const t = norm(text);
  if (t.length < 2) return [];
  // coordonnées GPS ou lien Google Maps / OpenStreetMap
  const m = text.match(/(-?\d{1,2}\.\d+)\s*[,; ]\s*(-?\d{1,3}\.\d+)/) || text.match(/@(-?\d+\.\d+),(-?\d+\.\d+)/);
  if (m) { const [x, y] = toXY(+m[2], +m[1]); return [{ nom: `${m[1]}, ${m[2]}`, type: "coordonnées GPS", x, y }]; }
  if (adresses === null) {
    adresses = [];
    try { const r = await fetch(base_ + "adresses.json"); if (r.ok) adresses = await r.json(); } catch (e) {}
  }
  const out = [];
  const add = (nom, type, x, y) => { const n = norm(nom); if (n.includes(t)) out.push({ nom, type, x, y, score: (n.startsWith(t) ? 0 : 1) + n.length / 200 }); };
  for (const p of W.lieux || []) add(p.nom, p.type_fr || "lieu", p.x, p.y);
  for (const [nom, x, y] of W.rues_index || []) add(nom, "rue", x, y);
  for (const z of W.quartiers || []) {
    if (z.x != null) add(z.nom, "quartier", z.x, z.y);
    else { const c = z.poly.reduce((a, p) => [a[0] + p[0] / z.poly.length, a[1] + p[1] / z.poly.length], [0, 0]); add(z.nom, "quartier", c[0], c[1]); }
  }
  for (const [nom, x, y] of adresses) add(nom, "adresse", x, y);
  out.sort((a, b) => a.score - b.score);
  const seen = new Set();
  return out.filter(o => { const k = o.nom + o.type; if (seen.has(k)) return false; seen.add(k); return true; }).slice(0, 10);
}

// adresse inconnue de la carte : on demande à OpenStreetMap (Nominatim), limité à la zone du jeu, une requête par recherche
async function nominatim(text) {
  const [x0, y0, x1, y1] = W.emprise;
  const [lo0, la0] = toLL(x0, y0), [lo1, la1] = toLL(x1, y1);
  const url = `https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&countrycodes=tn&accept-language=fr&bounded=1` +
    `&viewbox=${lo0},${la1},${lo1},${la0}&q=${encodeURIComponent(text)}`;
  try {
    const r = await fetch(url); const js = await r.json();
    if (js[0]) { const [x, y] = toXY(+js[0].lon, +js[0].lat); return { nom: js[0].display_name.split(",").slice(0, 2).join(","), type: "OpenStreetMap", x, y }; }
  } catch (e) {}
  return null;
}

function inPoly(x, y, poly) {
  let ins = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) ins = !ins;
  }
  return ins;
}

function segDist(px, py, a, b) {
  const dx = b[0] - a[0], dy = b[1] - a[1], L = dx * dx + dy * dy || 1;
  const t = Math.max(0, Math.min(1, ((px - a[0]) * dx + (py - a[1]) * dy) / L));
  return Math.hypot(px - a[0] - t * dx, py - a[1] - t * dy);
}

export function updateHud(px, py, tiles) {
  if (!W) return;
  // quartier : le plus petit contour qui contient le joueur, sinon le point nommé le plus proche (< 900 m)
  let best = null, ville = null;
  for (const z of W.quartiers || []) {
    if (!z.poly) continue;
    if (inPoly(px, py, z.poly)) {
      if (/locality|localadmin|town|city|admin7|admin8/.test(z.niveau)) { if (!ville || z.aire < ville.aire) ville = z; }
      else if (!best || z.aire < best.aire) best = z;
    }
  }
  if (!best) {
    let d0 = 900;
    for (const z of W.quartiers || []) if (z.x != null && !/town|village|city/.test(z.niveau)) {
      const d = Math.hypot(z.x - px, z.y - py); if (d < d0) { d0 = d; best = z; }
    }
  }
  const nomQ = best ? best.nom : null;
  const nomV = ville ? ville.nom : (W.label || "").split(/[(:–-]/)[0].trim();
  if (nomQ && nomQ !== qActuel) {
    qActuel = nomQ;
    $("banner").querySelector("b").textContent = nomQ;
    $("banner").querySelector("span").textContent = nomV || "";
    $("banner").style.opacity = 1;
    clearTimeout(bannerT); bannerT = setTimeout(() => ($("banner").style.opacity = 0), 4000);
  }
  // rue la plus proche (< 30 m)
  let rue = null, dr = 30;
  for (const t of tiles) for (const [nom, pts] of (t.data && t.data.rues) || []) {
    for (let i = 1; i < pts.length; i++) { const d = segDist(px, py, pts[i - 1], pts[i]); if (d < dr) { dr = d; rue = nom; } }
  }
  if (rue !== rueActuelle || nomQ !== $("rue").dataset.q) {
    rueActuelle = rue; $("rue").dataset.q = nomQ || "";
    $("rue").innerHTML = `${rue || ""}<small>${[nomQ, nomV].filter(Boolean).join(" · ")}</small>`;
  }
  // fiche photo d'un lieu important tout proche
  let f = null, df = 45;
  for (const p of photos) { const d = Math.hypot(p.x - px, p.y - py); if (d < df) { df = d; f = p; } }
  if (f !== ficheActuelle) {
    ficheActuelle = f;
    if (f) {
      $("fiche").querySelector("img").src = `assets/lieux/${f.fichier}`;
      $("fiche").querySelector("b").textContent = f.nom;
      const sm = $("fiche").querySelector("small"); sm.textContent = `Photo : ${f.auteur || "?"} · ${f.licence || ""} · `;
      const a = document.createElement("a"); a.href = f.source; a.target = "_blank"; a.rel = "noopener"; a.textContent = "source"; sm.append(a);
      $("fiche").style.display = "block";
    } else $("fiche").style.display = "none";
  }
}
