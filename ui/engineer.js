"use strict";
// engineer.js — «Режим инженера»: 3 экрана вместо 12 слайдов: 1 Подготовка → 2 Выполнение → 3 Итоги.
(function () {
  let timer = null, viewReportId = null, confirmed = {};
  const root = () => document.querySelector("#engRoot");
  const stepsBar = n => `<div class="wdots" style="max-width:520px">${["1 Подготовка", "2 Выполнение", "3 Итоги"].map((t, i) => `<i class="${i + 1 < n ? "done" : i + 1 === n ? "cur" : ""}" title="${t}"></i>`).join("")}</div><div class="dim" style="margin:-6px 0 12px">${["1 Подготовка", "2 Выполнение", "3 Итоги"].map((t, i) => (i + 1 === n ? "<b style='color:#fff'>" + t + "</b>" : t)).join(" &nbsp;→&nbsp; ")}</div>`;
  const stCls = s => s === "ВКЛ" ? "better" : s === "ВЫКЛ" ? "same" : "worse";

  const modeKey = "pcset_eng_mode", tgtKey = "pcset_eng_targets";
  const getMode = () => { try { return localStorage.getItem(modeKey) || "novice"; } catch (e) { return "novice"; } };
  const setMode = m => { try { localStorage.setItem(modeKey, m); } catch (e) { } };
  let targets = (() => { try { return JSON.parse(localStorage.getItem(tgtKey) || "[]"); } catch (e) { return []; } })();
  const saveTargets = () => { try { localStorage.setItem(tgtKey, JSON.stringify(targets)); } catch (e) { } };
  const fmtT = s => s == null ? "—" : s >= 60 ? Math.floor(s / 60) + " мин " + Math.round(s % 60) + " с" : s + " с";

  async function render() {
    if (tab !== "engineer") return;
    const st = await api.get("/api/engineer/state"); const el = root(); if (!el) return;
    const j = st.job || {}; const running = ["running", "waiting_manual", "waiting_guided"].includes(j.state);
    if (running) return renderRun(el, st);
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
    const ad = st.adobe || {};
    el.innerHTML = `${stepsBar(1)}
    ${(st.active || []).length ? `<div class="sev warn"><div>↶</div><div><b>Режим инженера оставил настройки включёнными (${st.active.length}).</b> Вернуть всё как было до его запуска? <button class="small" data-e="revert">↶ Вернуть всё как было</button></div></div>` : ""}
    <div class="card"><h2 style="margin:0 0 4px">${esc(pb.title)}</h2><div class="dim">${esc(pb.note || "")}</div>
      <p style="margin:10px 0 0">Приложение само по очереди применяет настройки, <b>проверяет что система их приняла</b>, ждёт пока ПК остынет и затихнет, делает замер, откатывает и проверяет откат.
      В конце — итоги в двух видах (для новичка и для профи), лучший сценарий, и раздел «что сделать вам». Все рекомендации сохраняются во вкладке «Рекомендации». Системные сценарии: около <b>${pb.estimateMin} мин</b>.</p></div>
    <div class="card"><h3 style="margin-top:0">Сценарии (${pb.scenarios.length})</h3><table>${pb.scenarios.map((s, i) => `<tr><td style="width:30px">${i + 1}</td><td><b>${esc(s.title)}</b>${s.manual ? ' <span class="pill failed">нужно ваше действие</span>' : ""}<div class="dim" style="font-size:12px">${s.tweaks.length ? s.tweaks.map(t => esc(t.title)).join("; ") : "без изменений настроек"}</div></td></tr>`).join("")}</table>
      ${pb.base.length ? `<div class="dim" style="margin-top:6px">Общая база для всех сценариев: ${pb.base.map(b => esc(b.title)).join("; ")}.</div>` : ""}</div>
    <div class="card"><h3 style="margin-top:0">Что ещё протестировать (по желанию)</h3>
      <label class="chk wchk"><input type="checkbox" data-e="tgt" data-id="ae" ${targets.includes("ae") ? "checked" : ""} ${ad.ae ? "" : "disabled"}> <b>After Effects: рендер тяжёлой сцены</b> — полностью автоматически в каждом сценарии (+2–4 мин на сценарий).
        <span class="dim">${ad.ae ? "найден: After Effects " + esc(ad.ae.version || "") : "не найден — укажите путь в «Настройки → Adobe»"}</span></label>
      <label class="chk wchk"><input type="checkbox" data-e="tgt" data-id="premiere" ${targets.includes("premiere") ? "checked" : ""}> <b>Premiere Pro: экспорт 4K</b> — программа сама не умеет, <u>панель проведёт вас по шагам</u> и засечёт время (программное и аппаратное кодирование, ~10 мин в конце).
        <span class="dim">${ad.premiere ? "найден: Premiere Pro " + esc(ad.premiere.version || "") : "не найден автоматически (можно всё равно)"}</span></label></div>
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
        <div class="progress"><i id="engBar" style="width:0"></i></div><div id="engStep" style="font-weight:600"></div><div id="engWait" class="dim"></div><div id="engManual"></div><div id="engGuided"></div></div>
        ${LiveBench.html("engLive")}<div class="card"><h3 style="margin-top:0">Журнал</h3><div class="log" id="engLog" style="max-height:260px"></div></div>`;
    }
    const pct = j.scenarioTotal ? Math.round(100 * Math.max(0, (j.scenarioIndex || 0) - 1) / j.scenarioTotal) : 0;
    el.querySelector("#engTitle").textContent = j.scenarioTitle ? `Сценарий ${j.scenarioIndex} из ${j.scenarioTotal}: ${j.scenarioTitle}` : "Подготовка…";
    el.querySelector("#engBar").style.width = pct + "%";
    el.querySelector("#engElapsed").textContent = j.startedAt ? "прошло " + Math.round((Date.now() / 1000 - j.startedAt) / 60) + " мин" : "";
    el.querySelector("#engStep").textContent = j.step || "";
    const w = j.wait; el.querySelector("#engWait").innerHTML = w ? `Ожидание «объективных условий»: температура CPU <b>${w.temp ?? "—"} °C</b> (нужно ≤ ${w.target}), загрузка ${w.load ?? "—"}% (нужно ≤ ${w.loadMax}); стабильно ${w.stable}/${w.need} с; ждём уже ${w.elapsed} с` : "";
    el.querySelector("#engManual").innerHTML = j.state === "waiting_manual" ? `<div class="sev crit" style="margin-top:10px"><div>✋</div><div><b>Нужно ваше действие: ${esc(j.manualTitle || "")}</b><div class="d" style="font-size:14px">${esc(j.manualPrompt || "")}</div><button data-e="continue" style="margin-top:8px">Готово — продолжить</button></div></div>` : "";
    const g = j.guided, ge = el.querySelector("#engGuided");
    if (j.state === "waiting_guided" && g) {
      const sig = g.id + g.status; if (ge.dataset.sig !== sig) { ge.dataset.sig = sig;
        ge.innerHTML = `<div class="sev crit" style="margin-top:10px"><div>✋</div><div style="flex:1"><b>${esc(g.title)}</b>
          <ol style="margin:8px 0 8px 18px;padding:0">${g.steps.map(s => `<li style="margin:4px 0">${esc(s)}</li>`).join("")}</ol>
          <div class="row"><button class="small ghost" data-e="reveal" data-path="${esc(g.sourcePath || "")}">📁 Показать исходное видео в проводнике</button><button class="small ghost" data-e="reveal" data-path="${esc(g.outPath)}">📁 Папка для результата</button></div>
          <div id="gStatus" style="margin:8px 0;font-weight:600"></div>
          <div class="row"><button data-e="gstart" id="gBtn">▶ Начинаю экспорт</button><button class="ghost" data-e="gskip">Пропустить этот тест</button></div></div></div>`; }
      const s = ge.querySelector("#gStatus"); if (s) s.innerHTML = g.status === "waiting_start" ? "Жду начала экспорта… (панель увидит файл результата или нажмите кнопку выше)" : g.status === "running" ? `⏱ Идёт экспорт: <b>${g.elapsed} с</b>, файл ${(g.size / 1048576).toFixed(1)} МБ — не трогайте ПК` : g.status;
      const bt = ge.querySelector("#gBtn"); if (bt) bt.disabled = g.status !== "waiting_start";
    } else { ge.innerHTML = ""; ge.dataset.sig = ""; }
    const lg = el.querySelector("#engLog"); lg.textContent = (j.log || []).join("\n"); lg.scrollTop = lg.scrollHeight;
    LiveBench.update(el.querySelector("#engLive")).catch(() => { });
  }

  // ───────── 3. Итоги (новичок / профи) ─────────
  function bestBanner(r, sc) {
    const rec = r.recommended || {}; const best = sc.find(s => s.id === rec.scenarioId) || {};
    const ok = r.state === "done";
    return `<div class="card diag" style="border-left-color:${rec.isBase ? "#8a8a8a" : "#6fd08c"}"><div class="dim" style="font-size:12px">ВЫЯВЛЕННЫЙ ЛУЧШИЙ СЦЕНАРИЙ · ${esc(r.ts.replace("T", " ").slice(0, 16))} · ${esc(r.state)}</div>
      <h2 style="margin:4px 0">⭐ ${ok ? esc(rec.title || "—") : "Запуск не завершён: " + esc(r.state)}</h2>
      <div>${ok ? (rec.isBase ? "Ничего менять не нужно: ни одна настройка не дала заметного выигрыша." : `Быстрее исходного на <b>${best.gainPct > 0 ? "+" : ""}${best.gainPct}%</b>.`) : ""} ${esc(rec.reason || (r.problems || []).join("; "))}</div>
      ${r.final && r.final.applied && r.final.applied.length ? `<div style="margin-top:6px">${r.final.verified ? "✅ Пресет применён и подтверждён системой." : "⚠ Пресет применён не полностью."} ${r.final.confirm ? `Повторный замер: ${r.final.confirm.gainPct > 0 ? "+" : ""}${r.final.confirm.gainPct}% к исходному.` : ""}</div>` : ""}</div>`;
  }
  function modeSwitch(active) {
    return `<div class="row"><b>Вид итогов:</b><button class="small ${active === "novice" ? "" : "ghost"}" data-e="mode" data-m="novice">🙂 Для новичка</button><button class="small ${active === "pro" ? "" : "ghost"}" data-e="mode" data-m="pro">🛠 Для профи</button>
      <button class="small ghost" data-act="tab" data-k="recs" style="margin-left:auto">📌 Все рекомендации</button><button class="small ghost" data-act="uploadModal">⬆ Отправить итоги мне</button>${(window._engActive || []).length ? '<button class="small ghost" data-e="revert">↶ Вернуть всё как было</button>' : ""}<button class="small ghost" data-e="back">← Новый запуск</button></div>`;
  }
  function manualCard(manual) {
    return `<div class="card" style="border-left:4px solid #e0b84d"><h3 style="margin-top:0">✋ Что нужно сделать вам (приложение этого сделать не может)</h3>
      ${manual.length ? `<ol style="padding-left:20px">${manual.map(a => `<li style="margin:8px 0"><label class="chk"><input type="checkbox" data-e="recdone" data-id="${a.recId || ""}" ${a.status === "done" ? "checked" : ""}> <b>${esc(a.title)}</b></label> <span class="pill">${esc(a.who)}</span><div class="dim" style="margin-left:24px">${esc(a.why)}</div></li>`).join("")}</ol><div class="dim">Отмеченное сохраняется. Весь список — всегда во вкладке «Рекомендации».</div>` : "Ручных действий не требуется."}</div>`;
  }
  function adobeCard(r, sc) {
    const ad = r.adobe || {}; const parts = [];
    const aes = sc.filter(s => s.ae);
    if (aes.length) {
      const base = aes[0].ae.seconds;
      parts.push(`<h3 style="margin-top:0">🎞 After Effects: рендер тяжёлой сцены</h3><table><tr><th>Сценарий</th><th class="n">Время</th><th class="n">к исходному</th><th>Что происходило</th></tr>${aes.map((s, i) => `<tr><td>${esc(s.title)}</td><td class="n"><b>${fmtT(s.ae.seconds)}</b></td><td class="n">${i ? (() => { const d = (s.ae.seconds - base) / base * 100; return `<span class="${d < -3 ? "better" : d > 3 ? "worse" : "same"}">${d > 0 ? "+" : ""}${d.toFixed(0)}%</span>`; })() : "—"}</td><td class="dim">${esc((s.ae.health || {}).verdict ? s.ae.health.verdict.join("; ") : "")}</td></tr>`).join("")}</table>
        <div class="dim">Сцена: ${aes[0].ae.params.width}×${aes[0].ae.params.height}, ${aes[0].ae.frames} кадров, ${aes[0].ae.params.layers} слоёв с шумами/размытием/смещением/свечением и motion blur. Меньше время — лучше. «Нормально ли это для вашего железа» я оценю по логам (время + загрузка CPU + троттлинг).</div>`);
    }
    const pr = ad.premiere;
    if (pr && (pr.tasks || []).length) {
      parts.push(`<h3>🎬 Premiere Pro: экспорт 4K (20 с, H.264)</h3><table><tr><th>Режим</th><th class="n">Время</th><th class="n">Скорость</th><th>Что происходило</th></tr>${pr.tasks.map(t => t.skipped ? `<tr><td>${esc(t.id)}</td><td colspan="3" class="dim">пропущено</td></tr>` : `<tr><td>${esc(t.title)}</td><td class="n"><b>${fmtT(t.seconds)}</b></td><td class="n">${t.fps ?? "—"} fps</td><td class="dim">${esc((t.health || {}).verdict ? t.health.verdict.join("; ") : "")}</td></tr>`).join("")}</table>
        ${pr.hardwareSpeedup ? `<div class="sev info" style="margin-top:8px"><div>⚡</div><div><b>Аппаратное кодирование быстрее в ${pr.hardwareSpeedup} раза.</b> ${pr.hardwareSpeedup >= 1.5 ? "Для черновиков и обычной публикации включайте «Hardware Encoding»." : "Выигрыш небольшой."}</div></div>` : ""}`);
    }
    return parts.length ? `<div class="card">${parts.join("")}</div>` : "";
  }
  function noviceView(r, sc, manual) {
    const base = sc.find(s => s.flat); const bi = sc.findIndex(s => s.flat);
    const f = (s, k) => s && s.flat ? s.flat[k] : null;
    const rec = sc.find(s => s.id === (r.recommended || {}).scenarioId) || base || {};
    const tile = (label, v, unit, sub) => `<div class="tile"><div class="l">${label}</div><div class="v">${v == null ? "—" : fmt(v)} <span style="font-size:13px">${unit}</span></div>${sub ? `<div class="l">${sub}</div>` : ""}</div>`;
    const word = g => g == null ? "" : g >= 3 ? "быстрее" : g <= -3 ? "медленнее" : "так же";
    const mxAbs = Math.max(5, ...sc.map(s => Math.abs(s.gainPct || 0)));
    return `${manualCard(manual)}
    <div class="card"><h3 style="margin-top:0">Главные цифры (с лучшим сценарием)</h3><div class="tiles">
      ${tile("Экспорт видео 1080p", f(rec, "ff_x264"), "fps", base ? "было " + fmt(f(base, "ff_x264")) : "")}
      ${tile("Температура ПК в простое", f(rec, "idle_temp"), "°C", "норма — до 60")}
      ${tile("Макс. температура при нагрузке", f(rec, "cpu_temp_max"), "°C", "предел 100")}
      ${aeTile(sc)}</div></div>
    <div class="card"><h3 style="margin-top:0">Какой сценарий лучше</h3>
      ${sc.map(s => `<div class="brow" style="grid-template-columns:minmax(180px,34%) 1fr 150px"><div class="bl"><b>${esc(s.title)}</b>${(r.recommended || {}).scenarioId === s.id ? " ⭐" : ""}${s.status !== "ok" ? ' <span class="worse">не применилось</span>' : ""}</div>
        <div class="bars"><div class="bar ${s.gainPct > 0 ? "l" : s.gainPct < 0 ? "l worse" : "f"}" style="width:${Math.max(3, Math.round(100 * Math.abs(s.gainPct || 0) / mxAbs))}%"><span>${s.gainPct != null ? (s.gainPct > 0 ? "+" : "") + s.gainPct + "%" : "—"}</span></div></div>
        <div class="bd">${s.gainPct == null ? "" : s === base ? "исходный (точка отсчёта)" : word(s.gainPct)}</div></div>`).join("")}
      <div class="dim" style="margin-top:6px">Показано, насколько быстрее/медленнее исходного при долгой нагрузке (экспорт, эффекты, все потоки). Разница меньше 3% — это погрешность.</div></div>
    ${adobeCard(r, sc)}`;
  }
  const aeTile = sc => { const a = sc.filter(s => s.ae); if (!a.length) return ""; const best = a.reduce((x, y) => x.ae.seconds <= y.ae.seconds ? x : y); return `<div class="tile"><div class="l">After Effects: рендер</div><div class="v">${fmtT(best.ae.seconds)}</div><div class="l">лучший сценарий</div></div>`; };
  function proView(r, sc, manual) {
    const rec = r.recommended || {};
    const cell = (row, i) => { const v = row.values[i]; if (v == null) return '<td class="n dim">—</td>'; const bi = sc.findIndex(s => s.flat); const base = row.values[bi];
      const d = base ? (v - base) / Math.abs(base) * 100 : null; const better = d == null ? 0 : (row.higherIsBetter ? d : -d);
      const cls = v === row.best && sc.filter(s => s.flat).length > 1 ? "best" : ""; return `<td class="n ${cls}">${fmt(v)}${i !== bi && d != null && Math.abs(d) >= 3 ? `<div class="${better > 0 ? "better" : "worse"}" style="font-size:11px">${d > 0 ? "+" : ""}${d.toFixed(0)}%</div>` : ""}</td>`; };
    return `${manualCard(manual)}
    <div class="card"><h3 style="margin-top:0">Сравнительная таблица сценариев</h3>
      <div class="sev info" style="margin:0 0 8px"><div>⭐</div><div><b>Лучший сценарий: ${esc(rec.title || "—")}</b> ${rec.isBase ? "(исходный — менять ничего не нужно)" : ""}<div class="d">${esc(rec.reason || "")}</div></div></div>
      <div style="overflow:auto"><table class="cmp"><tr><th>Метрика</th>${sc.map(s => `<th ${rec.scenarioId === s.id ? 'style="background:rgba(111,208,140,.12)"' : ""}>${esc(s.title)}${s.manual ? " ✋" : ""}${rec.scenarioId === s.id ? " ⭐" : ""}<div class="dim" style="font-weight:400">${s.status === "ok" ? (s.gainPct != null ? "итог " + (s.gainPct > 0 ? "+" : "") + s.gainPct + "%" : "") : "<span class='worse'>не применилось</span>"}${s.disqualified ? "<br><span class='worse'>" + esc(s.disqualified) + "</span>" : ""}</div></th>`).join("")}</tr>
      ${(r.table || []).map(row => `<tr><td>${esc(row.label)} <span class="dim">${esc(row.unit)}</span></td>${sc.map((s, i) => cell(row, i)).join("")}</tr>`).join("")}</table></div>
      <div class="dim" style="margin-top:6px">«итог» — среднее изменение устойчивых метрик к исходному сценарию. Жирным — лучшее значение в строке. Разница меньше 3% — шум.</div></div>
    ${adobeCard(r, sc)}
    <div class="card"><h3 style="margin-top:0">Журнал настроек: было → стало (проверено системой)</h3><div style="overflow:auto"><table><tr><th>Сценарий</th><th>Настройка</th><th>Действие</th><th>До</th><th>После</th><th>Подтверждено системой</th></tr>
      ${(r.settingsLog || []).map(x => `<tr><td>${esc(x.scenario)}</td><td>${esc(x.title)}</td><td>${x.action === "apply" ? "включить" : "вернуть"}</td><td class="${stCls(x.before)}">${esc(x.before)}</td><td class="${stCls(x.after)}">${esc(x.after)}</td><td>${x.verified ? '<span class="better">✔ да</span>' : '<span class="worse">✖ НЕТ</span>'}${x.preexisting ? " <span class='dim'>(уже было)</span>" : ""}<div class="dim" style="font-size:11px">${esc((x.detail || "").slice(0, 180))}</div></td></tr>`).join("")}</table></div></div>
    <div class="card"><h3 style="margin-top:0">Условия замеров</h3><table>${sc.map(s => `<tr><td>${esc(s.title)}</td><td class="dim">${s.settle ? (s.settle.ok ? "✔ перед замером ПК успокоился за " + s.settle.waitedSec + " с (" + (s.settle.temp ?? "—") + " °C)" : "⚠ не успел успокоиться (" + (s.settle.temp ?? "—") + " °C, загрузка " + (s.settle.load ?? "—") + "%)") : "—"}${(s.notes || []).map(n => "<br>" + esc(n)).join("")}${(s.idleTop || []).length ? "<br>в простое грузили CPU: " + s.idleTop.slice(0, 3).map(p => esc(p.name) + " " + p.cpuPct + "%").join(", ") : ""}</td></tr>`).join("")}</table></div>`;
  }
  async function renderReport(el, st, rid) {
    const mode = getMode(); const key = "rep:" + rid + ":" + mode;
    if (el.dataset.mode === key) return; el.dataset.mode = key;
    const r = await api.get("/api/engineer/report?id=" + rid); if (r.error) { el.innerHTML = stepsBar(3) + "<div class='card'>Отчёт не найден</div>"; return; }
    window._engActive = st.active || [];
    const sc = r.scenarios || []; const manual = r.manualActions || [];
    el.innerHTML = `${stepsBar(3)}${modeSwitch(mode)}${bestBanner(r, sc)}${mode === "novice" ? noviceView(r, sc, manual) : proView(r, sc, manual)}
      ${(r.problems || []).length ? `<div class="sev warn"><div>⚠️</div><div><b>Проблемы запуска:</b><ul>${r.problems.map(p => `<li>${esc(p)}</li>`).join("")}</ul></div></div>` : ""}`;
  }

  // ───────── действия ─────────
  document.addEventListener("click", async ev => {
    const t = ev.target.closest("[data-e]"); if (!t) return; const a = t.dataset.e;
    try {
      if (a === "tgt") { targets = targets.filter(x => x !== t.dataset.id); if (t.checked) targets.push(t.dataset.id); saveTargets(); return; }
      if (a === "mode") { setMode(t.dataset.m); root().dataset.mode = ""; return render(); }
      if (a === "recdone") { if (!t.dataset.id) return; await api.post("/api/recs/update", { id: t.dataset.id, status: t.checked ? "done" : "new" }); toast(t.checked ? "Отмечено как сделанное" : "Снова в списке", 2500); return; }
      if (a === "gstart") { await api.post("/api/engineer/guided/start"); return render(); }
      if (a === "gskip") { if (!confirm("Пропустить этот тест?")) return; await api.post("/api/engineer/guided/skip"); return render(); }
      if (a === "reveal") { await api.post("/api/adobe/reveal", { path: t.dataset.path }); return; }
      if (a === "chk") { confirmed[t.dataset.id] = t.checked; const el = root(); const st = await api.get("/api/engineer/state"); updatePrepLive(el, st); return; }
      ev.preventDefault();
      if (a === "start") { t.disabled = true; viewReportId = null; root().dataset.mode = ""; await api.post("/api/engineer/start", { confirmed: Object.keys(confirmed).filter(k => confirmed[k]), targets }); toast("Режим инженера запущен. Не трогайте ПК."); return render(); }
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
