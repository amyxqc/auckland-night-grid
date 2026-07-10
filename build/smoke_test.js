#!/usr/bin/env node
// Headless smoke test: decode payload from built HTML, verify self-consistency.
const fs = require("fs");

const path = require("path");
const html = fs.readFileSync(
  path.join(__dirname, "..", "auckland-scifi.html"), "utf8");

let fails = 0;
const check = (name, ok, detail = "") => {
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? "  (" + detail + ")" : ""}`);
  if (!ok) fails++;
};

// --- libraries present ---
for (const [name, marker] of [
  ["three.min.js",              "THREE.WebGLRenderer"],
  ["OrbitControls",             "THREE.OrbitControls ="],
  ["Pass",                      "THREE.Pass ="],
  ["EffectComposer",            "THREE.EffectComposer ="],
  ["RenderPass",                "THREE.RenderPass ="],
  ["ShaderPass",                "THREE.ShaderPass ="],
  ["CopyShader",                "THREE.CopyShader ="],
  ["LuminosityHighPassShader",  "THREE.LuminosityHighPassShader ="],
  ["UnrealBloomPass",           "THREE.UnrealBloomPass ="],
  ["earcut (window global)",    "window.earcut = earcut;"],
]) check(`lib: ${name}`, html.includes(marker));
check("earcut module.exports removed", !html.includes("module.exports = earcut"));
check("no CDN/external URLs at runtime",
  !/<(script|link|img)[^>]+(src|href)=["']https?:/.test(html));

// --- payload ---
const m = html.match(/const P = (\{.*?\});\n/s);
check("payload `const P` found", !!m);
const P = JSON.parse(m[1]);
const ta = (b64, T) => new T(Uint8Array.from(Buffer.from(b64, "base64")).buffer);

const bLens = ta(P.bLens, Uint16Array),  bRoles = ta(P.bRoles, Uint8Array);
const bStarts = ta(P.bStarts, Int32Array), bDeltas = ta(P.bDeltas, Int16Array);
const bRings = ta(P.bRings, Uint8Array), bHeights = ta(P.bHeights, Float32Array);
const rLens = ta(P.rLens, Uint16Array), rStarts = ta(P.rStarts, Int32Array);
const rDeltas = ta(P.rDeltas, Int16Array);

const sum = a => a.reduce((s, v) => s + v, 0);

check("meta.scale == 10", P.meta.scale === 10);
check("nBld matches arrays", P.meta.nBld === bRings.length && P.meta.nBld === bHeights.length,
  `nBld=${P.meta.nBld}`);
check("nRoad matches rLens", P.meta.nRoad === rLens.length, `nRoad=${P.meta.nRoad}`);
check("bld: sum(ringLens) - nRings == deltaPairs",
  sum(bLens) - bLens.length === bDeltas.length / 2,
  `${sum(bLens)} - ${bLens.length} == ${bDeltas.length / 2}`);
check("bld: nRings == sum(ringsPerBld) == roles.length",
  sum(bRings) === bLens.length && bRoles.length === bLens.length);
check("bld: starts pairs == nRings", bStarts.length === 2 * bLens.length);
check("bld: all rings >= 3 pts", bLens.every(v => v >= 3));
check("bld: first ring of each building is outer", (() => {
  let r = 0;
  for (let b = 0; b < bRings.length; b++) { if (bRoles[r] !== 0) return false; r += bRings[b]; }
  return true;
})());
check("road: sum(lens) - nLines == deltaPairs",
  sum(rLens) - rLens.length === rDeltas.length / 2,
  `${sum(rLens)} - ${rLens.length} == ${rDeltas.length / 2}`);
check("road: starts pairs == nLines", rStarts.length === 2 * rLens.length);
check("road: all polylines >= 2 pts", rLens.every(v => v >= 2));
check("heights all finite & > 0", bHeights.every(h => Number.isFinite(h) && h > 0));
const hmax = Math.max(...bHeights);
check("max height ~328 m (Sky Tower)", hmax > 300 && hmax < 400, `max=${hmax}`);
const defaulted = bHeights.filter(h => h === 4).length;
console.log(`info: ${defaulted} buildings at 4 m baseline (${(100 * defaulted / bHeights.length).toFixed(1)}%), ` +
  `${bHeights.length - defaulted} with real heights`);
console.log(`info: html size ${(html.length / 1e6).toFixed(2)} MB, ` +
  `${sum(bLens)} bld vertices, ${sum(rLens)} road vertices`);

console.log(fails === 0 ? "\nALL CHECKS PASSED" : `\n${fails} CHECK(S) FAILED`);
process.exit(fails === 0 ? 0 : 1);
