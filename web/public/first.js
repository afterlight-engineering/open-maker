/* The look and the theme, before the first picture, so that nobody sees a white flash at night. The page does it once more, and
   properly: src/start/look.ts and src/themes/on.ts. It stands in a file of its own, because the page runs no script from within itself. */
(function () {
  try {
    var root = document.documentElement;
    if (/OpenMakerApp/.test(navigator.userAgent)) root.dataset.app = ""; // its window keeps the usual sizes on every screen (src/sizes.css)
    var look = localStorage.getItem("open-maker.look");
    if (look !== "light" && look !== "dark") look = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    root.dataset.look = look;
    var colours = (JSON.parse(localStorage.getItem("open-maker.theme-first")) || {})[look];
    if (!colours) return;
    root.dataset.theme = "";
    for (var name in colours) if (/^--[a-z-]+$/.test(name)) root.style.setProperty(name, colours[name]);
  } catch {
    // Then the page does it a moment later.
  }
})();
