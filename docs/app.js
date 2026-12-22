const PROJECTS = [
  {
    id: "gtm-lead-enrichment",
    short: "AI GTM Lead Enrichment",
    tag: "TypeScript · Zod · SQLite",
    title: "Пайплайн обогащения, скоринга и human-in-the-loop очереди B2B-лидов",
    repoPath: "projects/ai-gtm-lead-enrichment-pipeline",
    desc: "Реальные данные из sample-data/leads.csv и signals.json. Демонстрирует детерминированный ICP-скоринг 0–100, строгую схему Zod и ручное утверждение перед отправкой первого письма."
  },
  {
    id: "webhook-triage-rag",
    short: "Webhook Triage & RAG",
    tag: "TypeScript · SQLite · BM25",
    title: "Триаж входящих вебхуков и RAG-ассистент по документации",
    repoPath: "projects/api-webhook-triage-and-rag-support",
    desc: "Реальные события из sample-data/events.json (429, 401, 504). Проверяет HMAC-подпись, классифицирует сбой и ищет ответ в базе runbook с точными ссылками на первоисточники."
  },
  {
    id: "pipeline-ops",
    short: "Pipeline Ops Dashboard",
    tag: "Python · HTTP · Log Masking",
    title: "Дашборд мониторинга воркеров с маскированием секретов",
    repoPath: "projects/pipeline-ops-dashboard",
    desc: "Данные из sample-data/workers.json. Классифицирует воркеров (healthy / stalled >15 мин / error при непустом last_error) и скрывает токены в логах до рендера."
  },
  {
    id: "marketplace-sync",
    short: "WB Inventory & КИЗ Sync",
    tag: "TypeScript · SQLite · Batching",
    title: "Автономная сверка складских остатков и маркировки FBS (Wildberries)",
    repoPath: "projects/marketplace-inventory-sync",
    desc: "Дедупликация CSV, отказ при битой выгрузке, условная запись только изменений (батчи по 300), дробление пачки 400/409 и привязка КИЗ с сохранением GS (0x1D)."
  },
  {
    id: "youtube-niche-agent",
    short: "YouTube Niche Agent",
    tag: "Python · Playwright · Vision QA",
    title: "Мультирыночный агент поиска ниш YouTube и 4-листовый отчёт",
    repoPath: "projects/youtube-niche-research-agent",
    desc: "Анализ рынков DE/PL/FR/ES, 9-кадровая мультимодальная проверка превью/контента, жёсткие стоп-фильтры (>33% слайдшоу, детский, чужой язык) и выгрузка в 4 листа."
  },
  {
    id: "content-pipeline",
    short: "Content Automation",
    tag: "Python · SQLite · QA Gate",
    title: "Оркестрация 3 форматов видео (narrative / meme / story) с SHA-256 дедупликацией",
    repoPath: "projects/content-automation-pipeline",
    desc: "Проверка жёстких правил длительности и хука до рендера, защита от повторной генерации через fingerprint и локальная очередь публикации."
  },
  {
    id: "video-publisher",
    short: "Multi-Channel Publisher",
    tag: "Python · Quotas · Idempotency",
    title: "Планировщик мультиканальной публикации short+long с изоляцией сбоев",
    repoPath: "projects/multi-channel-video-publisher",
    desc: "Приоритет парных пакетов short+long, идемпотентные done-маркеры и продолжение очереди остальных каналов при квотной ошибке одного канала."
  }
];

const LEADS = [
  { company: "Northwind Analytics", domain: "northwind.example", contact: "Avery Stone", title: "VP Sales", industry: "SaaS", employees: 180, tech: ["hubspot", "segment"], hiring: ["RevOps Manager"], news: "Opened a second sales pod in March", baseScore: 91, pains: ["Рост команды продаж требует единой аналитики воронки", "Ручная синхронизация HubSpot и Segment"], tone: "Executive & concise", status: "pending" },
  { company: "Lumen Freight", domain: "lumenfreight.example", contact: "Jordan Hale", title: "Head of Operations", industry: "Logistics", employees: 420, tech: ["salesforce"], hiring: ["Logistics Systems Lead"], news: "Missed pickup alerts are still handled in a shared inbox", baseScore: 86, pains: ["Алерты о срывах забора обрабатываются в общем почтовом ящике", "Нужен триаж событий и интеграция с Salesforce"], tone: "Operational ROI", status: "pending" },
  { company: "Kindred Bank", domain: "kindredbank.example", contact: "Morgan Lee", title: "Procurement Lead", industry: "Finance", employees: 900, tech: ["salesforce"], hiring: ["Vendor Onboarding Manager"], news: "New vendor reviews take two weeks", baseScore: 78, pains: ["Проверка новых поставщиков занимает две недели", "Высокая нагрузка на команду онбординга"], tone: "Compliance & speed", status: "pending" },
  { company: "Harbor Clinic", domain: "harborclinic.example", contact: "Riley Chen", title: "Office Manager", industry: "Healthcare", employees: 40, tech: [], hiring: [], news: "Front desk still copies referrals into a spreadsheet", baseScore: 62, pains: ["Регистратура переносит направления в таблицу вручную"], tone: "Practical small-team", status: "pending" },
  { company: "Pebble Studio", domain: "pebble.example", contact: "Sam Ortiz", title: "Founder", industry: "Agency", employees: 8, tech: ["notion"], hiring: [], news: "A three-person studio taking project work", baseScore: 44, pains: [], disqualify: "Размер команды (8 чел.) ниже минимального ICP-порога", status: "rejected" },
  { company: "Personal Desk", domain: "gmail.example", contact: "Pat Kim", title: "Blogger", industry: "Media", employees: 1, tech: [], hiring: [], news: "A personal site with no company footprint", baseScore: 12, pains: [], disqualify: "Персональный домен без B2B-профиля", status: "rejected" }
];

const WEBHOOK_EVENTS = [
  { source: "billing-sync", status: 429, message: "HTTP 429 retry-after 2 seconds", cls: "rate_limit", doc: "docs/rate-limits.md", answer: "Источник превысил квоту запросов. Не дробите и не ретрайте немедленно: читайте заголовок Retry-After (2 сек), применяйте экспоненциальный backoff с jitter и снижайте размер батча." },
  { source: "crm-push", status: 401, message: "HTTP 401 credential rejected", cls: "auth_failure", doc: "docs/auth-errors.md", answer: "Токен отклонён (401/403). Повторы бесполезны — остановите пачку немедленно, маскируйте ключ в логах, проверьте срок действия OAuth/API-токена и отправьте алерт дежурному." },
  { source: "shipment-close", status: 504, message: "upstream timeout after 10s", cls: "upstream_timeout", doc: "docs/timeouts.md", answer: "Апстрим не ответил за 10 сек (504). Проверьте идемпотентность операции закрытия отгрузки перед повтором, чтобы не создать дубль; разрешено до 3 безопасных ретраев." }
];

const WORKERS = [
  { name: "narrative-pipeline", lane: "content", hb: 2, err: null, queue: 2, logs: ["accepted demo-narrative-001", "manifest written", "auth Bearer demo_tok ok"] },
  { name: "marketplace-sync", lane: "integration", hb: 40, err: null, queue: 0, logs: ["last pass matched the cabinet", "north hub read only"] },
  { name: "webhook-ingest", lane: "support", hb: 1, err: "upstream HTTP 429 (token=demo_wb_77)", queue: 4, logs: ["signature accepted", "classified rate_limit", "retry scheduled in 2s"] }
];

const state = {
  activeProject: "gtm-lead-enrichment",
  icpThreshold: 70,
  selectedLeadIdx: 0,
  selectedEventIdx: 0,
  ragQuery: "429",
  workerFilter: "all",
  maskSecrets: true,
  dryRun: false,
  northHubWrite: false,
  batchConflict: false,
  ytMarket: "DE",
  ytSheet: "final",
  contentFormat: "narrative",
  contentDuration: 95,
  contentHook: 4,
  pubDone: { alpha: false, beta: false, gamma: true }
};

function maskSecret(str) {
  if (!state.maskSecrets) return str;
  return String(str)
    .replace(/(Bearer\s+)[A-Za-z0-9\-_]+/gi, "$1***")
    .replace(/(token=)[^\s)]+/gi, "$1***");
}

function renderTabs() {
  const container = document.getElementById("project-tabs");
  container.innerHTML = PROJECTS.map((p) => `
    <button type="button" class="tab-btn ${p.id === state.activeProject ? "is-active" : ""}" data-tab="${p.id}">
      <strong>${p.short}</strong>
      <span>${p.tag}</span>
    </button>
  `).join("");

  container.querySelectorAll("[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeProject = btn.dataset.tab;
      renderTabs();
      renderStage();
    });
  });
}

function renderStage() {
  const p = PROJECTS.find((x) => x.id === state.activeProject);
  const stage = document.getElementById("project-stage");
  const repoUrl = `https://github.com/Chop-AI/ai-automation-portfolio/tree/main/${p.repoPath}`;

  let bodyHtml = "";
  if (p.id === "gtm-lead-enrichment") bodyHtml = renderGtmView();
  else if (p.id === "webhook-triage-rag") bodyHtml = renderRagView();
  else if (p.id === "pipeline-ops") bodyHtml = renderOpsView();
  else if (p.id === "marketplace-sync") bodyHtml = renderSyncView();
  else if (p.id === "youtube-niche-agent") bodyHtml = renderYoutubeView();
  else if (p.id === "content-pipeline") bodyHtml = renderContentView();
  else if (p.id === "video-publisher") bodyHtml = renderPublisherView();

  stage.innerHTML = `
    <div class="stage-head">
      <div>
        <span class="badge badge--blue">${p.tag}</span>
        <h2>${p.title}</h2>
        <p>${p.desc}</p>
      </div>
      <a class="btn btn--primary" href="${repoUrl}" target="_blank" rel="noopener">Открыть код модуля ↗</a>
    </div>
    ${bodyHtml}
  `;
  bindStageEvents(p.id);
}

function renderGtmView() {
  const evaluated = LEADS.map((lead) => {
    const pass = lead.baseScore >= state.icpThreshold && !lead.disqualify;
    const effectiveStatus = !pass ? "rejected" : lead.status === "approved" ? "approved" : "pending";
    return { ...lead, effectiveStatus };
  });
  const pending = evaluated.filter((l) => l.effectiveStatus === "pending").length;
  const approved = evaluated.filter((l) => l.effectiveStatus === "approved").length;
  const rejected = evaluated.filter((l) => l.effectiveStatus === "rejected").length;
  const passRate = Math.round(((pending + approved) / evaluated.length) * 100);
  const selected = evaluated[state.selectedLeadIdx] || evaluated[0];

  const rows = evaluated.map((l, idx) => {
    const badgeCls = l.effectiveStatus === "approved" ? "badge--green" : l.effectiveStatus === "pending" ? "badge--amber" : "badge--red";
    const badgeTxt = l.effectiveStatus === "approved" ? "Approved" : l.effectiveStatus === "pending" ? "Pending review" : "Rejected";
    return `
      <tr>
        <td><strong>${l.company}</strong><br><small style="color:var(--ink-dim)">${l.contact} · ${l.title}</small></td>
        <td>${l.industry} (${l.employees})</td>
        <td><strong>${l.baseScore}</strong> / 100</td>
        <td><span class="badge ${badgeCls}">${badgeTxt}</span></td>
        <td>
          <button type="button" class="btn js-select-lead" data-idx="${idx}">JSON</button>
          ${l.effectiveStatus !== "rejected" ? `<button type="button" class="btn btn--green js-approve-lead" data-idx="${idx}">Approve</button>` : ""}
        </td>
      </tr>
    `;
  }).join("");

  const schemaObj = {
    company: selected.company,
    icpScore: selected.baseScore,
    gateThreshold: state.icpThreshold,
    passedGate: selected.baseScore >= state.icpThreshold && !selected.disqualify,
    pains: selected.pains.length ? selected.pains : null,
    tone: selected.tone || null,
    disqualifyReason: selected.disqualify || (selected.baseScore < state.icpThreshold ? `Score ${selected.baseScore} < порога ${state.icpThreshold}` : null),
    idempotencyKey: `${selected.contact.toLowerCase().replace(/\s+/g, ".")}@${selected.domain}`
  };

  return `
    <div class="controls-bar">
      <label for="icp-slider"><strong>Порог ICP Gate:</strong> <span id="icp-val">${state.icpThreshold}</span> / 100</label>
      <input id="icp-slider" type="range" min="40" max="90" step="5" value="${state.icpThreshold}">
      <button type="button" class="btn js-reset-gtm">Сбросить очередь</button>
    </div>
    <div class="kpi-strip">
      <div class="kpi-mini"><span>Ожидают проверки</span><strong>${pending}</strong></div>
      <div class="kpi-mini"><span>Одобрено к отправке</span><strong>${approved}</strong></div>
      <div class="kpi-mini"><span>Отсеяно гейтом</span><strong>${rejected}</strong></div>
      <div class="kpi-mini"><span>Gate Pass Rate</span><strong>${passRate} %</strong></div>
    </div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>Компания / Контакт</th><th>Сегмент</th><th>ICP Score</th><th>Статус</th><th>Действие</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
    <pre class="json-box">${JSON.stringify(schemaObj, null, 2)}</pre>
  `;
}

function renderRagView() {
  const ev = WEBHOOK_EVENTS[state.selectedEventIdx];
  const q = state.ragQuery.toLowerCase();
  const matched = WEBHOOK_EVENTS.find((e) =>
    e.message.toLowerCase().includes(q) || e.cls.includes(q) || e.doc.includes(q) || String(e.status).includes(q)
  ) || ev;

  return `
    <div class="controls-bar">
      <span><strong>Входящие вебхуки (sample-data/events.json):</strong></span>
      ${WEBHOOK_EVENTS.map((e, i) => `
        <button type="button" class="btn ${i === state.selectedEventIdx ? "btn--primary" : ""} js-select-event" data-idx="${i}">
          ${e.source} · HTTP ${e.status}
        </button>
      `).join("")}
    </div>
    <div class="grid-2">
      <div class="subcard">
        <h3>Классификация инцидента</h3>
        <p><span class="badge badge--green">HMAC-SHA256 Verified</span> <span class="badge badge--amber">${ev.cls}</span></p>
        <p style="margin-top:8px"><strong>Источник:</strong> ${ev.source}</p>
        <p><strong>Сообщение:</strong> <code>${ev.message}</code></p>
        <p><strong>Первоисточник runbook:</strong> <code>${ev.doc}</code></p>
      </div>
      <div class="subcard">
        <h3>RAG-поиск ответа по базе знаний (BM25)</h3>
        <input type="text" class="text-input js-rag-input" value="${state.ragQuery}" placeholder="Введите код ошибки: 429, 401, 504, timeout...">
        <p style="margin-top:10px;color:var(--ink-dim)"><strong>Найденный регламент (<code>${matched.doc}</code>):</strong></p>
        <p style="margin-top:6px">${matched.answer}</p>
      </div>
    </div>
  `;
}

function renderOpsView() {
  const classified = WORKERS.map((w) => {
    const status = w.err ? "error" : w.hb > 15 ? "stalled" : "healthy";
    return { ...w, status };
  }).filter((w) => state.workerFilter === "all" || w.status === state.workerFilter);

  return `
    <div class="controls-bar">
      ${["all", "healthy", "stalled", "error"].map((f) => `
        <button type="button" class="btn ${state.workerFilter === f ? "btn--primary" : ""} js-worker-filter" data-filter="${f}">
          ${f === "all" ? "Все (3)" : f}
        </button>
      `).join("")}
      <button type="button" class="btn ${state.maskSecrets ? "btn--green" : "btn--red"} js-toggle-mask">
        Маскирование секретов: ${state.maskSecrets ? "ВКЛ (***)" : "ВЫКЛ"}
      </button>
    </div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>Воркер</th><th>Линия</th><th>Heartbeat</th><th>Очередь</th><th>Статус</th><th>Логи и ошибка</th></tr></thead>
        <tbody>
          ${classified.map((w) => {
            const cls = w.status === "healthy" ? "badge--green" : w.status === "stalled" ? "badge--amber" : "badge--red";
            return `
              <tr>
                <td><strong>${w.name}</strong></td>
                <td>${w.lane}</td>
                <td>${w.hb} мин назад</td>
                <td>${w.queue}</td>
                <td><span class="badge ${cls}">${w.status}</span></td>
                <td><code>${w.logs.map(maskSecret).join(" | ")}${w.err ? " | ERR: " + maskSecret(w.err) : ""}</code></td>
              </tr>
            `;
          }).join("")}
        </tbody>
      </table>
    </div>
  `;
}

function renderSyncView() {
  const catalog = [
    { barcode: "4600001001", size: "M", mainCur: 12, mainCsv: 15, northCur: 4, northCsv: 4 },
    { barcode: "4600001002", size: "L", mainCur: 8, mainCsv: 0, northCur: 3, northCsv: 7 },
    { barcode: "4600001003", size: "XL", mainCur: 5, mainCsv: 5, northCur: 2, northCsv: 2 }
  ];
  return `
    <div class="controls-bar">
      <button type="button" class="btn ${state.dryRun ? "btn--primary" : ""} js-sync-toggle" data-key="dryRun">DRY_RUN: ${state.dryRun}</button>
      <button type="button" class="btn ${state.northHubWrite ? "btn--primary" : ""} js-sync-toggle" data-key="northHubWrite">SYNC_NORTH_HUB: ${state.northHubWrite}</button>
      <button type="button" class="btn ${state.batchConflict ? "btn--red" : ""} js-sync-toggle" data-key="batchConflict">Имитация конфликта CSV</button>
    </div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>Баркод / Размер</th><th>Main DC (910001)</th><th>North Hub (910002)</th><th>Итог пакета (batch <= 300)</th></tr></thead>
        <tbody>
          ${catalog.map((r, i) => {
            if (state.batchConflict && i === 0) {
              return `<tr><td>${r.barcode} (${r.size})</td><td colspan="3"><span class="badge badge--red">Отклонён конфликт дублей CSV (15 vs 19) — запись остановлена, каталог не занулён</span></td></tr>`;
            }
            const mainAction = state.dryRun ? "DRY_RUN (skip)" : r.mainCur !== r.mainCsv ? `PUT ${r.mainCur} → ${r.mainCsv}` : "без изменений";
            const northAction = !state.northHubWrite ? "read-only" : state.dryRun ? "DRY_RUN (skip)" : r.northCur !== r.northCsv ? `PUT ${r.northCur} → ${r.northCsv}` : "без изменений";
            return `<tr><td><code>${r.barcode}</code> (${r.size})</td><td>${mainAction}</td><td>${northAction}</td><td><span class="badge badge--green">Read-back сверен (0 расхождений)</span></td></tr>`;
          }).join("")}
        </tbody>
      </table>
    </div>
  `;
}

function renderYoutubeView() {
  const markets = {
    DE: { query: "garten ideen diy", niches: 4, channels: 18, top: "Mini-Teich & Balkon DIY (8.9/10)" },
    PL: { query: "domowe porady triki", niches: 3, channels: 14, top: "Naprawa AGD krok po kroku (8.4/10)" },
    FR: { query: "astuces maison bricolage", niches: 5, channels: 21, top: "Rénovation meuble sans budget (9.1/10)" },
    ES: { query: "trucos hogar jardin", niches: 3, channels: 12, top: "Huerto urbano en macetas (8.2/10)" }
  };
  const m = markets[state.ytMarket];
  return `
    <div class="controls-bar">
      <span><strong>Рынок поиска:</strong></span>
      ${Object.keys(markets).map((code) => `
        <button type="button" class="btn ${state.ytMarket === code ? "btn--primary" : ""} js-yt-market" data-m="${code}">${code}</button>
      `).join("")}
    </div>
    <div class="kpi-strip">
      <div class="kpi-mini"><span>Живой запрос</span><strong>${m.query}</strong></div>
      <div class="kpi-mini"><span>Найдено подниш</span><strong>${m.niches}</strong></div>
      <div class="kpi-mini"><span>Прошли 9-кадровый QA</span><strong>${m.channels}</strong></div>
      <div class="kpi-mini"><span>Лидер отбора</span><strong>${m.top}</strong></div>
    </div>
    <div class="subcard">
      <h3>Правила 9-кадрового Vision QA и 4-листового Excel-отчёта</h3>
      <p style="color:var(--ink-dim)">Жёсткий отказ: слайд-шоу &gt; 33 %, детский контент, чужой язык, нечитаемые кадры. Лицо на превью помечается предупреждением, но не блокирует проход. Листы: <b>Сводка</b>, <b>Финальный отбор</b>, <b>Первичный отбор</b>, <b>Отклонённые и ошибки</b>.</p>
    </div>
  `;
}

function renderContentView() {
  const rules = {
    narrative: { min: 45, max: 180, desc: "Обязателен выпуск long + short, длительность 45–180 с, хук >= 3 с." },
    meme: { min: 20, max: 50, desc: "Длительность 20–50 с, минимум 2 клипа, хук >= 2 с." },
    story: { min: 60, max: 90, desc: "Окно 60–90 с с открытием на хуке, без хвостовых фрагментов." }
  }[state.contentFormat];
  const validDur = state.contentDuration >= rules.min && state.contentDuration <= rules.max;
  const validHook = state.contentHook >= 3;
  const passed = validDur && validHook;
  return `
    <div class="controls-bar">
      ${["narrative", "meme", "story"].map((f) => `
        <button type="button" class="btn ${state.contentFormat === f ? "btn--primary" : ""} js-fmt" data-fmt="${f}">${f}</button>
      `).join("")}
      <label>Длительность: <strong>${state.contentDuration}с</strong> <input type="range" min="15" max="200" value="${state.contentDuration}" class="js-dur-slider"></label>
      <label>Хук: <strong>${state.contentHook}с</strong> <input type="range" min="1" max="10" value="${state.contentHook}" class="js-hook-slider"></label>
    </div>
    <div class="subcard">
      <h3>Результат QA Gate: <span class="badge ${passed ? "badge--green" : "badge--red"}">${passed ? "PASS → в очередь рендера" : "REJECTED (до рендера)"}</span></h3>
      <p>${rules.desc}</p>
      <p style="margin-top:6px;color:var(--ink-dim)">SHA-256 fingerprint проверяется в SQLite — завершённые и отклонённые задачи повторно не планируются.</p>
    </div>
  `;
}

function renderPublisherView() {
  const slots = [
    { key: "alpha", channel: "ChannelAlpha", pkg: "ep01_voyager (short + long)", quota: "1 short + 1 long" },
    { key: "beta", channel: "ChannelBeta", pkg: "ep01_cables (short only)", quota: "1 short" },
    { key: "gamma", channel: "ChannelGamma", pkg: "ep01_clip (short only)", quota: "1 short" }
  ];
  return `
    <div class="table-wrap">
      <table>
        <thead><tr><th>Канал</th><th>Пакет</th><th>Квота слота</th><th>Идемпотентный маркер</th><th>Действие</th></tr></thead>
        <tbody>
          ${slots.map((s) => `
            <tr>
              <td><strong>${s.channel}</strong></td>
              <td>${s.pkg}</td>
              <td>${s.quota}</td>
              <td><span class="badge ${state.pubDone[s.key] ? "badge--green" : "badge--amber"}">${state.pubDone[s.key] ? "done/ записан · архивирован" : "ожидает публикации"}</span></td>
              <td><button type="button" class="btn js-toggle-pub" data-key="${s.key}">${state.pubDone[s.key] ? "Сбросить done" : "Запустить слот"}</button></td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    </div>
  `;
}

function bindStageEvents(id) {
  if (id === "gtm-lead-enrichment") {
    const slider = document.getElementById("icp-slider");
    slider?.addEventListener("input", (e) => {
      state.icpThreshold = Number(e.target.value);
      renderStage();
    });
    document.querySelectorAll(".js-select-lead").forEach((b) =>
      b.addEventListener("click", () => { state.selectedLeadIdx = Number(b.dataset.idx); renderStage(); })
    );
    document.querySelectorAll(".js-approve-lead").forEach((b) =>
      b.addEventListener("click", () => { LEADS[Number(b.dataset.idx)].status = "approved"; renderStage(); })
    );
    document.querySelector(".js-reset-gtm")?.addEventListener("click", () => {
      LEADS.forEach((l) => { if (!l.disqualify) l.status = "pending"; });
      state.icpThreshold = 70;
      renderStage();
    });
  } else if (id === "webhook-triage-rag") {
    document.querySelectorAll(".js-select-event").forEach((b) =>
      b.addEventListener("click", () => { state.selectedEventIdx = Number(b.dataset.idx); renderStage(); })
    );
    const inp = document.querySelector(".js-rag-input");
    inp?.addEventListener("input", (e) => {
      const pos = e.target.selectionStart;
      state.ragQuery = e.target.value;
      renderStage();
      const next = document.querySelector(".js-rag-input");
      if (next) { next.focus(); next.setSelectionRange(pos, pos); }
    });
  } else if (id === "pipeline-ops") {
    document.querySelectorAll(".js-worker-filter").forEach((b) =>
      b.addEventListener("click", () => { state.workerFilter = b.dataset.filter; renderStage(); })
    );
    document.querySelector(".js-toggle-mask")?.addEventListener("click", () => {
      state.maskSecrets = !state.maskSecrets;
      renderStage();
    });
  } else if (id === "marketplace-sync") {
    document.querySelectorAll(".js-sync-toggle").forEach((b) =>
      b.addEventListener("click", () => { state[b.dataset.key] = !state[b.dataset.key]; renderStage(); })
    );
  } else if (id === "youtube-niche-agent") {
    document.querySelectorAll(".js-yt-market").forEach((b) =>
      b.addEventListener("click", () => { state.ytMarket = b.dataset.m; renderStage(); })
    );
  } else if (id === "content-pipeline") {
    document.querySelectorAll(".js-fmt").forEach((b) =>
      b.addEventListener("click", () => { state.contentFormat = b.dataset.fmt; renderStage(); })
    );
    document.querySelector(".js-dur-slider")?.addEventListener("input", (e) => {
      state.contentDuration = Number(e.target.value);
      renderStage();
    });
    document.querySelector(".js-hook-slider")?.addEventListener("input", (e) => {
      state.contentHook = Number(e.target.value);
      renderStage();
    });
  } else if (id === "video-publisher") {
    document.querySelectorAll(".js-toggle-pub").forEach((b) =>
      b.addEventListener("click", () => { state.pubDone[b.dataset.key] = !state.pubDone[b.dataset.key]; renderStage(); })
    );
  }
}

renderTabs();
renderStage();
