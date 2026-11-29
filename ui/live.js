"use strict";
// live.js — «как в настоящем бенчмарке»: что именно сейчас нагружается, нагрузка/температура/мощность/частота, графики за последние секунды.
(function () {
  const TAGS = { "CPU": "#e07070", "GPU": "#6fd08c", "ОЗУ": "#e0b84d", "ДИСК": "#4d86d6", "—": "#888" };
  function draw(cv, series, opts) {
    opts = opts || {}; const c = cv.getContext("2d"), w = cv.width = cv.clientWidth * 2, h = cv.height = cv.clientHeight * 2; c.clearRect(0, 0, w, h);
    c.strokeStyle = "#333"; c.lineWidth = 1; for (let i = 1; i < 4; i++) { c.beginPath(); c.moveTo(0, h * i / 4); c.lineTo(w, h * i / 4); c.stroke(); }
    series.forEach(s => {
      const d = s.d; const v = d.filter(x => x != null); if (v.length < 2) return;
      const mn = s.min != null ? s.min : Math.min(...v), mx = s.max != null ? s.max : Math.max(...v, mn + 1);
      c.strokeStyle = s.c; c.lineWidth = 2.5; c.beginPath(); let first = true;
      d.forEach((y, i) => { if (y == null) return; const px = i / Math.max(1, d.length - 1) * w, py = h - 6 - (y - mn) / (mx - mn) * (h - 12); first ? c.moveTo(px, py) : c.lineTo(px, py); first = false; }); c.stroke();
    });
  }
  const T = (v, u, d) => v == null ? "—" : (+v).toFixed(d == null ? 0 : d) + " " + u;
  window.drawSeries = draw;
  window.LiveBench = {
    html(id) {
      return `<div class="card live" id="${id}"><div class="row" style="margin-bottom:4px"><span class="tag" data-r="tag">—</span><b data-r="label" style="font-size:16px">Ожидание…</b><span class="dim" data-r="el" style="margin-left:auto"></span></div>
      <div class="dim" data-r="desc" style="margin-bottom:8px"></div><div class="progress"><i data-r="bar" style="width:0"></i></div>
      <div class="tiles" data-r="tiles"></div>
      <div class="lgrid"><div><div class="dim lg">Температура · мощность · частота CPU (последние 100 с)</div><canvas class="chart" data-r="c1"></canvas><div class="dim lgd" data-r="leg1"></div></div>
      <div><div class="dim lg" data-r="t2">Скорость текущего теста</div><canvas class="chart" data-r="c2"></canvas><div class="dim lgd" data-r="leg2"></div></div></div></div>`;
    },
    async update(root) {
      if (!root) return; const q = s => root.querySelector(`[data-r=${s}]`);
      const d = await api.get("/api/bench/live"); const j = d.job, s = d.sensors || {}, hist = d.history || [];
      const run = j.state === "running";
      q("tag").textContent = j.stageTag || "—"; q("tag").style.background = TAGS[j.stageTag] || "#888";
      q("label").textContent = run ? `${j.stageLabel || j.stage || "…"}${j.stageTotal ? `  (этап ${j.stageIndex} из ${j.stageTotal})` : ""}` : j.state === "done" ? "Замер завершён" : j.state === "error" ? "Ошибка: " + j.error : "Ожидание запуска";
      q("desc").textContent = run ? (j.stageDesc || "") + (j.needsGpu ? " — идёт в окне GPU-теста" : "") : "";
      q("el").textContent = run && j.stageStart ? "этап: " + Math.max(0, Math.round(Date.now() / 1000 - j.stageStart)) + " с" : "";
      q("bar").style.width = (j.progress || 0) + "%";
      const tile = (l, v, sub) => `<div class="tile"><div class="l">${l}</div><div class="v">${v}</div>${sub ? `<div class="l">${sub}</div>` : ""}</div>`;
      const hot = s.cpuTempC >= 93 ? "color:#ff7b7b" : s.cpuTempC >= 85 ? "color:#ffd27a" : "";
      q("tiles").innerHTML = tile("Загрузка CPU", T(s.cpuLoad, "%"), s.cpuPerfPct != null ? "производительность " + T(s.cpuPerfPct, "%") : "") +
        `<div class="tile"><div class="l">Температура CPU</div><div class="v" style="${hot}">${T(s.cpuTempC, "°C")}</div><div class="l">предел 100 °C</div></div>` +
        tile("Мощность CPU", T(s.cpuPowerW, "Вт"), s.cpuClockMHz ? "частота ядер " + T(s.cpuClockMHz / 1000, "ГГц", 2) : "") +
        (s.gpuLoad != null || s.gpuTempC != null ? tile("GPU", T(s.gpuLoad, "%"), (s.gpuTempC != null ? T(s.gpuTempC, "°C") + " · " : "") + (s.gpuClockMHz ? T(s.gpuClockMHz, "МГц") : "")) : "") +
        (s.nvmeTempC != null ? tile("Диск (NVMe)", T(s.nvmeTempC, "°C")) : "") + (s.fanRpm ? tile("Вентилятор", T(s.fanRpm, "об/мин")) : "");
      draw(q("c1"), [{ c: "#ff7b7b", d: hist.map(x => x.cpuTempC), min: 40, max: 100 }, { c: "#e0b84d", d: hist.map(x => x.cpuPowerW), min: 0, max: 70 }, { c: "#6fd08c", d: hist.map(x => x.cpuClockMHz), min: 0, max: 5500 }]);
      q("leg1").innerHTML = '<span style="color:#ff7b7b">■ температура (40–100 °C)</span> &nbsp; <span style="color:#e0b84d">■ мощность (0–70 Вт)</span> &nbsp; <span style="color:#6fd08c">■ частота (0–5,5 ГГц)</span>';
      // график скорости текущего теста
      const tk = d.ticks || []; let ser = [], lab = "Скорость текущего теста";
      if (tk.length) {
        const last = tk[tk.length - 1];
        if (last.rate !== undefined && last.t !== undefined) { ser = [{ c: "#4d86d6", d: tk.map(x => x.rate) }]; lab = "Пропускная способность по секундам (падение = троттлинг)"; }
        else if (last.mbs !== undefined) { ser = [{ c: "#4d86d6", d: tk.map(x => x.mbs) }]; lab = "Скорость диска, МБ/с по секундам"; }
        else if (last.fps !== undefined) { ser = [{ c: "#4d86d6", d: tk.map(x => x.fps) }]; lab = "Кадров в секунду (ffmpeg)"; }
        else if (last.frameMs !== undefined) { ser = [{ c: "#4d86d6", d: tk.map(x => x.frameMs) }]; lab = "Время кадра, мс (симуляция)"; }
        else if (last.rate !== undefined) { ser = [{ c: "#4d86d6", d: tk.map(x => x.rate) }]; lab = "Скорость по ядрам, операций/с"; }
      }
      q("t2").textContent = lab; draw(q("c2"), ser);
      const lv = tk.length ? tk[tk.length - 1] : null; q("leg2").textContent = lv ? "сейчас: " + Object.entries(lv).filter(([k]) => !["ev", "test"].includes(k)).map(([k, v]) => k + " " + (typeof v === "number" ? +v.toFixed(1) : v)).join(" · ") : (run ? "данные появятся в ходе теста" : "");
    },
  };
})();
