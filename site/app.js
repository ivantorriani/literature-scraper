const REPO = "ivantorriani/literature-scraper";
const API = `https://api.github.com/repos/${REPO}`;
const KEY = "literature-scraper-key";
const JOB = "literature-scraper-job";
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
    throw new Error("GitHub refused the key. Press the button again to enter a new one.");
  }
  if (!response.ok) {
    const error = new Error(`GitHub answered with an error (${response.status}). Try again in a minute.`);
    throw Object.assign(error, { passing: response.status >= 500 });
  }
  return response;
}

// Files are read from the repo itself, because the public site updates a little later.
// They are public, so the key isn't sent and needs no permission to read them.
async function savedFile(path) {
  const response = await fetch(`${API}/contents/site/${path}?ref=main`, {
    cache: "no-store", headers: { Accept: "application/vnd.github.raw" },
  });
  if (!response.ok) throw new Error(`The job finished, but its result could not be loaded (${response.status}). Try again in a minute.`);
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
  await FINISH[job.file](job);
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

// What to do with the result of each kind of job.
const FINISH = {
  "digest.yml": downloadDigest,
  "remake.yml": downloadDigest,
  "request.yml": async () => say("Saved. The next morning's PDF will use it."),
};

async function downloadDigest() {
  const digest = await (await savedFile("data/digest.json")).json();
  const { date } = digest;
  showArticles(digest);
  const pdf = await (await savedFile(`archive/${date}.pdf`)).blob();
  const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(pdf), download: `digest-${date}.pdf` });
  link.click();
  say("Your PDF has downloaded. It will be in the Archive in a minute or two.");
}

function showArticles({ date, note, topics, chosen: kept, searched_for: terms, failed_sources: failed }) {
  $("day").textContent = `Articles for ${date}`;
  $("note").textContent = [
    note,
    terms.length && !note ? `Searched for: ${terms.join(", ")}.` : "",
    failed.length ? `Could not read: ${failed.join(", ")}.` : "",
  ].filter(Boolean).join(" ");
  // A PDF with everything in it starts with nothing ticked, so picking a few takes only a few clicks.
  const everything = topics.every((topic) => topic.articles.every((article) => kept.includes(article.id)));
  $("topics").replaceChildren(...topics.map((topic) => {
    const section = document.createElement("section");
    const heading = document.createElement("h2");
    heading.textContent = topic.title;
    section.append(heading);
    if (!topic.articles.length) section.append("Nothing new in the past week.");
    for (const article of topic.articles) section.append(articleRow(article, !everything && kept.includes(article.id)));
    return section;
  }));
  $("results").hidden = $("choose").hidden = !topics.some((topic) => topic.articles.length);
  updateCount();
}

function articleRow(article, checked) {
  const row = document.createElement("div");
  row.className = "article";
  const box = Object.assign(document.createElement("input"), { type: "checkbox", id: article.id, value: article.id, checked });
  const label = Object.assign(document.createElement("label"), { htmlFor: article.id, textContent: article.title });
  const about = document.createElement("p");
  const link = Object.assign(document.createElement("a"), { href: article.link, target: "_blank", rel: "noopener", textContent: "Open" });
  about.append(`${article.source} · ${article.date} · `, link);
  const extract = Object.assign(document.createElement("p"), { textContent: article.extract });
  const text = document.createElement("div");
  text.append(label, about, extract);
  row.append(box, text);
  return row;
}

const boxes = () => [...document.querySelectorAll(".article input")];
const chosen = () => boxes().filter((box) => box.checked).map((box) => box.value);

function updateCount() {
  const count = chosen().length;
  $("make").textContent = count ? `Make PDF with ${count} article${count === 1 ? "" : "s"}` : "Make PDF";
  $("make").disabled = !count;
  $("all").textContent = count === boxes().length ? "Untick all" : "Tick all";
}

async function whileBusy(work) {
  const controls = () => document.querySelectorAll("main button, .article input");
  controls().forEach((c) => { c.disabled = true; });
  try {
    await work();
  } catch (error) {
    say(error instanceof TypeError ? "Could not reach GitHub. Check your connection and try again." : error.message);
  } finally {
    controls().forEach((c) => { c.disabled = false; });
    updateCount();
  }
}

$("run").addEventListener("click", async () => {
  if (!(await askForKey())) return;
  const label = "Finding and writing up today's articles. This can take two hours or more. You can close this page or your computer: the PDF will be in the Archive.";
  await whileBusy(() => runJob({ file: "digest.yml", inputs: {}, label }));
});

$("request").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!(await askForKey())) return;
  await whileBusy(() => runJob({ file: "request.yml", inputs: { text: $("text").value.trim() }, label: "Saving your request." }));
});

$("results").addEventListener("change", updateCount);

$("all").addEventListener("click", () => {
  const tick = chosen().length < boxes().length;
  boxes().forEach((box) => { box.checked = tick; });
  updateCount();
});

$("results").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!(await askForKey())) return;
  const ids = chosen().join(",");
  $("status").scrollIntoView({ block: "center" }); // progress is shown at the top of the page
  await whileBusy(() => runJob({ file: "remake.yml", inputs: { ids }, label: "Making a PDF with only the articles you chose. This takes a minute or two." }));
});

// The public site's own copies: what was asked for, and the latest articles. Neither exists at first.
async function publicFile(path) {
  const response = await fetch(path, { cache: "no-store" });
  return response.ok ? response.json() : null;
}

$("photo").addEventListener("error", () => { $("photo").style.visibility = "hidden"; });

try {
  const [request, digest] = await Promise.all([publicFile("data/request.json"), publicFile("data/digest.json")]);
  if (request) $("text").value = request.text;
  if (digest) showArticles(digest);
} catch {
  say("The latest articles could not be loaded. Refresh to try again.");
}

const unfinished = JSON.parse(localStorage.getItem(JOB));
if (unfinished && FINISH[unfinished.file] && localStorage.getItem(KEY)) whileBusy(() => followJob(unfinished));
