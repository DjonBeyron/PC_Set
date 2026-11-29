"use strict";
// ───────── утилиты ─────────
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const api = {
  async get(p) { const r = await fetch(p); const j = await r.json(); if (!r.ok) throw new Error(j.error || r.status); return j; },
  async post(p, b) { const r = await fetch(p, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b || {}) }); const j = await r.json(); if (!r.ok) throw new Error(j.error || r.status); return j; },
};
function toast(msg, ms = 5000) { const d = document.createElement("div"); d.textContent = msg; $("#toast").append(d); setTimeout(() => d.remove(), ms); }
const fmt = (v, d = 1) => v == null ? "—" : (typeof v === "number" ? (Math.abs(v) >= 1000 ? Math.round(v).toLocaleString("ru") : +v.toFixed(d)) : v);
const sevIcon = { crit: "⛔", warn: "⚠️", info: "ℹ️" };
let S = {}, tab = "overview", pollTimer = null, gpuRunning = false;

const ICONS = {
  cpu: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><rect x="6" y="6" width="12" height="12" rx="1"/><rect x="9.5" y="9.5" width="5" height="5"/><path d="M9 3v3M12 3v3M15 3v3M9 18v3M12 18v3M15 18v3M3 9h3M3 12h3M3 15h3M18 9h3M18 12h3M18 15h3"/></svg>',
  ram: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><rect x="2" y="7" width="20" height="9" rx="1"/><path d="M5 16v3M9 16v3M13 16v3M17 16v3M6 10v3M10 10v3M14 10v3M18 10v3"/></svg>',
  gpu: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><rect x="2" y="6" width="19" height="11" rx="1"/><circle cx="9" cy="11.5" r="3"/><circle cx="9" cy="11.5" r=".6"/><path d="M15 9h3M15 12h3M4 17v3M21 9v5"/></svg>',
  disk: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 15h6M17 15h.01"/><circle cx="12" cy="9.5" r="1.2"/></svg>',
  board: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><rect x="3" y="3" width="18" height="18" rx="1.5"/><rect x="7" y="7" width="5" height="5"/><path d="M15 7h3M15 10h3M7 16h10"/></svg>',
  monitor: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><rect x="3" y="4" width="18" height="12" rx="1"/><path d="M8 20h8M12 16v4"/></svg>',
  net: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M2 9a15 15 0 0 1 20 0M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0"/><circle cx="12" cy="19" r=".8"/></svg>',
  battery: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><rect x="2" y="8" width="17" height="9" rx="1.5"/><path d="M21 11v3M6 11v3M10 11v3"/></svg>',
  os: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M3 5l8-1.3v8H3zM13 3.5L21 2v9.7h-8zM3 13h8v8l-8-1.3zM13 13h8v9l-8-1.5z"/></svg>',
  driver: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M14 4l6 6-9 9H5v-6zM12 6l6 6"/></svg>',
  proc: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M3 12h4l2-6 4 12 2-6h6"/></svg>',
  power: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M12 3v9M6.5 6.5a8 8 0 1 0 11 0"/></svg>',
};

// ───────── вкладки ─────────
const TABS = [["overview", "Обзор"], ["hardware", "Железо"], ["sensors", "Датчики"], ["bench", "Бенчмарк"], ["history", "История"], ["engineer", "🛠 Инженер"], ["recs", "📌 Рекомендации"], ["repo", "Логи в репо"], ["settings", "Настройки"]];
function renderTabs() { $("#tabs").innerHTML = TABS.map(([k, l]) => `<button data-act="tab" data-k="${k}" class="${k === tab ? "on" : ""}">${l}</button>`).join(""); }
async function go(k) { tab = k; renderTabs(); clearInterval(pollTimer); pollTimer = null; $("#view").innerHTML = '<p class="dim">Загрузка…</p>'; try { await VIEWS[k](); } catch (e) { $("#view").innerHTML = `<div class="card">Ошибка: ${esc(e.message)}</div>`; } }
async function refreshState() {
  S = await api.get("/api/state");
  $("#ver").textContent = "v" + S.version; $("#ver").title = "Папка: " + S.root + " · pid " + S.pid + " · 1 клик — обновление, 2 клика — отправить логи";
  const b = $("#adminBadge"); b.className = "badge " + (S.admin ? "ok" : "no"); b.textContent = S.admin ? "● администратор" : "○ без прав админа — нажмите";
  b.dataset.act = S.admin ? "" : "elevate";
  const msgs = [];
  if (S.bootVersion && S.bootVersion !== S.version) msgs.push('Файлы обновлены до ' + S.version + ', но работает старый код (' + S.bootVersion + '). <button class="small" data-act="restartApp">Перезапустить приложение</button>');
  if (!S.windows) msgs.push("Режим разработки (не Windows): часть данных и тестов недоступна.");
  if (S.windows && !S.components.lhm.installed) msgs.push("Датчики температур/частот/мощности: установите LibreHardwareMonitor (Настройки → Компоненты).");
  if (!S.components.ffmpeg.installed) msgs.push("Монтажные тесты: установите ffmpeg (Настройки → Компоненты).");
  $("#banner").innerHTML = msgs.map(m => m.startsWith("Файлы обновлены") ? m : esc(m)).join("<br>");
}

// ───────── Обзор ─────────
const VIEWS = {};
function bar(pct, label, ind) { return `<div class="progress ${ind ? "ind" : ""}"><i style="width:${ind ? 100 : pct}%"></i></div><div class="dim">${esc(label || "")}${ind ? "" : " — " + pct + "%"}</div>`; }
function snapBar() { const j = S.snapshotJob || {}; if (j.state === "running") return `<div class="card"><b>Сбор данных о системе</b>${bar(j.pct || 0, j.label)}</div>`; if (j.state === "error") return `<div class="sev crit"><div>⛔</div><div><b>Сбор данных не удался</b><div class="d">${esc(j.error)}</div></div></div>`; return ""; }
function reqCard() {
  const rq = S.requirements || []; if (!rq.some(r => !r.ok)) return "";
  const row = r => { const p = r.progress || {}; let st;
    if (r.ok) st = '<span class="pill applied">установлено</span>';
    else if (p.error) st = `<span class="pill failed">ошибка</span> <span class="dim">${esc(p.error)}</span>`;
    else if (p.total) st = bar(Math.round(100 * p.got / p.total), "скачивание " + (p.got / 1048576).toFixed(1) + " / " + (p.total / 1048576).toFixed(1) + " МБ");
    else if (p.msg !== undefined && !p.done) st = bar(0, "выполняется… (" + (p.msg || "прогресс недоступен") + ")", true);
    else st = `<span class="pill">не установлено</span> <span class="dim">${esc(r.hint || (r.needAdmin && !S.admin ? "нужны права администратора" : ""))}</span>`;
    return `<tr><td>${r.ok ? "✅" : "⬜"} <b>${esc(r.title)}</b></td><td style="width:55%">${st}</td></tr>`; };
  return `<div class="card"><h3 style="margin-top:0">Для полной работы не хватает</h3><table>${rq.map(row).join("")}</table>
    <div class="row" style="margin-top:10px"><button data-act="setupStart" ${S.setupRunning ? "disabled" : ""}>${S.setupRunning ? "Идёт установка…" : "⬇ Скачать и установить недостающее"}</button><span class="dim">Всё бесплатное, с GitHub. Окон не будет — прогресс виден здесь.</span></div></div>`;
}
async function tickOverview() {
  if (tab !== "overview") return; const had = S.hasSnapshot; await refreshState();
  const a = $("#snapHolder"), b = $("#reqHolder"); if (a) a.innerHTML = snapBar(); if (b) b.innerHTML = reqCard();
  if (S.hasSnapshot !== had || (!had && S.snapshotJob.state === "done")) return go("overview");
  const f = $("#findHolder"); if (f && (tickOverview.n = (tickOverview.n || 0) + 1) % 3 === 0) { const fnd = await api.get("/api/findings"); f.innerHTML = findHtml(fnd); }
}
VIEWS.overview = async () => {
  await refreshState();
  const snap = await api.get("/api/snapshot"); const fnd = await api.get("/api/findings");
  const v = $("#view");
  pollTimer = setInterval(tickOverview, 1000);
  if (!snap.os) {
    v.innerHTML = `<h2>Первичный сбор данных</h2><div id="snapHolder">${snapBar() || '<div class="card dim">Запуск…</div>'}</div><div id="reqHolder">${reqCard()}</div>`; return;
  }
  const cpu = (snap.cpu || [])[0] || {}, gpus = snap.gpu || [];
  v.innerHTML = `
  <div class="row"><h2 style="margin:0;flex:1">${esc(snap.system.manufacturer)} ${esc(snap.system.model)}</h2>
    <button data-act="snapshot">⟳ Обновить снимок системы</button></div>
  <div id="snapHolder">${snapBar()}</div><div id="reqHolder">${reqCard()}</div>
  <div class="tiles">
    <div class="tile"><div class="l">Процессор</div><div class="v" style="font-size:15px">${esc(cpu.name)}</div><div class="l">${cpu.cores} ядер / ${cpu.threads} потоков</div></div>
    <div class="tile"><div class="l">Память</div><div class="v">${fmt(snap.system.totalRamGB)} ГБ</div><div class="l">${(snap.ram.modules || []).length} планок, ${esc(((snap.ram.modules || [])[0] || {}).configuredMHz || "?")} МГц</div></div>
    <div class="tile"><div class="l">Видео</div><div class="v" style="font-size:15px">${gpus.map(g => esc(g.name)).join("<br>") || "—"}</div></div>
    <div class="tile"><div class="l">Windows</div><div class="v" style="font-size:15px">${esc(snap.os.caption)}</div><div class="l">сборка ${esc(snap.os.build)}, аптайм ${fmt(snap.os.uptimeHours)} ч</div></div>
    <div class="tile"><div class="l">Схема питания</div><div class="v" style="font-size:14px">${esc(((snap.settings || {}).activePowerPlan || "").replace(/.*\(|\).*/g, "") || "?")}</div></div>
  </div>
  <h3>Найденные проблемы и замечания (${fnd.length})</h3>
  <div id="findHolder">${findHtml(fnd)}</div>
  <p class="dim">Снимок: ${esc(snap.collectedAt)}. Выводы пересчитываются автоматически (питание — в реальном времени); полный разбор — после загрузки логов в репозиторий.</p>`;
};
function findHtml(fnd) { return `${fnd.length ? fnd.map(f => `<div class="sev ${f.severity}"><div>${sevIcon[f.severity] || ""}</div><div><b>${esc(f.title)}</b><div class="d">${esc(f.detail)}</div>${f.fix ? `<div class="d">Проверяется в <a href="#" data-act="tab" data-k="engineer">режиме инженера</a></div>` : ""}</div></div>`).join("") : '<div class="card dim">Явных проблем по снимку не найдено. Запустите бенчмарк — он выявляет троттлинг и просадки.</div>'}`; }

// ───────── Железо ─────────
function kv(obj, depth = 0) {
  if (obj == null) return "—";
  if (Array.isArray(obj)) { if (!obj.length) return "—"; if (typeof obj[0] !== "object") return obj.map(esc).join(", "); return obj.map(o => `<div style="margin-bottom:6px;padding-left:8px;border-left:2px solid #444">${kv(o, depth + 1)}</div>`).join(""); }
  if (typeof obj === "object") return `<table class="kv">${Object.entries(obj).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${kv(v, depth + 1)}</td></tr>`).join("")}</table>`;
  return esc(obj);
}
VIEWS.hardware = async () => {
  const s = await api.get("/api/snapshot"); window._snap = s;
  if (!s.os) { $("#view").innerHTML = '<div class="card">Снимка ещё нет — вернитесь на «Обзор».</div>'; return; }
  const cards = [
    ["cpu", "Процессор", (s.cpu[0] || {}).name, "cpu"], ["ram", "Память", `${s.system.totalRamGB} ГБ`, "ram"], ["gpu", "Видеокарта", (s.gpu || []).map(g => g.name).join(" · "), "gpu"],
    ["disk", "Накопители", (s.disks || []).map(d => d.name).join(" · "), "disks"], ["board", "Материнская плата / BIOS", `${s.system.boardVendor || ""} ${s.system.boardModel || ""}`, "system"],
    ["monitor", "Мониторы", (s.monitors || []).map(m => m.name).filter(Boolean).join(" · ") || "—", "monitors"], ["net", "Сеть", (s.network || []).map(n => n.desc).join(" · "), "network"],
    ["battery", "Батарея", s.battery ? `износ ${s.battery.wearPct ?? "?"}%` : "нет", "battery"], ["os", "Windows", s.os.caption, "os"],
    ["driver", "Драйверы / проблемные устройства", `${(s.problemDevices || []).length} проблем`, "drivers"], ["proc", "Процессы и автозагрузка", `${(s.startup || []).length} в автозагрузке`, "procs"],
    ["power", "Настройки Windows (питание, игры, защита)", "влияют на скорость", "settings"]];
  const ageMin = s.collectedAt ? Math.round((Date.now() - new Date(s.collectedAt).getTime()) / 60000) : null; await refreshState(); const pw = S.power || {};
  $("#view").innerHTML = `<h2>Железо</h2><p class="dim">Снимок от ${esc((s.collectedAt || "").replace("T", " "))}${ageMin != null && ageMin > 10 ? ` — <b style="color:#ffb86b">устарел на ${ageMin} мин</b> <button class="small" data-act="snapshot">обновить</button>` : ""}. Питание сейчас (живое): ${pw.onAC === true ? "от сети" : pw.onAC === false ? "от батареи" : "н/д"}${pw.batteryPct != null ? ", заряд " + pw.batteryPct + "%" : ""}. Нажмите на иконку — откроются все характеристики.</p><div class="grid">${cards.map(([ic, t, sub, key]) => `<div class="hw" data-act="hw" data-k="${key}">${ICONS[ic]}<div><b>${t}</b><span>${esc(sub)}</span></div></div>`).join("")}</div>`;
};
function hwDetail(k) {
  const s = window._snap; const T = { cpu: ["Процессор", s.cpu], ram: ["Память", s.ram], gpu: ["Видеокарта", { gpu: s.gpu, nvidiaSmi: s.nvidiaSmi }], disks: ["Накопители", { disks: s.disks, volumes: s.volumes }],
    system: ["Система / плата / BIOS", s.system], monitors: ["Мониторы", s.monitors], network: ["Сеть", s.network], battery: ["Батарея", s.battery || "нет"], os: ["Windows", s.os],
    drivers: ["Драйверы", { problemDevices: s.problemDevices, keyDrivers: s.keyDrivers }], procs: ["Процессы", { topProcesses: s.topProcesses, startup: s.startup, services: s.services }], settings: ["Настройки Windows", s.settings] }[k];
  $("#modalBody").innerHTML = `<h2>${T[0]}</h2>${kv(T[1])}`; $("#modal").classList.remove("hidden");
}

// ───────── Датчики ─────────
function spark(cv, data, color = "#4d86d6") {
  const c = cv.getContext("2d"), w = cv.width = cv.clientWidth * 2, h = cv.height = cv.clientHeight * 2; c.clearRect(0, 0, w, h);
  const d = data.filter(x => x != null); if (d.length < 2) return; const mn = Math.min(...d), mx = Math.max(...d, mn + 1);
  c.strokeStyle = color; c.lineWidth = 2; c.beginPath(); d.forEach((v, i) => { const x = i / (d.length - 1) * w, y = h - 3 - (v - mn) / (mx - mn) * (h - 6); i ? c.lineTo(x, y) : c.moveTo(x, y); }); c.stroke();
}
let telRange = 3600;
VIEWS.sensors = async () => {
  await refreshState();
  const tiles = [["cpuTempC", "CPU температура", "°C"], ["cpuClockMHz", "CPU частота (ср.)", "МГц"], ["cpuPowerW", "CPU мощность", "Вт"], ["cpuLoad", "CPU загрузка", "%"], ["cpuPerfPct", "CPU «Performance» (ограничение)", "%"],
    ["gpuTempC", "GPU температура", "°C"], ["gpuClockMHz", "GPU частота", "МГц"], ["gpuPowerW", "GPU мощность", "Вт"], ["gpuLoad", "GPU загрузка", "%"]];
  $("#view").innerHTML = `<h2>Датчики <small class="dim" id="lhmState"></small></h2><div class="tiles" id="tiles">${tiles.map(([k, l, u]) => `<div class="tile" data-k="${k}"><div class="l">${l}</div><div class="v">—</div><canvas></canvas></div>`).join("")}</div><div id="gpuThr"></div>
  <h3>История (пишется всегда, даже вне тестов)</h3>
  <div class="row" id="telBtns">${[[900, "15 мин"], [3600, "1 час"], [21600, "6 часов"], [86400, "24 часа"]].map(([s, l]) => `<button class="small ${telRange === s ? "" : "ghost"}" data-act="telRange" data-s="${s}">${l}</button>`).join("")}<span class="dim" id="telInfo"></span></div>
  <canvas class="chart" id="telChart" style="height:200px"></canvas><div class="dim lgd"><span style="color:#ff7b7b">■ температура CPU (макс.)</span> &nbsp; <span style="color:#e0b84d">■ мощность (макс., 0–70 Вт)</span> &nbsp; <span style="color:#6fd08c">■ загрузка CPU, %</span> &nbsp; <span style="color:#4d86d6">■ память, %</span></div>
  <div id="telSpikes"></div>
  <h3>Все датчики</h3><div class="row"><input type="text" id="sFilter" placeholder="фильтр…"></div><div id="allSens"></div>`;
  const loadTel = async () => { if (tab !== "sensors") return; const d = await api.get("/api/telemetry?range=" + telRange); const el = $("#telChart"); if (!el) return; const P = d.points || [];
    drawSeries(el, [{ c: "#ff7b7b", d: P.map(x => x.T), min: 30, max: 100 }, { c: "#e0b84d", d: P.map(x => x.W), min: 0, max: 70 }, { c: "#6fd08c", d: P.map(x => x.L), min: 0, max: 100 }, { c: "#4d86d6", d: P.map(x => x.M), min: 0, max: 100 }]);
    $("#telInfo").textContent = d.count ? ` записей: ${d.count}, скачков температуры (+15 °C за секунды): ${d.spikeCount}` : " данных пока нет (запись началась с запуска приложения)";
    const fm = t => new Date(t * 1000).toLocaleTimeString("ru");
    $("#telSpikes").innerHTML = d.spikeCount ? `<h3>Скачки температуры${(d.triggers || []).length ? " · чаще всего их вызывает: " + d.triggers.map(([n, c]) => `<b>${esc(n)}</b> ×${c}`).join(", ") : ""}</h3><table><tr><th>Время</th><th class="n">Было</th><th class="n">Пик</th><th class="n">Мощность</th><th class="n">Частота</th><th class="n">Загрузка</th><th>Грузил CPU</th></tr>${d.spikes.slice().reverse().slice(0, 15).map(s => `<tr><td>${fm(s.t)}</td><td class="n">${s.base} °C</td><td class="n"><b>${s.peak} °C</b></td><td class="n">${s.W ?? "—"} Вт</td><td class="n">${s.C ?? "—"} МГц</td><td class="n">${s.L ?? "—"}%</td><td class="dim">${(s.top || []).map(p => esc(p[0]) + " " + p[1] + "%").join(", ") || "—"}</td></tr>`).join("")}</table><div class="dim">Скачок — быстрый рост температуры на ≥15 °C относительно последних секунд. Короткие (1–2 с) пики при загрузке в единицы процентов — нормальное поведение турбо-режима процессора.</div>` : ""; };
  await loadTel(); window._telTimer = setInterval(() => { if (tab !== "sensors") { clearInterval(window._telTimer); return; } loadTel().catch(() => { }); }, 5000);
  const upd = async () => {
    if (tab !== "sensors") return; const d = await api.get("/api/sensors"); const raw = d.raw || {};
    $("#lhmState").textContent = raw.lhm ? "(LibreHardwareMonitor активен)" : "(базовый режим: установите LibreHardwareMonitor и PawnIO в Настройках)";
    for (const [k, l, u] of tiles) { const t = $(`.tile[data-k=${k}]`); const v = d.summary[k]; t.querySelector(".v").textContent = v == null ? "—" : fmt(v) + " " + u; spark(t.querySelector("canvas"), d.history.map(x => x[k])); }
    const th = (d.summary.gpuThrottle || {}); $("#gpuThr").innerHTML = (th.thermal || th.power) ? `<div class="sev warn"><div>⚠️</div><div><b>GPU ограничена: ${th.thermal ? "температура " : ""}${th.power ? "питание" : ""}</b></div></div>` : "";
    const f = ($("#sFilter") || {}).value?.toLowerCase() || ""; const groups = {};
    (raw.sensors || []).forEach(s => { if (f && !(s.hw + s.type + s.name).toLowerCase().includes(f)) return; (groups[s.hw] = groups[s.hw] || []).push(s); });
    const unit = { Temperature: "°C", Clock: "МГц", Power: "Вт", Load: "%", Fan: "об/мин", Voltage: "В", Data: "ГБ", Factor: "", Throughput: "Б/с", Level: "%", Control: "%", Current: "А", Energy: "мВт·ч", SmallData: "МБ", Frequency: "Гц", Noise: "дБА" };
    $("#allSens").innerHTML = Object.entries(groups).map(([hw, l]) => `<details open><summary>${esc(hw)} <span class="dim">(${l.length})</span></summary><table><tr><th>Тип</th><th>Датчик</th><th class="n">Значение</th><th class="n">Мин</th><th class="n">Макс</th></tr>${l.map(s => `<tr><td>${esc(s.type)}</td><td>${esc(s.name)}</td><td class="n">${fmt(s.value, 2)} ${unit[s.type] || ""}</td><td class="n">${fmt(s.min, 1)}</td><td class="n">${fmt(s.max, 1)}</td></tr>`).join("")}</table></details>`).join("") || '<p class="dim">Нет данных датчиков (нужен LibreHardwareMonitor и права администратора).</p>';
  };
  await upd(); pollTimer = setInterval(upd, 1500);
};

// ───────── Бенчмарк ─────────
VIEWS.bench = async () => {
  await refreshState(); const b = S.bench; const runs = await api.get("/api/runs");
  $("#view").innerHTML = `<h2>Честный бенчмарк</h2>
  <div class="card"><p class="dim" style="margin-top:0">Нативные тесты (C# без внешних зависимостей) + ffmpeg (экспорт/эффекты, как в монтажных программах) + WebGL (GPU: игровая сцена и эффекты 4K). Во время замера ничего не запускайте, ноутбук — на зарядке. Для сравнения «до/после» используйте одни и те же настройки.</p>
  <div class="row">${Object.entries(S.suites).map(([k, l]) => `<label class="chk"><input type="checkbox" class="suite" value="${k}" ${S.defaultSuites.includes(k) ? "checked" : ""}> ${esc(l)}</label>`).join("")}</div>
  <div class="row"><select id="bPhase"><option value="before">ДО правок</option><option value="after">ПОСЛЕ правок</option><option value="other">Другое</option></select>
  <input type="text" id="bLabel" placeholder="Название замера (напр. «до оптимизации»)" style="flex:1;min-width:200px"><input type="text" id="bNote" placeholder="Условия (напр. «на морозе −20 °C», «на подставке»)" style="flex:1;min-width:200px"><button id="bStart" data-act="benchStart">▶ Запустить замер</button><button class="ghost" data-act="benchIdle" id="bIdle" title="Ничего не нагружает: пишет температуру, мощность, частоту и кто грузит CPU (≈1,5 мин). Не трогайте ПК.">🌡 Замерить ПК в простое</button><button class="ghost" data-act="benchCancel" id="bCancel">Стоп</button></div>
  <div id="bProg"></div></div>
  ${LiveBench.html("bLiveBox")}
  <div id="bLast"></div>
  <h3>Сохранённые замеры (${runs.length})</h3><div id="bRuns">${runsTable(runs)}</div>`;
  const tick = async () => { if (tab !== "bench") return; const st = await api.get("/api/bench/status"); renderProg(st); LiveBench.update($("#bLiveBox")).catch(() => { }); if (st.needsGpu && !gpuRunning) runGpu(); if (st.state === "done" && st.runId && !window._shown) { window._shown = st.runId; showRun(st.runId, "#bLast"); } if (st.state === "running") window._shown = null; };
  await tick(); pollTimer = setInterval(tick, 1500);
  if (b.state === "done" && b.runId) showRun(b.runId, "#bLast");
};
function runsTable(runs) { return runs.length ? `<table><tr><th>Дата</th><th>Фаза</th><th>Название</th><th>Итоги по группам</th><th></th></tr>${runs.slice().reverse().map(r => `<tr><td>${esc(r.ts.replace("T", " "))}</td><td>${esc({ before: "ДО", after: "ПОСЛЕ", other: "—" }[r.phase] || r.phase)}${S.baselineId === r.id ? ' <span class="pill applied">эталон</span>' : ""}</td><td>${esc(r.label || "")}</td><td class="mono">${Object.entries(r.scores || {}).map(([g, v]) => `${esc(g)} ${v}`).join(" · ")}</td><td><button class="small ghost" data-act="showRun" data-id="${r.id}">открыть</button></td></tr>`).join("")}</table>` : '<p class="dim">Замеров пока нет.</p>'; }
function renderProg(st) {
  const el = $("#bProg"); if (!el) return; const run = st.state === "running";
  $("#bStart").disabled = run; $("#bCancel").style.display = run ? "" : "none";
  if (st.state === "idle") { el.innerHTML = ""; return; }
  el.innerHTML = `<div class="progress"><i style="width:${st.progress || 0}%"></i></div><div>${run ? "Выполняется: <b>" + esc(st.stage) + "</b>" : st.state === "done" ? "✅ Готово" : st.state === "error" ? "❌ " + esc(st.error) : esc(st.state)}</div><div class="log">${esc((st.log || []).join("\n"))}</div>`;
}
async function runGpu() {
  gpuRunning = true; const ov = $("#gpuOverlay"); ov.classList.remove("hidden"); const bar = $("#gpuProg i");
  try {
    const sensT = setInterval(async () => { try { const d = await api.get("/api/sensors"); const s = d.summary || {}; $("#gpuSens").textContent = `CPU ${s.cpuTempC != null ? s.cpuTempC + " °C" : "—"} · ${s.cpuPowerW != null ? Math.round(s.cpuPowerW) + " Вт" : ""} · GPU ${s.gpuLoad != null ? Math.round(s.gpuLoad) + "%" : "—"} ${s.gpuTempC != null ? s.gpuTempC + " °C" : ""}`; } catch (e) { } }, 1000);
    const t0 = performance.now();
    const r = await GpuBench({ onProgress: (p, m) => { bar.style.width = Math.round(p * 100) + "%"; $("#gpuMsg").textContent = m; }, onFrame: f => { $("#gpuHud").textContent = `${f.fps.toFixed(0)} fps · ${f.ms.toFixed(1)} мс/кадр · прошло ${Math.round((performance.now() - t0) / 1000)} с`; } }).finally(() => clearInterval(sensT));
    $("#gpuInfo").textContent = r.renderer; await api.post("/api/bench/gpu", r);
  } catch (e) { toast("GPU-тест: " + e.message); await api.post("/api/bench/gpu", { error: e.message }); }
  ov.classList.add("hidden"); gpuRunning = false;
}
async function showRun(id, target) {
  const r = await api.get("/api/run?id=" + id); if (!r.id) return; const el = $(target); if (!el) return;
  const cmp = await api.get("/api/compare?a=" + id + "&b=" + id); const rows = cmp.rows.filter(x => x.after != null);
  const groups = {}; rows.forEach(x => (groups[x.group] = groups[x.group] || []).push(x));
  el.innerHTML = `<div class="card"><h3 style="margin-top:0">Результат: ${esc(r.label || r.id)} <span class="dim">${esc(r.ts.replace("T", " "))}</span></h3>
  <div class="scorebox">${Object.entries(r.scores || {}).map(([g, v]) => `<div class="tile"><div class="l">${esc(g)}</div><div class="v">${v}</div></div>`).join("")}</div>
  ${Object.entries(r.errors || {}).length ? `<div class="sev warn"><div>⚠️</div><div><b>Не выполнено:</b> ${Object.entries(r.errors).map(([k, v]) => esc(k + ": " + v)).join("; ")}</div></div>` : ""}
  ${(r.findings || []).map(f => `<div class="sev ${f.severity}"><div>${sevIcon[f.severity]}</div><div><b>${esc(f.title)}</b><div class="d">${esc(f.detail)}</div></div></div>`).join("")}
  ${Object.entries(groups).map(([g, l]) => `<h3>${esc(g)}</h3><table>${l.map(x => `<tr><td>${esc(x.label)}</td><td class="n">${fmt(x.after)} ${esc(x.unit)}</td></tr>`).join("")}</table>`).join("")}
  ${(r.results["cpu-mt"] || {}).timeline ? '<h3>Таймлайн нагрузки (устойчивость)</h3><canvas class="chart" id="chMt"></canvas><div class="dim" id="chLegend"></div>' : ""}
  ${(r.results.idle || {}).topProcesses ? `<h3>Простой: что грузит CPU</h3><table>${r.results.idle.topProcesses.slice(0, 8).map(p => `<tr><td>${esc(p.name)}</td><td class="n">${p.cpuPct}%</td></tr>`).join("") || "<tr><td class='dim'>ничего заметного</td></tr>"}</table>` : ""}
  ${r.results["gpu"] ? `<p class="dim">GPU: ${esc(r.results.gpu.renderer)}${r.results.gpu.software ? " — ПРОГРАММНЫЙ РЕНДЕР!" : ""}</p>` : ""}</div>`;
  if (!$("#chMt")) return;
  const st = (r.stages["cpu-mt"] || {}).sensors || {}; const tl = st.timeline || [];
  lineChart($("#chMt"), [{ l: "Пропускная способность CPU", c: "#4d86d6", d: (r.results["cpu-mt"] || {}).timeline || [] }, { l: "Частота CPU, МГц", c: "#6fd08c", d: tl.map(x => x.cpuClockMHz) }, { l: "Темп. CPU, °C", c: "#ff7b7b", d: tl.map(x => x.cpuTempC) }, { l: "Мощность CPU, Вт", c: "#e0b84d", d: tl.map(x => x.cpuPowerW) }]);
}
function lineChart(cv, series) {
  const c = cv.getContext("2d"), w = cv.width = cv.clientWidth * 2, h = cv.height = cv.clientHeight * 2; c.clearRect(0, 0, w, h);
  $("#chLegend").innerHTML = series.map(s => `<span style="color:${s.c}">■ ${s.l}</span>`).join(" &nbsp; ");
  series.forEach(s => { const d = s.d.map(v => v == null ? null : v); const v = d.filter(x => x != null); if (v.length < 2) return; const mn = Math.min(...v), mx = Math.max(...v, mn + 1);
    c.strokeStyle = s.c; c.lineWidth = 2.5; c.beginPath(); let first = true; d.forEach((y, i) => { if (y == null) return; const px = i / (d.length - 1) * w, py = h - 8 - (y - mn) / (mx - mn) * (h - 16); first ? c.moveTo(px, py) : c.lineTo(px, py); first = false; }); c.stroke(); });
}

// ───────── Итоговое сравнение: первый · предыдущий · свежий (столбики) ─────────
function renderReport3(rep) {
  if (rep.error) return `<div class="card dim">${esc(rep.error)}</div>`;
  const fmtRun = r => r ? `${esc(r.ts.replace("T", " ").slice(0, 16))} · ${esc(r.label || r.phase || "")} ${r.note ? `<b style="color:#ffd27a">[${esc(r.note)}]</b>` : ""} <span class="dim">v${esc(r.appVersion)}</span>` : "—";
  const dg = rep.diagnosis;
  const arrow = { better: "▲", worse: "▼", same: "≈" };
  const pct = (v, verdict) => v == null ? '<span class="dim">—</span>' : `<span class="${verdict}">${arrow[verdict] || ""} ${v > 0 ? "+" : ""}${v}%</span>`;
  const groups = {}; rep.rows.forEach(r => { if (r.latest != null || r.first != null) (groups[r.group] = groups[r.group] || []).push(r); });
  const bar = (v, max, cls, unit) => v == null ? `<div class="bar none"><span>—</span></div>` : `<div class="bar ${cls}" style="width:${Math.max(3, Math.round(100 * Math.abs(v) / (max || 1)))}%"><span>${fmt(v)} ${esc(unit)}</span></div>`;
  return `
  ${dg ? `<div class="card diag"><div class="dim" style="font-size:12px">ГЛАВНАЯ ПРОБЛЕМА ЭТОГО ПК · уверенность: ${esc(dg.confidence || "")}</div><h2 style="margin:4px 0 6px">${esc(dg.title)}</h2><div>${esc(dg.detail)}</div>
    ${(dg.evidence || []).length ? `<ul>${dg.evidence.map(e => `<li>${esc(e)}</li>`).join("")}</ul>` : ""}
    ${(dg.next || []).length ? `<div class="dim" style="margin-top:6px"><b>Что делать:</b></div><ol>${dg.next.map(e => `<li>${esc(e)}</li>`).join("")}</ol>` : ""}</div>` : ""}
  <div class="card"><div class="row"><span class="leg f"></span> <b>Первый (эталон)</b> ${fmtRun(rep.first)} <button class="small ghost" data-act="baselineSet" data-id="${rep.latest ? rep.latest.id : ""}" title="Сделать свежий замер новым эталоном (подтверждение)">сделать эталоном свежий…</button></div>
    <div class="row"><span class="leg p"></span> <b>Предыдущий</b> ${fmtRun(rep.prev)}</div><div class="row"><span class="leg l"></span> <b>Свежий</b> ${fmtRun(rep.latest)}</div>
    <div class="dim">Эталон — самый первый успешный замер, он сохраняется и не перезаписывается. Всего замеров: ${rep.count}. ${rep.protocolNote ? "Методика замера менялась: монтажные и дисковые метрики с новой очередью сравниваются с первым замером ТОЙ ЖЕ методики" + (rep.firstSameProtocol ? " (" + esc(rep.firstSameProtocol.ts.replace("T", " ").slice(0, 16)) + ")" : "") + "." : ""}</div></div>
  <div class="scorebox">${Object.entries(rep.groups).map(([g, v]) => `<div class="tile"><div class="l">${esc(g)}</div><div class="v ${v.first ? v.first.verdict : "same"}">${v.first ? (v.first.pct > 0 ? "+" : "") + v.first.pct + "%" : "—"}</div><div class="l">к первому</div><div class="l">${v.prev ? "к предыдущему: " + (v.prev.pct > 0 ? "+" : "") + v.prev.pct + "%" : ""}</div></div>`).join("")}</div>
  ${Object.entries(groups).map(([g, l]) => `<h3>${esc(g)}</h3>` + l.map(r => { const mx = Math.max(...[r.first, r.prev, r.latest].filter(x => x != null).map(Math.abs), 1);
    return `<div class="brow"><div class="bl">${esc(r.label)}${r.hib ? "" : ' <span class="dim">(меньше — лучше)</span>'}${r.note ? `<div class="dim" style="font-size:11px">${esc(r.note)}</div>` : ""}</div>
      <div class="bars">${bar(r.first, mx, "f", r.unit)}${bar(r.prev, mx, "p", r.unit)}${bar(r.latest, mx, "l " + (r.vFirst || ""), r.unit)}</div>
      <div class="bd">к первому: ${pct(r.vsFirst, r.vFirst)}<br>к предыдущему: ${pct(r.vsPrev, r.vPrev)}</div></div>`; }).join("")).join("")}`;
}

// ───────── История / сравнение ─────────
VIEWS.history = async () => {
  const runs = await api.get("/api/runs"); const hist = await api.get("/api/history");
  $("#view").innerHTML = `<h2>Итоговое сравнение</h2><div id="rep3"><p class="dim">Считаю…</p></div>
  <h2 style="margin-top:22px">Сравнить два замера вручную</h2>
  <div class="card"><div class="row"><span>Сравнить:</span><select id="cA">${runs.map(r => `<option value="${r.id}">${esc(r.ts.replace("T", " "))} ${esc(r.label || r.phase)}</option>`).join("")}</select><span>→</span>
  <select id="cB">${runs.map((r, i) => `<option value="${r.id}" ${i === runs.length - 1 ? "selected" : ""}>${esc(r.ts.replace("T", " "))} ${esc(r.label || r.phase)}</option>`).join("")}</select><button data-act="compare">Сравнить</button></div>
  <p class="dim">A = «до», B = «после». Разница меньше ±3% считается погрешностью замера.</p><div id="cmpOut"></div></div>
  <h3>Журнал действий (хранится локально в data/history.json и выгружается в репозиторий)</h3>
  <div class="card"><div class="row"><input type="text" id="cmtText" placeholder="Заметка в журнал (например: «после этого фикса игра стала лагать»)" style="flex:1"><button data-act="addComment">Добавить</button></div>
  <table><tr><th>Время</th><th>Тип</th><th>Событие</th></tr>${hist.events.slice().reverse().map(e => `<tr><td class="mono">${esc(e.ts.replace("T", " "))}</td><td>${esc(e.type)}</td><td>${esc(e.title)}${e.text ? "<br><span class='dim'>" + esc(e.text) + "</span>" : ""}</td></tr>`).join("")}</table></div>`;
  if (runs.length >= 2) { $("#cA").selectedIndex = Math.max(0, runs.length - 2); }
  api.get("/api/report3").then(rep => { const el = $("#rep3"); if (el) el.innerHTML = renderReport3(rep); }).catch(e => { const el = $("#rep3"); if (el) el.textContent = "Ошибка: " + e.message; });
};
async function doCompare() {
  const a = $("#cA").value, b = $("#cB").value; const c = await api.get(`/api/compare?a=${a}&b=${b}`); if (c.error) return toast(c.error);
  const arrow = { better: "▲ лучше", worse: "▼ хуже", same: "≈" };
  const groups = {}; c.rows.forEach(x => (groups[x.group] = groups[x.group] || []).push(x));
  $("#cmpOut").innerHTML = (c.protocolMismatch ? '<div class="sev warn"><div>⚠️</div><div><b>Замеры сделаны по разной методике</b> (после обновления приложения изменились ffmpeg/диск/остывание) — монтажные и дисковые цифры сравнивать нельзя, сделайте новый замер «ДО».</div></div>' : "") + `<div class="scorebox">${Object.entries(c.summary).map(([g, s]) => `<div class="tile"><div class="l">${esc(g)}</div><div class="v ${s.verdict}">${s.pct > 0 ? "+" : ""}${s.pct}%</div></div>`).join("")}</div>
  ${Object.entries(groups).map(([g, l]) => `<h3>${esc(g)}</h3><table><tr><th>Метрика</th><th class="n">До</th><th class="n">После</th><th class="n">Δ</th><th></th></tr>${l.map(x => `<tr><td>${esc(x.label)}</td><td class="n">${fmt(x.before)} ${esc(x.unit)}</td><td class="n">${fmt(x.after)} ${esc(x.unit)}</td><td class="n ${x.verdict || ""}">${x.deltaPct != null ? (x.deltaPct > 0 ? "+" : "") + x.deltaPct + "%" : "—"}</td><td class="${x.verdict || ""}">${arrow[x.verdict] || ""}</td></tr>`).join("")}</table>`).join("")}
  ${c.events.length ? `<h3>Между замерами произошло</h3>${c.events.map(e => `<div class="sev info"><div>🛠</div><div><b>${esc(e.title)}</b></div></div>`).join("")}` : ""}
  ${c.settingsDiff.length ? `<h3>Изменения в настройках системы между замерами</h3><table>${c.settingsDiff.map(d => `<tr><td class="mono">${esc(d.path)}</td><td class="mono">${esc(JSON.stringify(d.before))}</td><td>→</td><td class="mono">${esc(JSON.stringify(d.after))}</td></tr>`).join("")}</table>` : ""}`;
}

// ───────── Рекомендации (хранятся навсегда) ─────────
let recFilter = { app: "all", st: "active" };
VIEWS.recs = async () => {
  const d = await api.get("/api/recs"); const all = d.items || [];
  const apps = { all: "Все", premiere: "Premiere Pro", ae: "After Effects", general: "Система / общее" };
  const items = all.filter(x => (recFilter.app === "all" || x.app === recFilter.app) && (recFilter.st === "active" ? x.status === "new" : recFilter.st === "done" ? x.status === "done" : x.status === "dismissed"));
  const cnt = s => all.filter(x => x.status === s).length;
  $("#view").innerHTML = `<h2>Рекомендации</h2><p class="dim">Всё, что режим инженера и Claude советуют сделать. Здесь они хранятся всегда: можно вернуться, посмотреть шаги и отметить сделанное.</p>
  <div class="row">${Object.entries(apps).map(([k, l]) => `<button class="small ${recFilter.app === k ? "" : "ghost"}" data-act="recApp" data-k="${k}">${l}</button>`).join("")}<span style="margin-left:auto"></span>
    ${[["active", "Активные (" + cnt("new") + ")"], ["done", "Сделано (" + cnt("done") + ")"], ["hidden", "Скрытые (" + cnt("dismissed") + ")"]].map(([k, l]) => `<button class="small ${recFilter.st === k ? "" : "ghost"}" data-act="recSt" data-k="${k}">${l}</button>`).join("")}</div>
  ${items.length ? items.map(x => `<div class="card"><div class="row" style="margin-bottom:4px"><b style="font-size:15px">${esc(x.title)}</b><span class="pill">${esc(apps[x.app] || x.app)}</span>${x.level && x.level !== "все" ? `<span class="pill">${esc(x.level)}</span>` : ""}${x.kind === "manual" ? '<span class="pill failed">вручную</span>' : ""}</div>
    <div class="dim">${esc(x.why)}</div>
    ${(x.steps || []).length ? `<details style="margin-top:6px"><summary>Пошагово</summary><ol style="padding-left:20px">${x.steps.map(s => `<li style="margin:4px 0">${esc(s)}</li>`).join("")}</ol></details>` : ""}
    <div class="row" style="margin-top:8px">${x.status === "new" ? `<button class="small" data-act="recSet" data-id="${x.id}" data-s="done">✔ Сделано</button><button class="small ghost" data-act="recSet" data-id="${x.id}" data-s="dismissed">Скрыть</button>` : `<button class="small ghost" data-act="recSet" data-id="${x.id}" data-s="new">↩ Вернуть в активные</button>`}
      <input type="text" data-rnote="1" data-id="${x.id}" value="${esc(x.note || "")}" placeholder="заметка (сохраняется при выходе из поля)" style="flex:1;min-width:200px"><span class="dim" style="font-size:11px">${esc((x.createdAt || "").replace("T", " ").slice(0, 16))} · ${esc(x.source || "")}</span></div></div>`).join("") : '<div class="card dim">Здесь пока пусто.</div>'}`;
};

// ───────── Репозиторий ─────────
VIEWS.repo = async () => {
  await refreshState(); const pv = await api.get("/api/sync/preview"); const st = S.settings;
  $("#view").innerHTML = `<h2>Логи в репозиторий</h2>
  <div class="card"><div class="row"><b>${esc(st.repo)}</b><span class="dim">ветка ${esc(st.branch)} → <code>${esc(pv.prefix)}</code></span><button class="ghost small" data-act="repoCheck">проверить доступ</button><span id="repoChk" class="dim"></span></div>
  ${!st.tokenSet ? '<div class="sev warn"><div>⚠️</div><div><b>Нет токена GitHub.</b> Настройки → GitHub токен (fine-grained, доступ <i>Contents: Read and write</i> только к этому репозиторию).</div></div>' : ""}
  <p class="dim">Будет загружено: ${Object.entries(pv.files).slice(0, 8).map(([k, n]) => `${esc(k)} (${Math.round(n / 1024)} КБ)`).join(", ")}${Object.keys(pv.files).length > 8 ? " …" : ""}. Личные данные (имя пользователя, имя ПК, MAC) ${pv.redact ? "маскируются" : "<b>НЕ маскируются</b>"}; серийные номера не собираются вообще.</p>
  <textarea id="upComment" placeholder="Комментарий для разбора: что тормозит, что делали, что заметили (например: «в Premiere просадка при экспорте, после последнего фикса игры лагают»)"></textarea>
  <div class="row"><label class="chk"><input type="checkbox" id="upAppend" checked> <b>Дополнить</b> — сохранить прежние логи и комментарии в репозитории (если выключить — всё в папке этой машины будет заменено)</label></div>
  <button data-act="upload" id="upBtn">⬆ Загрузить в репозиторий</button> <span id="upOut"></span></div>
  <p class="dim">Потом напишите мне в чате «читай логи» — я прочитаю <code>reports/${esc(S.slug)}/</code>, отвечу выводами и выложу fix-паки.</p>`;
};

// ───────── Настройки ─────────
VIEWS.settings = async () => {
  await refreshState(); const s = S.settings, c = S.components;
  const comp = (n, title, desc, ok, extra = "") => `<tr><td><b>${title}</b><div class="dim">${desc}</div></td><td>${ok ? '<span class="pill applied">установлен</span>' + extra : '<span class="pill failed">нет</span>'}</td><td><button class="small" data-act="install" data-n="${n}">${ok ? "Переустановить" : "Установить"}</button> <span id="pg-${n}" class="dim"></span></td></tr>`;
  $("#view").innerHTML = `<h2>Настройки</h2>
  <div class="card"><h3 style="margin-top:0">Компоненты (бесплатные, с GitHub)</h3><table>
   ${comp("lhm", "LibreHardwareMonitor", "Датчики: температуры, частоты, мощность, вентиляторы, напряжения (MPL-2.0)", c.lhm.installed)}
   ${comp("pawnio", "PawnIO (драйвер для датчиков CPU/платы)", "Нужен LibreHardwareMonitor для температуры и мощности CPU. Ставится через winget (нужен админ).", c.pawnio)}
   ${comp("ffmpeg", "ffmpeg (BtbN)", "Монтажные тесты: декод, эффекты, экспорт CPU и аппаратные кодеры", c.ffmpeg.installed, `<div class="dim mono">${esc(c.ffmpeg.version || "")}</div>`)}
  </table><div class="row" style="margin-top:8px"><button class="ghost small" data-act="sensRestart">перезапустить датчики</button><span class="dim">после установки LibreHardwareMonitor/PawnIO</span></div></div>
  <div class="card"><h3 style="margin-top:0">GitHub</h3>
   <div class="row"><label>Репозиторий <input type="text" id="sRepo" value="${esc(s.repo)}"></label><label>Ветка <input type="text" id="sBranch" value="${esc(s.branch)}" style="width:100px"></label><label>Ветка обновлений (пусто = та же) <input type="text" id="sUpd" value="${esc(s.updateBranch)}" style="width:120px"></label></div>
   <div class="row"><label>Токен <input type="password" id="sToken" value="${esc(s.token)}" style="width:340px" placeholder="github_pat_…"></label><span class="dim">хранится только в data/settings.json на этом ПК</span></div>
   <div class="row"><label>Имя машины в отчётах <input type="text" id="sLabel" value="${esc(s.machineLabel)}" placeholder="например: desktop или china-laptop"></label><label class="chk"><input type="checkbox" id="sRedact" ${s.redact ? "checked" : ""}> маскировать личные данные</label></div></div>
  <div class="card"><h3 style="margin-top:0">Бенчмарк</h3><div class="row"><label>Папка для теста диска <input type="text" id="sDisk" value="${esc(s.diskTestDir)}" placeholder="пусто = C:\\pcset_bench"></label><label>Путь к After Effects (папка «Support Files» или aerender.exe; пусто = искать само) <input type="text" id="sAe" value="${esc(s.aePath || "")}" style="min-width:380px"></label></div><div class="row"><label>Размер, МБ <input type="number" id="sDiskMB" value="${s.diskTestMB}" style="width:90px"></label><label>Устойчивая нагрузка CPU, с <input type="number" id="sSus" value="${s.sustainedSec}" style="width:70px"></label></div>
   <p class="dim">Для диска с несколькими накопителями запустите замер отдельно, указав папку на нужном диске. 60+ секунд нагрузки лучше выявляют троттлинг.</p></div>
  <button data-act="saveSettings">Сохранить</button> <button class="ghost" data-act="quit">Закрыть приложение</button>`;
  pollTimer = setInterval(async () => { if (tab !== "settings") return; const st = await api.get("/api/state"); for (const n of ["lhm", "ffmpeg", "pawnio"]) { const p = st.components.progress[n]; const el = $("#pg-" + n); if (el && p) el.textContent = p.error ? "✖ " + p.error : p.done ? "✔ готово" : p.total ? Math.round(100 * p.got / p.total) + "%" : (p.msg || "…"); } }, 1000);
};

// ───────── действия ─────────
document.addEventListener("click", async ev => {
  const t = ev.target.closest("[data-act]"); if (!t) return; ev.preventDefault(); const a = t.dataset.act; if (!a) return;
  try {
    if (a === "tab") return go(t.dataset.k);
    if (a === "closeModal") return $("#modal").classList.add("hidden");
    if (a === "hw") return hwDetail(t.dataset.k);
    if (a === "elevate") { if (!confirm("Приложение перезапустится с правами администратора (запрос UAC).")) return; await api.post("/api/elevate"); toast("Перезапуск… откройте http://127.0.0.1:8765/ через несколько секунд", 15000); setTimeout(() => location.reload(), 6000); return; }
    if (a === "snapshot") { await api.post("/api/snapshot", {}); await refreshState(); const h = $("#snapHolder"); if (h) h.innerHTML = snapBar(); const w = setInterval(async () => { await refreshState(); if (S.snapshotJob.state !== "running") { clearInterval(w); if (tab === "overview") go("overview"); } }, 1000); return; }
    if (a === "setupStart") { await api.post("/api/setup/start"); await refreshState(); const b = $("#reqHolder"); if (b) b.innerHTML = reqCard(); return; }
    if (a === "benchStart") { const suites = [...document.querySelectorAll(".suite:checked")].map(x => x.value); if (!suites.length) return toast("Выберите хотя бы один набор"); window._shown = null; await api.post("/api/bench/start", { suites, phase: $("#bPhase").value, label: $("#bLabel").value, note: ($("#bNote") || {}).value || "" }); toast("Замер запущен. Не трогайте ПК и держите вкладку открытой."); return; }
    if (a === "benchIdle") { window._shown = null; await api.post("/api/bench/start", { suites: ["idle"], phase: "other", label: "простой", note: ($("#bNote") || {}).value || "" }); toast("Замер простоя запущен (~1,5 мин). Не трогайте ПК."); return; }
    if (a === "benchCancel") return api.post("/api/bench/cancel");
    if (a === "showRun") { go("bench").then(() => showRun(t.dataset.id, "#bLast")); return; }
    if (a === "compare") return doCompare();
    if (a === "baselineSet") { if (!t.dataset.id || !confirm("Сделать СВЕЖИЙ замер новым эталоном? Прежний эталон перестанет быть «первым» в сравнении (сам файл замера останется).")) return; await api.post("/api/baseline/set", { id: t.dataset.id }); toast("Эталон заменён"); return go("history"); }
    if (a === "addComment") { const v = $("#cmtText").value.trim(); if (!v) return; await api.post("/api/comment", { text: v }); return go("history"); }
    if (a === "viewScript") { const r = await api.get(`/api/fix/script?id=${t.dataset.id}&kind=${t.dataset.kind}`); $("#modalBody").innerHTML = `<h3>${esc(t.dataset.id)} / ${esc(t.dataset.kind)}</h3><div class="log" style="max-height:60vh">${esc(r.text)}</div>`; $("#modal").classList.remove("hidden"); return; }
    if (a === "repoCheck") { try { const r = await api.get("/api/sync/check"); $("#repoChk").innerHTML = `${r.push ? "✔ запись разрешена" : "✖ <b>записи нет</b>: " + esc(r.error || "")}; репозиторий ${r.private ? "приватный" : "<b style='color:#ffb86b'>ПУБЛИЧНЫЙ — логи увидят все</b>"}`; } catch (e) { $("#repoChk").textContent = "✖ " + e.message; } return; }
    if (a === "upload") return doUpload(t, "#upComment", "#upAppend", "#upOut");
    if (a === "mUpload") return doUpload(t, "#mComment", "#mAppend", "#mOut");
    if (a === "copyDiag") return copyDiag();
    if (a === "uploadModal") return openUploadModal();
    if (a === "telRange") { telRange = +t.dataset.s; return go("sensors"); }
    if (a === "recApp") { recFilter.app = t.dataset.k; return go("recs"); }
    if (a === "recSt") { recFilter.st = t.dataset.k; return go("recs"); }
    if (a === "recSet") { await api.post("/api/recs/update", { id: t.dataset.id, status: t.dataset.s }); return go("recs"); }
    if (a === "restartApp") return restartNow();
    if (a === "install") { await api.post("/api/component/install", { name: t.dataset.n }); toast("Загрузка запущена"); return; }
    if (a === "sensRestart") { await api.post("/api/sensors/restart"); return toast("Датчики перезапущены"); }
    if (a === "saveSettings") { await api.post("/api/settings", { repo: $("#sRepo").value.trim(), branch: $("#sBranch").value.trim(), updateBranch: $("#sUpd").value.trim(), token: $("#sToken").value, machineLabel: $("#sLabel").value, redact: $("#sRedact").checked, diskTestDir: $("#sDisk").value.trim(), aePath: $("#sAe").value.trim(), diskTestMB: +$("#sDiskMB").value || 2048, sustainedSec: +$("#sSus").value || 20 }); toast("Сохранено"); return refreshState(); }
    if (a === "quit") { await api.post("/api/quit"); document.body.innerHTML = "<p style='padding:30px'>Приложение остановлено. Можно закрыть вкладку.</p>"; return; }
  } catch (e) { toast("Ошибка: " + e.message, 9000); }
});
function updError(msg) {
  const ov = $("#updOv"); if (ov) ov.remove();
  $("#modalBody").innerHTML = `<h3>Обновление не выполнено</h3><div class="log">${esc(msg)}</div><p class="dim">Ручной способ: запустите <code>UPDATE.bat</code> в папке приложения. Чтобы я увидел причину — отправьте логи.</p><div class="row"><button data-act="closeModal" class="ghost">Закрыть</button><button onclick="openUploadModal()">Отправить логи в репозиторий</button></div>`;
  $("#modal").classList.remove("hidden");
}
async function doUpdate() {
  try {
    toast("Проверяю обновление…", 2500); const r = await api.get("/api/update/check"); if (r.error) return updError("Проверка версии: " + r.error);
    if (!r.available) return toast(`Установлена актуальная версия ${r.current}`);
    if (!confirm(`Доступна версия ${r.remote} (у вас ${r.current}). Обновить и перезапустить? Ваши данные (data/) сохранятся.`)) return;
    document.body.insertAdjacentHTML("beforeend", '<div class="modal" id="updOv"><div class="modal-box wide"><h3>Обновление…</h3><div class="progress ind"><i style="width:100%"></i></div><div class="dim" id="updMsg">Скачиваю файлы…</div></div></div>');
    const res = await api.post("/api/update/apply"); $("#updMsg").textContent = "Файлы заменены (" + res.files + ") в папке " + res.root + " (ветка " + res.branch + "), перезапускаю приложение…";
    const t0 = Date.now(); const w = setInterval(async () => {
      try { const s = await api.get("/api/state"); if (s.bootVersion === res.version) { clearInterval(w); location.reload(); } } catch (e) { }
      if (Date.now() - t0 > 45000) { clearInterval(w); updError("Файлы обновлены до " + res.version + ", но приложение не перезапустилось само. Закройте его и запустите START.bat."); }
    }, 1500);
  } catch (e) { updError("Установка обновления: " + e.message); }
}
async function doUpload(btn, cSel, aSel, oSel) {
  btn.disabled = true; $(oSel).textContent = "Собираю диагностику и загружаю…";
  try { const r = await api.post("/api/sync/upload", { comment: $(cSel).value, append: $(aSel).checked });
    $(oSel).innerHTML = `✔ ${r.mode === "append" ? "дополнено" : "заменено"} (${r.files.length} файлов${r.deleted ? ", удалено " + r.deleted : ""}) — <a href="${esc(r.url)}" target="_blank">открыть на GitHub</a>. Напишите в чат «читай логи».`; $(cSel).value = "";
  } catch (e) { $(oSel).textContent = "✖ " + e.message + (S.settings && !S.settings.tokenSet ? " — задайте токен в Настройки → GitHub" : ""); }
  btn.disabled = false;
}
async function openUploadModal() {
  await refreshState();
  $("#modalBody").innerHTML = `<h2>Отправить логи в репозиторий</h2><p class="dim">${esc(S.settings.repo)} · ветка ${esc(S.settings.branch)} → <code>reports/${esc(S.slug)}/</code>. В отчёт войдут снимок системы, замеры, история действий и диагностика (доступность GitHub, статус компонентов, ошибки из app.log).</p>
  ${!S.settings.tokenSet ? '<div class="sev warn"><div>⚠️</div><div><b>Нет токена GitHub</b> — Настройки → GitHub.</div></div>' : ""}
  <textarea id="mComment" placeholder="Комментарий: что не работает, что делали (необязательно)"></textarea>
  <div class="row"><label class="chk"><input type="checkbox" id="mAppend" checked> <b>Дополнить</b> — сохранить прежние логи и комментарии (выключено — заменить)</label></div>
  <div class="row"><button data-act="mUpload">⬆ Отправить в репозиторий</button><button class="ghost" data-act="copyDiag">Копировать диагностику</button></div><div id="mOut" class="dim"></div>`;
  $("#modal").classList.remove("hidden");
}
async function copyDiag() {
  toast("Собираю диагностику (до 15 с)…", 4000);
  try {
    const r = await api.get("/api/diag"); let ok = false;
    try { await navigator.clipboard.writeText(r.text); ok = true; } catch (e) { }
    if (!ok) { $("#modalBody").innerHTML = `<h3>Скопируйте вручную (Ctrl+A, Ctrl+C)</h3><textarea style="height:60vh" id="diagTxt"></textarea>`; $("#diagTxt").value = r.text; $("#modal").classList.remove("hidden"); $("#diagTxt").select(); }
    else toast("✔ Логи скопированы в буфер обмена — вставьте их в чат", 8000);
  } catch (e) { toast("Не удалось собрать логи: " + e.message, 8000); }
}
$("#btnHelp").onclick = () => go("engineer"); $("#btnHelp").textContent = "🛠 Режим инженера";
$("#btnRestart").onclick = () => { if (confirm("Закрыть ВСЕ копии PC SET и запустить заново? Идущий замер прервётся.")) restartNow(); };
async function restartNow() { await api.post("/api/restart"); toast("Перезапуск…", 10000); const t0 = Date.now(); const w = setInterval(async () => { try { const s = await api.get("/api/state"); if (s.pid && s.pid !== S.pid) { clearInterval(w); location.reload(); } } catch (e) { } if (Date.now() - t0 > 40000) { clearInterval(w); toast("Не перезапустилось — запустите RESTART.bat", 10000); } }, 1500); }
let verTimer = null;
$("#btnUpdate").onclick = doUpdate;
$("#ver").onclick = () => { clearTimeout(verTimer); verTimer = setTimeout(doUpdate, 300); };           // 1 клик — проверить обновление
$("#ver").ondblclick = () => { clearTimeout(verTimer); openUploadModal(); };                            // 2 клика — окно отправки логов в git
$("#ver").style.cursor = "pointer";
document.addEventListener("change", async ev => { const t = ev.target; if (t && t.dataset && t.dataset.rnote) { try { await api.post("/api/recs/update", { id: t.dataset.id, note: t.value }); toast("Заметка сохранена", 1500); } catch (e) { toast("Ошибка: " + e.message); } } });
(async () => { renderTabs(); await refreshState(); go("overview"); })();
