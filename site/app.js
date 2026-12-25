const REPO = "ivantorriani/literature-scraper";
const API = `https://api.github.com/repos/${REPO}`;
const KEY = "literature-scraper-key";
const JOB = "literature-scraper-job";
const PICKED = "literature-scraper-picked"; // topics that are picked but not known to be saved yet
const CHECK_EVERY = 5000;
const SETTLE = 1500; // after the last click, so that several clicks are saved together

const $ = (id) => document.getElementById(id);
const say = (text) => { $("status").textContent = text; };
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

async function github(path, options = {}) {
  const response = await fetch(API + path, {
    cache: "no-store",
    ...options,
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${localStorage.getItem(KEY)}`,
      ...options.headers,
    },
  });
  if (response.status === 401 || response.status === 403) {
    localStorage.removeItem(KEY);
    throw new Error("GitHub refused the key. Click a topic to enter a new one.");
  }
  if (!response.ok) {
    const error = new Error(`GitHub answered with an error (${response.status}). Try again in a minute.`);
    throw Object.assign(error, { passing: response.status >= 500 });
  }
  return response;
}

function askForKey() {
  if (localStorage.getItem(KEY)) return Promise.resolve(true);
  const dialog = $("key-dialog");
  dialog.returnValue = "";
  $("key").value = "";
  dialog.showModal();
  return new Promise((done) => {
    dialog.addEventListener("close", () => {
      const key = $("key").value.trim();
      $("key").value = "";
      if (dialog.returnValue === "save" && key) localStorage.setItem(KEY, key);
      done(Boolean(localStorage.getItem(KEY)));
    }, { once: true });
  });
}

// Start the job on GitHub that saves the topics, then follow it to the end.
// The job is remembered in this browser, so a reloaded or reopened page can pick it up again.
async function runJob(chosen) {
  const job = { chosen, tag: crypto.randomUUID(), started: Date.now() };
  const { topics, model } = parts(chosen);
  await github("/actions/workflows/request.yml/dispatches", {
    method: "POST",
    keepalive: true, // finishes even if the page is being closed
    body: JSON.stringify({ ref: "main", inputs: { topics, new_model: model, tag: job.tag } }),
  });
  localStorage.setItem(JOB, JSON.stringify(job));
  return followJob(job);
}

// Whether the job worked.
async function followJob(job) {
  const finished = await jobEnd(job);
  localStorage.removeItem(JOB);
  if (finished === "success") saved = job.chosen;
  return finished === "success";
}

// Losing the connection, as when the computer sleeps, doesn't stop the job, so keep checking until it's back.
async function jobEnd(job) {
  for (;;) {
    await wait(CHECK_EVERY);
    let runs;
    try {
      const answer = await github("/actions/workflows/request.yml/runs?event=workflow_dispatch&per_page=30");
      runs = (await answer.json()).workflow_runs;
    } catch (error) {
      if (error instanceof TypeError || error.passing) continue;
      throw error;
    }
    const run = runs.find((r) => r.display_title.includes(job.tag));
    if (run?.status === "completed") return run.conclusion;
    if (!run && Date.now() - job.started > 5 * 60000) return "never started";
  }
}

// A topic that is always included is picked and can't be changed.
function showTopics(topics) {
  $("grid").replaceChildren(...topics.map(({ id, title, always }) => {
    const cell = document.createElement("label");
    cell.append(Object.assign(document.createElement("input"), { type: "checkbox", value: id, disabled: always }),
      always ? `${title} (always included)` : title);
    return cell;
  }));
  $("request").hidden = false;
}

const boxes = () => [...document.querySelectorAll("#grid input")];
const picks = () => boxes().filter((box) => box.checked).map((box) => box.value).join();
const pick = (topics) => boxes().forEach((box) => { box.checked = box.disabled || topics.split(",").includes(box.value); });

// Everything the reader chose, as one string: the topics, then whether to use the new model.
const choice = () => `${picks()}|${$("new-model").checked ? "yes" : "no"}`;
const parts = (value) => { const [topics, model] = value.split("|"); return { topics, model: model ?? "no" }; };
const choose = (value) => { const { topics, model } = parts(value); pick(topics); $("new-model").checked = model === "yes"; };
let saved = "";
let saving = null;
let settling;

async function changed() {
  if (!(await askForKey())) return choose(saved);
  localStorage.setItem(PICKED, choice());
  clearTimeout(settling);
  settling = setTimeout(save, SETTLE);
}

$("grid").addEventListener("change", changed);
$("new-model").addEventListener("change", changed);

addEventListener("pagehide", save);

// Save what is picked, one job at a time. Topics clicked in the meantime are saved right after.
// Asking again while it is saving waits for the same save.
function save() {
  return (saving ??= saveNow().finally(() => { saving = null; }));
}

async function saveNow() {
  say("");
  try {
    const unfinished = JSON.parse(localStorage.getItem(JOB));
    if (unfinished) await followJob(unfinished);
    for (let failures = 0; (localStorage.getItem(PICKED) ?? saved) !== saved;) {
      if (await runJob(localStorage.getItem(PICKED))) failures = 0;
      else if (++failures === 3) throw new Error("GitHub could not save them. Click a topic to try again.");
    }
    localStorage.removeItem(PICKED);
  } catch (error) {
    say(`Your topics are not saved. ${error instanceof TypeError ? "Check your connection, then refresh." : error.message}`);
  }
}

// Generate: make today's PDF now from what is picked, and count down until it should be ready.
const DIGEST = "/actions/workflows/digest.yml";
const USUAL_TIME = 70 * 60000; // until there are past runs to go by
let generating = null;

const clock = (ms) => {
  const seconds = Math.max(0, Math.round(ms / 1000));
  const two = (number) => String(number).padStart(2, "0");
  return `${Math.floor(seconds / 3600)}:${two(Math.floor(seconds / 60) % 60)}:${two(seconds % 60)}`;
};

const runsOf = async (query) => (await (await github(`${DIGEST}/runs?${query}`)).json()).workflow_runs;

// The middle time of recent runs. One that took a few minutes only found the morning's PDF already made.
async function usualTime() {
  const times = (await runsOf("status=success&per_page=20"))
    .map((run) => Date.parse(run.updated_at) - Date.parse(run.run_started_at))
    .filter((time) => time > 10 * 60000)
    .sort((a, b) => a - b);
  return times[Math.floor(times.length / 2)] ?? USUAL_TIME;
}

// Follows the run that is already going, if there is one, and otherwise starts one.
async function makeToday() {
  $("clock").textContent = "";
  let run = (await runsOf("per_page=10")).find((r) => r.status !== "completed");
  const usual = await usualTime();
  const started = run ? Date.parse(run.created_at) : Date.now();
  let end = started + usual;
  const tick = () => { $("clock").textContent = clock(end - Date.now()); };
  tick();
  const ticking = setInterval(tick, 1000);
  try {
    let tag;
    if (!run) {
      clearTimeout(settling);
      await save();
      if (localStorage.getItem(PICKED) !== null) throw new Error("Your topics are not saved. Try again.");
      tag = crypto.randomUUID();
      await github(`${DIGEST}/dispatches`, { method: "POST", body: JSON.stringify({ ref: "main", inputs: { tag } }) });
      end = Date.now() + usual;
    }
    const dispatched = Date.now();
    while (run?.status !== "completed") {
      await wait(CHECK_EVERY);
      try {
        const runs = await runsOf("per_page=10");
        run = runs.find((r) => (run ? r.id === run.id : r.display_title.includes(tag))) ?? run;
      } catch (error) {
        if (!(error instanceof TypeError || error.passing)) throw error;
      }
      if (!run && Date.now() - dispatched > 5 * 60000) throw new Error("GitHub never started it. Try again.");
    }
  } finally {
    clearInterval(ticking);
  }
  if (run.conclusion !== "success") return show("Failed", run.html_url);
  const days = await publicFile("archive/index.json");
  show("Open PDF", `archive/${days[0].file}?v=${run.id}`);
}

// What replaces the clock when there is nothing left to count.
function show(text, link) {
  $("clock").replaceChildren(Object.assign(document.createElement(link ? "a" : "span"),
    { textContent: text, ...(link && { href: link, target: "_blank", rel: "noopener" }) }));
}

$("generate").addEventListener("click", async () => {
  if (!(await askForKey())) return;
  $("clock-dialog").showModal();
  generating ??= makeToday()
    .catch((error) => show(error instanceof TypeError ? "Check your connection." : error.message))
    .finally(() => { generating = null; });
});

// The public site's own copies. There is no digest before the first run.
async function publicFile(path) {
  const response = await fetch(path, { cache: "no-store" });
  return response.ok ? response.json() : null;
}

$("photo").addEventListener("error", () => { $("photo").style.visibility = "hidden"; });

try {
  const [topics, request, digest] = await Promise.all(["topics", "request", "digest"].map((name) => publicFile(`data/${name}.json`)));
  showTopics(topics);
  choose(`${request.topics.join()}|${request.new_model ? "yes" : "no"}`);
  saved = choice();
  if (digest?.failed_sources.length) $("note").textContent = `Could not read: ${digest.failed_sources.join(", ")}.`;
  if (localStorage.getItem(PICKED) && localStorage.getItem(KEY)) { // the page was closed before they were saved
    choose(localStorage.getItem(PICKED));
    save();
  }
} catch {
  say("The topics could not be loaded. Refresh to try again.");
}
