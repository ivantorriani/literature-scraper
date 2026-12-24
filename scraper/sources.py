"""The topics the reader can pick, and the sources each one is gathered from.

They are broad on purpose, so that every one of them has something new every day.
A topic has a title, the words that show an article is about it, an arXiv search if there is one, its own sources,
and general sources, which cover many subjects, so only their articles with the topic's words are used.

trust adds to the ranking: 2 = the biggest AI companies, 1 = company or well-known site, 0 = anyone can post.
"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote


def feed(name, url, trust=1):
    return {"name": name, "type": "feed", "url": url, "trust": trust}


def page(name, url, links, trust=1):
    """A site without a feed: a listing page, where `links` matches the addresses of its articles."""
    return {"name": name, "type": "page", "url": url, "trust": trust, "links": links}


def arxiv(query):
    return {"name": "arXiv", "type": "arxiv", "trust": 0.5, "url":
            f"https://export.arxiv.org/api/query?search_query={quote(query)}"
            "&sortBy=submittedDate&sortOrder=descending&max_results=100"}


def daily(path):
    return feed("ScienceDaily", f"https://www.sciencedaily.com/rss/{path}.xml", 0.7)


def phys(path):
    return feed("Phys.org", f"https://phys.org/rss-feed/{path}/", 0.7)


def techxplore(path):
    return feed("Tech Xplore", f"https://techxplore.com/rss-feed/{path}-news/", 0.7)


def spectrum(path):
    return feed("IEEE Spectrum", f"https://spectrum.ieee.org/feeds/topic/{path}.rss")


def devto(tag):
    return feed("dev.to", f"https://dev.to/feed/tag/{tag}", 0)


def _topics(rows):
    return {re.sub(r"\W+", "-", title.lower()): {
        "title": title, "words": words, "own": ([arxiv(search)] if search else []) + own, "general": general,
    } for title, words, search, own, general in rows}


# Sources that cover many subjects.
QUANTA = feed("Quanta", "https://www.quantamagazine.org/feed/")
ARS = feed("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index")
SPECTRUM = feed("IEEE Spectrum", "https://spectrum.ieee.org/feeds/feed.rss")
MIT = feed("MIT News", "https://news.mit.edu/rss/feed")
REVIEW = feed("MIT Technology Review", "https://www.technologyreview.com/feed/")
WIRED = feed("Wired", "https://www.wired.com/feed/category/science/latest/rss")
NEW_ATLAS = feed("New Atlas", "https://newatlas.com/index.rss", 0.7)
LIVE_SCIENCE = feed("Live Science", "https://www.livescience.com/feeds/all", 0.7)
SMITHSONIAN = feed("Smithsonian", "https://www.smithsonianmag.com/rss/latest_articles/")
PAPERS = {"name": "Hugging Face Daily Papers", "type": "hf-papers", "trust": 0.5,
          "url": "https://huggingface.co/api/daily_papers?limit=100"}

TOPICS = _topics([
    ("Artificial intelligence",
     "ai|artificial intelligence|machine learning|language model|llm|gpt|chatgpt|claude|gemini|llama|"
     "qwen|neural network|deep learning|agent|agentic|chatbot|transformer|openai|anthropic",
     "cat:cs.CL OR cat:cs.AI OR cat:cs.LG", [
         feed("TechCrunch", "https://techcrunch.com/category/artificial-intelligence/feed/"),
         feed("The Verge", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"),
         techxplore("machine-learning-ai"), daily("computers_math/artificial_intelligence"),
         feed("BAIR", "https://bair.berkeley.edu/blog/feed.xml"),
         feed("Simon Willison", "https://simonwillison.net/atom/everything/"),
         feed("Ahead of AI", "https://magazine.sebastianraschka.com/feed"),
         feed("Interconnects", "https://www.interconnects.ai/feed"),
         feed("Latent Space", "https://www.latent.space/feed"),
         feed("Lil'Log", "https://lilianweng.github.io/index.xml"),
         feed("Import AI", "https://importai.substack.com/feed"), PAPERS,
         feed("Alignment Forum", "https://www.alignmentforum.org/feed.xml", 0.7),
         feed("METR", "https://metr.org/feed.xml"),
         feed("Tech Policy Press", "https://www.techpolicy.press/rss/feed.xml"),
         feed("MarkTechPost", "https://www.marktechpost.com/feed/", 0.3),
         feed("Towards Data Science", "https://towardsdatascience.com/feed", 0.5),
     ], [
         REVIEW, ARS, WIRED, QUANTA, MIT, SPECTRUM, feed("Hacker News", "https://hnrss.org/best", 0),
     ]),
    ("Agentic AI workflows",
     r"claude code|codex|cursor|copilot|(?:coding|ai|persistent|parallel|background) agent|ai coding|vibe coding|"
     r"agent (?:team|skill|swarm|workflow|orchestration|harness\w*)|agentic|subagent|sub-agent|multi-agent|mcp|"
     r"claude\.md|context engineering|harness engineering|worktree|software factor\w+",
     'cat:cs.SE AND (abs:"coding agent" OR abs:"coding agents" OR abs:"agentic coding" OR abs:"Claude Code")', [
         feed("Claude Developers", "https://claude.dev/rss.xml", 2),
         feed("Simon Willison", "https://simonwillison.net/tags/coding-agents.atom"),
         feed("Addy Osmani", "https://addyo.substack.com/feed"),
         feed("Geoffrey Huntley", "https://ghuntley.com/rss/"),
         feed("Elite AI Assisted Coding", "https://eliteaiassistedcoding.substack.com/feed"),
         feed("Cobus Greyling", "https://cobusgreyling.substack.com/feed", 0.5),
         page("HumanLayer", "https://www.humanlayer.dev/blog", r"/blog/(?!tags)[^/]{6,}$"),
         page("Warp", "https://www.warp.dev/blog", r"/blog/[^/]{6,}$", 0.7),
         page("LangChain", "https://www.langchain.com/blog", r"langchain\.com/blog/[^/]{6,}$", 0.7),
         devto("claudecode"), devto("agenticcoding"),
     ], [
         feed("GitHub", "https://github.blog/ai-and-ml/feed/"),
         feed("The New Stack", "https://thenewstack.io/category/ai/feed/", 0.7),
         feed("Latent Space", "https://www.latent.space/feed"),
         feed("Pragmatic Engineer", "https://newsletter.pragmaticengineer.com/feed"),
         feed("Martin Fowler", "https://martinfowler.com/feed.atom"),
         feed("Armin Ronacher", "https://lucumr.pocoo.org/feed.atom"),
         feed("Hamel Husain", "https://hamel.dev/index.xml"),
         feed("Philipp Schmid", "https://www.philschmid.de/rss"),
         feed("Code with Andrea", "https://codewithandrea.com/rss.xml"),
         feed("Turing Post", "https://www.turingpost.com/feed", 0.7),
         feed("O'Reilly Radar", "https://www.oreilly.com/radar/feed/index.xml"),
         feed("Builder.io", "https://www.builder.io/blog/feed/xml", 0.7),
         feed("JetBrains", "https://blog.jetbrains.com/ai/feed/"), feed("InfoQ", "https://feed.infoq.com/", 0.8),
         feed("Hacker News", "https://hnrss.org/best", 0),
     ]),
    ("Computer vision",
     "computer vision|vision|visual|image|video|pixel|segmentation|object detection|detector|3d|"
     "gaussian splatting|nerf|depth estimation|camera|opencv|yolo|ocr|pose estimation",
     "cat:cs.CV", [
         feed("Roboflow", "https://blog.roboflow.com/rss/"), feed("LearnOpenCV", "https://learnopencv.com/feed/"),
         feed("PyImageSearch", "https://pyimagesearch.com/feed/"),
         page("Ultralytics", "https://www.ultralytics.com/blog", r"/blog/[^/]{6,}$"), devto("computervision"),
     ], [
         PAPERS, feed("BAIR", "https://bair.berkeley.edu/blog/feed.xml"),
         feed("Google Research", "https://research.google/blog/rss/"),
         feed("Microsoft Research", "https://www.microsoft.com/en-us/research/feed/"),
         feed("NVIDIA", "https://developer.nvidia.com/blog/feed/"), techxplore("machine-learning-ai"), MIT, SPECTRUM,
         feed("Towards Data Science", "https://towardsdatascience.com/feed", 0.5),
         feed("MarkTechPost", "https://www.marktechpost.com/feed/", 0.3),
     ]),
    ("Latest company research",
     r"research|paper|study|model|benchmark|evaluat\w+|training|reasoning|safety|alignment|"
     r"interpretability|dataset|algorithm|agents?|learning|science|discover\w*",
     None, [
         feed("OpenAI", "https://openai.com/news/rss.xml", 2),
         feed("OpenAI Developers", "https://developers.openai.com/rss.xml"),
         page("Anthropic Research", "https://www.anthropic.com/research", r"/research/[^/]{6,}$", 2),
         page("Anthropic Engineering", "https://www.anthropic.com/engineering", r"/(research|engineering)/[^/]{6,}$", 2),
         feed("Google DeepMind", "https://deepmind.google/blog/rss.xml", 2),
         feed("Google Research", "https://research.google/blog/rss/"),
         page("Meta AI", "https://ai.meta.com/blog/", r"/blog/[^/]{6,}$", 2),
         feed("Apple Machine Learning", "https://machinelearning.apple.com/rss.xml"),
         feed("Microsoft Research", "https://www.microsoft.com/en-us/research/feed/"),
         feed("Hugging Face", "https://huggingface.co/blog/feed.xml"),
         feed("NVIDIA", "https://developer.nvidia.com/blog/feed/"),
         page("Ai2", "https://allenai.org/blog", r"/blog/[^/]{6,}$"),
         page("Mistral AI", "https://mistral.ai/news", r"/news/[^/]{4,}$"),
     ], []),
    ("Software",
     "software|programming|developer|code|coding|open source|linux|python|javascript|typescript|rust|"
     "java|database|sql|cloud|kubernetes|api|framework|compiler|github|browser|web",
     "cat:cs.SE", [
         feed("InfoQ", "https://feed.infoq.com/", 0.8), feed("The New Stack", "https://thenewstack.io/feed/", 0.7),
         feed("GitHub", "https://github.blog/feed/"), feed("Cloudflare", "https://blog.cloudflare.com/rss/"),
         feed("Pragmatic Engineer", "https://newsletter.pragmaticengineer.com/feed"),
         feed("Stack Overflow", "https://stackoverflow.blog/feed/"),
         feed("Martin Fowler", "https://martinfowler.com/feed.atom"),
         feed("Phoronix", "https://www.phoronix.com/rss.php", 0.7),
         feed("It's FOSS", "https://itsfoss.com/rss/", 0.8),
         feed("The Register", "https://www.theregister.com/software/headlines.atom"),
     ], [
         ARS, feed("Hacker News", "https://hnrss.org/best", 0), feed("Lobsters", "https://lobste.rs/rss", 0.3),
     ]),
    ("Cybersecurity",
     r"security|hack\w*|breach\w*|malware|ransomware|vulnerabilit\w+|exploit\w*|phishing|encryption|"
     r"privacy|cyber\w*|zero-day|spyware",
     "cat:cs.CR", [
         feed("Krebs on Security", "https://krebsonsecurity.com/feed/"),
         feed("Schneier", "https://www.schneier.com/feed/atom/"),
         feed("BleepingComputer", "https://www.bleepingcomputer.com/feed/"),
         feed("Wired Security", "https://www.wired.com/feed/category/security/latest/rss"),
         feed("Google Project Zero", "https://googleprojectzero.blogspot.com/feeds/posts/default"),
         feed("Trail of Bits", "https://blog.trailofbits.com/feed/"),
         feed("Dark Reading", "https://www.darkreading.com/rss.xml"),
         feed("The Hacker News", "https://feeds.feedburner.com/TheHackersNews"),
         feed("The Record", "https://therecord.media/feed"),
         feed("The Register", "https://www.theregister.com/security/headlines.atom"),
         feed("EFF", "https://www.eff.org/rss/updates.xml"),
     ], [
         ARS, feed("Hacker News", "https://hnrss.org/best", 0), techxplore("security"),
     ]),
    ("Robotics",
     r"robot\w*|humanoid|drone|autonomous vehicle|self-driving|robotaxi|manipulation|exoskeleton",
     "cat:cs.RO", [
         spectrum("robotics"), techxplore("robotics"), daily("matter_energy/robotics"),
         feed("Robohub", "https://robohub.org/feed/"), feed("Robotiq", "https://blog.robotiq.com/rss.xml", 0.6),
     ], [
         NEW_ATLAS, ARS, REVIEW, MIT, SPECTRUM, feed("TechCrunch", "https://techcrunch.com/feed/"),
         feed("Interesting Engineering", "https://interestingengineering.com/feed", 0.5),
     ]),
    ("Gadgets and chips",
     r"phone|iphone|android|laptop|tablet|headset|smartwatch|wearable|chip\w*|processor|gpu|cpu|"
     "semiconductor|nvidia|intel|amd|tsmc|gadget|device|camera|console",
     None, [
         feed("Tom's Hardware", "https://www.tomshardware.com/feeds/all"),
         feed("The Verge", "https://www.theverge.com/rss/index.xml", 0.8),
         feed("Engadget", "https://www.engadget.com/rss.xml", 0.7),
         feed("CNX Software", "https://www.cnx-software.com/feed/"),
         feed("SemiEngineering", "https://semiengineering.com/feed/"), spectrum("semiconductors"),
         feed("Hackaday", "https://hackaday.com/blog/feed/", 0.7),
     ], [
         ARS, WIRED, NEW_ATLAS, feed("BBC", "https://feeds.bbci.co.uk/news/technology/rss.xml"), SPECTRUM,
     ]),
    ("Startups and business",
     r"startup|founder|funding|venture|acqui\w+|ipo|compan\w+|ceo|business|valuation|investor|revenue|"
     r"retail\w*|layoff",
     None, [
         feed("TechCrunch", "https://techcrunch.com/category/startups/feed/"),
         feed("TechCrunch", "https://techcrunch.com/category/venture/feed/"),
         feed("BBC", "https://feeds.bbci.co.uk/news/business/rss.xml"),
         feed("Lenny's Newsletter", "https://www.lennysnewsletter.com/feed"),
         feed("Stratechery", "https://stratechery.com/feed/"),
     ], [
         feed("TechCrunch", "https://techcrunch.com/feed/"),
         feed("The Guardian", "https://www.theguardian.com/business/rss"),
         feed("Rest of World", "https://restofworld.org/feed/latest"),
         feed("Hacker News", "https://hnrss.org/best", 0),
     ]),
    ("Economy and markets",
     r"econom\w+|inflation|market|stock|bond|interest rate|tariff|trade|bank\w*|fed|jobs|unemployment|"
     r"gdp|recession|price|tax\w*|wage|housing|debt",
     "cat:econ.GN OR cat:q-fin.GN", [
         feed("CNBC", "https://www.cnbc.com/id/20910258/device/rss/rss.html"),
         feed("CNBC", "https://www.cnbc.com/id/15839069/device/rss/rss.html"),
         feed("Liberty Street Economics", "https://libertystreeteconomics.newyorkfed.org/feed/"),
         feed("Econbrowser", "https://econbrowser.com/feed"),
         feed("Marginal Revolution", "https://marginalrevolution.com/feed"),
         feed("A Wealth of Common Sense", "https://awealthofcommonsense.com/feed/"),
         feed("Noahpinion", "https://www.noahpinion.blog/feed"),
     ], [
         feed("BBC", "https://feeds.bbci.co.uk/news/business/rss.xml"),
         feed("The Guardian", "https://www.theguardian.com/business/rss"), phys("science-news/economics-business"),
     ]),
    ("Politics and law",
     r"politic\w*|election|congress|senate|president|parliament|supreme court|court|law\w*|policy|"
     r"government|vote\w*|minister|democrat\w*|republican",
     None, [
         feed("BBC", "https://feeds.bbci.co.uk/news/politics/rss.xml"),
         feed("The Guardian", "https://www.theguardian.com/us-news/us-politics/rss"),
         feed("SCOTUSblog", "https://www.scotusblog.com/feed/"),
         feed("Lawfare", "https://www.lawfaremedia.org/feeds/articles"),
         feed("Just Security", "https://www.justsecurity.org/feed/"),
         feed("ProPublica", "https://www.propublica.org/feeds/propublica/main"),
     ], [
         phys("science-news/political-science"), feed("Techdirt", "https://www.techdirt.com/feed/", 0.7),
     ]),
    ("World news",
     "war|peace|military|minister|president|government|election|border|treaty|sanction|protest|troops|"
     r"diplomat\w*|nuclear|crisis|refugee",
     None, [
         feed("BBC", "https://feeds.bbci.co.uk/news/world/rss.xml"),
         feed("The Guardian", "https://www.theguardian.com/world/rss"),
         feed("Foreign Policy", "https://foreignpolicy.com/feed/"),
         feed("The Diplomat", "https://thediplomat.com/feed/"),
         feed("War on the Rocks", "https://warontherocks.com/feed/"),
         feed("Rest of World", "https://restofworld.org/feed/latest"),
     ], []),
    ("Climate and weather",
     r"climate|weather|global warming|hurricane|typhoon|tornado|flood\w*|drought|wildfire|heat wave|"
     r"heatwave|el niño|emission|carbon|glacier|sea level|rainfall|snow\w*|temperature",
     "cat:physics.ao-ph", [
         feed("Carbon Brief", "https://www.carbonbrief.org/feed/"),
         feed("Inside Climate News", "https://insideclimatenews.org/feed/"),
         feed("Yale Climate Connections", "https://yaleclimateconnections.org/feed/"),
         feed("Grist", "https://grist.org/feed/"), feed("Yale Environment 360", "https://e360.yale.edu/feed.xml"),
         daily("earth_climate/climate"), daily("earth_climate/severe_weather"),
         feed("RealClimate", "https://www.realclimate.org/index.php/feed/"),
     ], [
         feed("The Guardian", "https://www.theguardian.com/environment/rss"),
         feed("BBC", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"), phys("earth-news"),
         feed("Eos", "https://eos.org/feed"), LIVE_SCIENCE,
     ]),
    ("Energy and electric cars",
     r"energy|solar (?:power|panel|cell|farm|project|plant)|wind (?:power|farm|turbine)|batter\w+|"
     r"nuclear|fusion|electric\w*|ev|tesla|grid|power plant|hydrogen|oil|gas|charging",
     None, [
         feed("Electrek", "https://electrek.co/feed/"), feed("Canary Media", "https://www.canarymedia.com/rss.rss"),
         feed("CleanTechnica", "https://cleantechnica.com/feed/", 0.5),
         feed("pv magazine", "https://www.pv-magazine.com/feed/"),
         feed("World Nuclear News", "https://www.world-nuclear-news.org/rss"),
         feed("Charged", "https://chargedevs.com/feed/"),
         feed("The Guardian", "https://www.theguardian.com/environment/energy/rss"), techxplore("energy-green-tech"),
     ], [
         NEW_ATLAS, REVIEW, ARS, SPECTRUM, MIT,
     ]),
    ("Space",
     r"space\w*|nasa|esa|spacex|rocket|satellite|planet\w*|exoplanet|moon|lunar|mars|asteroid|comet|"
     r"star|galax\w+|black hole|telescope|astronaut|astronom\w+|orbit\w*|cosmic|universe",
     "cat:astro-ph.EP OR cat:astro-ph.GA OR cat:astro-ph.HE", [
         feed("Space.com", "https://www.space.com/feeds/all", 0.7),
         feed("Universe Today", "https://www.universetoday.com/feed/"),
         feed("SpaceNews", "https://spacenews.com/feed/"),
         feed("Spaceflight Now", "https://spaceflightnow.com/feed/"),
         feed("ESA", "https://www.esa.int/rssfeed/Our_Activities/Space_Science"),
         feed("The Planetary Society", "https://www.planetary.org/rss/articles"), phys("space-news"),
         daily("space_time"),
     ], [
         ARS, QUANTA, LIVE_SCIENCE, feed("BBC", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
         WIRED,
     ]),
    ("Physics and math",
     r"physic\w*|quantum|particle|photon\w*|laser|superconduct\w+|gravity|collider|math\w*|theorem|"
     "proof|prime number|geometry|equation|algebra",
     "cat:quant-ph OR cat:hep-ph OR cat:math.CO", [
         feed("Physics World", "https://physicsworld.com/feed/"), phys("physics-news"),
         phys("science-news/mathematics"), daily("matter_energy/physics"),
         feed("The Quantum Insider", "https://thequantuminsider.com/feed/", 0.7),
         feed("Terence Tao", "https://terrytao.wordpress.com/feed/"),
         feed("John D. Cook", "https://www.johndcook.com/blog/feed/"),
     ], [
         QUANTA, MIT, ARS, LIVE_SCIENCE, feed("Big Think", "https://bigthink.com/feed/all", 0.7),
     ]),
    ("Animals and nature",
     r"animal|species|wildlife|bird|fish\w*|insect|mammal|whale|shark|dog|cat|plant|forest|ocean|"
     r"ecosystem|evolution\w*|gene\w*|dna|biolog\w+|dinosaur|fossil|conservation",
     "cat:q-bio.PE", [
         feed("The Guardian", "https://www.theguardian.com/environment/wildlife/rss"),
         feed("Mongabay", "https://news.mongabay.com/feed/"), phys("biology-news/plants-animals"),
         phys("biology-news/ecology"), daily("plants_animals"),
     ], [
         LIVE_SCIENCE, SMITHSONIAN, QUANTA,
         feed("BBC", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"), NEW_ATLAS,
         phys("biology-news"),
     ]),
    ("Health and medicine",
     r"health\w*|medic\w+|disease|cancer|vaccine|virus|drug|patient|doctor|hospital|treatment|therapy|"
     "diabetes|heart|obesity|flu|infection|sleep|diet|clinical",
     None, [
         feed("BBC", "https://feeds.bbci.co.uk/news/health/rss.xml"),
         feed("Medical Xpress", "https://medicalxpress.com/rss-feed/"),
         feed("KFF Health News", "https://kffhealthnews.org/feed/"), daily("health_medicine"),
     ], [
         LIVE_SCIENCE, feed("Harvard Gazette", "https://news.harvard.edu/gazette/feed/"), ARS, NEW_ATLAS, MIT, WIRED,
     ]),
    ("Mind and brain",
     r"brain|mind|psycholog\w+|neuro\w+|memory|emotion\w*|anxiety|depression|cognit\w+|consciousness|"
     r"behavio\w+|mental health|personality|autism|adhd",
     "cat:q-bio.NC", [
         feed("PsyPost", "https://www.psypost.org/feed/", 0.7),
         feed("The Transmitter", "https://www.thetransmitter.org/feed/"), feed("Psyche", "https://psyche.co/feed"),
         feed("The Guardian", "https://www.theguardian.com/science/psychology/rss"), daily("mind_brain"),
         feed("Greater Good", "https://greatergood.berkeley.edu/site/rss"),
     ], [
         feed("Aeon", "https://aeon.co/feed.rss"), feed("Big Think", "https://bigthink.com/feed/all", 0.7), QUANTA,
         LIVE_SCIENCE, MIT, feed("Medical Xpress", "https://medicalxpress.com/rss-feed/"),
     ]),
    ("History and archaeology",
     r"histor\w+|ancient|archaeolog\w+|medieval|roman|egypt\w*|viking|empire|century|tomb|excavat\w+|"
     "prehistoric|neanderthal|artifact|dynasty|civili[sz]ation",
     None, [
         feed("Smithsonian", "https://www.smithsonianmag.com/rss/history/"),
         feed("Live Science", "https://www.livescience.com/feeds/tag/archaeology"),
         feed("The Guardian", "https://www.theguardian.com/science/archaeology/rss"),
         feed("HistoryExtra", "https://www.historyextra.com/feed/"),
         feed("Engelsberg Ideas", "https://engelsbergideas.com/feed/"),
         feed("Medievalists.net", "https://www.medievalists.net/feed/"),
         feed("The History Blog", "https://www.thehistoryblog.com/feed"),
         feed("Archaeology Magazine", "https://www.archaeology.org/feed/"), phys("science-news/archaeology-fossils"),
         daily("fossils_ruins"),
     ], [
         feed("Atlas Obscura", "https://www.atlasobscura.com/feeds/latest"),
         feed("Open Culture", "https://www.openculture.com/feed"),
         feed("JSTOR Daily", "https://daily.jstor.org/feed/"), feed("Aeon", "https://aeon.co/feed.rss"),
     ]),
    ("Movies, music and games",
     r"film\w*|movie|tv|television|series|music\w*|album|song|band|concert|game|gaming|playstation|"
     "xbox|nintendo|actor|director|netflix",
     None, [
         feed("The Guardian", "https://www.theguardian.com/culture/rss"),
         feed("BBC", "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml"),
         feed("Variety", "https://variety.com/feed/"), feed("IndieWire", "https://www.indiewire.com/feed/"),
         feed("Pitchfork", "https://pitchfork.com/feed/feed-album-reviews/rss"),
         feed("Stereogum", "https://www.stereogum.com/feed/", 0.6),
         feed("Consequence", "https://consequence.net/feed/", 0.7),
         feed("Polygon", "https://www.polygon.com/rss/index.xml"),
         feed("Eurogamer", "https://www.eurogamer.net/feed"),
         feed("Rock Paper Shotgun", "https://www.rockpapershotgun.com/feed"),
     ], [
         ARS, feed("Open Culture", "https://www.openculture.com/feed"),
     ]),
])

ALWAYS = "latest-company-research"  # gathered whatever the reader picks
USUAL = ["computer-vision", ALWAYS]  # until the reader picks some


def write_grid(path):
    """Save the topics for the website's grid."""
    grid = [{"id": name, "title": topic["title"], "always": name == ALWAYS} for name, topic in TOPICS.items()]
    Path(path).write_text(json.dumps(grid, indent=1) + "\n")


if __name__ == "__main__":  # python -m scraper.sources site/data/topics.json
    write_grid(sys.argv[1])
