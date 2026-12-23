# Spec: Literature Scraper, first version

Status: draft. Items marked **(assumed)** were not discussed and are Claude's choice.

## Problem Statement

New computer vision work and new research from AI companies is spread across dozens of blogs and paper sites. Checking them all takes too long, and there is no simple way to pick the good ones, read a proper summary of each, and keep a record by date.

## Solution

A public website with a white screen and two black buttons.

- **Run literature scrape** checks every source and shows the 10 most recent, relevant articles for each Topic: Computer vision and Latest company research. All start selected. I deselect the ones I don't want and get one Digest PDF.
- **Archive** opens a separate page listing each date with its Digest.

## User Stories

### Running a scrape

1. As the reader, I want a white screen with only two black buttons, so that there is nothing to figure out.
2. As the reader, I want one button to scrape both Topics together, so that I don't have to run each one.
3. As the reader, I want to start the scrape myself, so that it only runs when I want it.
4. As the reader, I want to paste my GitHub key once and have my browser remember it, so that the button works every time after that.
5. As the reader, I want to remove or replace the saved key, so that I can recover if it expires.
6. As the reader, I want to see that a scrape is running, so that I know to wait.
7. As the reader, I want a clear message if the scrape fails, so that I'm not left waiting.
8. As the reader, I want results to appear on the page when they are ready, so that I don't have to go to GitHub.

### Getting the right articles

9. As the reader, I want 10 articles for Computer vision and 10 for Latest company research, under separate headings, so that neither crowds out the other.
10. As the reader, I want blog posts and papers in the same list, so that I see everything new in one place.
11. As the reader, I want every source checked on every scrape, so that I get the latest material available.
12. As the reader, I want the search to go back up to a week when there are fewer than 10 new articles, so that the list isn't nearly empty on quiet days.
13. As the reader, I want to see each article's date, so that I can tell what is new.
14. As the reader, I want articles shown on earlier days left out, so that I never see the same one twice.
15. As the reader, I want the same story from two sources shown once, so that the list isn't padded.
16. As the reader, I want the most recent and relevant articles ranked first, so that the best ones are at the top.
17. As the reader, I want Latest company research to cover any field, so that it isn't limited to computer vision.
18. As the reader, I want sites without feeds, such as Anthropic, included from the start, so that major companies aren't missing.
19. As the reader, I want one broken source to be skipped and named, so that it doesn't stop the whole scrape.

### Making the Digest

20. As the reader, I want every article selected at first, so that I only have to remove what I don't want.
21. As the reader, I want to deselect articles, so that the Digest holds only what I chose.
22. As the reader, I want one PDF for all my chosen articles, so that I have a single thing to read.
23. As the reader, I want each article's title, source, date, summary and link in the Digest, so that I can open the original.
24. As the reader, I want each summary to be 1 to 2 pages, so that it has real substance.
25. As the reader, I want summaries written by specialist summarization models and not a general AI, so that they are bearable to read.
26. As the reader, I want to download the Digest, so that I can read it anywhere.

### Using the Archive

27. As the reader, I want each day's Digest saved to the Archive, so that I can come back to it.
28. As the reader, I want the Archive listed by date, newest first, so that I can find a day quickly.
29. As a visitor, I want to open the Archive without a key, so that I can read past Digests.

## Implementation Decisions

- **Hosting:** the site is static and public, on GitHub Pages. Scraping and PDF making run on GitHub Actions, because Pages cannot run them.
- **Two jobs (assumed):** a *scrape* job writes the article list. After I choose, a *digest* job summarizes only the chosen articles, builds the PDF and adds it to the Archive. This avoids summarizing articles I discard.
- **The key:** the buttons start those jobs using a GitHub key that I paste into my browser. It is stored only in that browser, never in the code or the repo. It is limited to this one repo and to running its jobs. The jobs save files with GitHub's own temporary key, so mine needs no permission to change code.
- **No schedule:** nothing runs automatically.
- **Sources:** each source is described in one list with its name, Topic, address, and type (feed, API or page). Adding a source should only mean adding to that list, except for page sources, which also need their own reader.
  - Computer vision: the computer vision blogs and tags in `iterations/iteration-1.txt`, arXiv's computer vision feed, and Hugging Face Daily Papers filtered to vision.
  - Latest company research: the company blogs in `iterations/iteration-1.txt`.
- **Choosing articles:** gather from all sources, drop anything already shown, merge duplicates, keep the last 24 hours, widen to 7 days if a Topic has fewer than 10, then rank by recency, Topic match, trusted source and community interest. If a week still gives fewer than 10, show what there is.
- **Already shown:** the repo keeps a record of shown articles so later scrapes can leave them out.
- **Summaries:** Paper-Summarizer-Qwen3-14B (trained on 110,000 research papers) for papers and Gemma 4 12B Faithful (tuned to add nothing to its source) for blog posts. Each reads the whole article and writes about a page. They replace `allenai/led-large-16384-arxiv` and `facebook/bart-large-cnn`, which invented and garbled text when tested.
- **Copyright:** the site, the repo and the job files never store the full text of other people's articles. The digest job reads the text, summarizes it, then discards it.
- **Politeness:** at most one arXiv request every 3 seconds, as its terms require. Bot checks and paywalls are not bypassed.
- **Second Digest on the same day (assumed):** it replaces the first.

## Testing Decisions

- Good tests check what comes out, such as the article list or the Digest, and not how the code gets there.
- **One seam (proposed):** run each job from its starting command with the outside world replaced: saved copies of source responses, a fixed clock, and a stand-in for the summarization models. Then check the files it produces.
- Cases to cover: more and fewer than 10 new articles, repeats from earlier days, duplicates across sources, a broken source, deselected articles left out of the Digest, and no full article text in any saved file.
- Real summary quality and length are judged by reading them, not by automated tests.
- The repo has no existing tests to follow.

## Out of Scope

- Scheduled morning runs.
- Agentic coding and other Topics, and separate buttons for each Topic.
- Individual AI writers' blogs, unless they are added to a Topic later.
- Full-article PDFs.
- Accounts, or letting visitors run scrapes.
- Semantic Scholar, OpenAlex, CVF Open Access, alphaXiv and OpenReview.

## Further Notes

- **Biggest risk:** the new models have not been tried yet, and it is unknown how long they take on GitHub's machines. The Try models job tests them on four known articles.
- A short blog post may not contain a page's worth of material. Forcing it to a page would mean repetition.
