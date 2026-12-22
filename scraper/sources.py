"""Every source the scrape checks. To add one, add a line here.

type:   feed (RSS/Atom), page (a listing page; `links` matches its article addresses),
        arxiv (arXiv API) or hf-papers (Hugging Face Daily Papers)
filter: True keeps only articles that mention the Topic, for sources that cover many subjects
trust:  adds to the ranking; 1 = company or well-known site, 0 = anyone can post
"""

TOPICS = [
    ("computer-vision", "Computer vision"),
    ("company-research", "Latest company research"),
]


def _source(topic, name, type, url, trust=1, **more):
    return {"topic": topic, "name": name, "type": type, "url": url, "trust": trust, **more}


CV, CO = "computer-vision", "company-research"
SOURCES = [
    _source(CV, "arXiv", "arxiv", "https://export.arxiv.org/api/query?search_query=cat:cs.CV"
            "&sortBy=submittedDate&sortOrder=descending&max_results=100", trust=0.5),
    _source(CV, "Hugging Face Daily Papers", "hf-papers",
            "https://huggingface.co/api/daily_papers?limit=100", trust=0.5, filter=True),
    _source(CV, "Roboflow", "feed", "https://blog.roboflow.com/rss/"),
    _source(CV, "LearnOpenCV", "feed", "https://learnopencv.com/feed/"),
    _source(CV, "PyImageSearch", "feed", "https://pyimagesearch.com/feed/"),
    _source(CV, "Ultralytics", "page", "https://www.ultralytics.com/blog", links=r"/blog/[^/]{6,}$"),
    _source(CV, "BAIR", "feed", "https://bair.berkeley.edu/blog/feed.xml", filter=True),
    _source(CV, "Towards Data Science", "feed", "https://towardsdatascience.com/feed", trust=0.5, filter=True),
    _source(CV, "Medium", "feed", "https://medium.com/feed/tag/computer-vision", trust=0, filter=True),
    _source(CV, "dev.to", "feed", "https://dev.to/feed/tag/computervision", trust=0, filter=True),
    _source(CO, "OpenAI", "feed", "https://openai.com/news/rss.xml"),
    _source(CO, "OpenAI Developers", "feed", "https://developers.openai.com/rss.xml"),
    _source(CO, "Anthropic Research", "page", "https://www.anthropic.com/research", links=r"/research/[^/]{6,}$"),
    _source(CO, "Anthropic Engineering", "page", "https://www.anthropic.com/engineering",
            links=r"/(research|engineering)/[^/]{6,}$"),
    _source(CO, "Google DeepMind", "feed", "https://deepmind.google/blog/rss.xml"),
    _source(CO, "Google Research", "feed", "https://research.google/blog/rss/"),
    _source(CO, "Meta AI", "page", "https://ai.meta.com/blog/", links=r"/blog/[^/]{6,}$"),
    _source(CO, "Apple Machine Learning", "feed", "https://machinelearning.apple.com/rss.xml"),
    _source(CO, "Microsoft Research", "feed", "https://www.microsoft.com/en-us/research/feed/"),
    _source(CO, "Hugging Face", "feed", "https://huggingface.co/blog/feed.xml"),
    _source(CO, "NVIDIA", "feed", "https://developer.nvidia.com/blog/feed/"),
    _source(CO, "Ai2", "page", "https://allenai.org/blog", links=r"/blog/[^/]{6,}$"),
]
