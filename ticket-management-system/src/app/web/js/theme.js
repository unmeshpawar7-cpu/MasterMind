// Day or night before the first paint, so a night visit never flashes white:
// the choice saved by the switch, otherwise the device's own setting. A classic script, run from <head>.
(function () {
  var saved = null;
  try { saved = window.localStorage.getItem("tms.theme"); } catch (e) { saved = null; }
  var dark = saved ? saved === "dark" : Boolean(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
})();
