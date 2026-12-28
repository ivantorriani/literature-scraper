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

// The most pages the PDF can have: the stops of the slider, from left to right. The same as in scraper/request.py.
const PAGES = ["5", "10", "15", "20", "25", "30", "35", "40", "45"];
const showPages = () => {
  const words = `up to ${PAGES[$("pages").value]} pages`;
  $("pages-words").textContent = words;
  $("pages").setAttribute("aria-valuetext", words);
};

// The knob clicks at every stop it passes, and phones that can also give a small buzz. The sound is made here:
// a very short burst of noise, a little higher towards the long end.
let sound;
let stop = 0;
function click(at, later) {
  const start = sound.currentTime + later;
  const noise = sound.createBufferSource();
  noise.buffer = sound.createBuffer(1, sound.sampleRate * 0.03, sound.sampleRate);
  noise.buffer.getChannelData(0).forEach((_, i, wave) => { wave[i] = (Math.random() * 2 - 1) * Math.exp(-i / (sound.sampleRate * 0.003)); });
  const tone = new BiquadFilterNode(sound, { type: "bandpass", frequency: 1600 + 110 * at, Q: 1.2 });
  noise.connect(tone).connect(new GainNode(sound, { gain: 0.9 })).connect(sound.destination);
  noise.start(start);
}
function slide() {
  showPages();
  const to = Number($("pages").value);
  const way = Math.sign(to - stop);
  try {
    sound ??= new AudioContext();
    sound.resume();
    for (let at = stop + way, n = 0; way && n < Math.abs(to - stop); at += way, n++) click(at, n * 0.035);
  } catch {} // the slider works without sound
  if (way) navigator.vibrate?.(Array(Math.abs(to - stop) * 2 - 1).fill(12));
  stop = to;
}

// Everything the reader chose, as one string: what to read about, whether to use the new model, and how long the PDF can be.
// The page has no button for the model any more. It keeps what was last saved.
let model = "no";
const choice = () => JSON.stringify({
  text: $("subject").value.trim().replace(/\s+/g, " "), model,
  pages: PAGES[$("pages").value],
});
const choose = (value) => {
  const { text, pages } = JSON.parse(value);
  model = JSON.parse(value).model;
  $("subject").value = text;
  $("pages").value = PAGES.includes(pages) ? PAGES.indexOf(pages) : PAGES.length - 1;
  stop = Number($("pages").value);
  showPages();
};
let saved = "";
let saving = null;

// Enter, or leaving the line, saves it.
async function changed() {
  if (!(await askForKey())) return;
  localStorage.setItem(TYPED, choice());
  save();
}

$("subject").addEventListener("change", changed);
$("pages").addEventListener("input", slide);
$("pages").addEventListener("change", changed); // when it is let go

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
      await save();
      if (localStorage.getItem(TYPED) !== null) throw new Error("This is not saved. Try again.");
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

// What it came to, on the page and in place of the clock.
function show(text, link) {
  for (const place of ["clock", "status"]) {
    $(place).replaceChildren(Object.assign(document.createElement(link ? "a" : "span"),
      { textContent: text, ...(link && { href: link, target: "_blank", rel: "noopener" }) }));
  }
}

// The lamp is green while a PDF is being made. Now and then it dims a little for a moment, but it never goes out.
let flickering;
function light(on) {
  clearTimeout(flickering);
  $("generate").style.setProperty("--light", on ? 1 : 0);
  $("generate").title = on ? "Making the PDF. Press to see the time left" : "Make today's PDF now";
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
  light(true);
  generating = makeToday()
    .catch((error) => show(error instanceof TypeError ? "Check your connection." : error.message))
    .finally(() => { generating = null; light(false); });
}

// The first press starts it. While the lamp is on, a press shows the time left.
$("generate").addEventListener("click", async () => {
  if (generating) return $("clock-dialog").showModal();
  if (await askForKey()) generating || generate();
});

// The public site's own copies. There is no digest before the first run.
async function publicFile(path) {
  const response = await fetch(path, { cache: "no-store" });
  return response.ok ? response.json() : null;
}

$("photo").addEventListener("error", () => { $("photo").style.visibility = "hidden"; });

try {
  const [request, digest] = await Promise.all(["request", "digest"].map((name) => publicFile(`data/${name}.json`)));
  choose(JSON.stringify({ text: request?.text ?? "", model: request?.new_model ? "yes" : "no", pages: request?.pages }));
  $("request").hidden = false;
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
