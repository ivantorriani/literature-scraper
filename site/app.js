const REPO = "ivantorriani/literature-scraper";
const API = `https://api.github.com/repos/${REPO}`;
const KEY = "literature-scraper-key";
const JOB = "literature-scraper-job";
const CHECK_EVERY = 5000;
const MOST = 20; // topics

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
    throw new Error("GitHub refused the key. Press the button again to enter a new one.");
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

// Start a job on GitHub, then follow it to the end.
// The job is remembered in this browser, so a reloaded or reopened page can pick it up again.
async function runJob(job) {
  job = { ...job, tag: crypto.randomUUID(), started: Date.now() };
  await github(`/actions/workflows/${job.file}/dispatches`, {
    method: "POST",
    body: JSON.stringify({ ref: "main", inputs: { ...job.inputs, tag: job.tag } }),
  });
  localStorage.setItem(JOB, JSON.stringify(job));
  await followJob(job);
}

async function followJob(job) {
  const finished = await jobEnd(job);
  localStorage.removeItem(JOB);
  if (finished === "cancelled") throw new Error("The job was stopped on GitHub before it finished.");
  if (finished !== "success") throw new Error("The job failed on GitHub. Open the repo's Actions tab to see why.");
  saved = job.inputs.topics;
  say("Saved. The next morning's PDF will be about these topics.");
}

// Losing the connection, as when the computer sleeps, doesn't stop the job, so keep checking until it's back.
async function jobEnd(job) {
  let answered = Date.now();
  for (;;) {
    const minutes = Math.floor((Date.now() - job.started) / 60000);
    const offline = Date.now() - answered > 4 * CHECK_EVERY;
    say(`${job.label}${minutes ? ` ${minutes} min so far.` : ""}${offline ? " No connection right now, but the job is still running on GitHub." : ""}`);
    await wait(CHECK_EVERY);
    let runs;
    try {
      const answer = await github(`/actions/workflows/${job.file}/runs?event=workflow_dispatch&per_page=30`);
      runs = (await answer.json()).workflow_runs;
    } catch (error) {
      if (error instanceof TypeError || error.passing) continue;
      throw error;
    }
    answered = Date.now();
    const run = runs.find((r) => r.display_title.includes(job.tag));
    if (!run && Date.now() - job.started > 5 * 60000) {
      localStorage.removeItem(JOB);
      throw new Error("GitHub did not start the job. Try again in a minute.");
    }
    if (run?.status === "completed") return run.conclusion;
  }
}

// The grid of topics, one group after another.
function showTopics(groups, picked) {
  $("groups").replaceChildren(...groups.map(({ group, topics }) => {
    const section = document.createElement("fieldset");
    const name = document.createElement("legend");
    name.textContent = group;
    const grid = document.createElement("div");
    grid.className = "grid";
    grid.append(...topics.map(({ id, title }) => {
      const cell = document.createElement("label");
      const box = Object.assign(document.createElement("input"), { type: "checkbox", value: id, checked: picked.includes(id) });
      cell.append(box, title);
      return cell;
    }));
    section.append(name, grid);
    return section;
  }));
  $("request").hidden = false;
  update();
}

const boxes = () => [...document.querySelectorAll("#groups input")];
const picks = () => boxes().filter((box) => box.checked).map((box) => box.value);
let saved = "";

function update() {
  const count = picks().length;
  const changed = picks().join() !== saved;
  $("count").textContent = `${count} topic${count === 1 ? "" : "s"} picked${count === MOST ? ", the most you can have" : ""}`;
  boxes().forEach((box) => { box.disabled = count >= MOST && !box.checked; });
  $("clear").disabled = !count;
  $("save").disabled = !count || !changed;
  $("save").textContent = changed ? "Save" : "Saved";
}

async function whileBusy(work) {
  const controls = document.querySelectorAll("main button, main input");
  controls.forEach((c) => { c.disabled = true; });
  try {
    await work();
  } catch (error) {
    say(error instanceof TypeError ? "Could not reach GitHub. Check your connection and try again." : error.message);
  } finally {
    controls.forEach((c) => { c.disabled = false; });
    update();
  }
}

$("request").addEventListener("change", update);

$("clear").addEventListener("click", () => {
  boxes().forEach((box) => { box.checked = false; });
  update();
});

$("request").addEventListener("submit", async (event) => {
  event.preventDefault();
  const topics = picks().join();
  if (!topics || !(await askForKey())) return;
  $("status").scrollIntoView({ block: "center" }); // progress is shown at the top of the page
  await whileBusy(() => runJob({ file: "request.yml", inputs: { topics }, label: "Saving your topics." }));
});

// The public site's own copies. There is no digest before the first run.
async function publicFile(path) {
  const response = await fetch(path, { cache: "no-store" });
  return response.ok ? response.json() : null;
}

$("photo").addEventListener("error", () => { $("photo").style.visibility = "hidden"; });

const unfinished = JSON.parse(localStorage.getItem(JOB));
const resuming = unfinished?.inputs.topics && localStorage.getItem(KEY);

try {
  const [groups, request, digest] = await Promise.all(["topics", "request", "digest"].map((name) => publicFile(`data/${name}.json`)));
  showTopics(groups, resuming ? unfinished.inputs.topics.split(",") : request.topics);
  saved = boxes().map((box) => box.value).filter((id) => request.topics.includes(id)).join(); // in the grid's order
  update();
  if (digest?.failed_sources.length) $("note").textContent = `Could not read: ${digest.failed_sources.join(", ")}.`;
} catch {
  say("The topics could not be loaded. Refresh to try again.");
}

if (resuming) whileBusy(() => followJob(unfinished));
