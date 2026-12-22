// Day or night before the first paint, so a night visit never flashes white. Each account keeps its own choice
// (tms.theme.<user_id>); signed out, the last choice made on this browser; otherwise the device's own setting.
// A classic script, run from <head>.
(function () {
  var saved = null;
  try {
    var user = JSON.parse(window.sessionStorage.getItem("tms.user") || "null");
    saved = (user && window.localStorage.getItem("tms.theme." + user.user_id)) || window.localStorage.getItem("tms.theme.last");
  } catch (e) { saved = null; }
  var dark = saved ? saved === "dark" : Boolean(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
})();
