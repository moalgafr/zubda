// Runs before the first paint, so a saved theme or language never flashes the wrong way.
(function () {
  var root = document.documentElement;
  try {
    root.dataset.theme = localStorage.getItem("zubda.theme") || "night";
    var ui = localStorage.getItem("zubda.ui") || (/^ar\b/.test(navigator.language) ? "ar" : "en");
    root.lang = ui;
    root.dir = ui === "ar" ? "rtl" : "ltr";
  } catch (e) {}
})();
