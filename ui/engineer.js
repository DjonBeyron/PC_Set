"use strict";
// engineer.js — «Режим инженера»: 3 экрана вместо 12 слайдов: 1 Подготовка → 2 Выполнение → 3 Итоги.
(function () {
  let timer = null, viewReportId = null, confirmed = {};
  const root = () => document.querySelector("#engRoot");
  const stepsBar = n => `<div class="wdots" style="max-width:520px">${["1 Подготовка", "2 Выполнение", "3 Итоги"].map((t, i) => `<i class="${i + 1 < n ? "done" : i + 1 === n ? "cur" : ""}" title="${t}"></i>`).join("")}</div><div class="dim" style="margin:-6px 0 12px">${["1 Подготовка", "2 Выполнение", "3 Итоги"].map((t, i) => (i + 1 === n ? "<b style='color:#fff'>" + t + "</b>" : t)).join(" &nbsp;→&nbsp; ")}</div>`;
  const stCls = s => s === "ВКЛ" ? "better" : s === "ВЫКЛ" ? "same" : "worse";

  async function render() {
    if (tab !== "engineer") return;
    const st = await api.get("/api/engineer/state"); const el = root(); if (!el) return;
    const j = st.job || {}; const running = ["running", "waiting_manual"].includes(j.state);
    if (running) return renderRun(el, st);
    if (viewReportId || (["done", "error", "cancelled"].includes(j.state) && j.reportId && viewReportId !== null)) { /* выбран отчёт */ }
    const rid = viewReportId || (["done", "error", "cancelled"].includes(j.state) ? j.reportId : null);
    if (rid) return renderReport(el, st, rid);
    return renderPrep(el, st);
  }

  // ───────── 1. Подготовка ─────────
  function renderPrep(el, st) {
    const pb = st.playbook;
    if (!pb) { el.innerHTML = stepsBar(1) + '<div class="card">Для этого ПК нет плейбука. Отправьте логи — я подготовлю.</div>'; return; }
    if (el.dataset.mode === "prep" && el.dataset.pb === pb.id) { updatePrepLive(el, st); return; }
    el.dataset.mode = "prep"; el.dataset.pb = pb.id;
    el.innerHTML = `${stepsBar(1)}
    ${(st.active || []).length ? `<div class="sev warn"><div>↶</div><div><b>Режим инженера оставил настройки включёнными (${st.active.length}).</b> Вернуть всё как было до его запуска? <button class="small" data-e="revert">↶ Вернуть всё как было</button></div></div>` : ""}
    <div class="card"><h2 style="margin:0 0 4px">${esc(pb.title)}</h2><div class="dim">${esc(pb.note || "")}</div>
      <p style="margin:10px 0 0">Приложение само по очереди применяет настройки, <b>проверяет что система их приняла</b>, ждёт пока ПК остынет и затихнет, делает замер, откатывает и проверяет откат.
      В конце — сравнительная таблица, лучший пресет (он применяется и перепроверяется повторным замером) и список того, что придётся сделать вручную. Примерно <b>${pb.estimateMin} мин</b>.</p></div>
    <div class="card"><h3 style="margin-top:0">Сценарии (${pb.scenarios.length})</h3><table>${pb.scenarios.map((s, i) => `<tr><td style="width:30px">${i + 1}</td><td><b>${esc(s.title)}</b>${s.manual ? ' <span class="pill failed">нужно ваше действие</span>' : ""}<div class="dim" style="font-size:12px">${s.tweaks.length ? s.tweaks.map(t => esc(t.title)).join("; ") : "без изменений настроек"}</div></td></tr>`).join("")}</table>
      ${pb.base.length ? `<div class="dim" style="margin-top:6px">Общая база для всех сценариев: ${pb.base.map(b => esc(b.title)).join("; ")}.</div>` : ""}</div>
    <div class="card"><h3 style="margin-top:0">Условия честного замера</h3><div id="engPre"></div>
      <div class="row" style="margin-top:12px"><button id="engStart" data-e="start" style="font-size:15px;padding:10px 22px">▶ Запустить режим инженера</button><span class="dim" id="engStartHint"></span></div>
      <div class="dim">Во время работы не трогайте ПК и держите эту вкладку браузера открытой.</div></div>
    ${st.reports.length ? `<div class="card"><h3 style="margin-top:0">Прошлые запуски</h3><table>${st.reports.slice().reverse().map(r => `<tr><td>${esc(r.ts.replace("T", " ").slice(0, 16))}</td><td>${esc(r.state)}</td><td>${esc(r.recommended || "")}</td><td><button class="small ghost" data-e="open" data-id="${r.id}">открыть итоги</button></td></tr>`).join("")}</table></div>` : ""}`;
    updatePrepLive(el, st);
  }
  function updatePrepLive(el, st) {
    const pb = st.playbook, pre = el.querySelector("#engPre"); if (!pre) return;
    const ac = st.power.onAC;
    const manualDone = pb.preconditions.filter(p => p.type === "manual").every(p => confirmed[p.id]);
    pre.innerHTML = pb.preconditions.map(p => p.type === "auto" ? `<div class="wchk">${ac === true ? "✅" : ac === false ? "⛔" : "❔"} ${esc(p.title)} <span class="dim">(проверено автоматически${ac === false ? " — ПОДКЛЮЧИТЕ ЗАРЯДКУ" : ""})</span></div>` :
      `<label class="chk wchk"><input type="checkbox" data-e="chk" data-id="${p.id}" ${confirmed[p.id] ? "checked" : ""}> ${esc(p.title)} <span class="dim">(подтверждаете вы)</span></label>`).join("") +
      (!st.admin ? '<div class="sev warn"><div>⚠️</div><div><b>Нет прав администратора.</b> <button class="small" data-act="elevate">Запустить от администратора</button></div></div>' : "");
    const can = manualDone && ac !== false && st.admin;
    const b = el.querySelector("#engStart"); if (b) b.disabled = !can;
    const h = el.querySelector("#engStartHint"); if (h) h.textContent = can ? "" : (!st.admin ? "нужны права администратора" : ac === false ? "подключите зарядку" : "отметьте условия выше");
  }

  // ───────── 2. Выполнение ─────────
  function renderRun(el, st) {
    const j = st.job;
    if (el.dataset.mode !== "run") {
      el.dataset.mode = "run";
      el.innerHTML = `${stepsBar(2)}<div class="card"><div class="row"><b id="engTitle" style="font-size:16px"></b><span class="dim" id="engElapsed" style="margin-left:auto"></span><button class="ghost small" data-e="cancel">Остановить и вернуть настройки</button></div>
        <div class="progress"><i id="engBar" style="width:0"></i></div><div id="engStep" style="font-weight:600"></div><div id="engWait" class="dim"></div><div id="engManual"></div></div>
        ${LiveBench.html("engLive")}<div class="card"><h3 style="margin-top:0">Журнал</h3><div class="log" id="engLog" style="max-height:260px"></div></div>`;
    }
    const pct = j.scenarioTotal ? Math.round(100 * Math.max(0, (j.scenarioIndex || 0) - 1) / j.scenarioTotal) : 0;
    el.querySelector("#engTitle").textContent = j.scenarioTitle ? `Сценарий ${j.scenarioIndex} из ${j.scenarioTotal}: ${j.scenarioTitle}` : "Подготовка…";
    el.querySelector("#engBar").style.width = pct + "%";
    el.querySelector("#engElapsed").textContent = j.startedAt ? "прошло " + Math.round((Date.now() / 1000 - j.startedAt) / 60) + " мин" : "";
    el.querySelector("#engStep").textContent = j.step || "";
    const w = j.wait; el.querySelector("#engWait").innerHTML = w ? `Ожидание «объективных условий»: температура CPU <b>${w.temp ?? "—"} °C</b> (нужно ≤ ${w.target}), загрузка ${w.load ?? "—"}% (нужно ≤ ${w.loadMax}); стабильно ${w.stable}/${w.need} с; ждём уже ${w.elapsed} с` : "";
    el.querySelector("#engManual").innerHTML = j.state === "waiting_manual" ? `<div class="sev crit" style="margin-top:10px"><div>✋</div><div><b>Нужно ваше действие: ${esc(j.manualTitle || "")}</b><div class="d" style="font-size:14px">${esc(j.manualPrompt || "")}</div><button data-e="continue" style="margin-top:8px">Готово — продолжить</button></div></div>` : "";
    const lg = el.querySelector("#engLog"); lg.textContent = (j.log || []).join("\n"); lg.scrollTop = lg.scrollHeight;
    LiveBench.update(el.querySelector("#engLive")).catch(() => { });
    if (j.needsGpu === undefined) { /* GPU-тест в режиме инженера не используется */ }
  }

  // ───────── 3. Итоги ─────────
  async function renderReport(el, st, rid) {
    if (el.dataset.mode === "rep:" + rid) return; el.dataset.mode = "rep:" + rid;
    const r = await api.get("/api/engineer/report?id=" + rid); if (r.error) { el.innerHTML = stepsBar(3) + "<div class='card'>Отчёт не найден</div>"; return; }
    const rec = r.recommended || {}; const sc = r.scenarios || [];
    const manual = r.manualActions || [];
    const cell = (row, i) => { const v = row.values[i]; if (v == null) return '<td class="n dim">—</td>'; const b = sc.find(s => s.flat); const bi = sc.findIndex(s => s.flat); const base = row.values[bi];
      const d = base ? (v - base) / Math.abs(base) * 100 : null; const better = d == null ? 0 : (row.higherIsBetter ? d : -d);
      const cls = v === row.best && sc.filter(s => s.flat).length > 1 ? "best" : ""; return `<td class="n ${cls}">${fmt(v)}${i !== bi && d != null && Math.abs(d) >= 3 ? `<div class="${better > 0 ? "better" : "worse"}" style="font-size:11px">${d > 0 ? "+" : ""}${d.toFixed(0)}%</div>` : ""}</td>`; };
    el.innerHTML = `${stepsBar(3)}
    <div class="card diag"><div class="dim" style="font-size:12px">ИТОГ РЕЖИМА ИНЖЕНЕРА · ${esc(r.ts.replace("T", " ").slice(0, 16))} · ${esc(r.state)}</div>
      <h2 style="margin:4px 0">${r.state === "done" ? (rec.isBase ? "Рекомендация: ничего не менять" : "Лучший пресет: " + esc(rec.title)) : "Запуск не завершён: " + esc(r.state)}</h2>
      <div>${esc(rec.reason || (r.problems || []).join("; "))}</div>
      ${r.final && r.final.applied && r.final.applied.length ? `<div style="margin-top:6px">${r.final.verified ? "✅ Пресет применён и подтверждён системой." : "⚠ Пресет применён не полностью."} ${r.final.confirm ? `Повторный замер: ${r.final.confirm.gainPct > 0 ? "+" : ""}${r.final.confirm.gainPct}% к исходному.` : ""}</div>` : ""}
      <div class="row" style="margin-top:10px"><button class="small" data-act="uploadModal">⬆ Отправить итоги мне (логи)</button>${(st.active || []).length ? '<button class="small ghost" data-e="revert">↶ Вернуть всё как было</button>' : ""}<button class="small ghost" data-e="back">← К подготовке / новый запуск</button></div></div>
    <div class="card ${manual.length ? "" : "dim"}" style="border-left:4px solid #e0b84d"><h3 style="margin-top:0">✋ Ручные действия (приложение сделать их не может)</h3>
      ${manual.length ? `<ol>${manual.map(a => `<li><b>${esc(a.title)}</b> <span class="pill">${esc(a.who)}</span><div class="dim">${esc(a.why)}</div></li>`).join("")}</ol>` : "Ручных действий не требуется."}</div>
    <div class="card"><h3 style="margin-top:0">Сравнительная таблица сценариев</h3><div style="overflow:auto"><table class="cmp"><tr><th>Метрика</th>${sc.map(s => `<th>${esc(s.title)}${s.manual ? " ✋" : ""}<div class="dim" style="font-weight:400">${s.status === "ok" ? (s.gainPct != null ? "итог " + (s.gainPct > 0 ? "+" : "") + s.gainPct + "%" : "") : "<span class='worse'>не применилось</span>"}${s.disqualified ? "<br><span class='worse'>" + esc(s.disqualified) + "</span>" : ""}${rec.scenarioId === s.id ? " ⭐" : ""}</div></th>`).join("")}</tr>
      ${(r.table || []).map(row => `<tr><td>${esc(row.label)} <span class="dim">${esc(row.unit)}</span></td>${sc.map((s, i) => cell(row, i)).join("")}</tr>`).join("")}</table></div>
      <div class="dim" style="margin-top:6px">«итог» — среднее изменение устойчивых метрик (CPU все потоки, экспорт 1080p/4K, эффекты) к исходному сценарию. Жирным — лучшее значение в строке. Разница меньше 3% — шум.</div></div>
    <div class="card"><h3 style="margin-top:0">Журнал настроек: было → стало (проверено системой)</h3><div style="overflow:auto"><table><tr><th>Сценарий</th><th>Настройка</th><th>Действие</th><th>До</th><th>После</th><th>Подтверждено системой</th></tr>
      ${(r.settingsLog || []).map(x => `<tr><td>${esc(x.scenario)}</td><td>${esc(x.title)}</td><td>${x.action === "apply" ? "включить" : "вернуть"}</td><td class="${stCls(x.before)}">${esc(x.before)}</td><td class="${stCls(x.after)}">${esc(x.after)}</td><td>${x.verified ? '<span class="better">✔ да</span>' : '<span class="worse">✖ НЕТ</span>'}${x.preexisting ? " <span class='dim'>(уже было)</span>" : ""}<div class="dim" style="font-size:11px">${esc((x.detail || "").slice(0, 180))}</div></td></tr>`).join("")}</table></div></div>
    <div class="card"><h3 style="margin-top:0">Условия замеров</h3><table>${sc.map(s => `<tr><td>${esc(s.title)}</td><td class="dim">${s.settle ? (s.settle.ok ? "✔ перед замером ПК успокоился за " + s.settle.waitedSec + " с (" + (s.settle.temp ?? "—") + " °C)" : "⚠ не успел успокоиться (" + (s.settle.temp ?? "—") + " °C, загрузка " + (s.settle.load ?? "—") + "%)") : "—"}${(s.notes || []).map(n => "<br>" + esc(n)).join("")}${(s.idleTop || []).length ? "<br>в простое грузили CPU: " + s.idleTop.slice(0, 3).map(p => esc(p.name) + " " + p.cpuPct + "%").join(", ") : ""}</td></tr>`).join("")}</table>
      ${(r.problems || []).length ? `<div class="sev warn" style="margin-top:8px"><div>⚠️</div><div><b>Проблемы:</b><ul>${r.problems.map(p => `<li>${esc(p)}</li>`).join("")}</ul></div></div>` : ""}</div>`;
  }

  // ───────── действия ─────────
  document.addEventListener("click", async ev => {
    const t = ev.target.closest("[data-e]"); if (!t) return; const a = t.dataset.e;
    try {
      if (a === "chk") { confirmed[t.dataset.id] = t.checked; const el = root(); const st = await api.get("/api/engineer/state"); updatePrepLive(el, st); return; }
      ev.preventDefault();
      if (a === "start") { t.disabled = true; viewReportId = null; root().dataset.mode = ""; await api.post("/api/engineer/start", { confirmed: Object.keys(confirmed).filter(k => confirmed[k]) }); toast("Режим инженера запущен. Не трогайте ПК."); return render(); }
      if (a === "cancel") { if (!confirm("Остановить и вернуть все настройки как было?")) return; await api.post("/api/engineer/cancel"); return; }
      if (a === "continue") { await api.post("/api/engineer/continue"); return render(); }
      if (a === "open") { viewReportId = t.dataset.id; root().dataset.mode = ""; return render(); }
      if (a === "back") { viewReportId = null; root().dataset.mode = ""; await api.post("/api/engineer/dismiss").catch(() => { }); return render(); }
      if (a === "revert") { if (!confirm("Вернуть все настройки, которые изменил режим инженера?")) return; t.disabled = true; toast("Возвращаю…", 6000); const r = await api.post("/api/engineer/revert"); toast(r.results.map(x => (x.ok ? "✔ " : "✖ ") + x.id).join("  "), 9000); root().dataset.mode = ""; return render(); }
    } catch (e) { toast("Ошибка: " + e.message, 9000); }
  });
  VIEWS.engineer = async () => {
    $("#view").innerHTML = '<div id="engRoot" data-mode=""></div>'; viewReportId = null;
    await refreshState(); await render(); timer = setInterval(() => { if (tab !== "engineer") { clearInterval(timer); return; } render().catch(() => { }); }, 1500); pollTimer = timer;
  };
  window.openEngineerReportUpload = () => openUploadModal();
})();
