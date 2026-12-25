// The window on a website: a browser that can't read the shapes or lay out the page says so, instead of an error or half a page.
// It is written so that such a browser can read it.
(function () {
  if (window.DecompressionStream && window.CSS && CSS.supports("container-type: size")) return;
  document.documentElement.setAttribute("data-old", ""); // src/try/main.tsx draws nothing then
  document.addEventListener("DOMContentLoaded", function () {
    document.getElementById("root").innerHTML = '<div class="load" role="alert"><p class="late now">This browser is too old for Open Maker. Try a newer one, or get the free app.<br><a href="/open-maker">Get the free app</a></p></div>';
  });
})();
