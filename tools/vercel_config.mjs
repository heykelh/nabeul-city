// Construction Vercel (déploiement depuis GitHub) : écrit web/config.local.js à partir des variables
// d'environnement du projet Vercel. Les clés ne sont donc jamais dans le dépôt GitHub.
//   NC_MONDE_URL       adresse publique de la carte sur Cloudflare R2 (https://pub-….r2.dev/)
//   NC_ESRI_API_KEY    clé Esri (satellite), limitée à l'adresse du site
//   NC_MAPILLARY_TOKEN jeton Mapillary (photos de rue)
//   NC_MAPTILER_KEY    facultatif
import { writeFileSync } from "node:fs";
const e = process.env, cfg = {};
if (e.NC_MONDE_URL) cfg.monde_url = e.NC_MONDE_URL.replace(/\/?$/, "/");
if (e.NC_ESRI_API_KEY) cfg.esri_api_key = e.NC_ESRI_API_KEY;
if (e.NC_MAPILLARY_TOKEN) cfg.mapillary_token = e.NC_MAPILLARY_TOKEN;
if (e.NC_MAPTILER_KEY) cfg.maptiler_key = e.NC_MAPTILER_KEY;
writeFileSync("web/config.local.js", `window.NC_CONFIG = ${JSON.stringify(cfg)};\n`);
console.log("config.local.js écrit :", Object.keys(cfg).join(", ") || "(aucune variable NC_…)");
if (!cfg.monde_url) console.warn("Attention : NC_MONDE_URL absent, le site cherchera la carte dans web/world/ (vide en ligne).");
