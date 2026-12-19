/* Stockfish 19 ASM-JS fallback.
   This build has no WASM dependency, so it avoids the failing WASM bootstrap.
   It is slower than the lite WASM build but works on ordinary static hosting.
   Stockfish.js is GPL-3.0: https://github.com/nmrugg/stockfish.js */
const roots = [
  "https://cdn.jsdelivr.net/npm/stockfish@19.0.2/bin/stockfish-19-asm.js",
  "https://unpkg.com/stockfish@19.0.2/bin/stockfish-19-asm.js"
];
let loaded = false;
let lastError = "";
for (const url of roots) {
  try {
    self.postMessage("info string Loading the compatibility build of Stockfish 19 (no WASM required)...");
    importScripts(url);
    loaded = true;
    break;
  } catch (error) {
    lastError = String(error && (error.message || error));
    self.postMessage("info string Engine source failed: " + lastError);
  }
}
if (!loaded) {
  self.postMessage("info string Stockfish loader failed: " + lastError);
  throw new Error("Could not load the Stockfish compatibility engine from either CDN. " + lastError);
}
