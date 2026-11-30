/* ==========================================================================
   JMH Daily Hub — Frontend Controller (Pure Vanilla ES6, Zero Dependencies)
   ========================================================================== */

(function () {
  "use strict";

  const STATE = {
    data: null,
    workFilter: "all",
    activeTourId: "pga",
    esportsGame: "all",
    esportsStatus: "all",
    streamFilter: "all",
    spoilerFree: true,
    revealedMatches: new Set(),
    readWorkIds: new Set(),
    editionDate: "",
  };

  const WMO_ZH = {
    0: "晴朗无云",
    1: "大部晴朗",
    2: "局部多云",
    3: "多云阴天",
    45: "轻雾",
    48: "雾凇",
    51: "毛毛细雨",
    53: "小雨",
    55: "持续细雨",
    61: "小阵雨",
    63: "中雨",
    65: "大雨",
    80: "分散阵雨",
    81: "中等阵雨",
    82: "强阵雨",
    95: "雷阵雨",
    96: "雷暴伴小冰雹",
    99: "强雷暴预警",
  };

  // Safe HTML escape
  function esc(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  // Get current date/time in GMT+8 (KL / Beijing)
  function getKLNow() {
    const now = new Date();
    const utcMs = now.getTime() + now.getTimezoneOffset() * 60000;
    return new Date(utcMs + 8 * 3600000);
  }

  function updateClockAndGreeting() {
    const kl = getKLNow();
    const hh = String(kl.getHours()).padStart(2, "0");
    const mm = String(kl.getMinutes()).padStart(2, "0");
    const clockEl = document.getElementById("liveClock");
    if (clockEl) {
      clockEl.textContent = `KL / BJ ${hh}:${mm}`;
    }

    const hour = kl.getHours();
    let greeting = "早安，来杯咖啡，5 分钟刷完今天";
    if (hour >= 11 && hour < 14) {
      greeting = "午间小憩，顺手看看午后吉隆坡雷暴预警";
    } else if (hour >= 14 && hour < 18) {
      greeting = "下午茶时刻，提前确认今晚能不能去打 150 颗球";
    } else if (hour >= 18 && hour < 23) {
      greeting = "晚间复盘，打完球回家补录像还是追一部悬疑剧？";
    } else if (hour >= 23 || hour < 5) {
      greeting = "夜深了，早点休息，明早咖啡配新晨报";
    }
    const greetEl = document.getElementById("coffeeGreeting");
    if (greetEl) greetEl.textContent = greeting;
  }

  // =========================================================================
  // Theme Management (Warm Coffee Paper <-> Espresso Dark)
  // =========================================================================
  function initTheme() {
    const btn = document.getElementById("themeToggle");
    const syncLabel = () => {
      const isDark = document.documentElement.getAttribute("data-theme") === "dark";
      const icon = document.getElementById("themeIcon");
      const label = document.getElementById("themeLabel");
      if (icon) icon.textContent = isDark ? "☀" : "☾";
      if (label) label.textContent = isDark ? "暖纸" : "深烘";
    };
    syncLabel();

    if (btn) {
      btn.addEventListener("click", () => {
        const isDark = document.documentElement.getAttribute("data-theme") === "dark";
        const next = isDark ? "light" : "dark";
        document.documentElement.setAttribute("data-theme", next);
        try {
          localStorage.setItem("jmh-theme", next);
        } catch (e) {}
        syncLabel();
      });
    }
  }

  // =========================================================================
  // Spoiler-Free State (Persisted in localStorage, Default ON)
  // =========================================================================
  function initSpoilerState() {
    try {
      const saved = localStorage.getItem("jmh-spoiler-free");
      STATE.spoilerFree = saved === null ? true : saved === "true";
    } catch (e) {
      STATE.spoilerFree = true;
    }

    const headerBtn = document.getElementById("headerSpoilerToggle");
    const mainSwitch = document.getElementById("mainSpoilerSwitch");

    const applySpoilerToggle = (nextVal) => {
      STATE.spoilerFree = Boolean(nextVal);
      if (STATE.spoilerFree) {
        STATE.revealedMatches.clear();
      }
      try {
        localStorage.setItem("jmh-spoiler-free", String(STATE.spoilerFree));
      } catch (e) {}
      syncSpoilerUI();
      renderEsports();
      renderExecStrip();
    };

    if (headerBtn) {
      headerBtn.addEventListener("click", () => applySpoilerToggle(!STATE.spoilerFree));
    }
    if (mainSwitch) {
      mainSwitch.addEventListener("change", (e) => applySpoilerToggle(e.target.checked));
    }
    syncSpoilerUI();
  }

  function syncSpoilerUI() {
    const headerBtn = document.getElementById("headerSpoilerToggle");
    const headerLabel = document.getElementById("headerSpoilerLabel");
    const mainSwitch = document.getElementById("mainSpoilerSwitch");
    const helper = document.getElementById("spoilerHelperText");

    if (headerBtn) headerBtn.setAttribute("aria-pressed", String(STATE.spoilerFree));
    if (headerLabel) headerLabel.textContent = STATE.spoilerFree ? "防剧透: 开" : "防剧透: 关";
    if (mainSwitch) mainSwitch.checked = STATE.spoilerFree;
    if (helper) {
      helper.textContent = STATE.spoilerFree
        ? "已隐藏昨夜比分，点击单场卡片单独解锁"
        : "已展示全部赛果比分，再次开启可一键隐藏";
    }
  }

  // =========================================================================
  // Read Progress (Work Top 5)
  // =========================================================================
  function loadReadProgress(editionDate) {
    STATE.editionDate = editionDate;
    try {
      const saved = localStorage.getItem(`jmh-read-${editionDate}`);
      if (saved) {
        STATE.readWorkIds = new Set(JSON.parse(saved));
      }
    } catch (e) {
      STATE.readWorkIds = new Set();
    }
  }

  function toggleWorkRead(id) {
    if (STATE.readWorkIds.has(id)) {
      STATE.readWorkIds.delete(id);
    } else {
      STATE.readWorkIds.add(id);
    }
    try {
      localStorage.setItem(
        `jmh-read-${STATE.editionDate}`,
        JSON.stringify(Array.from(STATE.readWorkIds))
      );
    } catch (e) {}
    updateReadProgressUI();
    renderWork();
  }

  function updateReadProgressUI() {
    const total = (STATE.data && STATE.data.work && STATE.data.work.items.length) || 5;
    const count = STATE.readWorkIds.size;
    const pct = total > 0 ? Math.min(100, Math.round((count / total) * 100)) : 0;

    const pill = document.getElementById("readProgressPill");
    const text = document.getElementById("readProgressText");
    const bar = document.getElementById("readingBarFill");

    if (text) text.textContent = count >= total ? `晨读完成 ${count}/${total}` : `晨读 ${count}/${total}`;
    if (pill) pill.classList.toggle("is-complete", count >= total);
    if (bar) bar.style.width = `${pct}%`;
  }

  // =========================================================================
  // Executive Strip (Top 4 Summary Cards)
  // =========================================================================
  function renderExecStrip() {
    if (!STATE.data) return;
    const { work, weather, esports, cinema } = STATE.data;

    // 1. Work
    const workVal = document.getElementById("execWorkVal");
    const workSub = document.getElementById("execWorkSub");
    const workCount = (work.items || []).length;
    if (workVal) workVal.textContent = `今日 ${workCount} 条核心头条`;
    if (workSub) {
      const done = STATE.readWorkIds.size;
      workSub.textContent = done > 0 ? `已读 ${done}/${workCount} · ${work.summarizer}` : `${work.summarizer} · 含一句话要点`;
    }

    // 2. Golf Weather
    const golfCard = document.getElementById("execGolfCard");
    const golfVal = document.getElementById("execGolfVal");
    const golfSub = document.getElementById("execGolfSub");
    if (weather && weather.range_verdict) {
      if (golfCard) {
        golfCard.classList.remove("status-go", "status-caution", "status-stop");
        golfCard.classList.add(`status-${weather.range_verdict.status}`);
      }
      if (golfVal) golfVal.textContent = weather.range_verdict.badge;
      if (golfSub) {
        golfSub.textContent = `当前 ${weather.current.temp}°C · ${weather.storm_alert.label}`;
      }
    }

    // 3. Esports
    const espVal = document.getElementById("execEsportsVal");
    const espSub = document.getElementById("execEsportsSub");
    const completedCnt = (esports.matches || []).filter((m) => m.status === "completed").length;
    const upcomingCnt = (esports.matches || []).filter((m) => m.status === "upcoming").length;
    if (espVal) {
      espVal.textContent = STATE.spoilerFree
        ? `防剧透保护 · ${completedCnt} 场待解锁`
        : `昨夜 ${completedCnt} 场赛果已显示`;
    }
    if (espSub) espSub.textContent = `近期焦点赛程 ${upcomingCnt} 场 (CS2 / LoL)`;

    // 4. Cinema nearest upcoming
    const cinVal = document.getElementById("execCinemaVal");
    const cinSub = document.getElementById("execCinemaSub");
    const upcomingMovies = (cinema.countdown || [])
      .map((m) => ({ ...m, calcDays: calcDaysLeft(m.release_date) }))
      .filter((m) => m.calcDays !== null && m.calcDays >= 0)
      .sort((a, b) => a.calcDays - b.calcDays);
    if (upcomingMovies.length > 0) {
      const nearest = upcomingMovies[0];
      if (cinVal) {
        cinVal.textContent =
          nearest.calcDays === 0 ? `《${nearest.title}》今日上映` : `距《${nearest.title}》${nearest.calcDays} 天`;
      }
      if (cinSub) cinSub.textContent = `${nearest.release_date} · ${nearest.platform}`;
    } else if (cinVal) {
      cinVal.textContent = "本周流媒体新片已更新";
    }
  }

  // =========================================================================
  // Section 01: Work Zone
  // =========================================================================
  function tagClass(tag) {
    if (tag === "Cisco") return "tag-cisco";
    if (tag === "NVIDIA 网络") return "tag-nvidia";
    if (tag === "AI DC") return "tag-aidc";
    return "tag-ai";
  }

  function renderWork() {
    const listEl = document.getElementById("workList");
    const badgeEl = document.getElementById("workSourceBadge");
    if (!listEl || !STATE.data) return;

    const { work } = STATE.data;
    if (badgeEl) badgeEl.textContent = work.summarizer || "RSS 精选";

    const items = (work.items || []).filter(
      (item) => STATE.workFilter === "all" || item.tag === STATE.workFilter
    );

    if (!items.length) {
      listEl.innerHTML = `<div class="empty-state">该分类今日暂无入选条目，试试切回「全部」查看今日 5 条头条。</div>`;
      return;
    }

    listEl.innerHTML = items
      .map((item) => {
        const isRead = STATE.readWorkIds.has(item.id);
        return `
          <article class="work-card ${isRead ? "is-read" : ""}" data-work-id="${esc(item.id)}">
            <div class="work-rank">${esc(item.rank)}</div>
            <div class="work-body">
              <div class="work-meta-row">
                <span class="tag-badge ${tagClass(item.tag)}">${esc(item.tag)}</span>
                <span class="work-source">${esc(item.source)} · ${esc(item.published)}</span>
              </div>
              <h3 class="work-headline">
                <a href="${esc(item.url)}" target="_blank" rel="noopener noreferrer">${esc(item.title)} ↗</a>
              </h3>
              <p class="work-takeaway">${esc(item.takeaway)}</p>
            </div>
            <div>
              <button type="button" class="read-check-btn" data-toggle-read="${esc(item.id)}">
                ${isRead ? "✓ 已读" : "标为已读"}
              </button>
            </div>
          </article>
        `;
      })
      .join("");

    listEl.querySelectorAll("[data-toggle-read]").forEach((btn) => {
      btn.addEventListener("click", () => {
        toggleWorkRead(btn.getAttribute("data-toggle-read"));
        renderExecStrip();
      });
    });
  }

  function bindWorkFilters() {
    const container = document.getElementById("workFilters");
    if (!container) return;
    container.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-filter]");
      if (!btn) return;
      STATE.workFilter = btn.getAttribute("data-filter");
      container.querySelectorAll(".filter-pill").forEach((el) => el.classList.remove("is-active"));
      btn.classList.add("is-active");
      renderWork();
    });
  }

  // =========================================================================
  // Section 02: Golf & Bukit Jalil / KL Weather
  // =========================================================================
  function renderWeather() {
    const panel = document.getElementById("weatherPanel");
    if (!panel || !STATE.data || !STATE.data.weather) return;

    const w = STATE.data.weather;
    const cur = w.current;
    const storm = w.storm_alert;
    const rv = w.range_verdict;
    const sat = w.saturday_tee;

    const slotsHtml = (w.hourly_slots || [])
      .map((s) => {
        const barH = Math.max(8, Math.min(100, s.rain_prob));
        const barCls = s.rain_prob >= 60 ? "rain-high" : s.rain_prob >= 35 ? "rain-mid" : "rain-low";
        return `
          <div class="hour-col ${s.is_evening_range ? "is-range-window" : ""}" title="${esc(s.hour)} · ${esc(s.desc)} · 降雨概率 ${s.rain_prob}%">
            <span class="hour-prob">${s.rain_prob}%</span>
            <div class="bar-track">
              <div class="bar-fill ${barCls}" style="height:${barH}%"></div>
            </div>
            <span class="hour-temp">${s.temp}°</span>
            <span class="hour-label">${esc(s.hour.slice(0, 2))}时</span>
          </div>
        `;
      })
      .join("");

    panel.innerHTML = `
      <div class="weather-top">
        <div>
          <h3 class="weather-loc">${esc(w.location)}</h3>
          <span class="weather-updated">更新：${esc(w.updated_at)} · Open-Meteo</span>
        </div>
        <div class="weather-temp-block">
          <div class="weather-temp-big">${esc(cur.temp)}°C</div>
          <span class="weather-desc">${esc(cur.desc)} · ${cur.temp_min}°–${cur.temp_max}°C</span>
        </div>
      </div>

      <div class="weather-metrics">
        <div class="w-metric"><span>体感温度</span><strong>${esc(cur.feels_like)}°C</strong></div>
        <div class="w-metric"><span>相对湿度</span><strong>${esc(cur.humidity)}%</strong></div>
        <div class="w-metric"><span>风速</span><strong>${esc(cur.wind_kmh)} km/h</strong></div>
        <div class="w-metric"><span>紫外线峰值</span><strong>UV ${esc(cur.uv_max)}</strong></div>
      </div>

      <div class="storm-alert level-${esc(storm.level)}">
        <strong>⚡ ${esc(storm.label)}</strong>${esc(storm.detail)}
      </div>

      <div class="range-verdict status-${esc(rv.status)}">
        <div class="verdict-header">
          <span class="verdict-kicker">EVENING DRIVING RANGE · 18:00–21:30</span>
          <span class="verdict-badge">${esc(rv.badge)}</span>
        </div>
        <h4 class="verdict-headline">${esc(rv.headline)}</h4>
        <p class="verdict-reason">${esc(rv.reason)}</p>
      </div>

      <div class="hourly-chart-box">
        <div class="hourly-chart-head">
          <span>今日分时降雨概率与气温</span>
          <span class="range-window-legend">18–21时 练球窗口</span>
        </div>
        <div class="hourly-bars">${slotsHtml}</div>
      </div>

      <div class="sat-tee-box">
        <div>
          <strong>⛳ ${esc(sat.label)}</strong>
          <span>${esc(sat.verdict)}</span>
        </div>
        <div class="sat-tee-meta">
          <div>${esc(sat.temp_range)}</div>
          <div>降雨 ${esc(sat.rain_prob)}%</div>
        </div>
      </div>
    `;
  }

  // Direct client-side refresh from Open-Meteo (free, keyless, CORS-enabled)
  async function refreshLiveKLWeather() {
    const btn = document.getElementById("refreshWeatherBtn");
    const label = document.getElementById("refreshWeatherText");
    if (!btn || btn.classList.contains("is-loading")) return;

    btn.classList.add("is-loading");
    if (label) label.textContent = "正在连接 Open-Meteo…";

    const url =
      "https://api.open-meteo.com/v1/forecast" +
      "?latitude=3.0547&longitude=101.6917" +
      "&current=temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m" +
      "&hourly=temperature_2m,precipitation_probability,precipitation,weather_code" +
      "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,uv_index_max,sunrise,sunset" +
      "&timezone=Asia%2FKuala_Lumpur&forecast_days=7";

    try {
      const resp = await fetch(url);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const raw = await resp.json();
      if (!raw.current) throw new Error("Incomplete Open-Meteo payload");

      const kl = getKLNow();
      const todayStr = `${kl.getFullYear()}-${String(kl.getMonth() + 1).padStart(2, "0")}-${String(kl.getDate()).padStart(2, "0")}`;
      const cur = raw.current;
      const hourly = raw.hourly || {};
      const daily = raw.daily || {};

      const times = hourly.time || [];
      const temps = hourly.temperature_2m || [];
      const probs = hourly.precipitation_probability || [];
      const precips = hourly.precipitation || [];
      const codes = hourly.weather_code || [];

      const targetHours = new Set([6, 9, 12, 15, 18, 21, 23]);
      const slots = [];
      const aftProbs = [];
      const aftCodes = [];
      const eveProbs = [];
      const eveCodes = [];
      const eveMm = [];

      times.forEach((ts, idx) => {
        if (!ts.startsWith(todayStr)) return;
        const h = Number(ts.slice(11, 13));
        const p = Number(probs[idx] ?? 0);
        const c = Number(codes[idx] ?? 2);
        const pr = Number(precips[idx] ?? 0);
        const t = Math.round(Number(temps[idx] ?? 30));

        if (h >= 13 && h <= 18) {
          aftProbs.push(p);
          aftCodes.push(c);
        }
        if (h >= 18 && h <= 21) {
          eveProbs.push(p);
          eveCodes.push(c);
          eveMm.push(pr);
        }
        if (targetHours.has(h)) {
          slots.push({
            hour: `${String(h).padStart(2, "0")}:00`,
            temp: t,
            rain_prob: p,
            precip_mm: Number(pr.toFixed(1)),
            code: c,
            desc: WMO_ZH[c] || "多云",
            is_evening_range: h >= 18 && h <= 21,
          });
        }
      });

      const maxAftP = aftProbs.length ? Math.max(...aftProbs) : 35;
      const hasAftStorm = aftCodes.some((c) => c === 95 || c === 96 || c === 99);
      const maxEveP = eveProbs.length ? Math.max(...eveProbs) : 25;
      const hasEveStorm = eveCodes.some((c) => c === 95 || c === 96 || c === 99);
      const maxEveMm = eveMm.length ? Math.max(...eveMm) : 0;

      let storm_alert;
      if (hasAftStorm || maxAftP >= 70) {
        storm_alert = {
          level: "high",
          label: "午后雷暴高发",
          detail: `13:00–18:00 最高降雨概率 ${maxAftP}%，Bukit Jalil 一带午后易有对流雷阵雨，外出备伞。`,
        };
      } else if (maxAftP >= 40) {
        storm_alert = {
          level: "medium",
          label: "午后局地阵雨",
          detail: `13:00–18:00 最高降雨概率 ${maxAftP}%，偶有短时过云雨，通常傍晚转稳。`,
        };
      } else {
        storm_alert = {
          level: "low",
          label: "午后天气稳定",
          detail: `13:00–18:00 最高降雨概率仅 ${maxAftP}%，无明显雷暴信号，注意防晒补水。`,
        };
      }

      let range_verdict;
      if (hasEveStorm || maxEveP >= 65 || maxEveMm >= 3.0) {
        range_verdict = {
          status: "stop",
          badge: "红灯 · 避雷歇脚",
          headline: "今晚不建议去打 150 颗球",
          reason: `18:00–21:00 降雨/雷暴概率高达 ${maxEveP}%，练习场易拉雷暴警报，建议室内练推杆。`,
        };
      } else if (maxEveP >= 35 || maxEveMm >= 1.0) {
        range_verdict = {
          status: "caution",
          badge: "黄灯 · 视云而定",
          headline: "今晚可打，建议选带顶棚打位",
          reason: `傍晚降雨概率 ${maxEveP}%，下班前扫一眼云图，无雷鸣即可去挥完 150 颗。`,
        };
      } else {
        range_verdict = {
          status: "go",
          badge: "绿灯 · 放心冲",
          headline: "今晚非常适合去打 150 颗球！",
          reason: `18:00–21:00 降雨概率仅 ${maxEveP}%，无雷暴干扰，下班拎包直奔练习场。`,
        };
      }

      // Saturday morning tee time
      let saturday_tee = STATE.data.weather.saturday_tee;
      const dTimes = daily.time || [];
      for (let i = 0; i < dTimes.length; i++) {
        const dStr = dTimes[i];
        const parts = dStr.split("-").map(Number);
        const dt = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2]));
        if (dt.getUTCDay() === 6) {
          const satMorning = [];
          times.forEach((ts, j) => {
            if (ts.startsWith(dStr)) {
              const hr = Number(ts.slice(11, 13));
              if (hr >= 7 && hr <= 11) satMorning.push(Number(probs[j] ?? 0));
            }
          });
          const mp = satMorning.length ? Math.max(...satMorning) : Number(daily.precipitation_probability_max[i] ?? 30);
          const tmin = Math.round(Number(daily.temperature_2m_min[i] ?? 24));
          const tmax = Math.round(Number(daily.temperature_2m_max[i] ?? 32));
          saturday_tee = {
            date: dStr,
            label: `周六早场 (${dStr.slice(5)})`,
            temp_range: `${tmin}°–${tmax}°C`,
            rain_prob: mp,
            verdict:
              mp >= 60
                ? "早场降雨风险偏高，备雨具或考虑改期"
                : mp >= 35
                  ? "早场多云偶有短阵雨，总体可以下场"
                  : "早场窗口极佳！建议抢 07:30 前第一波开球",
            status: mp >= 60 ? "stop" : mp >= 35 ? "caution" : "go",
          };
          break;
        }
      }

      const hh = String(kl.getHours()).padStart(2, "0");
      const mm = String(kl.getMinutes()).padStart(2, "0");
      STATE.data.weather = {
        ...STATE.data.weather,
        is_live: true,
        updated_at: `${hh}:${mm} GMT+8 (实时)`,
        current: {
          temp: Number(cur.temperature_2m.toFixed(1)),
          feels_like: Number(cur.apparent_temperature.toFixed(1)),
          humidity: Math.round(cur.relative_humidity_2m),
          wind_kmh: Number(cur.wind_speed_10m.toFixed(1)),
          desc: WMO_ZH[cur.weather_code] || "多云",
          temp_min: Math.round(Number(daily.temperature_2m_min?.[0] ?? 24)),
          temp_max: Math.round(Number(daily.temperature_2m_max?.[0] ?? 33)),
          uv_max: Number((daily.uv_index_max?.[0] ?? 9).toFixed(1)),
        },
        storm_alert,
        range_verdict,
        saturday_tee,
        hourly_slots: slots.length ? slots : STATE.data.weather.hourly_slots,
      };

      renderWeather();
      renderExecStrip();
      if (label) label.textContent = "已更新实时天气 ✓";
      setTimeout(() => {
        if (label) label.textContent = "刷新吉隆坡实时天气";
      }, 2800);
    } catch (err) {
      if (label) label.textContent = "暂未连上，保留快照";
      setTimeout(() => {
        if (label) label.textContent = "刷新吉隆坡实时天气";
      }, 2800);
    } finally {
      btn.classList.remove("is-loading");
    }
  }

  function renderGolfTours() {
    if (!STATE.data || !STATE.data.golf) return;
    const { tours, gear_news } = STATE.data.golf;
    const tabsEl = document.getElementById("tourTabs");
    const bodyEl = document.getElementById("tourBoardBody");
    const stateEl = document.getElementById("tourStatePill");
    const gearEl = document.getElementById("gearList");

    if (tabsEl && tours.length) {
      if (!tours.some((t) => t.id === STATE.activeTourId)) {
        STATE.activeTourId = tours[0].id;
      }
      tabsEl.innerHTML = tours
        .map(
          (t) => `
          <button type="button" class="tour-tab ${t.id === STATE.activeTourId ? "is-active" : ""}" data-tour="${esc(t.id)}">
            ${esc(t.tour_name)} · ${esc(t.tour_zh)}
          </button>
        `
        )
        .join("");

      tabsEl.querySelectorAll("[data-tour]").forEach((btn) => {
        btn.addEventListener("click", () => {
          STATE.activeTourId = btn.getAttribute("data-tour");
          renderGolfTours();
        });
      });
    }

    const active = tours.find((t) => t.id === STATE.activeTourId) || tours[0];
    if (active && bodyEl) {
      if (stateEl) stateEl.textContent = active.state_zh || "赛果更新";
      const rows = (active.leaders || [])
        .map((p) => {
          const isUnder = String(p.score).startsWith("-");
          return `
            <tr>
              <td class="lb-pos">${esc(p.pos)}</td>
              <td class="lb-player">${esc(p.player)}<span class="lb-country">${esc(p.country)}</span></td>
              <td class="lb-rounds">${esc(p.rounds)}</td>
              <td class="lb-score ${isUnder ? "under-par" : ""}">${esc(p.score)}</td>
            </tr>
          `;
        })
        .join("");

      bodyEl.innerHTML = `
        <h3 class="tour-event-title">${esc(active.event_name)}</h3>
        <div class="tour-event-sub">
          <span>${esc(active.venue || active.tour_name)} · ${esc(active.status_detail)}</span>
          <a href="${esc(active.url)}" target="_blank" rel="noopener noreferrer">完整领先榜 ↗</a>
        </div>
        <table class="leaderboard-table">
          <thead>
            <tr>
              <th>排名</th>
              <th>球员</th>
              <th>各轮杆数 / 进度</th>
              <th style="text-align:right">总成绩</th>
            </tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      `;
    }

    if (gearEl) {
      gearEl.innerHTML = (gear_news || [])
        .map(
          (g) => `
          <a class="gear-item" href="${esc(g.url)}" target="_blank" rel="noopener noreferrer">
            <div class="gear-item-top">
              <strong>${esc(g.title)}</strong>
              <span class="gear-meta">${esc(g.source)} · ${esc(g.published)}</span>
            </div>
            <p>${esc(g.summary)}</p>
          </a>
        `
        )
        .join("");
    }
  }

  // =========================================================================
  // Section 03: Esports (CS2 & LoL + Spoiler-Free Mode)
  // =========================================================================
  function renderEsports() {
    const gridEl = document.getElementById("esportsGrid");
    const tickerEl = document.getElementById("esportsTicker");
    if (!gridEl || !STATE.data || !STATE.data.esports) return;

    const { matches, news_ticker } = STATE.data.esports;
    const filtered = (matches || []).filter((m) => {
      const okGame = STATE.esportsGame === "all" || m.game === STATE.esportsGame;
      const okStatus = STATE.esportsStatus === "all" || m.status === STATE.esportsStatus;
      return okGame && okStatus;
    });

    if (!filtered.length) {
      gridEl.innerHTML = `<div class="empty-state">当前筛选条件下暂无赛事，点击「全部项目 / 全部场次」查看完整列表。</div>`;
    } else {
      gridEl.innerHTML = filtered
        .map((m) => {
          const isCompleted = m.status === "completed";
          const isHidden = isCompleted && STATE.spoilerFree && !STATE.revealedMatches.has(m.id);
          const gameCls = m.game === "CS2" ? "game-cs2" : "game-lol";
          const gameLabel = m.game === "CS2" ? "CS2" : "LoL";

          const winA = isCompleted && !isHidden && m.winner === "a";
          const winB = isCompleted && !isHidden && m.winner === "b";

          let scoreCenterHtml = "";
          if (!isCompleted) {
            scoreCenterHtml = `<span class="score-vs">VS · ${esc(m.format)}</span>`;
          } else if (isHidden) {
            scoreCenterHtml = `<span class="score-masked">🔒 点击解锁比分</span>`;
          } else {
            scoreCenterHtml = `<span class="score-revealed">${esc(m.score_a)} : ${esc(m.score_b)}</span>`;
          }

          const hintText = !isCompleted
            ? "未开赛 · 焦点预告"
            : isHidden
              ? "防剧透保护中 · 点击本卡解锁"
              : STATE.spoilerFree
                ? "已解锁 · 再次点击可重新隐藏"
                : "赛果已展开";

          return `
            <article class="match-card ${isCompleted && STATE.spoilerFree ? "is-spoiler-clickable" : ""}"
                     data-match-id="${esc(m.id)}"
                     data-completed="${isCompleted ? "1" : "0"}"
                     tabindex="${isCompleted && STATE.spoilerFree ? "0" : "-1"}"
                     role="${isCompleted && STATE.spoilerFree ? "button" : "article"}"
                     aria-label="${esc(m.team_a)} 对阵 ${esc(m.team_b)}，${isHidden ? "比分已隐藏，点击解锁" : "赛果"}">
              <div class="match-top">
                <div class="match-badges">
                  <span class="game-badge ${gameCls}">${gameLabel}</span>
                  <span class="tourney-name">${esc(m.tournament)}</span>
                </div>
                <span class="match-time">${esc(m.time_label)} · ${esc(m.format)}</span>
              </div>

              <div class="match-scoreboard">
                <div class="team-side ${winA ? "is-winner" : ""}">
                  ${winA ? '<span class="winner-dot" aria-hidden="true"></span>' : ""}
                  <span>${esc(m.team_a)}</span>
                </div>
                <div class="score-center">${scoreCenterHtml}</div>
                <div class="team-side team-right ${winB ? "is-winner" : ""}">
                  <span>${esc(m.team_b)}</span>
                  ${winB ? '<span class="winner-dot" aria-hidden="true"></span>' : ""}
                </div>
              </div>

              <div class="match-maps ${isHidden ? "is-masked" : ""}">
                ${isHidden ? "小局比分与地图详情已隐藏 · 点击本卡片解锁" : esc(m.maps)}
              </div>

              <div class="match-footer">
                <span>💡 ${esc(m.vod_note)}</span>
                <span class="reveal-hint">${esc(hintText)}</span>
              </div>
            </article>
          `;
        })
        .join("");

      gridEl.querySelectorAll('.match-card[data-completed="1"]').forEach((card) => {
        const toggleReveal = () => {
          if (!STATE.spoilerFree) return;
          const id = card.getAttribute("data-match-id");
          if (STATE.revealedMatches.has(id)) {
            STATE.revealedMatches.delete(id);
          } else {
            STATE.revealedMatches.add(id);
          }
          renderEsports();
        };
        card.addEventListener("click", toggleReveal);
        card.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            toggleReveal();
          }
        });
      });
    }

    if (tickerEl) {
      tickerEl.innerHTML = (news_ticker || [])
        .map(
          (n) => `
          <a class="ticker-item" href="${esc(n.url)}" target="_blank" rel="noopener noreferrer">
            <b>[${esc(n.game)}]</b>${esc(n.title)} ↗
          </a>
        `
        )
        .join("");
    }
  }

  function bindEsportsFilters() {
    const gameBox = document.getElementById("esportsGameFilters");
    const statusBox = document.getElementById("esportsStatusFilters");

    if (gameBox) {
      gameBox.addEventListener("click", (e) => {
        const btn = e.target.closest("[data-game]");
        if (!btn) return;
        STATE.esportsGame = btn.getAttribute("data-game");
        gameBox.querySelectorAll(".filter-pill").forEach((el) => el.classList.remove("is-active"));
        btn.classList.add("is-active");
        renderEsports();
      });
    }

    if (statusBox) {
      statusBox.addEventListener("click", (e) => {
        const btn = e.target.closest("[data-status]");
        if (!btn) return;
        STATE.esportsStatus = btn.getAttribute("data-status");
        statusBox.querySelectorAll(".filter-pill").forEach((el) => el.classList.remove("is-active"));
        btn.classList.add("is-active");
        renderEsports();
      });
    }
  }

  // =========================================================================
  // Section 04: Cinema & Streaming Radar
  // =========================================================================
  function calcDaysLeft(dateStr) {
    if (!dateStr) return null;
    const parts = dateStr.split("-").map(Number);
    if (parts.length !== 3) return null;
    const kl = getKLNow();
    const todayUtc = Date.UTC(kl.getFullYear(), kl.getMonth(), kl.getDate());
    const targetUtc = Date.UTC(parts[0], parts[1] - 1, parts[2]);
    return Math.round((targetUtc - todayUtc) / 86400000);
  }

  function renderCinema() {
    if (!STATE.data || !STATE.data.cinema) return;
    const { updated_week, countdown, streaming_picks } = STATE.data.cinema;

    const weekBadge = document.getElementById("cinemaWeekBadge");
    if (weekBadge && updated_week) weekBadge.textContent = `${updated_week} 片单`;

    const cdGrid = document.getElementById("countdownGrid");
    if (cdGrid) {
      const sorted = (countdown || [])
        .map((m) => ({ ...m, calcDays: calcDaysLeft(m.release_date) }))
        .sort((a, b) => {
          const aUp = a.calcDays !== null && a.calcDays >= 0;
          const bUp = b.calcDays !== null && b.calcDays >= 0;
          if (aUp !== bUp) return aUp ? -1 : 1;
          if (aUp) return a.calcDays - b.calcDays;
          return (b.calcDays ?? -9999) - (a.calcDays ?? -9999);
        });

      cdGrid.innerHTML = sorted
        .map((m) => {
          const days = m.calcDays;
          let badgeHtml;
          if (days === null) {
            badgeHtml = `<div class="cd-badge"><span class="cd-days-num">待定</span><span class="cd-days-unit">档期关注</span></div>`;
          } else if (days > 0) {
            badgeHtml = `<div class="cd-badge"><span class="cd-days-num">${days}</span><span class="cd-days-unit">天后上映</span></div>`;
          } else if (days === 0) {
            badgeHtml = `<div class="cd-badge is-released"><span class="cd-days-num">今日</span><span class="cd-days-unit">正式上映</span></div>`;
          } else {
            badgeHtml = `<div class="cd-badge is-released"><span class="cd-days-num">已上映</span><span class="cd-days-unit">口碑监控</span></div>`;
          }

          const r = m.ratings || {};
          return `
            <a class="countdown-card" href="${esc(m.url)}" target="_blank" rel="noopener noreferrer">
              <div>
                <div class="cd-top">
                  <div>
                    <h4 class="cd-title">《${esc(m.title)}》</h4>
                    <span class="cd-orig">${esc(m.original_title)} · ${esc(m.release_date)}</span>
                  </div>
                  ${badgeHtml}
                </div>
                <div class="cd-meta">
                  <p><strong>${esc(m.category)}</strong> · ${esc(m.platform)} · ${esc(m.director_or_cast)}</p>
                  <p>${esc(m.status_note)}</p>
                </div>
              </div>
              <div class="ratings-row">
                <span class="rating-pill">豆瓣<strong>${esc(r.douban || "—")}</strong></span>
                <span class="rating-pill">IMDb<strong>${esc(r.imdb || "—")}</strong></span>
                <span class="rating-pill">烂番茄<strong>${esc(r.rt || "—")}</strong></span>
              </div>
            </a>
          `;
        })
        .join("");
    }

    const stGrid = document.getElementById("streamingGrid");
    if (stGrid) {
      const picks = (streaming_picks || []).filter((item) => {
        if (STATE.streamFilter === "all") return true;
        return item.genre === STATE.streamFilter || item.platform === STATE.streamFilter;
      });

      if (!picks.length) {
        stGrid.innerHTML = `<div class="empty-state">当前筛选暂无片单，切回「全部」查看本周推荐。</div>`;
      } else {
        stGrid.innerHTML = picks
          .map((item) => {
            const platCls = item.platform === "Netflix" ? "platform-netflix" : "platform-disney";
            const r = item.ratings || {};
            return `
              <a class="stream-card" href="${esc(item.url)}" target="_blank" rel="noopener noreferrer">
                <div>
                  <div class="stream-top">
                    <span class="platform-badge ${platCls}">${esc(item.platform)}</span>
                    <span class="genre-tag">${esc(item.genre)} · ${esc(item.tag)}</span>
                  </div>
                  <h4 class="stream-title">《${esc(item.title)}》</h4>
                  <span class="cd-orig">${esc(item.original_title)} · ${esc(item.release_info)}</span>
                  <p class="stream-pitch">${esc(item.pitch)}</p>
                </div>
                <div class="ratings-row">
                  <span class="rating-pill">豆瓣<strong>${esc(r.douban || "—")}</strong></span>
                  <span class="rating-pill">IMDb<strong>${esc(r.imdb || "—")}</strong></span>
                  <span class="rating-pill">烂番茄<strong>${esc(r.rt || "—")}</strong></span>
                </div>
              </a>
            `;
          })
          .join("");
      }
    }
  }

  function bindStreamingFilters() {
    const box = document.getElementById("streamingFilters");
    if (!box) return;
    box.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-stream]");
      if (!btn) return;
      STATE.streamFilter = btn.getAttribute("data-stream");
      box.querySelectorAll(".filter-pill").forEach((el) => el.classList.remove("is-active"));
      btn.classList.add("is-active");
      renderCinema();
    });
  }

  // =========================================================================
  // Scroll Spy for Sticky Nav
  // =========================================================================
  function initScrollSpy() {
    const links = Array.from(document.querySelectorAll(".ribbon-nav .nav-link"));
    const sections = links
      .map((l) => document.getElementById(l.getAttribute("data-section")))
      .filter(Boolean);

    if (!sections.length || !("IntersectionObserver" in window)) return;

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            const id = entry.target.id;
            links.forEach((l) =>
              l.classList.toggle("is-active", l.getAttribute("data-section") === id)
            );
          }
        });
      },
      { rootMargin: "-25% 0px -60% 0px" }
    );
    sections.forEach((s) => observer.observe(s));
  }

  // =========================================================================
  // Bootstrap
  // =========================================================================
  async function boot() {
    initTheme();
    initSpoilerState();
    updateClockAndGreeting();
    setInterval(updateClockAndGreeting, 30000);

    bindWorkFilters();
    bindEsportsFilters();
    bindStreamingFilters();
    initScrollSpy();

    const refreshBtn = document.getElementById("refreshWeatherBtn");
    if (refreshBtn) {
      refreshBtn.addEventListener("click", refreshLiveKLWeather);
    }

    try {
      const resp = await fetch(`data/daily.json?v=${Date.now()}`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      STATE.data = await resp.json();

      const meta = STATE.data.meta || {};
      const dateEl = document.getElementById("editionDate");
      const stampEl = document.getElementById("generatedAtStamp");
      const footerEl = document.getElementById("footerMeta");
      if (dateEl) dateEl.textContent = meta.edition_label || meta.edition_date || "今日晨报";
      if (stampEl) stampEl.textContent = meta.generated_at || "已同步";
      if (footerEl) {
        footerEl.textContent = `最近生成：${meta.generated_at || "—"} · 数据源：Open-Meteo / Cisco & NVIDIA RSS / ESPN Golf / HLTV / 本地片单`;
      }

      loadReadProgress(meta.edition_date || "today");
      updateReadProgressUI();
      renderExecStrip();
      renderWork();
      renderWeather();
      renderGolfTours();
      renderEsports();
      renderCinema();
    } catch (err) {
      const workList = document.getElementById("workList");
      if (workList) {
        workList.innerHTML = `<div class="empty-state">无法加载 <code>data/daily.json</code>（请通过本地 HTTP 服务打开，如 <code>python3 -m http.server 8080</code>，或先运行 <code>python3 scripts/fetch_daily.py</code>）。</div>`;
      }
      console.error("Failed to load daily.json:", err);
    }
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
