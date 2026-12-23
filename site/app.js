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
async function runJob(topics) {
  const job = { topics, tag: crypto.randomUUID(), started: Date.now() };
  await github("/actions/workflows/request.yml/dispatches", {
    method: "POST",
    keepalive: true, // finishes even if the page is being closed
    body: JSON.stringify({ ref: "main", inputs: { topics, tag: job.tag } }),
  });
  localStorage.setItem(JOB, JSON.stringify(job));
  return followJob(job);
}

// Whether the job worked.
async function followJob(job) {
  const finished = await jobEnd(job);
  localStorage.removeItem(JOB);
  if (finished === "success") saved = job.topics;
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
let saved = "";
let saving = false;
let settling;

$("grid").addEventListener("change", async () => {
  if (!(await askForKey())) return pick(saved);
  localStorage.setItem(PICKED, picks());
  clearTimeout(settling);
  settling = setTimeout(save, SETTLE);
});

addEventListener("pagehide", save);

// Save what is picked, one job at a time. Topics clicked in the meantime are saved right after.
async function save() {
  if (saving) return;
  saving = true;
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
  } finally {
    saving = false;
  }
}

// The public site's own copies. There is no digest before the first run.
async function publicFile(path) {
  const response = await fetch(path, { cache: "no-store" });
  return response.ok ? response.json() : null;
}

$("photo").addEventListener("error", () => { $("photo").style.visibility = "hidden"; });

try {
  const [topics, request, digest] = await Promise.all(["topics", "request", "digest"].map((name) => publicFile(`data/${name}.json`)));
  showTopics(topics);
  pick(request.topics.join());
  saved = picks();
  if (digest?.failed_sources.length) $("note").textContent = `Could not read: ${digest.failed_sources.join(", ")}.`;
  if (localStorage.getItem(PICKED) && localStorage.getItem(KEY)) { // the page was closed before they were saved
    pick(localStorage.getItem(PICKED));
    save();
  }
} catch {
  say("The topics could not be loaded. Refresh to try again.");
}
