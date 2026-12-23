"""Every source the scrape checks. To add one, add a line here.

type:   feed (RSS/Atom), page (a listing page; `links` matches its article addresses),
        arxiv (arXiv API) or hf-papers (Hugging Face Daily Papers)
filter: True keeps only articles that mention the Topic, for sources that cover many subjects
topic:  OTHER sources are only checked when the reader has asked for something
trust:  adds to the ranking; 1 = company or well-known site, 0 = anyone can post
"""

TOPICS = [
    ("computer-vision", "Computer vision"),
    ("company-research", "Latest company research"),
]


def _source(topic, name, type, url, trust=1, **more):
    return {"topic": topic, "name": name, "type": type, "url": url, "trust": trust, **more}


CV, CO, OTHER = "computer-vision", "company-research", "other"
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
    _source(OTHER, "Claude", "page", "https://claude.com/blog", links=r"/blog/[^/]{6,}$"),
    _source(OTHER, "Cursor", "page", "https://cursor.com/blog", links=r"/blog/[^/]{6,}$"),
    _source(OTHER, "Cognition", "page", "https://cognition.ai/blog", links=r"/blog/[^/]{6,}$"),
    _source(OTHER, "GitHub", "feed", "https://github.blog/feed/"),
    _source(OTHER, "Simon Willison", "feed", "https://simonwillison.net/atom/everything/"),
    _source(OTHER, "Armin Ronacher", "feed", "https://lucumr.pocoo.org/feed.atom"),
    _source(OTHER, "Addy Osmani", "feed", "https://addyosmani.com/rss.xml"),
    _source(OTHER, "Hamel Husain", "feed", "https://hamel.dev/index.xml"),
    _source(OTHER, "Pragmatic Engineer", "feed", "https://newsletter.pragmaticengineer.com/feed"),
    _source(OTHER, "Sebastian Raschka", "feed", "https://magazine.sebastianraschka.com/feed"),
    _source(OTHER, "Interconnects", "feed", "https://www.interconnects.ai/feed"),
    _source(OTHER, "Latent Space", "feed", "https://www.latent.space/feed"),
    _source(OTHER, "Eugene Yan", "feed", "https://eugeneyan.com/rss/"),
    _source(OTHER, "Lil'Log", "feed", "https://lilianweng.github.io/index.xml"),
    _source(OTHER, "Medium: AI agents", "feed", "https://medium.com/feed/tag/ai-agents", trust=0),
    _source(OTHER, "Hacker News", "feed", "https://hnrss.org/best", trust=0),
]
