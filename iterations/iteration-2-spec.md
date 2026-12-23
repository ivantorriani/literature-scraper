# Spec: Literature Scraper, iteration 2

Iteration 3 replaced the text box described here with a grid of topics. See iteration-3.txt.

Status: built and running. Items marked **(assumed)** were not discussed and are Claude's choice.

## Problem Statement

The Digest is full of jargon and jumps straight into specifics. It does not say why a problem matters or what was missing before. I also have to start each scrape myself and wait for it, and I cannot say what I am interested in today.

## Solution

Every morning a Digest is already waiting. Each article starts with background and context, then the main idea in plain words, then the specifics. The night before, I can type what I want and get articles that match. City photographs in black and white sit on the website and between the articles.

## User Stories

### Reading a write-up
1. As the reader, I want each write-up to open with background and context, so that I know why the problem matters.
2. As the reader, I want to know why the authors are solving it, so that I understand their reason.
3. As the reader, I want to know what was missing before, so that I can see the gap being filled.
4. As the reader, I want the justification for the work, so that I can judge whether it is worth it.
5. As a reader with no computer science background, I want the main idea in plain words first, so that I can follow the specifics.
6. As the reader, I want the specifics after that, so that I still get the substance.
7. As the reader, I want jargon explained or left out, so that I am not lost.
8. As the reader, I want each write-up to stay within 2 pages, so that it stays readable.
9. As the reader, I want nothing made up, so that I can trust the background as much as the summary.

### The morning Digest
10. As the reader, I want the run to start by itself, so that I never have to click and wait.
11. As the reader, I want the Digest ready by 7 a.m. Pacific, so that I can read it in the morning.
12. As the reader, I want all the day's articles summarized without picking first, so that nothing waits on me.
13. As the reader, I want a dropdown next to each PDF in the Archive where I untick articles and shorten that PDF, so that I keep only what I want to read.
14. As the reader, I want the Digest saved to the Archive, so that I can come back to it.
15. As the reader, I want no Run button on the website, so that I can't start a run by accident. A missed morning can be recovered from GitHub's Actions page.

### Saying what I want
16. As the reader, I want a text box where I describe my interests in my own words, so that I can guide the day's articles.
17. As the reader, I want my request saved, so that it is used every morning until I change it.
18. As the reader, I want to change it the night before, so that tomorrow's Digest follows it.
19. As the reader, I want to see the saved request, so that I know what tomorrow will search for.
20. As the reader, I want a request to give one list of up to 10 matching articles from the listed sources, so that I get only what I asked for.
21. As the reader, I want an empty box to give the usual two Topics, so that typing is optional.

### Photographs
22. As the reader, I want a black and white city photograph in the middle of the website with the buttons just above it, so that the page looks good.
23. As the reader, I want a new photograph on the website every day.
24. As the reader, I want a page before each article with its title and a centered photograph, so that articles are clearly separated.
25. As the reader, I want new photographs in each day's Digest, so that it feels fresh.

## Implementation Decisions

- **No APIs that charge or run AI for us.** All models run inside our own jobs. Free public lookups are fine.
- **Summaries in two passes:** the current paper and blog models write the accurate summary, then a small open chat model (Qwen) rewrites it in the order background and context, plain main idea, specifics.
- **Background and context:** drawn first from the article itself. The paper model already has a research context field, which is currently cut off; keep it. A retrieval step adds related public sources, such as the authors' own announcement and cited work. If nothing supports a point, leave it out. Sentences with numbers that the notes don't contain are dropped.
- **Copyright:** text fetched for context is used and discarded, never stored, as with articles today.
- **Schedule:** one daily run that starts at 3:17 a.m. Pacific, following daylight saving, with a second start at 4:47 that only does the work if the first never came. It scrapes, summarizes everything and builds the Digest. This replaces the earlier "no schedule" decision.
- **Shortening:** the browser cuts the unticked articles' pages out of the PDF and downloads the result. Nothing is generated again, no job runs, and the PDF in the Archive stays whole. The Archive's index holds the page each article starts on.
- **Archive list:** each article shows its title, one sentence about it (the first of its main idea), and on the right a small picture from the article itself if it has one. Only a thumbnail of up to 320 px is kept. Logos, banners and portraits of authors are skipped.
- **Saved request:** the site starts a small job that saves the request in the repo, so the browser key needs no new permission. **(assumed)** The repo is public, so the request is visible to anyone.
- **Matching a request:** a local Qwen model pulls keywords from the request, and those filter and rank the articles from all the sources listed in iteration 1, including the ones no Topic uses. arXiv is searched in every field. If nothing matches, the usual two Topics are shown with a note.
- **Photographs:** black and white city photographs from anywhere in the world, taken from Wikimedia Commons, public domain or CC0 only. **(assumed)** They are not cropped to a square. No picture repeats within a Digest.

## Testing Decisions

- Good tests check what comes out, such as the article list or the Digest, and not how the code gets there.
- **Seam (existing):** run each job from its starting command with the outside world replaced: saved source and photo responses, a fixed clock and stand-in models.
- Cases to cover: a request and an empty box, a request with few matches, write-up section order and 2-page limit, a photo page before every article, a photo source that is down (the Digest is still made), the page each article starts on, and no fetched article text saved.
- Plain language and truthfulness are judged by reading real output, not by automated tests.

## Out of Scope

- Training our own model. The rough steps are in the iteration 2 notes.
- New sources or new fixed Topics.
- Paid services.

## Further Notes

- **Biggest risk: missing 7 a.m.** Single articles have taken 4 to 35 minutes, the rewrite adds time, and only 18 run at once, so 20 articles can need two rounds. If runs are too slow, start earlier.
- Scheduled GitHub jobs often start late, which is another reason for an early start.
- A small model rewriting a summary may introduce errors. Compare rewrites with the originals before relying on them.
