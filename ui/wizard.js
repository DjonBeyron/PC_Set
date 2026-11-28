"use strict";
// wizard.js — режим тестирования: слайд за слайдом ведёт по всему циклу «замер ДО → логи → исправления → замер ПОСЛЕ → сравнение».
// Состояние шага и id замеров хранится в localStorage, поэтому после обновления/перезапуска приложения режим продолжается с того же слайда.
(function () {
  const KEY = "pcset_wiz";
  const load = () => { try { return Object.assign({ i: 0, active: false, profile: "quick", beforeRun: null, afterRun: null, uploaded1: false, uploaded2: false }, JSON.parse(localStorage.getItem(KEY) || "{}")); } catch (e) { return { i: 0, active: false, profile: "quick" }; } };
  const W = { st: load(), timer: null, ctx: {} };
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(W.st)); } catch (e) { } };
  const $w = s => document.querySelector("#wiz " + s);
  const PROFILES = { quick: { name: "Быстрый (≈4 мин)", sustained: 20, diskMB: 1024, suites: ["cpu", "mem", "disk", "latency", "edit", "game"] },
                     full: { name: "Полный (≈10–12 мин, лучше ловит троттлинг, + простой)", sustained: 60, diskMB: 2048, suites: ["cpu", "mem", "disk", "latency", "edit", "game", "idle"] } };
  const ok = (b, t) => `<span class="${b ? "better" : "worse"}">${b ? "✔" : "✖"}</span> ${t}`;

  // ───────── слайды ─────────
  const STEPS = [];

  STEPS.push({ id: "intro", title: "Что мы сделаем", render(el) {
    el.innerHTML = `<p>Цель — выяснить, <b>что именно тормозит</b> ваш ПК, и честно показать, помогли ли исправления. Весь путь займёт 20–30 минут вместе с ожиданием моих исправлений.</p>
    <ol class="wl"><li>Проверим, что всё нужное установлено</li><li>Подготовим ПК к честному замеру</li><li>Снимок системы и замер <b>«ДО»</b></li><li>Отправим логи мне (я прочитаю и подготовлю исправления)</li><li>Установим обновление и <b>применим исправления</b></li><li>Замер <b>«ПОСЛЕ»</b> и таблица сравнения</li></ol>
    <p class="dim">Вы можете выйти в любой момент — режим продолжится с того же слайда. Кнопка «Справка» открывает короткую текстовую памятку.</p>
    <button class="ghost small" data-w="help">Справка</button>`; } });

  STEPS.push({ id: "prep", title: "Подготовка приложения", render(el) {
    el.innerHTML = `<div id="wChecks"></div>
    <h3>Имя машины и GitHub</h3><div class="row"><label>Имя машины <input type="text" id="wLabel" placeholder="desktop / china-laptop"></label>
    <label>Токен GitHub <input type="password" id="wToken" placeholder="github_pat_…" style="width:280px"></label><button class="small" data-w="saveCfg">Сохранить</button><span id="wCfgMsg" class="dim"></span></div>
    <p class="dim">Токен: fine-grained, только репозиторий PC_Set, <i>Contents: Read and write</i>. Нужен для отправки логов. Хранится только на этом ПК.</p>`;
    const s = S.settings || {}; $w("#wLabel").value = s.machineLabel || "";
  }, tick(el) {
    const rq = S.requirements || [], miss = rq.filter(r => !r.ok);
    $w("#wChecks").innerHTML = `<div class="card">${ok(S.admin, "Права администратора" + (S.admin ? "" : ' — <button class="small" data-w="elevate">Запустить от администратора</button>'))}</div>
      <div class="card"><b>Компоненты</b>${reqCard() || `<div class="better">✔ Всё установлено</div>`}</div>
      <div class="card">${ok(S.settings && S.settings.tokenSet, "Токен GitHub " + (S.settings && S.settings.tokenSet ? "задан" : "не задан (нужен для отправки логов)"))}</div>`;
  }, canNext: () => true, hint: () => (S.requirements || []).some(r => !r.ok) ? "Не всё установлено — часть тестов будет пропущена" : "" });

  STEPS.push({ id: "cond", title: "Условия честного замера", render(el) {
    el.innerHTML = `<p>Цифры зависят от состояния ПК. Выполните по списку и отметьте галочками:</p>
    <div id="wPower"></div>
    <label class="chk wchk"><input type="checkbox" class="wc"> Закрыл браузерные вкладки (кроме этой), мессенджеры, Premiere / After Effects / игры</label>
    <label class="chk wchk"><input type="checkbox" class="wc"> Закрыл ненужное в трее (облачные синхронизации, торренты, обновления)</label>
    <label class="chk wchk"><input type="checkbox" class="wc"> ПК не занят загрузкой/установкой (Windows Update, антивирус не сканирует)</label>
    <label class="chk wchk"><input type="checkbox" class="wc"> Схема питания та же, что в обычной работе (не меняю её между замерами)</label>
    <label class="chk wchk"><input type="checkbox" class="wc"> Дам ПК 2–3 минуты постоять в простое перед стартом</label>
    <p class="dim">Во время замера не трогайте мышь и <b>не сворачивайте вкладку</b> — на GPU-этапе она должна быть активной.</p>`;
    el.querySelectorAll(".wc").forEach(c => c.onchange = () => W.update());
  }, tick() {
    const p = S.power || {}, lap = !!(window._snap && window._snap.system && window._snap.system.isLaptop);
    $w("#wPower").innerHTML = p.onAC === false ? `<div class="sev warn"><div>⚠️</div><div><b>Питание: работа от батареи.</b> Подключите зарядку — замер на батарее занижен.</div></div>` :
      p.onAC === true ? `<div class="card">${ok(true, "Питание от сети подключено")}</div>` : `<div class="card dim">Состояние питания не определено (стационарный ПК или не Windows).</div>`;
  }, canNext: () => [...document.querySelectorAll("#wiz .wc")].every(c => c.checked) && (S.power || {}).onAC !== false,
  hint: () => (S.power || {}).onAC === false ? "Подключите зарядку" : ([...document.querySelectorAll("#wiz .wc")].every(c => c.checked) ? "" : "Отметьте все пункты") });

  STEPS.push({ id: "snap", title: "Снимок системы", render(el) {
    el.innerHTML = `<p>Соберём полную картину: железо, драйверы, настройки Windows, процессы. Займёт 15–60 секунд.</p><button data-w="snap" id="wSnapBtn">⟳ Собрать снимок</button><div id="wSnap" style="margin-top:12px"></div>`;
  }, tick() {
    const j = S.snapshotJob || {}; const el = $w("#wSnap"); if (!el) return;
    if (j.state === "running") el.innerHTML = bar(j.pct || 0, j.label); else if (j.state === "error") el.innerHTML = `<div class="sev crit"><div>⛔</div><div>${esc(j.error)}</div></div>`;
    else if (S.hasSnapshot) el.innerHTML = `<div class="better">✔ Снимок готов</div><div id="wFind"></div>`;
    const b = $w("#wSnapBtn"); if (b) b.disabled = j.state === "running";
    if (S.hasSnapshot && j.state !== "running" && !W.ctx.finds) { W.ctx.finds = 1; api.get("/api/findings").then(f => { const h = $w("#wFind"); if (h) h.innerHTML = `<h3>Что видно уже сейчас (${f.length})</h3>` + (f.slice(0, 6).map(x => `<div class="sev ${x.severity}"><div>${sevIcon[x.severity]}</div><div><b>${esc(x.title)}</b></div></div>`).join("") || '<span class="dim">явных проблем нет</span>'); }); }
  }, canNext: () => S.hasSnapshot && (S.snapshotJob || {}).state !== "running", hint: () => S.hasSnapshot ? "" : "Сначала соберите снимок" });

  function benchStep(phase) {
    const key = phase === "before" ? "beforeRun" : "afterRun";
    return { id: "bench-" + phase, title: phase === "before" ? "Замер «ДО правок»" : "Замер «ПОСЛЕ правок»", render(el) {
      const locked = phase === "after";
      el.innerHTML = `${locked ? `<p>Те же условия, что и в замере «ДО»: зарядка, закрытые программы, <b>тот же профиль</b>. Если применяли исправления с перезагрузкой — перезагрузитесь и подождите 2–3 минуты.</p>` : `<p>Выберите профиль. Во время замера ПК будет нагружен — это нормально.</p>`}
      <div class="row">${Object.entries(PROFILES).map(([k, p]) => `<label class="chk"><input type="radio" name="wprof" value="${k}" ${W.st.profile === k ? "checked" : ""} ${locked ? "disabled" : ""}> ${p.name}</label>`).join("")}</div>
      <div class="row"><input type="text" id="wBLabel" placeholder="Название замера" value="${phase === "before" ? "до исправлений" : "после исправлений"}" style="min-width:220px"><input type="text" id="wBNote" placeholder="Условия (на морозе, на подставке…)" style="min-width:220px"><button id="wBStart" data-w="bench" data-phase="${phase}">▶ Запустить замер</button><button class="ghost" data-w="benchStop" id="wBStop" style="display:none">Стоп</button></div>
      <div id="wBProg"></div>${LiveBench.html("wLiveBox")}<div id="wBRes"></div>`;
      el.querySelectorAll("input[name=wprof]").forEach(r => r.onchange = () => { W.st.profile = r.value; save(); });
      W.ctx.shown = null; if (W.st[key]) W.ctx.showRun = W.st[key];
    }, async tick() {
      const st = await api.get("/api/bench/status"); const run = st.state === "running";
      const b = $w("#wBStart"), s = $w("#wBStop"); if (!b) return; b.disabled = run; s.style.display = run ? "" : "none";
      if (st.needsGpu && !gpuRunning) runGpu();
      if (run && !W.ctx.waiting && !W.st[key]) W.ctx.waiting = phase;   // вернулись на слайд во время идущего замера
      LiveBench.update($w("#wLiveBox")).catch(() => { });
      const pr = $w("#wBProg");
      if (st.state === "idle") pr.innerHTML = ""; else pr.innerHTML = `<div class="progress"><i style="width:${st.progress || 0}%"></i></div><div>${run ? "Выполняется: <b>" + esc(st.stage) + "</b>" + (st.needsGpu ? " — <b>не сворачивайте вкладку</b>" : "") : st.state === "done" ? "✅ Готово" : st.state === "error" ? "❌ " + esc(st.error) : esc(st.state)}</div><div class="log" style="max-height:110px">${esc((st.log || []).slice(-6).join("\n"))}</div>`;
      if (st.state === "done" && st.runId && W.ctx.waiting === phase) { W.st[key] = st.runId; W.ctx.showRun = st.runId; W.ctx.waiting = null; save(); }
      if (W.ctx.showRun && W.ctx.shown !== W.ctx.showRun) {
        W.ctx.shown = W.ctx.showRun; const r = await api.get("/api/run?id=" + W.ctx.showRun); if (!r.id || !$w("#wBRes")) return;
        $w("#wBRes").innerHTML = `<h3>Результат</h3><div class="scorebox">${Object.entries(r.scores || {}).map(([g, v]) => `<div class="tile"><div class="l">${esc(g)}</div><div class="v">${v}</div></div>`).join("")}</div>` +
          (r.findings || []).slice(0, 8).map(f => `<div class="sev ${f.severity}"><div>${sevIcon[f.severity]}</div><div><b>${esc(f.title)}</b><div class="d">${esc(f.detail)}</div></div></div>`).join("") + (Object.keys(r.errors || {}).length ? `<div class="dim">Не выполнено: ${Object.entries(r.errors).map(([k, v]) => esc(k + ": " + v)).join("; ")}</div>` : "");
        W.update();
      }
    }, canNext: () => !!W.st[key], hint: () => W.st[key] ? "" : "Запустите замер и дождитесь его окончания" };
  }
  STEPS.push(benchStep("before"));

  function uploadStep(n) {
    const first = n === 1;
    return { id: "up" + n, title: first ? "Отправка логов мне" : "Отправка итоговых логов", render(el) {
      el.innerHTML = `<p>${first ? "Отправляем снимок, замер «ДО», историю и диагностику в репозиторий. Я прочитаю их и подготовлю исправления." : "Отправим результаты после исправлений, чтобы я проверил эффект."}</p>
      <textarea id="wCmt" placeholder="${first ? "Что тормозит и где: например «Premiere — лагает предпросмотр, экспорт долго»; «в играх просадки». Чем больше деталей — тем точнее разбор." : "Что стало лучше/хуже субъективно? Остались ли лаги?"}"></textarea>
      <div class="row"><label class="chk"><input type="checkbox" id="wApp" checked> <b>Дополнить</b> (сохранить прежние логи и комментарии в репозитории)</label></div>
      <div class="row"><button data-w="upload" data-n="${n}" id="wUpBtn">⬆ Отправить в репозиторий</button></div><div id="wUpOut" class="dim"></div>
      ${W.st["uploaded" + n] ? '<div class="better">✔ Уже отправлено в этой сессии</div>' : ""}`;
    }, tick() { }, canNext: () => true, hint: () => W.st["uploaded" + n] ? "" : "Логи ещё не отправлены" ,
    after: first ? `<div class="sev info"><div>💬</div><div><b>Теперь напишите мне в чат: «читай логи».</b><div class="d">Я прочитаю отчёт и выложу fix-паки. Когда я отвечу — переходите к следующему слайду (можно закрыть режим и вернуться).</div></div></div>` : `<div class="sev info"><div>💬</div><div><b>Напишите мне в чат: «читай логи»</b> — разберу итог.</div></div>` };
  }
  STEPS.push(uploadStep(1));

  STEPS.push({ id: "update", title: "Получить исправления (обновление)", render(el) {
    el.innerHTML = `<p>Когда я сообщу, что исправления готовы, обновите приложение — fix-паки приходят вместе с ним.</p>
    <div class="row"><button data-w="chkUpd">Проверить обновление</button><button class="ghost" data-w="restart">⟲ Жёсткий перезапуск</button></div><div id="wUpd" class="dim" style="margin-top:8px"></div>
    <p class="dim">Если приложение не обновляется — запустите <code>UPDATE.bat</code> в папке приложения (он сам закроет все копии, обновит и запустит заново).</p>`;
  }, tick() { }, canNext: () => true });

  STEPS.push({ id: "fixes", title: "Применение исправлений", render(el) {
    el.innerHTML = `<p>Читайте описание каждого исправления. Перед применением создаётся точка восстановления и снимок системы; каждое можно откатить.</p><div id="wFx"></div>`;
    W.ctx.fxHash = "";
  }, async tick() {
    const fx = await api.get("/api/fixes"); const h = JSON.stringify(fx.map(f => [f.id, (f.state || {}).status, (f.state || {}).ts]));
    if (h === W.ctx.fxHash || !$w("#wFx")) return; W.ctx.fxHash = h;
    $w("#wFx").innerHTML = (fx.some(f => f.deprecated && ["applied", "unconfirmed"].includes((f.state || {}).status)) ? `<div class="sev crit"><div>↶</div><div><b>Применены исправления, которые лучше убрать.</b><div class="d"><button class="small" data-w="undoAllBad">↶ Откатить всё не рекомендуемое</button></div></div></div>` : "") + (!S.admin ? `<div class="sev warn"><div>⚠️</div><div><b>Нет прав администратора</b> — <button class="small" data-w="elevate">Запустить от администратора</button></div></div>` : "") +
      (fx.map(f => { const st = f.state || {}; return `<div class="card"><b>${esc(f.title)}</b> <span class="pill ${f.risk}">риск: ${esc(f.risk)}</span>${st.status && st.status !== "new" ? `<span class="pill ${st.status}">${st.status === "unconfirmed" ? "применён? (по бэкапу)" : esc(st.status)}</span>` : ""}${f.deprecated ? '<span class="pill failed">не рекомендуется</span>' : ""}${st.verified === true ? '<span class="pill applied">подтверждено системой</span>' : st.verified === false ? '<span class="pill failed">НЕ подтверждено системой</span>' : (st.status === "applied" ? '<span class="pill">проверки нет</span>' : "")}${f.reboot ? '<span class="pill">нужна перезагрузка</span>' : ""}
        <div class="dim" style="margin:6px 0">${esc(f.description)}</div><div class="row"><button class="small" data-w="fxApply" data-id="${f.id}">▶ Применить</button>${f.scripts.verify ? `<button class="small ghost" data-w="fxVerify" data-id="${f.id}">🔎 Проверить сейчас</button>` : ""}${f.scripts.undo ? `<button class="small ghost" data-w="fxUndo" data-id="${f.id}" ${["applied", "unconfirmed"].includes(st.status) ? "" : "disabled"}>↶ Откатить</button>` : ""}</div>
        ${(st.steps || []).length ? `<div class="dim">${st.steps.map(x => (x.ok ? "✔ " : "✖ ") + esc(x.name) + (x.ok ? "" : " — " + esc(x.detail))).join("<br>")}</div>` : ""}
        ${st.status === "failed" ? `<div class="log">${esc((st.stdout || "") + (st.stderr || ""))}</div><div class="dim">Отправьте логи (двойной клик по версии) — причина будет в отчёте.</div>` : ""}</div>`; }).join("") || '<div class="card dim">Исправлений пока нет. Вернитесь после того, как я отвечу на «читай логи», и обновите приложение на предыдущем слайде.</div>');
  }, canNext: () => true });

  STEPS.push(benchStep("after"));

  STEPS.push({ id: "compare", title: "Сравнение: первый · предыдущий · свежий", render(el) { el.innerHTML = `<div id="wCmp" class="dim">Считаю…</div>`; W.ctx.cmpDone = false; },
    async tick() {
      if (W.ctx.cmpDone || !$w("#wCmp")) return; W.ctx.cmpDone = true;
      try { const rep = await api.get("/api/report3"); $w("#wCmp").innerHTML = renderReport3(rep); } catch (e) { $w("#wCmp").textContent = "Ошибка: " + e.message; }
    }, canNext: () => true });

  STEPS.push(uploadStep(2));

  STEPS.push({ id: "done", title: "Готово", render(el) {
    el.innerHTML = `<p style="font-size:16px">🎉 Цикл завершён. История замеров и действий сохранена локально (<code>data/history.json</code>) и в репозитории.</p>
    <ul><li>Хотите ещё круг оптимизации — напишите «читай логи», я подготовлю следующие правки, затем повторите слайды «Получить исправления → Применение → Замер ПОСЛЕ».</li><li>Все замеры и таблицы доступны во вкладках «Бенчмарк» и «История и сравнение».</li></ul>
    <button data-w="reset">Начать режим заново</button>`; }, canNext: () => false });

  // ───────── оболочка ─────────
  function ensureDom() {
    if (document.getElementById("wiz")) return;
    document.body.insertAdjacentHTML("beforeend", `<div id="wiz" class="wiz hidden"><div class="wiz-box">
      <div class="wiz-head"><div><span id="wStep" class="dim"></span><h2 id="wTitle" style="margin:2px 0 0"></h2></div><button class="ghost small" data-w="exit">✕ Выйти</button></div>
      <div id="wDots" class="wdots"></div><div id="wBody" class="wiz-body"></div><div id="wAfter"></div>
      <div class="wiz-foot"><button class="ghost" data-w="prev" id="wPrev">← Назад</button><span id="wHint" class="dim"></span><button data-w="next" id="wNext">Далее →</button></div></div></div>`);
    $w("").addEventListener("click", onClick);
  }
  W.update = function () {
    const s = STEPS[W.st.i]; if (!s || !document.getElementById("wiz")) return;
    $w("#wPrev").disabled = W.st.i === 0;
    const can = s.canNext ? s.canNext() : true; const nx = $w("#wNext"); nx.disabled = !can; nx.style.display = W.st.i === STEPS.length - 1 ? "none" : "";
    $w("#wHint").textContent = s.hint ? s.hint() : "";
  };
  function renderStep() {
    const s = STEPS[W.st.i]; W.ctx = {}; save();
    $w("#wStep").textContent = `Шаг ${W.st.i + 1} из ${STEPS.length}`; $w("#wTitle").textContent = s.title;
    $w("#wDots").innerHTML = STEPS.map((x, i) => `<i class="${i < W.st.i ? "done" : i === W.st.i ? "cur" : ""}" title="${esc(x.title)}"></i>`).join("");
    $w("#wAfter").innerHTML = s.after && W.st["uploaded" + (s.id === "up1" ? 1 : 2)] ? s.after : "";
    s.render($w("#wBody")); W.update(); tickNow();
  }
  async function tickNow() { try { await refreshState(); const s = STEPS[W.st.i]; if (s && s.tick) await s.tick($w("#wBody")); W.update(); } catch (e) { } }
  async function onClick(ev) {
    const t = ev.target.closest("[data-w]"); if (!t) return; ev.preventDefault(); const a = t.dataset.w;
    try {
      if (a === "exit") return close();
      if (a === "next") { if (W.st.i < STEPS.length - 1) { W.st.i++; renderStep(); } return; }
      if (a === "prev") { if (W.st.i > 0) { W.st.i--; renderStep(); } return; }
      if (a === "reset") { W.st = { i: 0, active: true, profile: W.st.profile }; save(); return renderStep(); }
      if (a === "help") return showHowTo();
      if (a === "elevate") { if (confirm("Приложение перезапустится с правами администратора (UAC). Режим продолжится с этого слайда.")) { await api.post("/api/elevate"); toast("Перезапуск…", 15000); setTimeout(() => location.reload(), 7000); } return; }
      if (a === "saveCfg") { const p = { machineLabel: $w("#wLabel").value }; if ($w("#wToken").value) p.token = $w("#wToken").value; await api.post("/api/settings", p); $w("#wToken").value = ""; $w("#wCfgMsg").textContent = "✔ сохранено"; return tickNow(); }
      if (a === "setupStart") { await api.post("/api/setup/start"); return tickNow(); }
      if (a === "snap") { W.ctx.finds = 0; await api.post("/api/snapshot", {}); return tickNow(); }
      if (a === "bench") { const p = PROFILES[W.st.profile]; await api.post("/api/settings", { sustainedSec: p.sustained, diskTestMB: p.diskMB }); W.ctx.waiting = t.dataset.phase; W.ctx.showRun = null; W.ctx.shown = null; $w("#wBRes").innerHTML = ""; await api.post("/api/bench/start", { suites: p.suites, phase: t.dataset.phase, label: $w("#wBLabel").value, note: ($w("#wBNote") || {}).value || "" }); return tickNow(); }
      if (a === "benchStop") return api.post("/api/bench/cancel");
      if (a === "upload") { t.disabled = true; $w("#wUpOut").textContent = "Собираю диагностику и отправляю…"; try { const r = await api.post("/api/sync/upload", { comment: $w("#wCmt").value, append: $w("#wApp").checked }); W.st["uploaded" + t.dataset.n] = true; save(); $w("#wUpOut").innerHTML = `✔ ${r.mode === "append" ? "дополнено" : "заменено"} (${r.files.length} файлов) — <a href="${esc(r.url)}" target="_blank">открыть на GitHub</a>`; $w("#wAfter").innerHTML = STEPS[W.st.i].after; } catch (e) { $w("#wUpOut").textContent = "✖ " + e.message + (S.settings && !S.settings.tokenSet ? " — задайте токен на слайде «Подготовка»" : ""); } t.disabled = false; return W.update(); }
      if (a === "chkUpd") { $w("#wUpd").textContent = "Проверяю…"; const r = await api.get("/api/update/check"); if (r.error) return void ($w("#wUpd").innerHTML = `<span class="worse">✖ ${esc(r.error)}</span>`); if (!r.available) return void ($w("#wUpd").innerHTML = `<span class="better">✔ Установлена актуальная версия ${esc(r.current)}</span> — если я писал о новых исправлениях, а их нет, подождите минуту и проверьте снова.`); $w("#wUpd").innerHTML = `Доступна версия <b>${esc(r.remote)}</b> (у вас ${esc(r.current)}). <button class="small" data-w="doUpd">Установить и перезапустить</button>`; return; }
      if (a === "doUpd") return doUpdate();
      if (a === "restart") { if (confirm("Закрыть ВСЕ копии PC SET и запустить заново?")) restartNow(); return; }
      if (a === "fxApply") { if (window._fixBusy) return toast("Подождите: другое исправление ещё применяется — они идут по одному"); if (!confirm("Применить исправление? Будет создана точка восстановления и снимок системы (до минуты).")) return; window._fixBusy = true; $w("").querySelectorAll("[data-w=fxApply],[data-w=fxUndo]").forEach(b => b.disabled = true); toast("Применяю… не закрывайте приложение"); try { const r = await api.post("/api/fix/apply", { id: t.dataset.id }); toast(r.status !== "applied" ? "✖ Скрипт завершился с ошибкой, см. шаги" : r.verified === false ? "⚠ Скрипт выполнен, но система НЕ подтвердила изменение" : r.verified === true ? "✔ Применено и подтверждено системой" : "✔ Выполнено (проверки нет)", 9000); } finally { window._fixBusy = false; } W.ctx.fxHash = ""; return tickNow(); }
      if (a === "undoAllBad") { if (window._fixBusy) return toast("Подождите: идёт другое действие"); if (!confirm("Откатить все не рекомендуемые исправления? Это займёт 1–2 минуты.")) return; window._fixBusy = true; t.disabled = true; toast("Откатываю… не закрывайте приложение", 8000); try { const r = await api.post("/api/fix/undo_deprecated", {}); toast(r.results.map(x => (x.status === "reverted" ? (x.verified === false ? "⚠ " : "✔ ") : "✖ ") + x.title.slice(0, 40)).join("  |  "), 14000); } finally { window._fixBusy = false; } W.ctx.fxHash = ""; return tickNow(); }
      if (a === "fxVerify") { t.disabled = true; try { const r = await api.post("/api/fix/verify", { id: t.dataset.id, mode: "apply" }); toast((r.ok ? "✔ Подтверждено: " : "✖ НЕ в ожидаемом состоянии: ") + r.output.replace(/\n/g, " | ").slice(0, 300), 12000); } finally { t.disabled = false; } return; }
      if (a === "fxUndo") { if (!confirm("Откатить исправление?")) return; t.disabled = true; const r = await api.post("/api/fix/undo", { id: t.dataset.id }); toast(r.status === "reverted" ? "✔ Откатено" : "✖ Ошибка"); W.ctx.fxHash = ""; return tickNow(); }
    } catch (e) { toast("Ошибка: " + e.message, 9000); }
  }
  function open() { ensureDom(); W.st.active = true; save(); $w("").classList.remove("hidden"); clearInterval(W.timer); W.timer = setInterval(tickNow, 1000); renderStep(); }
  function close() { W.st.active = false; save(); clearInterval(W.timer); $w("").classList.add("hidden"); }
  window.openWizard = open; window._wiz = { W, PROFILES, STEPS };
  document.getElementById("btnHelp").onclick = open;
  document.getElementById("btnHelp").textContent = "▶ Режим тестирования";
  if (W.st.active) setTimeout(open, 600);   // продолжить после перезапуска/обновления
})();
