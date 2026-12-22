const REPO = "ivantorriani/literature-scraper";
const API = `https://api.github.com/repos/${REPO}`;
const KEY = "literature-scraper-key";
const CHECK_EVERY = 5000;

const $ = (id) => document.getElementById(id);
const say = (text) => { $("status").textContent = text; };
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

// The reader's own date, as YYYY-MM-DD.
const today = () => new Date().toLocaleDateString("en-CA");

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
  if (!response.ok) throw new Error(`GitHub answered with an error (${response.status}). Try again in a minute.`);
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

// Start a job on GitHub and wait for it to finish.
async function runJob(file, inputs, label) {
  const tag = crypto.randomUUID();
  await github(`/actions/workflows/${file}/dispatches`, {
    method: "POST",
    body: JSON.stringify({ ref: "main", inputs: { ...inputs, tag } }),
  });
  const started = Date.now();
  for (;;) {
    await wait(CHECK_EVERY);
    const minutes = Math.floor((Date.now() - started) / 60000);
    say(`${label}${minutes ? ` ${minutes} min so far.` : ""}`);
    const { workflow_runs: runs } = await (await github(`/actions/workflows/${file}/runs?event=workflow_dispatch&per_page=10`)).json();
    const run = runs.find((r) => r.display_title.includes(tag));
    if (!run && minutes >= 5) throw new Error("GitHub did not start the job. Try again in a minute.");
    if (run?.status !== "completed") continue;
    if (run.conclusion !== "success") throw new Error("The job failed on GitHub. Open the repo's Actions tab to see why.");
    return;
  }
}

function showArticles({ topics, failed_sources: failed }) {
  $("topics").replaceChildren(...topics.map((topic) => {
    const section = document.createElement("section");
    const heading = document.createElement("h2");
    heading.textContent = topic.title;
    section.append(heading);
    if (!topic.articles.length) section.append("Nothing new in the past week.");
    for (const article of topic.articles) section.append(articleRow(article));
    return section;
  }));
  $("results").hidden = !topics.some((topic) => topic.articles.length);
  updateCount();
  say(failed.length ? `Could not read: ${failed.join(", ")}.` : "");
}

function articleRow(article) {
  const row = document.createElement("div");
  row.className = "article";
  const box = Object.assign(document.createElement("input"), { type: "checkbox", id: article.id, value: article.id, checked: true });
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

const chosen = () => [...document.querySelectorAll(".article input:checked")].map((box) => box.value);

function updateCount() {
  const count = chosen().length;
  $("make").textContent = `Make PDF (${count})`;
  $("make").disabled = !count;
}

async function whileBusy(work) {
  const controls = [...document.querySelectorAll("main button, .article input")];
  controls.forEach((c) => { c.disabled = true; });
  try {
    await work();
  } catch (error) {
    say(error instanceof TypeError ? "Could not reach GitHub. Check your connection and try again." : error.message);
  } finally {
    document.querySelectorAll("main button, .article input").forEach((c) => { c.disabled = false; });
    updateCount();
  }
}

$("run").addEventListener("click", async () => {
  if (!(await askForKey())) return;
  await whileBusy(async () => {
    say("Checking every source.");
    await runJob("scrape.yml", { date: today() }, "Checking every source.");
    showArticles(await (await savedFile("data/articles.json")).json());
  });
});

$("results").addEventListener("change", updateCount);

$("results").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!(await askForKey())) return;
  const ids = chosen();
  const date = today();
  await whileBusy(async () => {
    const label = `Summarizing ${ids.length} article${ids.length === 1 ? "" : "s"}. This can take up to an hour. Keep this page open to download the PDF, or find it in the Archive later.`;
    say(label);
    await runJob("digest.yml", { date, ids: ids.join(",") }, label);
    const pdf = await (await savedFile(`archive/${date}.pdf`)).blob();
    const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(pdf), download: `digest-${date}.pdf` });
    link.click();
    say("Your PDF has downloaded. It will be in the Archive in a minute or two.");
  });
});
