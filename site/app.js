const REPO = "ivantorriani/literature-scraper";
const API = `https://api.github.com/repos/${REPO}`;
const KEY = "literature-scraper-key";
const JOB = "literature-scraper-saving";
const TYPED = "literature-scraper-typed"; // what is chosen but not known to be saved yet
const CHECK_EVERY = 5000;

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
    throw new Error("GitHub refused the key. Type again to enter a new one.");
  }
  if (!response.ok) {
    const error = new Error(`GitHub answered with an error (${response.status}). Try again in a minute.`);
    throw Object.assign(error, { passing: response.status >= 500 || response.status === 409 });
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

// Start the job on GitHub that saves what is chosen, then follow it to the end.
// The job is remembered in this browser, so a reloaded or reopened page can pick it up again.
async function runJob(chosen) {
  const job = { chosen, tag: crypto.randomUUID(), started: Date.now() };
  const { text, model, pages } = JSON.parse(chosen);
  await github("/actions/workflows/request.yml/dispatches", {
    method: "POST",
    keepalive: true, // finishes even if the page is being closed
    body: JSON.stringify({ ref: "main", inputs: { text, new_model: model, pages, tag: job.tag } }),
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

// The most pages the PDF can have, from the shortest to the longest. The same as in scraper/request.py.
const PAGES = ["5", "10", "15", "20", "25", "30", "35", "40", "45"];
let length = PAGES.length - 1; // its place in that list
function setLength(place) {
  length = place;
  $("pages").textContent = `PDF length: up to ${PAGES[length]} pages`;
  $("shorter").disabled = length === 0;
  $("longer").disabled = length === PAGES.length - 1;
}

// Everything the reader chose, as one string: what to read about, whether to use the new model, and how long the PDF can be.
// The page has no button for the model any more. It keeps what was last saved.
let model = "yes";
const choice = () => JSON.stringify({
  text: $("subject").value.trim().replace(/\s+/g, " "), model,
  pages: PAGES[length],
});
const choose = (value) => {
  const { text, pages } = JSON.parse(value);
  model = JSON.parse(value).model;
  $("subject").value = text;
  fit();
  setLength(PAGES.includes(pages) ? PAGES.indexOf(pages) : PAGES.length - 1);
};
let saved = "";
let saving = null;

// It starts as one line. When the text fills it, the line slides down to make room for another row, and back up again.
// The text is measured in a hidden copy, so measuring doesn't disturb the slide.
const copy = $("subject").cloneNode();
copy.removeAttribute("id");
copy.className = "line copy";
copy.tabIndex = -1;
copy.ariaHidden = "true";
$("ask").append(copy);
function fit() {
  if (!$("subject").offsetWidth) return; // not on the page yet
  copy.style.width = `${$("subject").offsetWidth}px`;
  copy.value = $("subject").value;
  $("subject").style.height = `${copy.scrollHeight + 2}px`; // and the line itself
}
let width; // the clock and the size of the window change it
new ResizeObserver(() => { if ($("subject").offsetWidth !== width) { width = $("subject").offsetWidth; fit(); } }).observe($("subject"));
$("subject").addEventListener("input", () => {
  if ($("subject").value.includes("\n")) $("subject").value = $("subject").value.replace(/\s*\n\s*/g, " "); // pasted
  fit();
});
$("subject").addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.isComposing) return;
  event.preventDefault();
  $("subject").blur();
});

// Enter, or leaving the line, saves it.
async function changed() {
  if (!(await askForKey())) return;
  localStorage.setItem(TYPED, choice());
  save();
}

$("subject").addEventListener("change", changed);

// Pressing + or - several times saves once, after the last press.
let pressed;
for (const [id, step] of [["longer", 1], ["shorter", -1]]) {
  $(id).addEventListener("click", () => {
    setLength(length + step);
    clearTimeout(pressed);
    pressed = setTimeout(changed, 800);
  });
}

// Closing the page saves what is still being typed.
addEventListener("pagehide", () => {
  if (!saved || !localStorage.getItem(KEY)) return;
  if (choice() !== saved) localStorage.setItem(TYPED, choice());
  save();
});

// Save what is chosen, one job at a time. Anything typed in the meantime is saved right after.
// Asking again while it is saving waits for the same save.
function save() {
  return (saving ??= saveNow().finally(() => { saving = null; }));
}

async function saveNow() {
  say("");
  try {
    const unfinished = JSON.parse(localStorage.getItem(JOB));
    if (unfinished) await followJob(unfinished);
    for (let failures = 0; (localStorage.getItem(TYPED) ?? saved) !== saved;) {
      if (await runJob(localStorage.getItem(TYPED))) failures = 0;
      else if (++failures === 3) throw new Error("GitHub could not save it. Press Enter to try again.");
    }
    if (localStorage.getItem(TYPED) !== null) say("Saved for the next morning.");
    localStorage.removeItem(TYPED);
  } catch (error) {
    say(`This is not saved. ${error instanceof TypeError ? "Check your connection, then refresh." : error.message}`);
  }
}

// Generate: make today's PDF now from what is typed, and count down until it should be ready.
const DIGEST = "/actions/workflows/digest.yml";
const USUAL_TIME = 70 * 60000; // until there are past runs to go by
let generating = null;
let stopping = false;

const clock = (ms) => {
  const seconds = Math.max(0, Math.round(ms / 1000));
  const two = (number) => String(number).padStart(2, "0");
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds / 60) % 60;
  return `${hours ? `${hours}:${two(minutes)}` : minutes}:${two(seconds % 60)}`;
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
  let run = (await runsOf("per_page=10")).find((r) => r.status !== "completed");
  const usual = await usualTime();
  const started = run ? Date.parse(run.created_at) : Date.now();
  let end = started + usual;
  const tick = () => { $("clock").textContent = clock(end - Date.now()); };
  tick();
  $("clock").hidden = stopping;
  const ticking = setInterval(tick, 1000);
  try {
    let tag;
    if (!run) {
      clearTimeout(pressed);
      if (choice() !== saved) localStorage.setItem(TYPED, choice());
      await save();
      if (localStorage.getItem(TYPED) !== null) throw new Error("This is not saved. Try again.");
      if (stopping) return show("Stopped.");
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
        if (run && run.status !== "completed" && stopping) await github(`/actions/runs/${run.id}/cancel`, { method: "POST" });
      } catch (error) {
        if (!(error instanceof TypeError || error.passing)) throw error;
      }
      if (!run && Date.now() - dispatched > 5 * 60000) throw new Error("GitHub never started it. Try again.");
    }
  } finally {
    clearInterval(ticking);
    $("clock").hidden = true;
  }
  if (run.conclusion === "cancelled") return show("Stopped.");
  if (run.conclusion !== "success") return show("Failed", run.html_url);
  const days = await publicFile("archive/index.json");
  show("Open PDF", `archive/${days[0].file}?v=${run.id}`);
}

// What it came to.
function show(text, link) {
  $("status").replaceChildren(Object.assign(document.createElement(link ? "a" : "span"),
    { textContent: text, ...(link && { href: link, target: "_blank", rel: "noopener" }) }));
}

// The triangle is green while a PDF is being made. Now and then it dims a little for a moment, but it never goes out.
let flickering;
function light(on) {
  clearTimeout(flickering);
  $("generate").classList.toggle("on", on);
  $("stop").disabled = !on;
  $("generate").style.setProperty("--light", 1);
  $("generate").title = on ? "Making the PDF" : "Make today's PDF now";
  $("generate").ariaLabel = $("generate").title;
  if (on && !matchMedia("(prefers-reduced-motion: reduce)").matches) flicker();
}
const between = (least, most) => least + Math.random() * (most - least);
function flicker() {
  flickering = setTimeout(() => {
    $("generate").style.setProperty("--light", between(0.6, 0.88));
    flickering = setTimeout(() => {
      $("generate").style.setProperty("--light", between(0.94, 1));
      flicker();
    }, between(60, 260));
  }, Math.random() < 0.3 ? between(120, 350) : between(400, 2800)); // sometimes twice in a row
}

function generate() {
  stopping = false;
  light(true);
  generating = makeToday()
    .catch((error) => show(error instanceof TypeError ? "Check your connection." : error.message))
    .finally(() => { generating = null; light(false); });
}

$("generate").addEventListener("click", async () => {
  if (!generating && (await askForKey())) generating || generate();
});

// Stops the run on GitHub, or keeps it from starting.
$("stop").addEventListener("click", () => {
  stopping = true;
  $("stop").disabled = true;
  $("clock").hidden = true;
  say("Stopping…");
});

// The public site's own copies. There is no digest before the first run.
async function publicFile(path) {
  const response = await fetch(path, { cache: "no-store" });
  return response.ok ? response.json() : null;
}

$("photo").addEventListener("error", () => { $("photo").style.visibility = "hidden"; });

try {
  const [request, digest] = await Promise.all(["request", "digest"].map((name) => publicFile(`data/${name}.json`)));
  $("request").hidden = false;
  choose(JSON.stringify({ text: request?.text ?? "", model: request?.new_model === false ? "no" : "yes", pages: request?.pages }));
  saved = choice();
  $("note").textContent = [
    digest?.without_sources?.length && `Found no sources for: ${digest.without_sources.join(", ")}.`,
    digest?.failed_sources.length && `Could not read: ${digest.failed_sources.join(", ")}.`,
  ].filter(Boolean).join(" ");
  if (localStorage.getItem(TYPED) && localStorage.getItem(KEY)) { // the page was closed before it was saved
    choose(localStorage.getItem(TYPED));
    save();
  }
  if (localStorage.getItem(KEY) && !generating) { // one may be going already, such as the morning's
    runsOf("per_page=10").then((runs) => { if (!generating && runs.some((r) => r.status !== "completed")) generate(); }, () => {});
  }
} catch {
  say("The page could not be loaded. Refresh to try again.");
}
