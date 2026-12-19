"use strict";
// Applies stored appearance attributes before first paint. No network, no secrets.
(() => {
  const palettes = [
    "indigo", "teal", "amber", "rose", "emerald", "slate",
    "cyrus-gold", "sapphire", "amethyst", "copper", "forest", "aurora",
  ];
  let mode = "system",
    palette = "cyrus-gold",
    motion = "on";
  try {
    mode = localStorage.getItem("cyrusasha.desk.mode") || "system";
    palette = localStorage.getItem("cyrusasha.desk.palette") || "cyrus-gold";
    motion = localStorage.getItem("cyrusasha.desk.motion") || "on";
  } catch {
    /* storage is optional */
  }
  if (!["system", "light", "dark"].includes(mode)) mode = "system";
  if (!palettes.includes(palette)) palette = "cyrus-gold";
  const dark =
    mode === "dark" ||
    (mode === "system" && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
  const root = document.documentElement;
  root.dataset.mode = dark ? "dark" : "light";
  root.dataset.theme = palette;
  root.dataset.motion = motion === "off" ? "off" : "on";
  root.dataset.modeChoice = mode;
})();
