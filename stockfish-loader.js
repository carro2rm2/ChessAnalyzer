/* Stockfish 19 lite, single-threaded browser worker loader.
   The matching WASM file is fetched from the same pinned npm release.
   Stockfish.js is GPL-3.0: https://github.com/nmrugg/stockfish.js */
self.Module = self.Module || {};
self.Module.locateFile = function (path) {
  if (path.endsWith(".wasm")) {
    return "https://cdn.jsdelivr.net/npm/stockfish@19.0.2/bin/stockfish-19-lite-single.wasm";
  }
  return path;
};
importScripts("https://cdn.jsdelivr.net/npm/stockfish@19.0.2/bin/stockfish-19-lite-single.js");
