/* Stockfish 19 lite single-threaded loader.
   Stockfish.js is GPL-3.0: https://github.com/nmrugg/stockfish.js */
const roots = [
  "https://cdn.jsdelivr.net/npm/stockfish@19.0.2/bin/",
  "https://unpkg.com/stockfish@19.0.2/bin/"
];
let loaded = false;
let lastError = "";
for (const root of roots) {
  try {
    const wasmUrl = root + "stockfish-19-lite-single.wasm";
    self.Module = {
      locateFile: function (path, prefix) {
        return path.endsWith(".wasm") ? wasmUrl : (prefix || "") + path;
      },
      print: function (line) { self.postMessage(String(line)); },
      printErr: function (line) { self.postMessage("info string engine: " + String(line)); }
    };
    self.postMessage("info string Loading Stockfish from " + root);
    importScripts(root + "stockfish-19-lite-single.js");
    loaded = true;
    break;
  } catch (error) {
    lastError = String(error && (error.message || error));
    self.postMessage("info string CDN load failed: " + lastError);
  }
}
if (!loaded) {
  self.postMessage("info string Stockfish loader failed: " + lastError);
  throw new Error("Could not load Stockfish engine JavaScript from either CDN. " + lastError);
}
