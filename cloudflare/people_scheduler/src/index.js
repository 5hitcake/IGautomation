// Startet zu jedem Cron-Termin den passenden Modus von people_post.yml, story_reels.yml,
// grillbibel_post.yml, poc_post.yml, daily_post.yml (Mindset) bzw. token_refresh.yml.
// Secrets (per wrangler aus den GitHub-Secrets gesetzt):
//   GH_DISPATCH_TOKEN   fein granularer GitHub-Token, nur dieses Repo, "Actions: Read and write"
//   TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID   Warnung, falls der Start scheitert
export const SCHEDULE = {
  "30 7 * * *": "Morgen-Freigabe (2 Personen fuer 8:13 + 14:13)",
  "13 11 * * *": "Warteschlange 8:13 jetzt posten",
  "13 17 * * *": "Warteschlange 14:13 jetzt posten",
  "43 20 * * *": "Abend-Freigabe (Reel fuer 20:43)",
};

// Ab Mo 28.12.2026 wird @people.that.dont.exist zu ARCADE RIVALS: die People-Termine oben enden
// (People auf Wunsch ab Sa 26.12. gestoppt), ab Sa 26.12. taeglich ein Spiel-Reel
// (party_post.yml): Freigabe per Telegram 11:22-12:45 UTC (zwischen den Fenstern der anderen Seiten),
// Post aus der Warteschlange um 18:22 deutscher Zeit.
export const PEOPLE_END = Date.parse("2026-12-26T00:00:00Z");
export const PARTY_WORKFLOW = "party_post.yml";
export const PARTY_START = Date.parse("2026-12-26T00:00:00Z"); // Start vorgezogen auf Sa 26.12.
export const PARTY_REVIEW_UTC = "11:22";
export const PARTY_POST_BERLIN = "18:22";
export const PARTY_MODES = { review: "Freigabe (Post spaeter um 18:22)", post: "Warteschlange jetzt posten" };

// ARCADE RIVALS Tages-Top-10 (arcade_daily.yml): 00:22 deutscher Zeit (= 23:22 UTC Winter / 22:22 UTC Sommer).
// Der Workflow postet nur, wenn auf der Plattform der Spiel-des-Tages-Modus an ist und genug Spieler da waren.
export const ARCADE_DAILY_WORKFLOW = "arcade_daily.yml";
export const ARCADE_DAILY_SLOT = "00:22";
export function arcadeDailyDue(scheduledTime) {
  return new Date(scheduledTime).getTime() >= PARTY_START && berlinTime(scheduledTime).hhmm === ARCADE_DAILY_SLOT;
}

// ARCADE RIVALS Tageszahlen per Telegram (arcade_stats.yml): 23:52 deutscher Zeit.
export const ARCADE_STATS_WORKFLOW = "arcade_stats.yml";
export const ARCADE_STATS_SLOT = "23:52";
export function arcadeStatsDue(scheduledTime) {
  return new Date(scheduledTime).getTime() >= PARTY_START && berlinTime(scheduledTime).hhmm === ARCADE_STATS_SLOT;
}

export function partyMode(scheduledTime) {
  if (new Date(scheduledTime).getTime() < PARTY_START) return null;
  const d = new Date(scheduledTime);
  const utc = `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")}`;
  if (utc === PARTY_REVIEW_UTC) return PARTY_MODES.review;
  if (berlinTime(scheduledTime).hhmm === PARTY_POST_BERLIN) return PARTY_MODES.post;
  return null;
}

// Story-Reels (story_reels.yml) + Grillbibel (grillbibel_post.yml): EIN gemeinsamer
// Cron-Trigger (Gratis-Tarif: max. 5 pro Konto). Der Worker schaut auf die Uhrzeit und startet
// nur zu den Zeiten in STORY_SLOTS (UTC) bzw. GRILLBIBEL_SLOTS (deutsche Zeit).
// Stunden 8-19 decken die Grillbibel-Termine in Sommer- und Winterzeit ab,
// Stunden 0,1,4,5,14,15 die Power-of-Christ-Termine (POC_SLOTS).
export const STORY_CRON = "22,52 0,1,2,4,5,6,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23 * * *";
export const STORY_WORKFLOW = "story_reels.yml";
// Dez. 2026 umgestellt (Auswertung data/insights): Grusel mittags kaum Aufrufe -> 16:37 DE.
// Vorschau-Fenster (75 Min.) bleiben getrennt: Raetsel 12:52-14:07, Grusel 14:22-15:37,
// Fadenbild 15:52-17:07, Grusel 17:52-19:07, Raetsel 19:22-20:37 UTC.
export const STORY_SLOTS = {
  "14:22": { slot: "22 14 * * *", account: "horror" },
  "17:52": { slot: "52 17 * * *", account: "horror" },
  "12:52": { slot: "52 12 * * *", account: "mysteries" },
  "19:22": { slot: "22 19 * * *", account: "mysteries" },
};

// Fadenbild-Reels (string_art.yml): Vorschau 75 Min. vor dem Termin, Termine 11:07 + 17:07 UTC,
// dazu 22:07 UTC jeden Tag ein Muster. Fenster 09:52-11:07, 15:52-17:07 und 20:52-22:07
// ueberschneiden sich nicht mit den Story-Reel-Freigaben (evtl. derselbe Telegram-Bot).
export const STRING_WORKFLOW = "string_art.yml";
export const STRING_SLOTS = {
  "09:52": "52 9 * * *",
  "15:52": "52 15 * * *",
  "20:52": "52 20 * * *", // Muster-Termin (nach der letzten Story-Freigabe 19:22-20:37)
};

export function stringSlot(scheduledTime) {
  const d = new Date(scheduledTime);
  const hhmm = `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")}`;
  return STRING_SLOTS[hhmm] || null;
}

// Grillbibel (Konto des frueheren Kaufkraft-Checks): taeglich ein Reel und abends der Wischbeitrag dazu.
// Deutsche Zeit (Europe/Berlin), Sommer-/Winterzeit automatisch.
export const GRILLBIBEL_WORKFLOW = "grillbibel_post.yml";
export const GRILLBIBEL_SLOTS = {
  weekday: "13:52", // Reel Mo-Fr (Wunsch: ca. 14 Uhr)
  weekend: "13:52", // Reel Sa+So
};
export const GRILLBIBEL_BEITRAG_SLOT = "17:52"; // Wischbeitrag zum Reel des Tages (ca. 18 Uhr)

export function grillbibelBeitragDue(scheduledTime) {
  return berlinTime(scheduledTime).hhmm === GRILLBIBEL_BEITRAG_SLOT;
}

// Power of Christ (poc_post.yml): deutsche Zeit, Sommer-/Winterzeit automatisch.
// 06:52 = 05:52 UTC (Winter) / 04:52 UTC (Sommer); 16:22 = 15:22 / 14:22 UTC.
export const POC_WORKFLOW = "poc_post.yml";
export const POC_SLOTS = {
  "02:22": "poc-prep", // Vorproduktion beider Reels (frische Gratis-Kontingente nach 00:00 UTC)
  "06:52": "poc-verse", // Vers-Reel, online ca. 07:00
  "16:22": "poc-story", // Bibelgeschichte, online ca. 16:35
};

export function pocSlot(scheduledTime) {
  return POC_SLOTS[berlinTime(scheduledTime).hhmm] || null;
}

// Mindset-Zitat-Reel (daily_post.yml): deutsche Zeit, Sommer-/Winterzeit automatisch.
// Der GitHub-Cron dafuer kam 8-14 Stunden zu spaet. 20:52 = 19:52 UTC (Winter) / 18:52 UTC (Sommer).
export const MINDSET_WORKFLOW = "daily_post.yml";
export const MINDSET_SLOT = "20:52";

export function mindsetDue(scheduledTime) {
  return berlinTime(scheduledTime).hhmm === MINDSET_SLOT;
}

// Token-Erneuerung (token_refresh.yml): montags 10:22 deutscher Zeit (= 09:22 UTC im Winter,
// 08:22 UTC im Sommer, beides im STORY_CRON). Der GitHub-Cron dafuer fiel aus, deshalb hier.
export const TOKEN_WORKFLOW = "token_refresh.yml";
export const TOKEN_SLOT = { weekday: "Mon", hhmm: "10:22" };

// Instagram-Wochenbericht (ig_insights.yml): montags 11:22 deutscher Zeit, nach der Token-Erneuerung.
// Der GitHub-Cron dafuer fiel am 07.12. aus.
export const INSIGHTS_WORKFLOW = "ig_insights.yml";
export const INSIGHTS_SLOT = { weekday: "Mon", hhmm: "11:22" };

// Kommentar-Antworten (ig_comment_replies.yml): alle 2 Stunden zur Minute 22 (UTC, gerade Stunden).
// Der GitHub-Cron dafuer lief nur etwa 2x am Tag.
export const COMMENTS_WORKFLOW = "ig_comment_replies.yml";

// Neue Einsendungen der Grillbibel-Website per Telegram melden: bei jedem STORY_CRON (zweimal pro Stunde).
// Der GitHub-Cron dafuer lief in 10 Stunden nur einmal.
export const EINSENDUNGEN_WORKFLOW = "grillbibel_einsendungen.yml";

export function commentsDue(scheduledTime) {
  const d = new Date(scheduledTime);
  return d.getUTCMinutes() === 22 && d.getUTCHours() % 2 === 0;
}

export function insightsDue(scheduledTime) {
  const { weekday, hhmm } = berlinTime(scheduledTime);
  return weekday === INSIGHTS_SLOT.weekday && hhmm === INSIGHTS_SLOT.hhmm;
}

export function tokenRefreshDue(scheduledTime) {
  const { weekday, hhmm } = berlinTime(scheduledTime);
  return weekday === TOKEN_SLOT.weekday && hhmm === TOKEN_SLOT.hhmm;
}

export function berlinTime(scheduledTime) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Europe/Berlin", weekday: "short", hour: "2-digit", minute: "2-digit", hour12: false,
  }).formatToParts(new Date(scheduledTime));
  const get = (t) => parts.find((p) => p.type === t).value;
  return { weekday: get("weekday"), hhmm: `${get("hour")}:${get("minute")}` };
}

// Posting-Zeit-Test (content/post_times.json, gepflegt von scripts/ig_insights.py):
// Steht dort fuer eine Gruppe "best", gilt diese Uhrzeit; sonst wird taeglich reihum eine der
// "candidates" genommen. Ohne Datei (oder bei Fehler) gelten die festen GRILLBIBEL_SLOTS.
export const POST_TIMES_URL = (repo) => `https://raw.githubusercontent.com/${repo}/main/content/post_times.json`;

export function berlinDayIndex(scheduledTime) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/Berlin", year: "numeric", month: "2-digit", day: "2-digit",
  }).format(new Date(scheduledTime));
  return Math.floor(Date.parse(`${parts}T00:00:00Z`) / 86400000);
}

export function plannedSlot(group, fallback, scheduledTime) {
  if (!group) return fallback;
  if (group.best) return group.best;
  const c = group.candidates || [];
  return c.length ? c[berlinDayIndex(scheduledTime) % c.length] : fallback;
}

export function grillbibelReelDue(scheduledTime, times) {
  const { weekday, hhmm } = berlinTime(scheduledTime);
  const isWeekend = weekday === "Sat" || weekday === "Sun";
  const cfg = (times && times.grillbibel) || {};
  const slot = isWeekend
    ? plannedSlot(cfg.weekend, GRILLBIBEL_SLOTS.weekend, scheduledTime)
    : plannedSlot(cfg.weekday, GRILLBIBEL_SLOTS.weekday, scheduledTime);
  return hhmm === slot;
}

async function loadPostTimes(env) {
  try {
    const res = await fetch(POST_TIMES_URL(env.GH_REPO), { cf: { cacheTtl: 300 } });
    return res.ok ? await res.json() : null;
  } catch (e) {
    console.log(`post_times.json nicht lesbar: ${e}`);
    return null;
  }
}

export function storySlot(scheduledTime) {
  const d = new Date(scheduledTime);
  const hhmm = `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")}`;
  return STORY_SLOTS[hhmm] || null;
}

async function dispatch(env, inputs, workflow) {
  const url = `https://api.github.com/repos/${env.GH_REPO}/actions/workflows/${workflow || env.GH_WORKFLOW}/dispatches`;
  return fetch(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GH_DISPATCH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "people-scheduler",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ ref: env.GH_REF || "main", inputs }),
  });
}

async function warn(env, text) {
  if (!env.TELEGRAM_BOT_TOKEN || !env.TELEGRAM_CHAT_ID) return;
  await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: env.TELEGRAM_CHAT_ID, text }),
  });
}

async function start(env, label, inputs, workflow) {
  let detail = "";
  for (let attempt = 1; attempt <= 3; attempt++) {
    const res = await dispatch(env, inputs, workflow);
    if (res.status === 204) {
      console.log(`Gestartet: ${label}`);
      return true;
    }
    detail = `HTTP ${res.status}: ${(await res.text()).slice(0, 200)}`;
    console.log(`Versuch ${attempt} fehlgeschlagen - ${detail}`);
    await new Promise((r) => setTimeout(r, 5000 * attempt));
  }
  await warn(env, `⚠️ Zeitgeber konnte "${label}" nicht starten (${detail}). Bitte in GitHub Actions per Run workflow starten.`);
  return false;
}

export function jobsFor(cron, scheduledTime, times = null) {
  const jobs = [];
  if (cron === STORY_CRON) {
    const slot = storySlot(scheduledTime);
    if (slot) {
      jobs.push({
        label: `Story-Reel ${slot.account} (${slot.slot})`,
        inputs: { account: slot.account, publish: "true", slot: slot.slot },
        workflow: STORY_WORKFLOW,
      });
    }
    const stringSlotCron = stringSlot(scheduledTime);
    if (stringSlotCron) {
      jobs.push({
        label: `Fadenbild-Reel (${stringSlotCron})`,
        inputs: { publish: "true", slot: stringSlotCron },
        workflow: STRING_WORKFLOW,
      });
    }
    const grill = [];
    if (grillbibelReelDue(scheduledTime, times)) grill.push("reel");
    if (grillbibelBeitragDue(scheduledTime)) grill.push("beitrag");
    for (const art of grill) {
      jobs.push({
        label: `Grillbibel ${art}`,
        inputs: { art, rezept: "", publish: "true", planned: "true" },
        workflow: GRILLBIBEL_WORKFLOW,
      });
    }
    const poc = pocSlot(scheduledTime);
    if (poc) {
      const kind = { "poc-verse": "verse", "poc-story": "story", "poc-prep": "prep" }[poc];
      jobs.push({
        label: `Power of Christ ${kind}`,
        inputs: { kind, publish: kind === "prep" ? "false" : "true", slot: poc },
        workflow: POC_WORKFLOW,
      });
    }
    const party = partyMode(scheduledTime);
    if (party) {
      jobs.push({ label: `Arcade Rivals: ${party}`, inputs: { mode: party, game: "" }, workflow: PARTY_WORKFLOW });
    }
    if (arcadeStatsDue(scheduledTime)) {
      jobs.push({ label: "Arcade Rivals Tageszahlen", inputs: { day: "" }, workflow: ARCADE_STATS_WORKFLOW });
    }
    if (arcadeDailyDue(scheduledTime)) {
      jobs.push({ label: "Arcade Rivals Tages-Top-10", inputs: { mode: "Posten (wenn Modus an und genug Spieler)", day: "" }, workflow: ARCADE_DAILY_WORKFLOW });
    }
    if (mindsetDue(scheduledTime)) {
      jobs.push({ label: "Mindset-Zitat-Reel", inputs: { slot: "mindset" }, workflow: MINDSET_WORKFLOW });
    }
    if (tokenRefreshDue(scheduledTime)) {
      jobs.push({ label: "Token-Erneuerung", inputs: { dry_run: "false" }, workflow: TOKEN_WORKFLOW });
    }
    if (insightsDue(scheduledTime)) {
      jobs.push({ label: "Instagram-Wochenbericht", inputs: { send: "true" }, workflow: INSIGHTS_WORKFLOW });
    }
    jobs.push({ label: "Grillbibel Einsendungen", inputs: {}, workflow: EINSENDUNGEN_WORKFLOW });
    if (commentsDue(scheduledTime)) {
      jobs.push({ label: "Kommentar-Antworten", inputs: { check: "false" }, workflow: COMMENTS_WORKFLOW });
    }
    return jobs;
  }
  const mode = SCHEDULE[cron];
  if (mode && new Date(scheduledTime).getTime() >= PEOPLE_END) {
    console.log(`People-Termin beendet (People gestoppt am 26.12.2026): ${mode}`);
  } else if (mode) jobs.push({ label: mode, inputs: { mode } });
  else console.log(`Unbekannter Termin: ${cron}`);
  return jobs;
}

export default {
  async scheduled(event, env) {
    const failed = [];
    const times = event.cron === STORY_CRON ? await loadPostTimes(env) : null;
    for (const job of jobsFor(event.cron, event.scheduledTime, times)) {
      if (!(await start(env, job.label, job.inputs, job.workflow))) failed.push(job.label);
    }
    if (failed.length) throw new Error(`Dispatch fehlgeschlagen: ${failed.join(", ")}`);
  },
};
