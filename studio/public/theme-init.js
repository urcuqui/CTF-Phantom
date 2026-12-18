// Applies the stored theme before first paint (external file: the CSP forbids inline scripts).
(function () {
  var pref = "system";
  try { pref = window.localStorage.getItem("ctf-phantom-studio:theme") || "system"; } catch (e) { /* storage blocked */ }
  var dark = pref === "dark" || (pref !== "light" && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
})();
