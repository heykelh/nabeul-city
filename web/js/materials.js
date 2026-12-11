// Nabeul City — matériaux : textures de détail plaquées en coordonnées monde + façades dessinées par le shader.
// Un seul matériau par type de couche, partagé par toutes les tuiles (moins de travail pour les petites cartes graphiques).
import * as THREE from "three";

const NAMES = ["chaux", "asphalte", "paves", "galets", "terre", "sable", "herbe", "toit"];
const TEX = {};
// uniformes partagés par tous les matériaux : heure (animations) et nuit (0 = jour, 1 = nuit noire)
export const U = { uTime: { value: 0 }, uNight: { value: 0 }, uRelief: { value: 1 } };
const CACHE = new Map();

// couche du pipeline -> [texture, taille d'un motif en mètres]
const LAYER = {
  Sol: ["terre", 7], Sol_nu: ["terre", 7], Routes: ["asphalte", 6], Pistes: ["terre", 5], Trottoirs: ["paves", 2],
  Lit_oued_sec: ["galets", 3.5], Berges_oued: ["terre", 4], Plage: ["sable", 6], Parcs: ["herbe", 3], Prairie: ["terre", 5],
  Terrains_sport: ["herbe", 2.5], Foret: ["herbe", 4], Garrigue: ["terre", 5], Cultures: ["terre", 6], Vergers: ["terre", 5],
  Cimetieres: ["galets", 2], Voie_ferree: ["galets", 1.5],
  Corniche: ["paves", 1.0], Ruines: ["terre", 4], Paves_medina: ["paves", 0.7],
};

export async function loadTextures(base, maxAniso = 4) {
  const L = new THREE.TextureLoader();
  try {   // bibliothèque de façades (tools/make_facades.py) : 4 x 4 tuiles travée x étage
    const f = await L.loadAsync(base.replace("textures/", "facades/") + "atlas.jpg");
    f.colorSpace = THREE.SRGBColorSpace; f.anisotropy = maxAniso; TEX.facades = f;
    const fn = await L.loadAsync(base.replace("textures/", "facades/") + "atlas_n.jpg");   // relief des façades
    fn.anisotropy = maxAniso; TEX.facades_n = fn;
  } catch (e) { console.warn("atlas de façades ou son relief absent", e); }
  await Promise.all(NAMES.map(async n => {
    const t = await L.loadAsync(`${base}${n}.png`);
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.anisotropy = maxAniso;
    TEX[n] = t;
    try {   // relief du sol (tools/make_textures.py ou tools/get_textures.py)
      const tn = await L.loadAsync(`${base}${n}_n.png`);
      tn.wrapS = tn.wrapT = THREE.RepeatWrapping; tn.anisotropy = maxAniso; TEX[n + "_n"] = tn;
    } catch (e) {}
  }));
}

function make(mode, texName, scale, sat = null) {
  // sat = {tex, x0, y0, S} : photo satellite de la tuile (matériau propre à la tuile, non partagé)
  const key = `${mode}|${texName}|${scale}${sat ? "|sat" : ""}`;
  if (!sat && CACHE.has(key)) return CACHE.get(key);
  // flatShading : les tuiles n'ont pas de normales, three.js les déduit de chaque triangle
  const m = new THREE.MeshStandardMaterial({ vertexColors: true, flatShading: true, roughness: mode === 2 ? 0.2 : mode === 3 ? 0.8 : 0.95, metalness: 0, envMapIntensity: 0.45 });
  m.userData.shared = !sat;
  m.defines = { ...(m.defines || {}), MODE: mode, ...(sat ? { SAT: 1 } : {}) };   // garder STANDARD, sinon le calcul de lumière est faussé
  m.customProgramCacheKey = () => key;
  m.onBeforeCompile = sh => {
    sh.uniforms.uTex = { value: TEX[texName] || TEX.terre };
    sh.uniforms.uRoof = { value: TEX.toit };
    sh.uniforms.uFac = { value: TEX.facades || TEX.chaux };
    sh.uniforms.uScale = { value: scale };
    sh.uniforms.uFacN = { value: TEX.facades_n || TEX.chaux };
    sh.uniforms.uTexN = { value: TEX[(texName || "") + "_n"] || TEX.facades_n || TEX.chaux };
    sh.uniforms.uTime = U.uTime; sh.uniforms.uNight = U.uNight; sh.uniforms.uRelief = U.uRelief;
    if (sat) { sh.uniforms.uSat = { value: sat.tex }; sh.uniforms.uSat0 = { value: new THREE.Vector2(sat.x0, sat.y0) }; sh.uniforms.uSatS = { value: sat.S }; }
    sh.vertexShader = "varying vec3 vWPos;\nvarying vec3 vWNrm;\n#if MODE == 4\nattribute vec4 _facade;\nvarying vec4 vFac;\n#endif\n" + sh.vertexShader.replace("#include <begin_vertex>",
      "#include <begin_vertex>\n vWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;\n vWNrm = mat3(modelMatrix) * objectNormal;\n#if MODE == 4\n vFac = _facade;\n#endif");
    sh.fragmentShader = "uniform sampler2D uTex;\nuniform sampler2D uRoof;\nuniform sampler2D uFac;\nuniform sampler2D uFacN;\nuniform sampler2D uTexN;\nuniform float uScale;\nuniform float uTime;\nuniform float uNight;\nuniform float uRelief;\n#if MODE == 4\nvarying vec4 vFac;\n#endif\n#ifdef SAT\nuniform sampler2D uSat;\nuniform vec2 uSat0;\nuniform float uSatS;\n#endif\nvarying vec3 vWPos;\nvarying vec3 vWNrm;\n" +
      sh.fragmentShader.replace("#include <color_fragment>", `#include <color_fragment>
vec3 ncGlow = vec3(0.0);   // lumière propre la nuit (fenêtres allumées, vitrines)
vec3 ncN = vec3(0.0);      // normale en relief (monde), si calculée
{
  // les couleurs du pipeline sont en sRGB (comme dans un logiciel de dessin) : conversion en linéaire pour l'éclairage
  diffuseColor.rgb = pow(diffuseColor.rgb, vec3(2.2));
  // normale exportée par le pipeline si elle existe (bâtiments), sinon déduite du triangle
  vec3 n = dot(vWNrm, vWNrm) > 0.25 ? normalize(vWNrm) : normalize(cross(dFdx(vWPos), dFdy(vWPos)));
  float d = 1.0;
#if MODE == 4
  // bâtiments : façades en images, une tuile par travée et par étage (atlas 4 x 4, voir tools/make_facades.py)
  if (abs(n.y) > 0.7) {
    d = texture2D(uRoof, vWPos.xz / 6.0).r;
    #ifdef SAT
    diffuseColor.rgb = texture2D(uSat, vec2((vWPos.x - uSat0.x) / uSatS, (-vWPos.z - uSat0.y) / uSatS)).rgb;
    d = mix(1.0, d, 0.2);
    #endif
  } else if (vFac.w < -0.5 || vFac.y < -0.02 || vFac.y >= vFac.z) {
    vec2 t = normalize(vec2(-n.z, n.x));
    d = texture2D(uTex, vec2(dot(vWPos.xz, t), vWPos.y) / uScale).r;     // acrotère, soubassement : enduit nu
  } else {
    float bay = floor(vFac.x), st = floor(vFac.y);
    vec2 f = fract(vFac.xy);
    float wcode = vFac.w;
    float nbk = floor(wcode / 100.0 + 0.01);  // nombre d'étages du haut en briques rouges pas encore enduites
    bool brick = nbk > 0.5;
    wcode = mod(wcode, 100.0);
    bool shop = wcode > 9.5;
    float style = mod(wcode, 10.0);
    float salt = floor(dot(vColor.rgb, vec3(97.0, 389.0, 1543.0)) + vColor.a * 7919.0);   // propre à chaque bâtiment (sa couleur), stable sur tout le mur
    float h = fract(sin(dot(vec3(bay, st, style + salt), vec3(12.9898, 78.233, 37.719))) * 43758.5453);
    float tile = style;
    if (brick && st >= vFac.z - nbk && st > 0.5) {
      // briques creuses rouges en rangs, joints clairs, baies brutes sans menuiserie
      vec2 bq = vec2(vFac.x * 3.3 / 0.30, vFac.y * 3.2 / 0.20);
      bq.x += mod(floor(bq.y), 2.0) * 0.5;
      float joint = max(step(fract(bq.x), 0.06), step(fract(bq.y), 0.1));
      float hole = step(0.32, f.x) * step(f.x, 0.68) * step(0.18, f.y) * step(f.y, 0.78);
      float n_ = fract(sin(dot(floor(bq), vec2(12.9898, 78.233))) * 43758.5453);
      vec3 br = mix(vec3(0.42, 0.13, 0.06), vec3(0.55, 0.20, 0.09), n_);
      diffuseColor.rgb = mix(mix(br, vec3(0.55, 0.50, 0.44), joint), vec3(0.03, 0.03, 0.035), hole);
      float ossature = max(step(0.88, f.y), max(step(f.x, 0.05), step(0.95, f.x)));     // poutres et poteaux en béton brut
      diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.60, 0.58, 0.54), ossature * (1.0 - hole));
      d = 1.0;
    } else if (style > 7.5 && !(st < 0.5 && shop)) {
      // immeuble de bureaux vitré (centre moderne) : mur-rideau bleu, montants et nez de dalle clairs
      vec2 g = vec2(fract(vFac.x * 2.0), fract(vFac.y));
      float frame = max(step(g.x, 0.06), step(0.9, g.y));
      vec3 glass = mix(vec3(0.05, 0.16, 0.30), vec3(0.32, 0.52, 0.70), clamp(0.35 + 0.5 * g.y + 0.15 * sin(vWPos.x * 0.07 + vWPos.z * 0.05), 0.0, 1.0));
      diffuseColor.rgb = mix(glass, vec3(0.80, 0.82, 0.84), frame);
      d = 1.0;
      ncGlow = vec3(0.75, 0.85, 1.0) * (1.0 - frame) * step(h, 0.45) * uNight * 1.2;
    } else {
    if (st < 0.5) {
      if (shop) tile = 12.0 + floor(h * 4.0);
      else tile = (h < 0.3) ? 10.0 + floor(h * 6.66) : 8.0 + floor(h * 2.0);
    } else if (h > 0.85) tile = mod(style + 3.0, 8.0);                    // un peu de variété d'une travée à l'autre
    vec2 auv = vec2(mod(tile, 4.0) + clamp(f.x, 0.003, 0.997), 3.0 - floor(tile / 4.0) + clamp(f.y, 0.003, 0.997)) / 4.0;
    vec3 c = textureGrad(uFac, auv, dFdx(vFac.xy) / 2.6, dFdy(vFac.xy) / 2.6).rgb;
    // couleur propre au bâtiment (blanc, crème, sable, ocre…) appliquée à l'enduit seulement : volets et portes gardent leur couleur
    float lum = max(max(c.r, c.g), c.b), sat = lum - min(min(c.r, c.g), c.b);
    float plaster = smoothstep(0.45, 0.7, lum) * (1.0 - smoothstep(0.06, 0.16, sat));
    vec3 tint = clamp(diffuseColor.rgb / 0.93, 0.0, 1.0);
    diffuseColor.rgb = c * mix(vec3(1.0), tint, plaster);
    d = 1.0;
    // relief : creux des fenêtres, volets et balcons en saillie (atlas_n.jpg), estompé au loin
    vec3 tn = textureGrad(uFacN, auv, dFdx(vFac.xy) / 2.6, dFdy(vFac.xy) / 2.6).xyz * 2.0 - 1.0;
    float far_ = smoothstep(0.08, 0.35, max(fwidth(vFac.x), fwidth(vFac.y)));
    tn.xy *= (1.0 - far_) * uRelief;
    vec3 tg = normalize(cross(vec3(0.0, 1.0, 0.0), n));
    ncN = normalize(tg * tn.x + vec3(0.0, 1.0, 0.0) * tn.y + n * max(tn.z, 0.2));
    // la nuit : une partie des fenêtres s'allume (vitres sombres de l'atlas), les vitrines encore plus
    float glassy = (1.0 - smoothstep(0.06, 0.16, lum)) * (1.0 - smoothstep(0.05, 0.12, sat));
    float lit = (st < 0.5 && shop) ? step(h, 0.8) : step(fract(h * 7.31), 0.32);
    ncGlow = vec3(1.0, 0.66, 0.34) * glassy * lit * uNight * ((st < 0.5 && shop) ? 2.2 : 1.4);
    }
  }
#elif MODE >= 2
  // eau, portes, végétation : couleur seule
#elif MODE == 0
  // sol : projection verticale, deux échelles mélangées pour casser la répétition
  d = texture2D(uTex, vWPos.xz / uScale).r;
  d = mix(d, texture2D(uTex, vWPos.xz / (uScale * 3.7) + 0.37).r, 0.35);
  {
    vec3 tn = texture2D(uTexN, vWPos.xz / uScale).xyz * 2.0 - 1.0;
    float far_ = smoothstep(0.03, 0.2, fwidth(vWPos.x / uScale));
    tn.xy *= 0.8 * (1.0 - far_) * uRelief;
    if (n.y > 0.7) ncN = normalize(vec3(tn.x, max(tn.z, 0.2), -tn.y));
  }
  #ifdef SAT
  // photo satellite réelle : remplace la couleur calculée, le grain de la texture ne garde qu'un léger relief
  diffuseColor.rgb = texture2D(uSat, vec2((vWPos.x - uSat0.x) / uSatS, (-vWPos.z - uSat0.y) / uSatS)).rgb;
  d = mix(1.0, d, 0.25);
  #endif
#else
  if (abs(n.y) > 0.7) {
    d = texture2D(uRoof, vWPos.xz / 6.0).r;                       // toit-terrasse
    #ifdef SAT
    diffuseColor.rgb = texture2D(uSat, vec2((vWPos.x - uSat0.x) / uSatS, (-vWPos.z - uSat0.y) / uSatS)).rgb;  // le vrai toit vu du ciel
    d = mix(1.0, d, 0.2);
    #endif
  } else {
    vec2 t = normalize(vec2(-n.z, n.x));
    float u = dot(vWPos.xz, t);                                      // abscisse le long de la façade
    d = texture2D(uTex, vec2(u, vWPos.y) / uScale).r;
  #ifdef USE_COLOR_ALPHA
    float a = vColor.a;
    if (a < 0.99) {                                                  // bâtiment : fenêtres par étage
      float phase = floor(a * 255.0 + 0.5) / 250.0 * 3.2;
      float hrel = vWPos.y - phase;
      float fl = floor(hrel / 3.2), fy = fract(hrel / 3.2) * 3.2;
      float col = floor(u / 3.4), fx = fract(u / 3.4) * 3.4;
      float h = fract(sin(dot(vec3(fl, col, floor(a * 255.0 + 0.5)), vec3(12.9898, 78.233, 37.719))) * 43758.5453);
      bool win = fx > 1.15 && fx < 2.25 && fy > 1.0 && fy < 2.3;
      bool shut = ((fx > 0.6 && fx < 1.15) || (fx > 2.25 && fx < 2.8)) && fy > 1.0 && fy < 2.3;
      vec3 bleu = vec3(0.012, 0.06, 0.24);
      vec3 mur = diffuseColor.rgb;
      if (h > 0.22) {                                                // ~22 % de pans de mur aveugles
        if (h > 0.84) { if (win) diffuseColor.rgb = bleu; }          // volets fermés
        else {
          if (win) {
            bool frame = fx < 1.24 || fx > 2.16 || fy < 1.09 || fy > 2.21;
            diffuseColor.rgb = frame ? vec3(0.8) : vec3(0.006, 0.009, 0.013) + 0.01 * h;
          } else if (shut && h > 0.45) diffuseColor.rgb = bleu;      // volets ouverts
          if (fx > 1.05 && fx < 2.35 && fy > 0.9 && fy < 1.0) diffuseColor.rgb *= 0.78;   // appui de fenêtre
        }
      }
      // au loin, un motif plus fin qu'un pixel scintille : on le remplace progressivement par sa teinte moyenne
      float px = max(fwidth(u), fwidth(vWPos.y));
      vec3 moyenne = mix(mur, vec3(0.03, 0.05, 0.1), 0.16);
      diffuseColor.rgb = mix(diffuseColor.rgb, moyenne, smoothstep(0.04, 0.16, px));
      float bottom = smoothstep(0.0, 0.7, hrel + 0.4);               // salissure en pied de mur
      diffuseColor.rgb *= mix(0.82, 1.0, bottom);
    }
  #endif
  }
#endif
  diffuseColor.rgb *= d;
}`).replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
  if (dot(ncN, ncN) > 0.5) normal = normalize((viewMatrix * vec4(ncN, 0.0)).xyz);`)
      .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
  totalEmissiveRadiance += ncGlow;`);
  };
  CACHE.set(key, m);
  return m;
}

// Remplace les matériaux importés d'une tuile par les matériaux partagés (ou ceux de la tuile si sat est fourni).
const SPECIAL = {};
function special(name) {
  if (SPECIAL[name]) return SPECIAL[name];
  let m;
  if (name === "Littoral") m = new THREE.MeshStandardMaterial({ color: 0x3fb0b6, roughness: 0.1, transparent: true, opacity: 0.55, depthWrite: false });
  else {
    m = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.6, transparent: true, opacity: 0.6, depthWrite: false });
    m.onBeforeCompile = sh => {       // écume qui va et vient
      sh.uniforms.uTime = U.uTime;
      sh.vertexShader = "varying vec3 vEW;\n" + sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vEW = (modelMatrix * vec4(transformed, 1.0)).xyz;");
      sh.fragmentShader = "uniform float uTime;\nvarying vec3 vEW;\n" + sh.fragmentShader.replace("#include <dithering_fragment>",
        "#include <dithering_fragment>\n gl_FragColor.a *= 0.35 + 0.65 * pow(0.5 + 0.5 * sin(uTime * 0.9 + vEW.x * 0.15 + vEW.z * 0.11), 2.0);");
    };
  }
  m.userData.shared = true;
  return (SPECIAL[name] = m);
}

export function applyMaterials(root, sat = null) {
  root.traverse(o => {
    if (!o.isMesh) return;
    const n = o.name || "";
    let mat = null;
    if (/^Batiments/.test(n) && !o.geometry.attributes._facade && o.geometry.attributes.uv1 && o.geometry.attributes.uv2) {
      // coordonnées de façade stockées dans TEXCOORD_1/2 (compatibles avec la compression) : on les regroupe en vec4
      const a1 = o.geometry.attributes.uv1, a2 = o.geometry.attributes.uv2, f = new Float32Array(a1.count * 4);
      for (let i = 0; i < a1.count; i++) { f[i * 4] = a1.getX(i); f[i * 4 + 1] = a1.getY(i); f[i * 4 + 2] = a2.getX(i); f[i * 4 + 3] = a2.getY(i); }
      o.geometry.setAttribute("_facade", new THREE.BufferAttribute(f, 4));
      o.geometry.deleteAttribute("uv1"); o.geometry.deleteAttribute("uv2");
    }
    if (/^(Littoral|Ecume)/.test(n)) mat = special(n.startsWith("Littoral") ? "Littoral" : "Ecume");
    else if (/^Batiments/.test(n)) mat = make(o.geometry.attributes._facade ? 4 : 1, "chaux", 4, sat);
    else if (/^(Murs|Villas)/.test(n)) mat = make(1, "chaux", 4);
    else if (/^(Eau|Piscines)/.test(n)) mat = make(2, "eau", 1);
    else if (/^(Portes|Vegetation|Mosquees|Mobilier|Equipements|Voitures|Ruines_murets|Neapolis)/.test(n)) mat = make(3, "objets", 1);
    else {
      const k = Object.keys(LAYER).find(k => n.startsWith(k));
      if (k) mat = make(0, LAYER[k][0], LAYER[k][1], sat);
    }
    if (mat && mat !== o.material) { if (!o.material.userData.shared) o.material.dispose(); o.material = mat; }
  });
}
