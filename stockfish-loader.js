/* Stockfish 19 lite, single-threaded browser worker loader.
   The matching WASM file is fetched from a pinned npm release.
   Stockfish.js is GPL-3.0: https://github.com/nmrugg/stockfish.js */
const stockfishCdnRoots = [
  "https://cdn.jsdelivr.net/npm/stockfish@19.0.2/bin/",
  "https://unpkg.com/stockfish@19.0.2/bin/"
];
let stockfishLoaded = false;
for (const root of stockfishCdnRoots) {
  try {
    self.Module = self.Module || {};
    self.Module.locateFile = function (path) {
      return path.endsWith(".wasm") ? root + "stockfish-19-lite-single.wasm" : path;
    };
    importScripts(root + "stockfish-19-lite-single.js");
    stockfishLoaded = true;
    break;
  } catch (error) {
    // Try the alternate CDN if the first script request fails.
  }
}
if (!stockfishLoaded) {
  throw new Error("Could not load Stockfish from either configured CDN.");
}
