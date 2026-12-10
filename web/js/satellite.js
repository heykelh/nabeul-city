// Nabeul City — photo satellite EN DIRECT plaquée sur le sol et les toits.
// Rien n'est stocké : les images sont demandées au fournisseur à chaque partie (conditions d'utilisation respectées).
// Clés : config/secrets.json -> web/config.local.js (écrit par tools/serve.py, jamais versionné).
import * as THREE from "three";

const CFG = window.NC_CONFIG || {};

export const satEnabled = () => !!(CFG.esri_api_key || CFG.maptiler_key || CFG.satellite_url);

export function satCredit() {
  if (CFG.satellite_url) return CFG.satellite_credit || "Imagerie satellite";
  if (CFG.esri_api_key) return "Imagerie : Esri, Maxar, Earthstar Geographics · Powered by Esri";
  if (CFG.maptiler_key) return "Imagerie : © MapTiler © fournisseurs satellite";
  return "";
}

function urlFor(z, x, y) {
  if (CFG.satellite_url) return CFG.satellite_url.replace("{z}", z).replace("{x}", x).replace("{y}", y);
  if (CFG.esri_api_key) return `https://ibasemaps-api.arcgis.com/arcgis/rest/services/World_Imagery/MapServer/tile/${z}/${y}/${x}?token=${encodeURIComponent(CFG.esri_api_key)}`;
  return `https://api.maptiler.com/tiles/satellite-v2/${z}/${x}/${y}.jpg?key=${encodeURIComponent(CFG.maptiler_key)}`;
}

const lon2x = (lon, z) => (lon + 180) / 360 * 2 ** z;
const lat2y = (lat, z) => { const r = lat * Math.PI / 180; return (1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * 2 ** z; };

let active = 0;
const queue = [];
function loadImage(src) {          // au plus 6 images en même temps
  return new Promise(res => {
    const run = () => {
      active++;
      const im = new Image(); im.crossOrigin = "anonymous";
      im.onload = () => { active--; next(); res(im); };
      im.onerror = () => { active--; next(); res(null); };
      im.src = src;
    };
    queue.push(run); next();
  });
}
function next() { while (active < 6 && queue.length) queue.shift()(); }

// Compose une texture pour une tuile du jeu : bounds = [ouest, sud, est, nord] en degrés.
export async function satTexture(bounds, z, size) {
  const [w, s, e, n] = bounds;
  const X0 = lon2x(w, z), X1 = lon2x(e, z), Y0 = lat2y(n, z), Y1 = lat2y(s, z);
  const cv = document.createElement("canvas"); cv.width = cv.height = size;
  const ctx = cv.getContext("2d");
  const sx = size / (X1 - X0), sy = size / (Y1 - Y0);
  const jobs = [];
  for (let tx = Math.floor(X0); tx <= Math.floor(X1); tx++)
    for (let ty = Math.floor(Y0); ty <= Math.floor(Y1); ty++)
      jobs.push(loadImage(urlFor(z, tx, ty)).then(im => { if (im) ctx.drawImage(im, (tx - X0) * sx, (ty - Y0) * sy, sx + 0.6, sy + 0.6); return !!im; }));
  const ok = (await Promise.all(jobs)).filter(Boolean).length;
  if (!ok) return null;
  const t = new THREE.CanvasTexture(cv);
  t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping;
  return t;
}
