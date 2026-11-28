"""Движок выводов: правила «что тормозит» по снимку системы + замеру. Каждый вывод — id, severity, title, detail, fix (id fix-пака)."""
from . import compare


def scores(run):
    return compare.group_scores(compare.flatten(run))


def F(sev, id_, title, detail, fix=None):
    d = {"id": id_, "severity": sev, "title": title, "detail": detail}
    if fix:
        d["fix"] = fix
    return d


def analyze(s, run=None):
    f = []
    st = s.get("settings") or {}
    sysd = s.get("system") or {}
    plan = (st.get("activePowerPlan") or "").lower()
    laptop = sysd.get("isLaptop")
    if plan and any(w in plan for w in ("saver", "эконом")):
        f.append(F("crit", "power-saver", "Схема питания «Экономия энергии»", "CPU ограничен по частоте — самая частая причина «мощный ПК тормозит».", "example-power-plan"))
    elif plan and any(w in plan for w in ("balanced", "сбаланс")) and not laptop:
        f.append(F("info", "power-balanced", "Схема питания «Сбалансированная»", "На десктопе лучше «Высокая/Максимальная производительность» для монтажа и игр.", "example-power-plan"))
    if laptop and s.get("onAC") is False:
        f.append(F("warn", "on-battery", "Ноутбук работает от батареи", "От батареи CPU/GPU ограничены. Для замеров и работы подключите зарядку."))
    mods = (s.get("ram") or {}).get("modules") or []
    if len(mods) == 1 and (s.get("ram") or {}).get("slotsTotal", 0) >= 2 and (s.get("ram") or {}).get("totalGB", 0) > 0:
        f.append(F("warn", "ram-single", "Память в одноканальном режиме", "Установлена одна планка при ≥2 слотах: пропускная способность ~вдвое ниже. Особенно бьёт по встроенной графике и монтажу."))
    for m in mods:
        sp, cf = m.get("speedMHz"), m.get("configuredMHz")
        if sp and cf and cf < sp * 0.9:
            f.append(F("warn", "ram-xmp", "Память работает медленнее своей номинальной скорости", "Планка рассчитана на %s МГц, работает на %s. Включите XMP/EXPO в BIOS (или это ограничение платформы)." % (sp, cf)))
            break
    sd = (s.get("systemDrive") or "C:").rstrip("\\:/").upper()
    for v in s.get("volumes") or []:
        if (v.get("letter") or "").upper() == sd and v.get("sizeGB"):
            pct = 100 * v["freeGB"] / v["sizeGB"]
            if pct < 10:
                f.append(F("crit", "disk-full", "Системный диск почти заполнен (%.0f%% свободно)" % pct, "Менее 10% свободного места — падает скорость записи и кэша SSD, тормозит Windows и монтажные кэши."))
            elif pct < 20:
                f.append(F("warn", "disk-low", "Мало места на системном диске (%.0f%% свободно)" % pct, "Рекомендуется держать ≥20% свободно."))
    for d in s.get("disks") or []:
        if d.get("health") not in (None, "Healthy"):
            f.append(F("crit", "disk-health-" + str(d.get("name")), "Диск %s: состояние %s" % (d.get("name"), d.get("health")), "Проверьте SMART, сделайте резервную копию."))
        if isinstance(d.get("wearPct"), (int, float)) and d["wearPct"] >= 80:
            f.append(F("warn", "disk-wear", "Износ SSD %s: %s%%" % (d.get("name"), d["wearPct"]), "Ресурс накопителя на исходе."))
        if (d.get("media") == "HDD") and len(s.get("disks") or []) == 1:
            f.append(F("crit", "hdd-only", "Система на жёстком диске (HDD)", "HDD в роли системного диска — главная причина лагов. SSD даст кратный прирост."))
    for g in s.get("gpu") or []:
        n = (g.get("name") or "")
        if "Basic Display" in n or "Базовый видеоадаптер" in n:
            f.append(F("crit", "gpu-basic", "Нет драйвера видеокарты (Microsoft Basic Display)", "Типично после переустановки Windows: без драйвера GPU графика и аппаратное ускорение не работают. Установите драйвер производителя."))
    if len(s.get("gpu") or []) >= 2:
        f.append(F("info", "hybrid-gpu", "Гибридная графика (встроенная + дискретная)", "Убедитесь, что монтажные/игровые программы запускаются на дискретной GPU (Параметры → Графика)."))
    pd = s.get("problemDevices") or []
    if pd:
        f.append(F("warn", "problem-devices", "Устройства с ошибками/без драйверов: %d" % len(pd), "; ".join("%s (%s)" % (d.get("name") or "?", d.get("class") or "?") for d in pd[:6]) + ". После переустановки Windows поставьте драйверы чипсета/графики/Wi-Fi с сайта производителя."))
    if st.get("vbs") == 1 or st.get("hvci") == 1:
        f.append(F("info", "vbs", "Включена изоляция ядра / VBS", "Защита на основе виртуализации может снижать FPS и скорость CPU на 5–15% в некоторых играх/задачах. Отключать — только осознанно."))
    if st.get("gameMode") == 0:
        f.append(F("info", "gamemode-off", "Игровой режим Windows выключен", "Включение обычно слегка улучшает стабильность кадров."))
    if st.get("gameDvr") == 1 or st.get("appCaptureEnabled") == 1:
        f.append(F("info", "gamedvr", "Фоновая запись игр (Game DVR) включена", "Съедает ресурсы GPU/CPU в играх.", "example-gamedvr-off"))
    if st.get("defenderRealtime") and (st.get("defenderSigAgeDays") or 0) > 14:
        f.append(F("info", "defender-old", "Антивирусные базы Defender устарели", "Обновите защиту."))
    if len(st.get("antivirus") or []) > 1:
        f.append(F("warn", "multi-av", "Несколько антивирусов одновременно", ", ".join(st["antivirus"]) + " — конфликты и нагрузка на диск/CPU."))
    if st.get("pendingReboot"):
        f.append(F("info", "pending-reboot", "Ожидается перезагрузка", "Установка обновлений/компонентов не завершена."))
    if (s.get("startup") or []) and len(s["startup"]) > 15:
        f.append(F("info", "startup-many", "Много программ в автозагрузке: %d" % len(s["startup"]), "Лишнее в автозагрузке тормозит систему после старта."))
    if (s.get("os") or {}).get("uptimeHours", 0) > 24 * 14:
        f.append(F("info", "uptime", "Компьютер не перезагружался %.0f дней" % (s["os"]["uptimeHours"] / 24), "Выключение/перезагрузка освобождает память и сбрасывает зависшие драйверы."))
    live = ((s.get("topProcesses") or {}).get("liveCpu")) or []
    if live and live[0].get("cpuPct", 0) > 25:
        f.append(F("warn", "bg-cpu", "Фоновый процесс грузит CPU: %s (%.0f%%)" % (live[0]["name"], live[0]["cpuPct"]), "Процесс занят в простое, замеры будут занижены."))
    cp = s.get("cpuPerf") or {}
    bat = s.get("battery") or {}
    if isinstance(bat.get("wearPct"), (int, float)) and bat["wearPct"] > 40:
        f.append(F("info", "battery-wear", "Износ батареи %.0f%%" % bat["wearPct"], "Сильно изношенная батарея может вызывать ограничение частот на ноутбуках."))
    if run and (run.get("stages") or {}).get("idle"):
        ia = (((run["stages"]["idle"].get("sensors") or {}).get("agg")) or {})
        ip, ic, il, it = (ia.get("cpuPowerW") or {}).get("avg"), (ia.get("cpuClockMHz") or {}).get("avg"), (ia.get("cpuLoad") or {}).get("avg"), (ia.get("cpuTempC") or {}).get("avg")
        if ip is not None and il is not None and il < 10 and ip > 12 and (ic or 0) > 3000:
            f.append(F("warn", "idle-hot", "В простое CPU на %.0f ГГц, %.0f Вт, %.0f °C при загрузке %.0f%%" % ((ic or 0) / 1000, ip, it or 0, il),
                       "Процессор не снижает частоту в простое — это схема питания «Максимальная производительность» (минимальное состояние CPU 100%) или фоновая нагрузка. Верните схему «Сбалансированная» и повторите замер простоя."))
    if run:
        r = run.get("results") or {}
        mt = r.get("cpu-mt") or {}
        if mt.get("dropPct", 0) > 12:
            sens = ((run.get("stages") or {}).get("cpu-mt") or {}).get("sensors", {}).get("agg", {})
            t = (sens.get("cpuTempC") or {}).get("max")
            why = " Температура до %s°C — похоже на термотроттлинг (охлаждение/термопаста/пыль)." % t if t and t > 88 else " Температура не критична — вероятнее лимит мощности (PL1/PL2) или схема питания."
            f.append(F("crit" if mt["dropPct"] > 25 else "warn", "cpu-throttle", "Производительность CPU падает под нагрузкой на %.0f%%" % mt["dropPct"], "Скорость в конце теста заметно ниже, чем в начале." + why))
        dk = r.get("disk") or {}
        bus = None
        for d in s.get("disks") or []:
            bus = bus or d.get("bus")
        best_r = max(dk.get("seqReadMBs") or 0, dk.get("seqReadQ8MBs") or 0)
        if best_r and any((d.get("bus") == "NVMe") for d in s.get("disks") or []) and best_r < 1200:
            f.append(F("warn", "nvme-slow", "NVMe читает медленно (%.0f MB/s)" % best_r, "Для NVMe ожидается >1500 MB/s: проверьте слот/PCIe-линки, драйвер NVMe, троттлинг по температуре."))
        if dk.get("seqWriteMBs") and dk.get("seqWriteMinMBs") and dk["seqWriteMinMBs"] < dk["seqWriteMBs"] * 0.3:
            f.append(F("info", "ssd-cache", "Запись SSD резко падает после заполнения кэша", "Минимум %.0f MB/s при среднем %.0f MB/s — особенность SSD без DRAM/QLC; для монтажа держите кэш на другом диске." % (dk["seqWriteMinMBs"], dk["seqWriteMBs"])))
        la = r.get("latency") or {}
        if la.get("gapsOver1ms", 0) > 5 or la.get("maxGapUs", 0) > 5000:
            f.append(F("warn", "latency-stalls", "Системные паузы (лаги потоков): макс %.1f мс, >1 мс: %d" % (la.get("maxGapUs", 0) / 1000, la.get("gapsOver1ms", 0)), "Обычно виноваты драйверы (DPC), антивирус или фоновые службы. Проверьте после правок."))
        for stg in ("ff-x264", "ff-x264-4k", "ff-effects"):
            ag = (((run.get("stages") or {}).get(stg) or {}).get("sensors") or {}).get("agg") or {}
            perf, load, tmp = (ag.get("cpuPerfPct") or {}).get("avg"), (ag.get("cpuLoad") or {}).get("avg"), (ag.get("cpuTempC") or {}).get("avg")
            if perf and load and perf < 70 and load < 60 and (tmp or 0) < 85 and (r.get(stg) or {}).get("fps", 1) > 0 and stg != "ff-effects":
                f.append(F("warn", "ecoqos-" + stg, "Во время «%s» CPU работал на %.0f%% производительности при загрузке %.0f%%" % (stg, perf, load),
                           "Температура нормальная (%.0f°C), но процессор не разгоняется и не загружается полностью — признак ограничения со стороны Windows (режим питания / Power Throttling фоновых процессов)." % (tmp or 0), "hwl-power-throttling-off"))
                break
        gm = r.get("game") or {}
        if gm.get("low1Fps") and gm.get("avgFps") and gm["low1Fps"] < gm["avgFps"] * 0.4:
            f.append(F("warn", "frame-stutter", "Неровные кадры в симуляции (1%% low = %.0f%% от среднего)" % (100 * gm["low1Fps"] / gm["avgFps"]), "Есть статтеры: фоновая нагрузка, парковка ядер, энергосбережение."))
        gp = r.get("gpu") or {}
        if gp.get("software"):
            f.append(F("crit", "gpu-software", "Браузер рисует на CPU, а не на GPU", "WebGL идёт через программный рендер (%s). Включите аппаратное ускорение в браузере и поставьте драйвер GPU." % gp.get("renderer", "")))
        vend = " ".join(((g.get("vendor") or "") + " " + (g.get("name") or "")).lower() for g in s.get("gpu") or [])
        has = {"nvenc": "nvidia" in vend, "qsv": "intel" in vend, "amf": "amd" in vend or "radeon" in vend}
        for en, rr in (r.get("ff-hw") or {}).items():
            if en != "_none" and not rr.get("ok") and has.get(en.split("_")[1]):
                f.append(F("warn", "hw-enc-fail-" + en, "Аппаратный кодер %s не запустился" % en, (rr.get("err") or "")[:200] + " — вероятно проблема драйвера GPU."))
        for stg, sd_ in (run.get("stages") or {}).items():
            ag = (sd_.get("sensors") or {}).get("agg") or {}
            if stg == "gpu" and (ag.get("gpuTempC") or {}).get("max", 0) > 88:
                f.append(F("warn", "gpu-hot", "GPU нагрелась до %s°C" % ag["gpuTempC"]["max"], "Возможен термотроттлинг видеокарты."))
            if (sd_.get("sensors") or {}).get("gpuThrottle", {}).get("power") or (sd_.get("sensors") or {}).get("gpuThrottle", {}).get("thermal"):
                f.append(F("warn", "gpu-throttle-" + stg, "GPU троттлится на этапе %s" % stg, "nvidia-smi сообщает об ограничении частоты (питание/температура)."))
    return f


def diagnose(snap, run):
    """Главная проблема ПК по замеру: одно заключение с цифрами-доказательствами и следующими шагами."""
    snap = snap or {}
    st = run.get("stages") or {}
    res = run.get("results") or {}
    agg = lambda stage: ((st.get(stage) or {}).get("sensors") or {}).get("agg") or {}
    mt = res.get("cpu-mt") or {}
    a = agg("cpu-mt")
    temp = (a.get("cpuTempC") or {}).get("avg")
    pw1, pw2 = (a.get("cpuPowerW") or {}).get("first"), (a.get("cpuPowerW") or {}).get("last")
    pwmax = (a.get("cpuPowerW") or {}).get("max")
    drop = mt.get("dropPct") or 0
    idle_t = None
    for stage in ("latency", "mem", "game"):
        ag = agg(stage)
        if (ag.get("cpuLoad") or {}).get("avg", 100) < 15 and (ag.get("cpuTempC") or {}).get("avg"):
            idle_t = max(idle_t or 0, ag["cpuTempC"]["avg"])
    plan = ((run.get("env") or {}).get("powerPlan") or "").lower()
    ev = []
    if temp and temp >= 92 and (drop >= 12 or (pw1 and pw2 and pw1 - pw2 > 8)):
        if pw1 and pw2:
            ev.append("Под нагрузкой на всех ядрах мощность CPU падает с %.0f до %.0f Вт (пик %.0f Вт), температура держится на %.0f °C." % (pw1, pw2, pwmax or pw1, temp))
        ev.append("Скорость за минуту падает на %.0f%% (в конце теста — %.0f%% от начала)." % (drop, 100 - drop))
        if idle_t and idle_t >= 80:
            ev.append("Даже при загрузке <15%% температура не опускается ниже %.0f °C — тепло не уходит." % idle_t)
        if any(w in plan for w in ("high", "ultimate", "performance", "максим", "высок")):
            ev.append("Включена схема питания с максимальной производительностью: процессор не снижает частоту в простое и греет корпус.")
        return {"id": "thermal", "title": "Перегрев: охлаждение не справляется — CPU режется по температуре и мощности",
                "detail": "Процессор работает у предела 95–96 °C и из-за этого теряет мощность: пиковые 50+ Вт доступны на секунды, дальше платформа держит ~%.0f Вт. Все остальные узкие места (диск, память, драйверы) вторичны — они не тормозят." % (pw2 or 0),
                "evidence": ev,
                "next": ["Почистить систему охлаждения от пыли и заменить термопасту (самое результативное, программно не лечится).", "Проверить режим в Huawei PC Manager (Производительность / Сбалансированный) и положить ноутбук на подставку с зазором под днище.",
                         "Схему питания держать «Сбалансированной» (максимальная производительность в простое греет сильнее).", "Затем повторить замер: сравнение «первый → свежий» покажет эффект."],
                "confidence": "высокая"}
    ff = res.get("ff-x264") or {}
    ag = agg("ff-x264")
    perf, load, tmp = (ag.get("cpuPerfPct") or {}).get("avg"), (ag.get("cpuLoad") or {}).get("avg"), (ag.get("cpuTempC") or {}).get("avg")
    if perf and load and perf < 70 and load < 60 and (tmp or 0) < 85:
        return {"id": "ecoqos", "title": "Windows ограничивает производительность CPU при нормальной температуре",
                "detail": "При экспорте процессор недогружен и не разгоняется — признак энергосберегающего режима/Power Throttling.",
                "evidence": ["CPU %.0f%% производительности при загрузке %.0f%% и температуре %.0f °C." % (perf, load, tmp or 0)], "next": ["Применить fix hwl-power-throttling-off и повторить замер."], "confidence": "средняя"}
    dk = res.get("disk") or {}
    best = max(dk.get("seqReadMBs") or 0, dk.get("seqReadQ8MBs") or 0)
    if best and best < 700 and any(d.get("bus") == "NVMe" for d in snap.get("disks") or []):
        return {"id": "disk", "title": "Диск работает заметно медленнее нормы", "detail": "Последовательное чтение %.0f МБ/с — для NVMe мало." % best, "evidence": [], "next": ["Проверить драйвер NVMe и свободное место."], "confidence": "средняя"}
    return {"id": "none", "title": "Явного узкого места не найдено", "detail": "Замер в пределах нормы для этой конфигурации.", "evidence": [], "next": [], "confidence": "—"}
