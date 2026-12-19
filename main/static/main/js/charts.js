/* Chart.js wrappers — data comes from Django (json_script), colors from the active theme. */
(function () {
  "use strict";
  if (!window.Chart) return;
  var charts = [];

  function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
  function palette() {
    return { text: css("--muted"), grid: css("--chart-grid"), primary: css("--primary"), accent: css("--accent"),
      danger: css("--danger"), success: css("--success"), warning: css("--warning"), info: css("--info"), surface: css("--surface") };
  }
  function baseOptions(p) {
    return {
      responsive: true, maintainAspectRatio: false, animation: { duration: 700 },
      plugins: { legend: { labels: { color: p.text, font: { family: "IBM Plex Sans Arabic" }, usePointStyle: true, boxWidth: 8 } },
        tooltip: { rtl: true, titleFont: { family: "IBM Plex Sans Arabic" }, bodyFont: { family: "IBM Plex Sans Arabic" } } },
      scales: {
        x: { ticks: { color: p.text, maxRotation: 0, autoSkipPadding: 12 }, grid: { display: false }, border: { display: false } },
        y: { beginAtZero: true, ticks: { color: p.text, precision: 0 }, grid: { color: p.grid }, border: { display: false } },
      },
    };
  }
  function alpha(hex, a) {
    var h = hex.replace("#", "");
    if (h.length !== 6) return hex;
    return "rgba(" + parseInt(h.substr(0, 2), 16) + "," + parseInt(h.substr(2, 2), 16) + "," + parseInt(h.substr(4, 2), 16) + "," + a + ")";
  }

  var builders = {
    trend: function (ctx, data, p) {
      return new Chart(ctx, { type: "line", data: { labels: data.labels, datasets: [
        { label: "مفقودات", data: data.lost, borderColor: p.danger, backgroundColor: alpha(p.danger, 0.08), fill: true, tension: 0.35, cubicInterpolationMode: "monotone", pointRadius: 0, pointHoverRadius: 4, borderWidth: 2 },
        { label: "موجودات", data: data.found, borderColor: p.accent, backgroundColor: alpha(p.accent, 0.12), fill: true, tension: 0.35, cubicInterpolationMode: "monotone", pointRadius: 0, pointHoverRadius: 4, borderWidth: 2 },
      ] }, options: baseOptions(p) });
    },
    categories: function (ctx, data, p) {
      var o = baseOptions(p); o.indexAxis = "y"; o.scales.x.stacked = true; o.scales.y.stacked = true;
      o.scales.x.grid = { color: p.grid }; o.scales.y.grid = { display: false };
      return new Chart(ctx, { type: "bar", data: { labels: data.labels, datasets: [
        { label: "مفقودات", data: data.lost, backgroundColor: alpha(p.danger, 0.75), borderRadius: 6, barThickness: 16 },
        { label: "موجودات", data: data.found, backgroundColor: p.accent, borderRadius: 6, barThickness: 16 },
      ] }, options: o });
    },
    locations: function (ctx, data, p) {
      var o = baseOptions(p); delete o.scales;
      o.cutout = "68%"; o.plugins.legend.position = "bottom";
      var colors = [p.primary, p.accent, p.info, p.warning, p.success, p.danger, "#8B5CF6", "#94A3B8"];
      return new Chart(ctx, { type: "doughnut", data: { labels: data.labels, datasets: [
        { data: data.values, backgroundColor: colors, borderColor: p.surface, borderWidth: 3 } ] }, options: o });
    },
    statuses: function (ctx, data, p) {
      var map = { OPEN: p.info, UNDER_REVIEW: p.warning, MATCHED: p.accent, VERIFIED: p.success, RETURNED: p.primary, CLOSED: "#94A3B8" };
      var o = baseOptions(p); o.plugins.legend.display = false;
      return new Chart(ctx, { type: "bar", data: { labels: data.labels, datasets: [
        { data: data.values, backgroundColor: data.keys.map(function (k) { return map[k]; }), borderRadius: 8, barThickness: 26 } ] }, options: o });
    },
  };

  function render() {
    charts.forEach(function (c) { c.destroy(); });
    charts = [];
    var source = document.getElementById("chart-data");
    if (!source) return;
    var all = JSON.parse(source.textContent);
    var p = palette();
    Chart.defaults.font.family = "IBM Plex Sans Arabic, Inter, sans-serif";
    document.querySelectorAll("canvas[data-chart]").forEach(function (canvas) {
      var key = canvas.getAttribute("data-chart");
      if (builders[key] && all[key]) charts.push(builders[key](canvas, all[key], p));
    });
  }
  render();
  window.addEventListener("trace:themechange", function () { setTimeout(render, 30); });
})();
