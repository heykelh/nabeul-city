// Nabeul City — touche P : la vraie photo de rue Mapillary la plus proche du héros (CC BY-SA, affichée en direct).
const CFG = window.NC_CONFIG || {};
export const photosEnabled = () => !!CFG.mapillary_token;

let box = null, list = [], idx = 0;

function ui() {
  if (box) return box;
  box = document.createElement("div");
  box.id = "photo";
  box.innerHTML = `<style>
    #photo{position:fixed;inset:auto 14px 14px auto;width:min(560px,calc(100vw - 28px));background:var(--card);border:2px solid var(--blue);
      border-radius:14px;padding:10px;box-shadow:0 8px 30px rgba(10,30,60,.35);z-index:4;display:none}
    #photo img{display:block;width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:8px;background:#ccd}
    #photo p{margin:6px 2px 0;font-size:13px;display:flex;gap:8px;flex-wrap:wrap;justify-content:space-between}
    #photo a{color:var(--blue)}
  </style><img alt="Photo de rue Mapillary"><p><span id="ph-info"></span><span>N : photo suivante · P : fermer</span></p>`;
  document.body.append(box);
  return box;
}

function show() {
  const b = ui(), p = list[idx];
  if (!p) { b.style.display = "block"; b.querySelector("img").removeAttribute("src"); b.querySelector("#ph-info").textContent = "Aucune photo Mapillary à moins de 80 m."; return; }
  b.style.display = "block";
  b.querySelector("img").src = p.thumb_1024_url;
  const info = b.querySelector("#ph-info"); info.textContent = "";
  const date = p.captured_at ? new Date(p.captured_at).toLocaleDateString("fr-FR", { year: "numeric", month: "long" }) : "date inconnue";
  const a = document.createElement("a");
  a.href = `https://www.mapillary.com/app/?pKey=${p.id}`; a.target = "_blank"; a.rel = "noopener";
  a.textContent = "© Mapillary (CC BY-SA)";
  info.append(`${Math.round(p.d)} m · ${date} · `, a);
}

export async function togglePhoto(lon, lat, heroX, heroY, toLocal) {
  const b = ui();
  if (b.style.display === "block") { b.style.display = "none"; return; }
  const d = 0.0008;  // ~ 80 m autour du héros (l'API exige des zones de moins de 0,01°)
  const url = "https://graph.mapillary.com/images?" + new URLSearchParams({
    access_token: CFG.mapillary_token, fields: "id,thumb_1024_url,computed_geometry,geometry,captured_at,compass_angle",
    bbox: [lon - d, lat - d * 0.8, lon + d, lat + d * 0.8].map(v => v.toFixed(6)).join(","), limit: "60" });
  b.style.display = "block"; b.querySelector("#ph-info").textContent = "Recherche des photos…";
  try {
    const r = await fetch(url); const j = await r.json();
    list = (j.data || []).map(p => {
      const g = (p.computed_geometry || p.geometry).coordinates, [x, y] = toLocal(g[0], g[1]);
      return { ...p, d: Math.hypot(x - heroX, y - heroY) };
    }).filter(p => p.thumb_1024_url).sort((a, b) => a.d - b.d);
    idx = 0; show();
  } catch (e) { b.querySelector("#ph-info").textContent = "Mapillary ne répond pas (connexion ou jeton)."; }
}

export function nextPhoto() { if (box && box.style.display === "block" && list.length) { idx = (idx + 1) % list.length; show(); } }
