// Nabeul City — ambiance : heure du jour (soleil, ciel, brume, lumières), mer animée, post-traitement
// (occlusion ambiante, halo des lumières la nuit, étalonnage méditerranéen).
import * as THREE from "three";
import { Sky } from "three/addons/objects/Sky.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { GTAOPass } from "three/addons/postprocessing/GTAOPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { U } from "./materials.js";

const HOURS = [8, 12, 17, 19.7, 22.5];                 // touche H : matin, midi, après-midi, coucher de soleil, nuit
const LABEL = h => h < 6 || h >= 21 ? "nuit" : h < 10 ? "matin" : h < 15 ? "midi" : h < 19 ? "après-midi" : "coucher de soleil";

// étalonnage : un peu de chaleur, de contraste et de saturation, léger vignetage
const Grade = {
  uniforms: { tDiffuse: { value: null }, uWarm: { value: 0.04 }, uSat: { value: 1.12 }, uVig: { value: 0.22 } },
  vertexShader: "varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
  fragmentShader: `uniform sampler2D tDiffuse; uniform float uWarm, uSat, uVig; varying vec2 vUv;
    void main(){ vec4 c = texture2D(tDiffuse, vUv);
      float l = dot(c.rgb, vec3(0.2126, 0.7152, 0.0722));
      c.rgb = mix(vec3(l), c.rgb, uSat);
      c.rgb *= vec3(1.0 + uWarm, 1.0 + uWarm * 0.4, 1.0 - uWarm * 0.6);
      float v = smoothstep(0.85, 0.25, distance(vUv, vec2(0.5)));
      c.rgb *= mix(1.0 - uVig, 1.0, v);
      gl_FragColor = c; }`,
};

const Clean = {
  uniforms: { tDiffuse: { value: null } },
  vertexShader: "varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
  fragmentShader: `uniform sampler2D tDiffuse; varying vec2 vUv;
    void main(){ vec4 c = texture2D(tDiffuse, vUv);
      if (any(isnan(c)) || any(isinf(c))) c = vec4(0.0, 0.0, 0.0, 1.0);
      gl_FragColor = vec4(min(c.rgb, vec3(60.0)), c.a); }`,
};

export function createAtmosphere(renderer, scene, camera, quality) {
  const sky = new Sky(); sky.scale.setScalar(2400); scene.add(sky);
  const su = sky.material.uniforms;
  su.turbidity.value = 6; su.rayleigh.value = 1.5; su.mieCoefficient.value = 0.004; su.mieDirectionalG.value = 0.8;
  scene.fog = new THREE.Fog(0xd3e2ea, 220, 900);
  const hemi = new THREE.HemisphereLight(0xeef7ff, 0xd8c49c, 0.55);
  const sun = new THREE.DirectionalLight(0xfff0d8, 2.4);
  sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -80, right: 80, top: 80, bottom: -80, near: 1, far: 400 });
  sun.shadow.bias = -0.0005; sun.shadow.normalBias = 0.04;
  const moon = new THREE.DirectionalLight(0x9db4ff, 0);
  scene.add(hemi, sun, sun.target, moon);
  // lampadaires : quelques vraies lumières qui suivent le joueur la nuit (les plus proches)
  const lamps = [0, 1, 2, 3].map(() => { const l = new THREE.PointLight(0xffc27a, 0, 26, 1.6); scene.add(l); return l; });

  // mer : vaguelettes calculées dans le shader, reflets du ciel par la carte d'environnement
  const seaMat = new THREE.MeshStandardMaterial({ color: 0x1d6f9c, roughness: 0.12, metalness: 0.0, envMapIntensity: 1.0 });
  seaMat.onBeforeCompile = sh => {
    sh.uniforms.uTime = U.uTime;
    sh.vertexShader = "varying vec3 vSW;\n" + sh.vertexShader.replace("#include <begin_vertex>",
      "#include <begin_vertex>\n vSW = (modelMatrix * vec4(transformed, 1.0)).xyz;");
    sh.fragmentShader = "uniform float uTime;\nvarying vec3 vSW;\n" + sh.fragmentShader.replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
  {
    vec2 p = vSW.xz; float t = uTime;
    vec2 g = vec2(0.0);
    g += vec2(0.8, 0.6) * cos(dot(p, vec2(0.8, 0.6)) * 0.35 + t * 1.1) * 0.10;
    g += vec2(-0.5, 0.9) * cos(dot(p, vec2(-0.5, 0.9)) * 0.62 + t * 1.7) * 0.07;
    g += vec2(0.95, -0.3) * cos(dot(p, vec2(0.95, -0.3)) * 1.30 + t * 2.3) * 0.045;
    g += vec2(0.2, 1.0) * cos(dot(p, vec2(0.2, 1.0)) * 2.7 + t * 3.1) * 0.025;
    float fade = 1.0 - smoothstep(60.0, 900.0, length(vSW - cameraPosition));
    vec3 wn = normalize(vec3(-g.x * fade, 1.0, -g.y * fade));
    normal = normalize((viewMatrix * vec4(wn, 0.0)).xyz);
  }`);
  };
  const sea = new THREE.Mesh(new THREE.PlaneGeometry(60000, 60000), seaMat);
  sea.rotation.x = -Math.PI / 2; sea.position.y = -0.7; sea.receiveShadow = true; scene.add(sea);

  // environnement (reflets, lumière d'ambiance) recalculé quand l'heure change
  const pm = new THREE.PMREMGenerator(renderer), es = new THREE.Scene(), s2 = new Sky();
  s2.scale.setScalar(1000); es.add(s2);
  let envRT = null;

  // post-traitement
  let composer = null, gtao = null, bloom = null, grade = null;
  function buildComposer(q) {
    if (composer) { composer.dispose(); composer = null; }
    if (q === 0) return;
    composer = new EffectComposer(renderer);
    composer.addPass(new RenderPass(scene, camera));
    composer.addPass(new ShaderPass(Clean));            // élimine les pixels invalides (NaN) avant les flous
    const w = innerWidth, h = innerHeight;
    gtao = new GTAOPass(scene, camera, w, h);
    gtao.output = GTAOPass.OUTPUT.Default;
    gtao.blendIntensity = q === 2 ? 1.0 : 0.85;
    gtao.updateGtaoMaterial({ radius: 1.6, distanceExponent: 1.3, thickness: 1.5, scale: 1.0, samples: q === 2 ? 16 : 8 });
    gtao.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: q === 2 ? 6 : 4, rings: 2, samples: q === 2 ? 16 : 8 });
    composer.addPass(gtao);
    bloom = new UnrealBloomPass(new THREE.Vector2(w, h), 0.15, 0.5, 0.95);
    composer.addPass(bloom);
    grade = new ShaderPass(Grade);
    composer.addPass(grade);
    composer.addPass(new OutputPass());
    composer.setSize(w, h);
  }

  let hour = 17, flow = false, envDirty = true;
  const sunDir = new THREE.Vector3();
  const C = (a, b, t) => new THREE.Color(a).lerp(new THREE.Color(b), THREE.MathUtils.clamp(t, 0, 1));
  function setHour(h) {
    hour = ((h % 24) + 24) % 24;
    // trajectoire du soleil à Nabeul (lever ~6 h à l'est, coucher ~20 h à l'ouest, hauteur max ~70°)
    const k = (hour - 6) / 14;
    const elev = 72 * Math.sin(Math.PI * k);                       // degrés (négatif la nuit)
    const az = 90 + 180 * k;                                       // 90° = est, 270° = ouest
    sunDir.setFromSphericalCoords(1, THREE.MathUtils.degToRad(90 - elev), THREE.MathUtils.degToRad(180 - az));
    su.sunPosition.value.copy(sunDir);
    const day = THREE.MathUtils.smoothstep(elev, -4, 8);           // 0 la nuit, 1 en plein jour
    const low = 1 - THREE.MathUtils.smoothstep(elev, 4, 28);       // lumière rasante, chaude
    U.uNight.value = 1 - THREE.MathUtils.smoothstep(elev, -6, 4);
    sun.intensity = 2.6 * day;
    sun.color.copy(C(0xfff2dc, 0xff9a52, low));
    hemi.intensity = 0.1 + 0.48 * day;
    hemi.color.copy(C(0x5a6c96, 0xeef7ff, day));
    hemi.groundColor.copy(C(0x1a1d26, 0xd8c49c, day));
    moon.intensity = 0.35 * U.uNight.value;
    scene.fog.color.copy(C(C(0x0b1424, 0xe9c39c, day).getHex(), 0xd3e2ea, 1 - low));
    renderer.toneMappingExposure = 0.88 - 0.15 * U.uNight.value;
    lamps.forEach(l => (l.intensity = 9 * U.uNight.value));
    if (bloom) { bloom.strength = 0.15 + 0.75 * U.uNight.value; bloom.threshold = 0.95 - 0.4 * U.uNight.value; }
    if (grade) grade.uniforms.uWarm.value = 0.03 + 0.06 * low * day;
    envDirty = true;
  }
  function refreshEnv() {
    Object.assign(s2.material.uniforms.sunPosition.value, sunDir);
    s2.material.uniforms.turbidity.value = 6; s2.material.uniforms.rayleigh.value = 1.5;
    const rt = pm.fromScene(es);
    if (envRT) envRT.dispose();
    envRT = rt; scene.environment = rt.texture;
    envDirty = false;
  }

  let envTimer = 0;
  setHour(hour); buildComposer(quality);
  return {
    sun, sky, lamps,
    get hour() { return hour; }, label: () => `${LABEL(hour)} (${Math.floor(hour)} h ${String(Math.round((hour % 1) * 60)).padStart(2, "0")})`,
    nextHour() { const i = HOURS.findIndex(x => x > hour + 0.01); setHour(HOURS[i < 0 ? 0 : i]); },
    toggleFlow() { flow = !flow; return flow; },
    setHour,
    setQuality(q) { buildComposer(q); sun.shadow.mapSize.set(q === 2 ? 4096 : 2048, q === 2 ? 4096 : 2048); if (sun.shadow.map) { sun.shadow.map.dispose(); sun.shadow.map = null; } },
    resize(w, h) { if (composer) composer.setSize(w, h); },
    update(dt, focus) {
      U.uTime.value += dt;
      if (flow) { setHour(hour + dt / 120); }               // 1 heure de jeu = 2 minutes réelles
      if (envDirty && (envTimer += dt) > (flow ? 5 : 0)) { envTimer = 0; refreshEnv(); }
      sun.position.set(focus.x + sunDir.x * 160, focus.y + Math.max(sunDir.y, 0.05) * 160, focus.z + sunDir.z * 160);
      sun.target.position.copy(focus);
      moon.position.set(focus.x - 60, focus.y + 120, focus.z + 40); moon.target = sun.target;
      sky.position.copy(camera.position);
    },
    render() { if (composer) composer.render(); else renderer.render(scene, camera); },
  };
}
