"""Every topic the reader can pick, and the sources each one is gathered from. To add one, add a line here.

A topic has a title, the words that show an article is about it, an arXiv search if arXiv covers it, and its own sources.
A group's general sources cover many subjects, so only their articles with a topic's words are used for it.

trust adds to the ranking: 1 = company or well-known site, 0 = anyone can post.
"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote


def feed(name, url, trust=1):
    return {"name": name, "type": "feed", "url": url, "trust": trust}


def page(name, url, links):
    """A site without a feed: a listing page, where `links` matches the addresses of its articles."""
    return {"name": name, "type": "page", "url": url, "trust": 1, "links": links}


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


JOURNAL = -0.5  # dense papers, so news about the same topic goes first


def frontiers(journal):
    return feed("Frontiers", f"https://www.frontiersin.org/journals/{journal}/rss", JOURNAL)


def plos(journal):
    return feed("PLOS", f"https://journals.plos.org/{journal}/feed/atom", JOURNAL)


def spectrum(path):
    return feed("IEEE Spectrum", f"https://spectrum.ieee.org/feeds/topic/{path}.rss")


def mit(path):
    return feed("MIT News", f"https://news.mit.edu/rss/topic/{path}")


def conversation(section):
    return feed("The Conversation", f"https://theconversation.com/us/{section}/articles.atom", 0.8)


def devto(tag):
    return feed("dev.to", f"https://dev.to/feed/tag/{tag}", 0)


QUANTA = feed("Quanta", "https://www.quantamagazine.org/feed/")
ARS = feed("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index")
SPECTRUM = feed("IEEE Spectrum", "https://spectrum.ieee.org/feeds/feed.rss")
MIT = feed("MIT News", "https://news.mit.edu/rss/feed")
REVIEW = feed("MIT Technology Review", "https://www.technologyreview.com/feed/")
HARVARD = feed("Harvard Gazette", "https://news.harvard.edu/gazette/feed/")
BERKELEY = feed("Berkeley News", "https://news.berkeley.edu/feed/")
ATLAS = feed("New Atlas", "https://newatlas.com/index.rss", 0.7)
LIVE = feed("Live Science", "https://www.livescience.com/feeds/all", 0.7)
WIRED = feed("Wired", "https://www.wired.com/feed/category/science/latest/rss")
HACKER_NEWS = feed("Hacker News", "https://hnrss.org/best", 0)
PLOS_ONE = plos("plosone")
SMITHSONIAN = feed("Smithsonian", "https://www.smithsonianmag.com/rss/latest_articles/")
AEON = feed("Aeon", "https://aeon.co/feed.rss")
PSYCHE = feed("Psyche", "https://psyche.co/feed")
SCIENCE = [QUANTA, MIT, LIVE, WIRED, HARVARD, BERKELEY, ATLAS, PLOS_ONE]

# (group, its general sources, [(title, words, arXiv search or None, its own sources)])
GROUPS = [
    ("Artificial intelligence", [
        REVIEW, QUANTA, ARS, MIT, HACKER_NEWS, spectrum("artificial-intelligence"), mit("artificial-intelligence2"),
        {"name": "Hugging Face Daily Papers", "type": "hf-papers", "trust": 0.5, "url": "https://huggingface.co/api/daily_papers?limit=100"},
        feed("BAIR", "https://bair.berkeley.edu/blog/feed.xml"),
        feed("Towards Data Science", "https://towardsdatascience.com/feed", 0.5),
        feed("Simon Willison", "https://simonwillison.net/atom/everything/"),
        feed("Sebastian Raschka", "https://magazine.sebastianraschka.com/feed"),
        feed("Interconnects", "https://www.interconnects.ai/feed"),
        feed("Latent Space", "https://www.latent.space/feed"),
        feed("Lil'Log", "https://lilianweng.github.io/index.xml"),
        feed("Import AI", "https://importai.substack.com/feed"),
        feed("MarkTechPost", "https://www.marktechpost.com/feed/", 0.3),
        feed("Google Research", "https://research.google/blog/rss/"),
        feed("Microsoft Research", "https://www.microsoft.com/en-us/research/feed/"),
    ], [
        ("Computer vision",
         "computer vision|vision|visual|image|video|pixel|segmentation|object detection|detector|3d|"
         "gaussian splatting|nerf|depth estimation|camera|opencv|yolo|ocr|pose estimation",
         "cat:cs.CV", [
             feed("Roboflow", "https://blog.roboflow.com/rss/"), feed("LearnOpenCV", "https://learnopencv.com/feed/"),
             feed("PyImageSearch", "https://pyimagesearch.com/feed/"),
             page("Ultralytics", "https://www.ultralytics.com/blog", r"/blog/[^/]{6,}$"), devto("computervision"),
         ]),
        ("Latest company research",
         r"research|paper|study|model|benchmark|evaluat\w+|training|reasoning|safety|alignment|"
         r"interpretability|dataset|algorithm|agents?|learning|science|discover\w*",
         None, [
             feed("OpenAI", "https://openai.com/news/rss.xml"),
             feed("OpenAI Developers", "https://developers.openai.com/rss.xml"),
             page("Anthropic Research", "https://www.anthropic.com/research", r"/research/[^/]{6,}$"),
             page("Anthropic Engineering", "https://www.anthropic.com/engineering", r"/(research|engineering)/[^/]{6,}$"),
             feed("Google DeepMind", "https://deepmind.google/blog/rss.xml"),
             feed("Google Research", "https://research.google/blog/rss/"),
             page("Meta AI", "https://ai.meta.com/blog/", r"/blog/[^/]{6,}$"),
             feed("Apple Machine Learning", "https://machinelearning.apple.com/rss.xml"),
             feed("Microsoft Research", "https://www.microsoft.com/en-us/research/feed/"),
             feed("Hugging Face", "https://huggingface.co/blog/feed.xml"),
             feed("NVIDIA", "https://developer.nvidia.com/blog/feed/"),
             page("Ai2", "https://allenai.org/blog", r"/blog/[^/]{6,}$"),
         ]),
        ("Language models",
         "language model|llm|gpt|claude|gemini|llama|qwen|transformer|chatbot|token|prompt",
         "cat:cs.CL", [
             feed("Ahead of AI", "https://magazine.sebastianraschka.com/feed"), devto("llm"),
         ]),
        ("AI agents",
         r"agents?|agentic|tool use|multi-agent|orchestrat\w+|autonomous",
         'cat:cs.MA OR (cat:cs.AI AND abs:"agents")', [
             page("Claude", "https://claude.com/blog", r"/blog/[^/]{6,}$"), devto("agents"),
         ]),
        ("Coding with AI",
         "coding agent|code generation|copilot|cursor|claude code|codex|coding assistant|vibe coding|"
         "ai coding",
         'cat:cs.SE AND (abs:"language model" OR abs:"code generation")', [
             page("Cursor", "https://cursor.com/blog", r"/blog/[^/]{6,}$"),
             page("Cognition", "https://cognition.ai/blog", r"/blog/[^/]{6,}$"),
             feed("Addy Osmani", "https://addyosmani.com/rss.xml"),
             feed("Armin Ronacher", "https://lucumr.pocoo.org/feed.atom"),
         ]),
        ("AI safety",
         r"ai safety|alignment|misalign\w+|jailbreak|red team\w*|guardrail|harm\w*|deceptive|oversight|"
         "catastrophic",
         'abs:"AI safety" OR abs:"AI alignment" OR abs:"jailbreak"', [
             feed("Alignment Forum", "https://www.alignmentforum.org/feed.xml", 0.7),
             page("Anthropic Research", "https://www.anthropic.com/research", r"/research/[^/]{6,}$"),
         ]),
        ("How AI models think",
         r"interpretab\w+|explainab\w+|mechanistic|circuits?|probing|sparse autoencoder|features?|"
         "internals?",
         'abs:"interpretability" AND (cat:cs.LG OR cat:cs.CL OR cat:cs.AI)', [
             feed("Transformer Circuits", "https://transformer-circuits.pub/feed.xml"),
         ]),
        ("Machine learning theory",
         r"generali[sz]ation|optimi[sz]\w+|gradient|convergence|bound|neural network|deep learning|"
         r"theor\w+",
         "cat:stat.ML", [
             feed("CMU ML Blog", "https://blog.ml.cmu.edu/feed/"),
             feed("Machine Learning Mastery", "https://machinelearningmastery.com/feed/", 0.5),
         ]),
        ("Reinforcement learning",
         "reinforcement learning|reward|policy gradient|rl|rlhf|q-learning|bandit",
         'abs:"reinforcement learning"', []),
        ("Image and video generation",
         "diffusion|text-to-image|image generation|video generation|generative|midjourney|sora|"
         "stable diffusion",
         'cat:cs.CV AND (abs:"diffusion model" OR abs:"video generation")', []),
        ("Speech and audio AI",
         "speech|audio|voice|text-to-speech|transcription|speaker|sound",
         "cat:cs.SD OR cat:eess.AS", []),
        ("Recommendation and search",
         r"recommend\w+|search engine|retrieval|ranking|information retrieval|rag|embedding",
         "cat:cs.IR", [
             feed("Eugene Yan", "https://eugeneyan.com/rss/"),
         ]),
        ("AI in medicine",
         r"medical|clinical|patients?|hospital|diagnos\w+|radiolog\w+|health",
         '(cat:cs.LG OR cat:cs.CV OR cat:cs.AI) AND (abs:"clinical" OR abs:"medical")', [
             frontiers("digital-health"), plos("digitalhealth"),
         ]),
        ("AI in science",
         "scientific discovery|ai for science|protein|simulation|scientist|materials discovery|"
         "laboratory",
         'abs:"scientific discovery" OR abs:"AI for science"', [
             feed("Owl Posting", "https://www.owlposting.com/feed"),
         ]),
        ("AI policy and society",
         r"regulation|policy|law|governance|copyright|jobs|bias|ethic\w+|society|privacy",
         "cat:cs.CY", [
             conversation("technology"), feed("AI Snake Oil", "https://www.normaltech.ai/feed"),
             feed("Tech Policy Press", "https://www.techpolicy.press/rss/feed.xml"),
         ]),
        ("AI evaluation",
         r"benchmark|evaluat\w+|leaderboard|evals?|hallucination",
         'abs:"benchmark" AND cat:cs.CL', [
             feed("Hamel Husain", "https://hamel.dev/index.xml"), feed("METR", "https://metr.org/feed.xml"),
         ]),
    ]),
    ("Software", [
        HACKER_NEWS, ARS, feed("Lobsters", "https://lobste.rs/rss", 0.3),
        feed("InfoQ", "https://feed.infoq.com/", 0.8), feed("GitHub", "https://github.blog/feed/"),
        feed("Cloudflare", "https://blog.cloudflare.com/rss/"),
        feed("Pragmatic Engineer", "https://newsletter.pragmaticengineer.com/feed"),
        feed("Stack Overflow", "https://stackoverflow.blog/feed/"),
        feed("The New Stack", "https://thenewstack.io/feed/", 0.7),
        feed("Martin Fowler", "https://martinfowler.com/feed.atom"),
    ], [
        ("Software engineering",
         r"software engineering|refactor\w*|code review|testing|architecture|maintain\w*|technical debt|"
         "developer",
         "cat:cs.SE", [
             devto("softwareengineering"),
         ]),
        ("Programming languages",
         "programming language|compiler|type system|rust|python|haskell|zig|golang|swift|kotlin|"
         "interpreter",
         "cat:cs.PL", [
             feed("Rust", "https://blog.rust-lang.org/feed.xml"), feed("Go", "https://go.dev/blog/feed.atom"),
             devto("rust"),
         ]),
        ("Web development",
         "web|css|javascript|typescript|react|html|browser|frontend|svelte|webassembly",
         None, [
             feed("CSS-Tricks", "https://css-tricks.com/feed/"),
             feed("Smashing Magazine", "https://www.smashingmagazine.com/feed/"),
             feed("web.dev", "https://web.dev/static/blog/feed.xml"),
             feed("Josh Comeau", "https://www.joshwcomeau.com/rss.xml"), feed("WebKit", "https://webkit.org/feed/"),
             devto("webdev"),
         ]),
        ("Mobile apps",
         r"ios|android|swift\w*|kotlin|mobile|iphone|app store|flutter|react native",
         None, [
             feed("Android Developers", "https://android-developers.googleblog.com/atom.xml"),
             feed("Swift by Sundell", "https://www.swiftbysundell.com/rss"), devto("android"), devto("ios"),
         ]),
        ("Databases",
         r"database|sql|postgres\w*|sqlite|query|index\w*|storage engine|transaction|duckdb|nosql",
         "cat:cs.DB", [
             feed("Planet PostgreSQL", "https://planet.postgresql.org/rss20.xml", 0.7),
             feed("DuckDB", "https://duckdb.org/feed.xml"), devto("database"),
         ]),
        ("Cloud and infrastructure",
         "cloud|kubernetes|docker|aws|serverless|devops|infrastructure|observability|"
         "distributed system",
         "cat:cs.DC", [
             feed("AWS Architecture", "https://aws.amazon.com/blogs/architecture/feed/"),
             feed("Kubernetes", "https://kubernetes.io/feed.xml"),
             feed("Google Cloud", "https://cloudblog.withgoogle.com/rss/"), devto("devops"),
         ]),
        ("Data engineering",
         r"data engineer\w*|pipeline|etl|warehouse|spark|kafka|dbt|lakehouse|streaming|iceberg",
         None, [
             feed("Data Engineering Weekly", "https://www.dataengineeringweekly.com/feed"), devto("dataengineering"),
         ]),
        ("Cybersecurity",
         r"security|vulnerabilit\w+|malware|exploit|ransomware|breach|hack\w*|phishing|zero-day",
         "cat:cs.CR", [
             feed("Krebs on Security", "https://krebsonsecurity.com/feed/"),
             feed("Schneier", "https://www.schneier.com/feed/atom/"),
             feed("BleepingComputer", "https://www.bleepingcomputer.com/feed/"),
             feed("Wired Security", "https://www.wired.com/feed/category/security/latest/rss"),
             feed("Google Project Zero", "https://googleprojectzero.blogspot.com/feeds/posts/default"),
             feed("Trail of Bits", "https://blog.trailofbits.com/feed/"),
         ]),
        ("Cryptography and privacy",
         r"cryptograph\w*|encrypt\w*|privacy|zero-knowledge|post-quantum|signature|surveillance",
         'cat:cs.CR AND (abs:"cryptographic" OR abs:"privacy" OR abs:"encryption")', [
             feed("EFF", "https://www.eff.org/rss/updates.xml"),
             feed("Cryptography Engineering", "https://blog.cryptographyengineering.com/feed/"),
         ]),
        ("Operating systems",
         "linux|kernel|operating system|windows|macos|scheduler|memory management|filesystem|bsd",
         "cat:cs.OS", [
             feed("Phoronix", "https://www.phoronix.com/rss.php", 0.7),
         ]),
        ("Open source",
         "open[- ]source|foss|licen[sc]e|maintainer|community|contributor",
         None, [
             devto("opensource"), feed("FOSS Force", "https://fossforce.com/feed/", 0.8),
             feed("It's FOSS", "https://itsfoss.com/rss/", 0.8),
             feed("Linux Foundation", "https://www.linuxfoundation.org/blog/rss.xml"),
             feed("OpenSSF", "https://openssf.org/feed/"),
         ]),
        ("Game development",
         "game|unity|unreal|godot|shader|rendering|gameplay",
         "cat:cs.GR", [
             feed("Godot", "https://godotengine.org/rss.xml"),
             feed("Game Developer", "https://www.gamedeveloper.com/rss.xml"), devto("gamedev"),
         ]),
        ("Design and user experience",
         r"user experience|ux|usability|interface|accessib\w+|design system|user research|prototyp\w+",
         "cat:cs.HC", [
             feed("Nielsen Norman Group", "https://www.nngroup.com/feed/rss/"),
         ]),
        ("Algorithms",
         r"algorithm|data structure|complexity|sorting|graph|computab\w+|p versus np",
         "cat:cs.DS OR cat:cs.CC", [
             feed("Computational Complexity", "https://blog.computationalcomplexity.org/feeds/posts/default"),
             feed("Shtetl-Optimized", "https://scottaaronson.blog/?feed=rss2"),
         ]),
        ("Data visualization",
         "visuali[sz]ation|chart|map|graphic|dashboard|infographic",
         'cat:cs.HC AND abs:"visualization"', [
             feed("Datawrapper", "https://blog.datawrapper.de/feed/"),
         ]),
        ("Startups and product",
         r"startup|founder|product|venture|growth|customer|fundrais\w+",
         None, [
             feed("TechCrunch Startups", "https://techcrunch.com/category/startups/feed/", 0.7),
             feed("Lenny's Newsletter", "https://www.lennysnewsletter.com/feed"),
             feed("Stratechery", "https://stratechery.com/feed/"),
         ]),
    ]),
    ("Machines and engineering", [
        SPECTRUM, ATLAS, MIT, ARS, REVIEW, feed("Hackaday", "https://hackaday.com/blog/feed/", 0.7),
        feed("Interesting Engineering", "https://interestingengineering.com/feed", 0.5),
        daily("matter_energy/engineering"),
    ], [
        ("Robotics",
         r"robot\w*|humanoid|manipulat\w+|gripper|quadruped|locomotion",
         "cat:cs.RO", [
             spectrum("robotics"), techxplore("robotics"), daily("matter_energy/robotics"),
             frontiers("robotics-and-ai"), feed("Robohub", "https://robohub.org/feed/"),
             feed("Robotiq", "https://blog.robotiq.com/rss.xml", 0.6),
         ]),
        ("Self-driving cars",
         "self-driving|autonomous vehicle|driverless|waymo|robotaxi|lidar|autopilot",
         'abs:"autonomous driving"', [
             spectrum("transportation"), feed("Electrek", "https://electrek.co/feed/", 0.7),
         ]),
        ("Drones and aviation",
         "drone|aircraft|aviation|airplane|flight|uav|helicopter|airline|airliner",
         'abs:"UAV" OR abs:"drone"', [
             spectrum("aerospace"), feed("Simple Flying", "https://simpleflying.com/feed/", 0.5),
             feed("DroneDJ", "https://dronedj.com/feed/", 0.5),
         ]),
        ("Computer chips",
         r"chip|semiconductor|processor|gpu|transistor|cpu|wafer|tsmc|lithograph\w+|risc-v",
         "cat:cs.AR", [
             spectrum("semiconductors"), feed("SemiEngineering", "https://semiengineering.com/feed/"),
             feed("Chips and Cheese", "https://chipsandcheese.com/feed"),
         ]),
        ("Electronics and gadgets",
         r"electronic\w*|circuit|sensor|arduino|raspberry pi|gadget|hardware|soldering|pcb",
         "cat:eess.SP", [
             feed("CNX Software", "https://www.cnx-software.com/feed/"),
             feed("The Verge", "https://www.theverge.com/rss/index.xml", 0.8),
             feed("Engadget", "https://www.engadget.com/rss.xml", 0.7),
         ]),
        ("3D printing and making",
         r"3d[- ]print\w*|additive manufacturing|maker|cnc|laser cutter",
         None, [
             feed("3DPrint.com", "https://3dprint.com/feed/"),
             feed("3D Printing Industry", "https://3dprintingindustry.com/feed/"),
             daily("matter_energy/3-d_printing"),
         ]),
        ("Virtual and augmented reality",
         "virtual reality|augmented reality|vr|ar|headset|mixed reality|xr|smart glasses",
         'abs:"virtual reality" OR abs:"augmented reality"', [
             feed("Road to VR", "https://www.roadtovr.com/feed/"), feed("UploadVR", "https://www.uploadvr.com/rss/"),
             frontiers("virtual-reality"),
         ]),
        ("Internet and networks",
         "network|5g|6g|wireless|internet|router|satellite internet|broadband|wi-?fi",
         "cat:cs.NI", [
             spectrum("telecommunications"), feed("APNIC", "https://blog.apnic.net/feed/"),
         ]),
        ("Quantum computing",
         r"quantum comput\w+|qubit|quantum",
         'cat:quant-ph AND abs:"quantum computing"', [
             phys("physics-news/quantum-physics"), daily("computers_math/quantum_computers"),
             feed("The Quantum Insider", "https://thequantuminsider.com/feed/", 0.7),
         ]),
        ("Brain-computer interfaces",
         "brain[- ]computer interface|brain[- ]machine|neuralink|neural implant|bci|electrode|"
         r"neuroprosthe\w+",
         'abs:"brain-computer interface"', [
             spectrum("biomedical"), frontiers("human-neuroscience"),
         ]),
        ("Civil engineering and bridges",
         "bridge|concrete|tunnel|infrastructure|construction|building|structural|dam",
         None, [
             frontiers("built-environment"),
             feed("Practical Engineering", "https://practical.engineering/blog?format=rss"),
             daily("matter_energy/civil_engineering"),
         ]),
        ("Control and automation",
         r"control system|controller|automation|industrial|feedback|factory|manufactur\w+",
         "cat:eess.SY", [
             feed("Automation World", "https://www.automationworld.com/__rss/website-scheduled-content.xml?input=%7B%22sectionAlias%22%3A%22home%22%7D"),
         ]),
    ]),
    ("Energy and climate", [
        feed("Carbon Brief", "https://www.carbonbrief.org/feed/"),
        feed("Canary Media", "https://www.canarymedia.com/rss.rss"),
        feed("Inside Climate News", "https://insideclimatenews.org/feed/"),
        feed("Yale Environment 360", "https://e360.yale.edu/feed.xml"), feed("Grist", "https://grist.org/feed/"),
        feed("Mongabay", "https://news.mongabay.com/feed/"), conversation("environment"), ATLAS, MIT, REVIEW,
        SPECTRUM, feed("CleanTechnica", "https://cleantechnica.com/feed/", 0.5),
    ], [
        ("Climate change",
         "climate|warming|emissions?|carbon|greenhouse|paris agreement",
         'cat:physics.ao-ph AND abs:"climate"', [
             daily("earth_climate/climate"), frontiers("climate"), plos("climate"),
             feed("RealClimate", "https://www.realclimate.org/index.php/feed/"),
         ]),
        ("Solar and wind power",
         r"solar (?:power|panel|cell|farm|energy|project|module|plant|capacity)|wind power|wind turbine|photovoltaic|wind farm|renewable\w*|perovskite",
         'abs:"solar cell" OR abs:"photovoltaic"', [
             feed("pv magazine", "https://www.pv-magazine.com/feed/"), daily("matter_energy/solar_energy"),
             daily("matter_energy/wind_energy"),
         ]),
        ("Batteries",
         "batter(?:y|ies)|lithium|energy storage|electrolyte|cathode|solid-state|sodium-ion",
         'abs:"lithium-ion" OR abs:"battery"', [
             daily("matter_energy/batteries"),
         ]),
        ("Electric vehicles",
         "electric vehicle|ev|tesla|charging|electric car|e-bike|byd",
         None, [
             feed("Electrek", "https://electrek.co/feed/"), feed("Charged", "https://chargedevs.com/feed/"),
             feed("The EV Report", "https://theevreport.com/feed", 0.6),
         ]),
        ("Nuclear power and fusion",
         "nuclear|fusion|reactor|tokamak|uranium|fission|iter",
         'cat:physics.plasm-ph AND abs:"fusion"', [
             feed("World Nuclear News", "https://www.world-nuclear-news.org/rss"),
             daily("matter_energy/nuclear_energy"), phys("physics-news/plasma-physics"),
         ]),
        ("Power grids",
         "grid|electricity|utility|transmission|blackout|power plant|hydrogen",
         'cat:eess.SY AND abs:"power grid"', [
             spectrum("energy"), techxplore("energy-green-tech"), frontiers("energy-research"),
         ]),
        ("Weather and storms",
         r"weather|hurricane|tornado|storm|forecast\w*|rainfall|flood|heatwave|el ni\w+",
         "cat:physics.ao-ph", [
             feed("Yale Climate Connections", "https://yaleclimateconnections.org/feed/"),
             daily("earth_climate/severe_weather"), daily("earth_climate/weather"),
         ]),
        ("Water",
         "water|drought|river|groundwater|desalination|aquifer|drinking water|sewage",
         None, [
             daily("earth_climate/water"), frontiers("water"), plos("water"),
         ]),
        ("Pollution and waste",
         r"pollut\w+|plastic|microplastic|recycl\w+|waste|toxic|pfas|air quality|landfill",
         None, [
             daily("earth_climate/pollution"), daily("earth_climate/recycling_and_waste"),
             frontiers("environmental-science"),
         ]),
        ("Conservation",
         r"conservation|endangered|biodiversity|extinct\w*|rewilding|deforestation|habitat|poach\w+",
         None, [
             phys("biology-news/ecology"), daily("plants_animals/endangered_animals"),
             frontiers("conservation-science"),
         ]),
    ]),
    ("Space and physics", [
        QUANTA, MIT, LIVE, ARS, feed("Physics World", "https://physicsworld.com/feed/"), WIRED,
        daily("matter_energy/physics"), feed("Universe Today", "https://www.universetoday.com/feed/"),
        feed("Space.com", "https://www.space.com/feeds/all", 0.7),
        feed("Big Think", "https://bigthink.com/feed/all", 0.7), feed("Nautilus", "https://nautil.us/feed/"),
    ], [
        ("Space missions",
         "nasa|spacex|rocket|launch|astronaut|mission|artemis|spacecraft|moon|mars|space station",
         None, [
             feed("ESA", "https://www.esa.int/rssfeed/Our_Activities/Space_Science"),
             feed("SpaceNews", "https://spacenews.com/feed/"),
             feed("Spaceflight Now", "https://spaceflightnow.com/feed/"),
             feed("The Planetary Society", "https://www.planetary.org/rss/articles"),
             phys("space-news/space-exploration"),
         ]),
        ("Planets and exoplanets",
         r"planet\w*|exoplanet|jupiter|saturn|venus|mars|asteroid|comet|moon",
         "cat:astro-ph.EP", [
             daily("space_time/extrasolar_planets"), daily("space_time/solar_system"),
             phys("space-news/planetary-sciences"),
         ]),
        ("Stars and black holes",
         "star|stellar|black hole|supernova|neutron star|pulsar|gravitational wave|white dwarf",
         "cat:astro-ph.HE OR cat:astro-ph.SR", [
             phys("space-news/astronomy"), daily("space_time/black_holes"), daily("space_time/stars"),
         ]),
        ("Galaxies and the universe",
         r"galax\w+|cosmolog\w+|dark matter|dark energy|big bang|universe|james webb|jwst",
         "cat:astro-ph.CO OR cat:astro-ph.GA", [
             daily("space_time/cosmology"), daily("space_time/galaxies"),
         ]),
        ("Particle physics",
         "particle|quark|higgs|collider|cern|neutrino|boson|muon|standard model",
         "cat:hep-ph OR cat:hep-ex", [
             feed("Fermilab", "https://news.fnal.gov/feed/"),
             feed("Not Even Wrong", "https://www.math.columbia.edu/~woit/wordpress/?feed=rss2"),
             feed("Of Particular Significance", "https://profmattstrassler.com/feed/"),
         ]),
        ("Quantum physics",
         r"quantum|entangle\w+|superposition|wave function",
         "cat:quant-ph", [
             phys("physics-news/quantum-physics"), daily("matter_energy/quantum_physics"),
         ]),
        ("Gravity and spacetime",
         "gravity|relativity|spacetime|string theory|einstein|gravitational",
         "cat:gr-qc OR cat:hep-th", [
             feed("Not Even Wrong", "https://www.math.columbia.edu/~woit/wordpress/?feed=rss2"),
         ]),
        ("Lasers and light",
         r"laser|optic\w*|photon\w*|light|lens|hologra\w+",
         "cat:physics.optics", [
             phys("physics-news/optics-photonics"), frontiers("photonics"),
         ]),
        ("Fluids and turbulence",
         r"fluid|turbulen\w+|flow|vortex|aerodynamic\w*|droplet|bubble",
         "cat:physics.flu-dyn", [
             phys("physics-news/soft-matter"),
         ]),
        ("Superconductors and strange matter",
         r"superconduct\w+|topological|condensed matter|magnet\w*|spin|semimetal|graphene",
         "cat:cond-mat.supr-con OR cat:cond-mat.mes-hall OR cat:cond-mat.str-el", [
             phys("physics-news/condensed-matter"), phys("physics-news/superconductivity"),
             daily("matter_energy/graphene"),
         ]),
    ]),
    ("Chemistry and materials", [
        MIT, phys("chemistry-news"), daily("matter_energy/chemistry"), ATLAS, SPECTRUM,
        feed("Physics World", "https://physicsworld.com/feed/"), daily("matter_energy/materials_science"),
    ], [
        ("Chemistry",
         r"chemi\w+|molecul\w+|reaction|catalyst|synthesis|compound|enzyme",
         "cat:physics.chem-ph", [
             phys("chemistry-news/analytical-chemistry"), phys("chemistry-news/biochemistry"), frontiers("chemistry"),
             feed("Compound Interest", "https://www.compoundchem.com/feed/"),
         ]),
        ("New materials",
         "material|alloy|polymer|composite|ceramic|metamaterial|coating|crystal|metal",
         "cat:cond-mat.mtrl-sci", [
             phys("chemistry-news/materials-science"), frontiers("materials"), phys("chemistry-news/polymers"),
         ]),
        ("Nanotechnology",
         r"nano\w+|graphene|quantum dot|atom\w*",
         'abs:"nanoparticle" OR abs:"nanostructure"', [
             phys("nanotech-news/nano-materials"), phys("nanotech-news/bio-medicine"),
             daily("matter_energy/nanotechnology"), feed("Nanowerk", "https://www.nanowerk.com/nwfeedcomplete.xml"),
         ]),
        ("Drug discovery",
         r"drug|molecule|compound|pharma\w*|therapeutic|clinical trial|inhibitor|binding",
         'abs:"drug discovery"', [
             frontiers("pharmacology"), daily("health_medicine/pharmacology"),
         ]),
    ]),
    ("Mathematics", [
        QUANTA, MIT, daily("computers_math/mathematics"), phys("science-news/mathematics"), HACKER_NEWS,
    ], [
        ("Mathematics",
         r"math\w*|theorem|proof|conjecture|geometry|topology|algebra|prime",
         "cat:math.CO OR cat:math.NT OR cat:math.GT", [
             feed("Terence Tao", "https://terrytao.wordpress.com/feed/"),
             feed("The Aperiodical", "https://aperiodical.com/feed/"),
             feed("John Baez", "https://johncarlosbaez.wordpress.com/feed/"),
             feed("John D. Cook", "https://www.johndcook.com/blog/feed/"),
             feed("Quomodocumque", "https://quomodocumque.wordpress.com/feed/"),
         ]),
        ("Statistics and probability",
         r"statistic\w*|probabilit\w+|bayes\w*|regression|sampling|causal|random",
         "cat:stat.ME OR cat:stat.AP", [
             feed("R-bloggers", "https://www.r-bloggers.com/feed/", 0.4),
         ]),
        ("Number theory",
         "number theory|prime|integer|diophantine|riemann|modular form",
         "cat:math.NT", [
             feed("Quomodocumque", "https://quomodocumque.wordpress.com/feed/"),
         ]),
        ("Geometry and shapes",
         r"geometr\w+|topolog\w+|manifold|knot|tiling|polyhedr\w+|curvature",
         "cat:math.GT OR cat:math.DG OR cat:math.MG", [
             feed("John Baez", "https://johncarlosbaez.wordpress.com/feed/"),
         ]),
        ("Game theory",
         r"game theory|auction|mechanism design|equilibrium|nash|voting|strateg\w+",
         "cat:cs.GT OR cat:econ.TH", []),
        ("Chaos and complex systems",
         r"chao\w+|complex system|emergen\w+|network|nonlinear|self-organi\w+|fractal",
         "cat:nlin.CD OR cat:nlin.AO OR cat:physics.soc-ph", [
             feed("Complexity Digest", "https://comdig.unam.mx/feed/"),
         ]),
    ]),
    ("Life sciences", [
        *SCIENCE, phys("biology-news"), plos("plosbiology"), daily("plants_animals"), SMITHSONIAN,
        feed("Nautilus", "https://nautil.us/feed/"),
    ], [
        ("Genetics and DNA",
         r"gene\w*|dna|genom\w+|mutation|heredit\w+|chromosome|rna|epigenetic\w*",
         "cat:q-bio.GN", [
             plos("plosgenetics"), daily("plants_animals/genetics"), frontiers("genetics"),
         ]),
        ("Gene editing and biotechnology",
         r"crispr|gene editing|biotech\w*|synthetic biology|gene therapy|bioengineer\w+|cultured meat",
         None, [
             phys("biology-news/biotechnology"), daily("plants_animals/biotechnology"),
             frontiers("bioengineering-and-biotechnology"),
         ]),
        ("Proteins and molecules of life",
         r"protein|enzyme|molecul\w+|alphafold|folding|peptide|ribosome",
         "cat:q-bio.BM", [
             frontiers("molecular-biosciences"), daily("plants_animals/biochemistry"),
         ]),
        ("Cells",
         r"cell\w*|mitochondri\w+|membrane|stem cell|organoid|tissue",
         "cat:q-bio.CB OR cat:q-bio.SC", [
             phys("biology-news/cell-microbiology"), frontiers("cell-and-developmental-biology"),
             daily("plants_animals/cell_biology"),
         ]),
        ("Bacteria and viruses",
         r"bacteri\w+|virus\w*|microb\w+|pathogen|fung\w+|antibiotic|phage",
         None, [
             plos("plospathogens"), frontiers("microbiology"), daily("plants_animals/microbiology"),
         ]),
        ("Evolution",
         r"evolution\w*|darwin\w*|natural selection|ancestor|species|speciation|adaptation",
         "cat:q-bio.PE", [
             phys("biology-news/evolution"), daily("fossils_ruins/evolution"), frontiers("ecology-and-evolution"),
         ]),
        ("Animals",
         "animal|bird|mammal|insect|dog|cat|whale|primate|bee|fish|species",
         None, [
             phys("biology-news/plants-animals"), daily("plants_animals/animals"), frontiers("veterinary-science"),
         ]),
        ("Plants and forests",
         r"plant|tree|forest|flower|seed|photosynthesis|crop|botan\w+",
         None, [
             frontiers("plant-science"), daily("plants_animals/botany"), daily("plants_animals/trees"),
             frontiers("forests-and-global-change"),
         ]),
        ("Oceans and marine life",
         r"ocean|marine|sea|coral|fish\w*|whale|shark|reef|deep-sea",
         None, [
             frontiers("marine-science"), daily("earth_climate/oceanography"), daily("plants_animals/marine_biology"),
         ]),
        ("Dinosaurs and fossils",
         r"dinosaur|fossil|paleonto\w+|extinct\w*|prehistoric|jurassic|cretaceous|mammoth",
         None, [
             phys("science-news/archaeology-fossils"), daily("fossils_ruins/dinosaurs"),
             daily("fossils_ruins/fossils"), daily("fossils_ruins/paleontology"),
         ]),
        ("Computational biology",
         r"computational|bioinformatic\w*|modeling|simulation|algorithm|sequenc\w+",
         "cat:q-bio.QM", [
             plos("ploscompbiol"), frontiers("bioinformatics"),
         ]),
    ]),
    ("Health and medicine", [
        LIVE, HARVARD, conversation("health"), feed("KFF Health News", "https://kffhealthnews.org/feed/"), WIRED,
        plos("plosmedicine"), PLOS_ONE, daily("health_medicine"), MIT,
    ], [
        ("Cancer",
         r"cancer|tumou?r|oncolog\w+|chemotherapy|leuk\w+|melanoma|metasta\w+",
         None, [
             daily("health_medicine/cancer"), frontiers("oncology"),
         ]),
        ("The heart",
         r"heart|cardi\w+|blood pressure|stroke|cholesterol|arter\w+|hypertension",
         None, [
             daily("health_medicine/heart_disease"), frontiers("cardiovascular-medicine"),
             daily("health_medicine/hypertension"),
         ]),
        ("Brain diseases",
         r"alzheimer\w*|dementia|parkinson\w*|epilep\w+|multiple sclerosis|als|neurodegenerat\w+",
         None, [
             frontiers("aging-neuroscience"), frontiers("neurology"),
         ]),
        ("Infectious diseases",
         r"infect\w+|flu|influenza|covid\w*|tuberculosis|malaria|hiv|measles|outbreak|bird flu",
         None, [
             daily("health_medicine/infectious_diseases"), plos("plosntds"),
             feed("Avian Flu Diary", "https://afludiary.blogspot.com/feeds/posts/default", 0.6),
         ]),
        ("Vaccines and immunity",
         r"vaccin\w+|immun\w+|antibod\w+|t cell|allerg\w+|autoimmun\w+",
         None, [
             frontiers("immunology"), daily("health_medicine/vaccines"), daily("health_medicine/immune_system"),
         ]),
        ("Diabetes and weight",
         r"diabet\w+|obes\w+|insulin|weight|glp-1|ozempic|metabol\w+",
         None, [
             daily("health_medicine/diabetes"), daily("health_medicine/obesity"), frontiers("endocrinology"),
         ]),
        ("Food and nutrition",
         r"nutrition\w*|diet\w*|food|vitamin|protein|sugar|eating|gut|microbiome",
         None, [
             frontiers("nutrition"), daily("health_medicine/nutrition"),
             feed("Food Politics", "https://www.foodpolitics.com/feed/"),
         ]),
        ("Exercise and sport",
         r"exercise|fitness|sport|athlet\w+|running|muscle|training|workout",
         None, [
             frontiers("sports-and-active-living"), daily("health_medicine/fitness"),
             daily("health_medicine/sports_medicine"), feed("Outside", "https://www.outsideonline.com/feed/", 0.6),
         ]),
        ("Sleep",
         r"sleep\w*|insomnia|circadian|dream\w*|melatonin|nap",
         None, [
             daily("mind_brain/sleep_disorders"), frontiers("sleep"), daily("health_medicine/sleep_disorders"),
             feed("The Conversation", "https://theconversation.com/us/topics/sleep-148/articles.atom", 0.8),
         ]),
        ("Aging and longevity",
         r"aging|ageing|longevity|lifespan|older adult|elderly|senescen\w+",
         None, [
             daily("health_medicine/healthy_aging"), frontiers("aging"),
             feed("Lifespan.io", "https://www.lifespan.io/feed/"),
         ]),
        ("Mental health",
         r"mental health|depress\w+|anxiety|psychiatr\w+|therapy|ptsd|suicid\w+|stress|bipolar",
         None, [
             daily("mind_brain/mental_health"), daily("mind_brain/depression"), frontiers("psychiatry"), PSYCHE,
         ]),
        ("Public health",
         r"public health|epidemi\w+|policy|health care|insurance|mortality|smoking|population",
         None, [
             frontiers("public-health"), plos("globalpublichealth"),
         ]),
        ("Medical devices and surgery",
         r"surg\w+|implant|prosthe\w+|medical device|wearable|transplant|scan|imaging|mri",
         "cat:physics.med-ph", [
             spectrum("biomedical"), daily("health_medicine/medical_devices"), frontiers("surgery"),
         ]),
        ("Pregnancy and children",
         r"pregnan\w+|bab(?:y|ies)|child\w*|infant|birth|pediatric\w*|fertility|parent\w*",
         None, [
             frontiers("pediatrics"), daily("health_medicine/children's_health"),
             daily("health_medicine/pregnancy_and_childbirth"),
         ]),
    ]),
    ("Mind and behavior", [
        AEON, PSYCHE, HARVARD, BERKELEY, LIVE, QUANTA, daily("mind_brain"),
        feed("Nautilus", "https://nautil.us/feed/"), feed("PsyPost", "https://www.psypost.org/feed/", 0.7), MIT,
        PLOS_ONE, feed("Big Think", "https://bigthink.com/feed/all", 0.7),
    ], [
        ("Neuroscience",
         r"brain|neuro\w+|neuron|cortex|synap\w+|dopamine|hippocamp\w+",
         "cat:q-bio.NC", [
             daily("mind_brain/neuroscience"), frontiers("neuroscience"),
             feed("The Transmitter", "https://www.thetransmitter.org/feed/"),
             feed("Knowing Neurons", "https://knowingneurons.com/feed/"),
         ]),
        ("Psychology",
         r"psycholog\w+|behavio\w+|personality|emotion\w*|cognit\w+|motivation|bias",
         None, [
             frontiers("psychology"), daily("mind_brain/psychology"),
         ]),
        ("Memory and learning",
         r"memor\w+|learning|attention|forget\w*|recall|study habits|intelligence",
         None, [
             daily("mind_brain/memory"), daily("mind_brain/intelligence"),
             feed("The Learning Scientists", "https://www.learningscientists.org/blog?format=rss"),
         ]),
        ("Consciousness",
         r"conscious\w*|awareness|psychedelic|meditat\w+|free will|self|mind",
         None, [
             feed("Qualia Computing", "https://qualiacomputing.com/feed/", 0.5),
             feed("Noema", "https://www.noemamag.com/feed/"), feed("Philosophy Now", "https://philosophynow.org/rss"),
         ]),
        ("Relationships and social life",
         r"relationship|social|friend\w*|marriage|love|loneliness|family|trust",
         None, [
             daily("mind_brain/relationships"), daily("mind_brain/social_psychology"),
             feed("Greater Good", "https://greatergood.berkeley.edu/site/rss"),
         ]),
        ("Education",
         r"educat\w+|school|teach\w*|student|classroom|universit\w+|literacy|curriculum",
         None, [
             conversation("education"), frontiers("education"), daily("mind_brain/educational_psychology"),
             feed("The Hechinger Report", "https://hechingerreport.org/feed/"),
             feed("EdSurge", "https://www.edsurge.com/articles_rss"),
         ]),
        ("Language and linguistics",
         r"language|linguist\w+|word|grammar|speech|bilingual\w*|dialect|writing system",
         None, [
             feed("Language Log", "https://languagelog.ldc.upenn.edu/nll/?feed=rss2"),
             daily("mind_brain/language_acquisition"), frontiers("language-sciences"),
             feed("Superlinguo", "https://www.superlinguo.com/rss", 0.8),
         ]),
    ]),
    ("Money and society", [
        feed("Marginal Revolution", "https://marginalrevolution.com/feed"), conversation("business"),
        conversation("politics"), BERKELEY, HARVARD, MIT, daily("science_society"),
        feed("Our World in Data", "https://ourworldindata.org/atom.xml"),
        feed("Works in Progress", "https://www.worksinprogress.news/feed"),
        feed("Noahpinion", "https://www.noahpinion.blog/feed"), phys("science-news/social-sciences"),
        feed("Rest of World", "https://restofworld.org/feed/latest"),
    ], [
        ("Economics",
         r"econom\w+|inflation|gdp|trade|tariff|recession|wage|labou?r market|productivity",
         "cat:econ.GN", [
             feed("Liberty Street Economics", "https://libertystreeteconomics.newyorkfed.org/feed/"),
             phys("science-news/economics-business"), feed("Econbrowser", "https://econbrowser.com/feed"),
             feed("Conversable Economist", "https://conversableeconomist.com/feed/"),
         ]),
        ("Finance and markets",
         r"financ\w+|stock|market|invest\w+|bond|bank\w*|portfolio|interest rate|hedge",
         "cat:q-fin.GN OR cat:q-fin.PM OR cat:q-fin.ST", [
             feed("Alpha Architect", "https://alphaarchitect.com/feed/"),
             feed("Bank Underground", "https://bankunderground.co.uk/feed/"),
             feed("A Wealth of Common Sense", "https://awealthofcommonsense.com/feed/"),
         ]),
        ("Crypto and blockchain",
         r"crypto\w*|bitcoin|blockchain|ethereum|stablecoin|token|defi",
         'abs:"blockchain"', [
             feed("Ethereum", "https://blog.ethereum.org/feed.xml"), frontiers("blockchain"),
         ]),
        ("Work and business",
         r"work\w*|manage\w+|leader\w*|compan(?:y|ies)|employ\w+|remote work|team|productivity|"
         "organi[sz]ation",
         None, [
             feed("MIT Sloan Review", "https://sloanreview.mit.edu/feed/"),
             feed("Farnam Street", "https://fs.blog/feed/"), feed("Cal Newport", "https://calnewport.com/feed/"),
         ]),
        ("Politics and government",
         r"politic\w*|election|democra\w+|government|vot\w+|congress|parliament|polic(?:y|ies)|law",
         None, [
             frontiers("political-science"), phys("science-news/political-science"),
             feed("Good Authority", "https://goodauthority.org/feed/"),
             feed("Lawfare", "https://www.lawfaremedia.org/feeds/articles"),
         ]),
        ("Law and rights",
         r"law\w*|court|legal|justice|rights|police|prison|crim\w+|constitution\w*",
         None, [
             feed("SCOTUSblog", "https://www.scotusblog.com/feed/"),
             feed("Balkinization", "https://balkin.blogspot.com/feeds/posts/default"),
             feed("Just Security", "https://www.justsecurity.org/feed/"),
             feed("ProPublica", "https://www.propublica.org/feeds/propublica/main"),
             feed("Techdirt", "https://www.techdirt.com/feed/", 0.7),
         ]),
        ("World affairs and defense",
         r"war|military|defen[cs]e|china|russia|ukraine|nato|diploma\w+|geopolitic\w*|sanction|weapon",
         None, [
             feed("War on the Rocks", "https://warontherocks.com/feed/"),
             feed("The Diplomat", "https://thediplomat.com/feed/"),
             feed("Lowy Interpreter", "https://www.lowyinstitute.org/the-interpreter/rss.xml"),
         ]),
        ("Cities and transport",
         r"cit(?:y|ies)|urban|transit|housing|train|bus|traffic|street|zoning|rail\w*",
         None, [
             feed("Strong Towns", "https://www.strongtowns.org/journal?format=rss"), frontiers("sustainable-cities"),
             feed("Streetsblog", "https://usa.streetsblog.org/feed"), daily("science_society/urbanization"),
             feed("Construction Physics", "https://www.construction-physics.com/feed"),
         ]),
        ("Inequality and development",
         r"inequal\w+|povert\w+|develop\w+ countr\w+|aid|income|gender|race|racial|migra\w+",
         None, [
             frontiers("sociology"), daily("science_society/poverty_and_learning"),
         ]),
        ("Media and the internet",
         r"media|journalis\w+|misinformation|social media|news|tiktok|platform|online|influencer",
         "cat:cs.SI", [
             feed("Nieman Lab", "https://www.niemanlab.org/feed/"), frontiers("communication"),
         ]),
        ("Farming and food supply",
         r"farm\w*|agricultur\w+|crop|livestock|food supply|soil|harvest|fertili[sz]er",
         None, [
             frontiers("sustainable-food-systems"), phys("biology-news/agriculture"),
             daily("plants_animals/agriculture_and_food"), feed("Civil Eats", "https://civileats.com/feed/"),
         ]),
        ("How science works",
         r"peer review|reproducib\w+|scientist|science funding|publish\w+|research integrity|"
         "open science|metascience",
         "cat:cs.DL", [
             feed("Retraction Watch", "https://retractionwatch.com/feed/"),
             feed("The Scholarly Kitchen", "https://scholarlykitchen.sspnet.org/feed/"),
             frontiers("research-metrics-and-analytics"),
         ]),
    ]),
    ("History, ideas and the arts", [
        AEON, PSYCHE, SMITHSONIAN, feed("Atlas Obscura", "https://www.atlasobscura.com/feeds/latest"),
        conversation("arts"), feed("Open Culture", "https://www.openculture.com/feed"),
        feed("JSTOR Daily", "https://daily.jstor.org/feed/"),
        feed("Colossal", "https://www.thisiscolossal.com/feed/"),
        feed("The Public Domain Review", "https://publicdomainreview.org/rss.xml"),
        feed("Literary Hub", "https://lithub.com/feed/"),
    ], [
        ("Archaeology",
         r"archaeolog\w*|excavat\w+|ancient|artifact|tomb|bronze age|neolithic|burial|ruins",
         None, [
             phys("science-news/archaeology-fossils"), daily("fossils_ruins/archaeology"), LIVE,
             daily("fossils_ruins/ancient_civilizations"),
             feed("The History Blog", "https://www.thehistoryblog.com/feed"),
             feed("Archaeology Magazine", "https://www.archaeology.org/feed/"),
         ]),
        ("History",
         r"histor\w+|century|empire|war|medieval|ancient|revolution|colonial",
         None, [
             feed("Medievalists.net", "https://www.medievalists.net/feed/"),
             feed("ACOUP", "https://acoup.blog/feed/"), feed("Engelsberg Ideas", "https://engelsbergideas.com/feed/"),
             feed("HistoryExtra", "https://www.historyextra.com/feed/"),
         ]),
        ("Human origins",
         "neanderthal|hominin|homo sapiens|human evolution|ancestor|denisovan|stone tool|early human",
         None, [
             daily("fossils_ruins/human_evolution"), daily("fossils_ruins/early_humans"), LIVE,
             feed("New Scientist", "https://www.newscientist.com/subject/humans/feed/"),
             feed("Anthropology.net", "https://www.anthropology.net/feed", 0.8),
         ]),
        ("Philosophy",
         r"philosoph\w+|ethic\w*|moral\w*|metaphysic\w*|stoic\w*|meaning|truth|kant|aristotle|plato",
         None, [
             feed("Daily Nous", "https://dailynous.com/feed/"),
             feed("1000-Word Philosophy", "https://1000wordphilosophy.com/feed/"),
             feed("3 Quarks Daily", "https://3quarksdaily.com/feed", 0.6),
             feed("Philosophy Now", "https://philosophynow.org/rss"), feed("Noema", "https://www.noemamag.com/feed/"),
         ]),
        ("Religion and myth",
         r"religio\w+|god|myth\w*|church|islam\w*|buddh\w+|christian\w*|faith|ritual|spiritual\w*",
         None, [
             feed("The Conversation", "https://theconversation.com/us/ethics/articles.atom", 0.8),
             feed("The Christian Century", "https://www.christiancentury.org/rss.xml"),
             feed("Tricycle", "https://tricycle.org/feed/"), feed("Lion's Roar", "https://www.lionsroar.com/feed/"),
             feed("The Revealer", "https://therevealer.org/feed/"),
         ]),
        ("Books and writing",
         "book|novel|writer|poe(?:m|t|try)|literature|author|fiction|essay",
         None, [
             feed("The Paris Review", "https://www.theparisreview.org/blog/feed/"),
             feed("The Marginalian", "https://www.themarginalian.org/feed/"),
         ]),
        ("Art and museums",
         r"art\w*|museum|paint\w+|sculpt\w+|gallery|exhibition|drawing",
         None, [
             feed("ARTnews", "https://www.artnews.com/feed/"),
             feed("The Art Newspaper", "https://www.theartnewspaper.com/rss.xml"),
             feed("Hyperallergic", "https://hyperallergic.com/rss/"),
         ]),
        ("Photography",
         r"photo\w*|camera|lens|darkroom|portrait|street photography",
         None, [
             feed("PetaPixel", "https://petapixel.com/feed/"),
             feed("Fstoppers", "https://fstoppers.com/rss.xml", 0.6),
             feed("Digital Photography School", "https://digital-photography-school.com/feed/", 0.6),
         ]),
        ("Architecture",
         r"architect\w*|building|house|interior|skyscraper|design",
         None, [
             feed("Designboom", "https://www.designboom.com/feed/"),
             feed("The Architect's Newspaper", "https://www.archpaper.com/feed/"),
             feed("ArchitectureAU", "https://architectureau.com/rss.xml"),
             feed("Yanko Design", "https://www.yankodesign.com/feed/", 0.6),
             feed("Archinect", "https://archinect.com/feed/1/news"),
         ]),
        ("Graphic design and type",
         r"graphic design|typograph\w+|typeface|font|logo|branding|poster|illustration",
         None, [
             feed("It's Nice That", "https://feeds2.feedburner.com/itsnicethat/SlXC"),
             feed("Creative Boom", "https://www.creativeboom.com/feed/"),
             feed("Print", "https://www.printmag.com/feed/"),
         ]),
        ("Music",
         r"music\w*|song|album|composer|instrument|jazz|orchestra|melod\w+|concert",
         None, [
             feed("CDM", "https://cdm.link/feed/"), feed("Ethan Hein", "https://www.ethanhein.com/wp/feed/"),
             feed("Stereogum", "https://www.stereogum.com/feed/", 0.6),
             feed("Pitchfork", "https://pitchfork.com/feed/feed-album-reviews/rss"),
             feed("Consequence", "https://consequence.net/feed/", 0.7),
             feed("MusicRadar", "https://www.musicradar.com/feeds/all", 0.7),
         ]),
        ("Film and television",
         r"film\w*|movie|cinema|television|director|screenplay|series|animation",
         None, [
             feed("IndieWire", "https://www.indiewire.com/feed/"),
             feed("No Film School", "https://nofilmschool.com/rss.xml"),
             feed("SlashFilm", "https://www.slashfilm.com/feed/", 0.8),
             feed("Collider", "https://collider.com/feed/", 0.6), feed("Variety", "https://variety.com/feed/"),
         ]),
        ("Video games",
         r"video game|game\w*|nintendo|playstation|xbox|steam|esports",
         None, [
             feed("Rock Paper Shotgun", "https://www.rockpapershotgun.com/feed"),
             feed("Eurogamer", "https://www.eurogamer.net/feed"),
             feed("Ars Gaming", "https://feeds.arstechnica.com/arstechnica/gaming"),
             feed("Polygon", "https://www.polygon.com/rss/index.xml"),
         ]),
        ("Cooking",
         r"cook\w*|recipe|baking|bread|kitchen|chef|restaurant|flavou?r|ferment\w+",
         None, [
             feed("Smitten Kitchen", "https://smittenkitchen.com/feed/"),
             feed("Budget Bytes", "https://www.budgetbytes.com/feed/"),
             feed("David Lebovitz", "https://www.davidlebovitz.com/feed/"),
             feed("Eater", "https://www.eater.com/rss/index.xml"),
             feed("King Arthur Baking", "https://www.kingarthurbaking.com/blog/feed"),
             feed("RecipeTin Eats", "https://www.recipetineats.com/feed/"),
             feed("Vittles", "https://www.vittlesmagazine.com/feed"),
         ]),
        ("Travel and places",
         r"travel\w*|journey|destination|touris\w+|island|explor\w+|hik\w+",
         None, [
             feed("Nomadic Matt", "https://www.nomadicmatt.com/feed/"),
             feed("Longreads", "https://longreads.com/feed/"),
             feed("Atlas Obscura", "https://www.atlasobscura.com/feeds/latest"),
         ]),
    ]),
    ("The Earth", [
        LIVE, MIT, phys("earth-news"), daily("earth_climate"), conversation("environment"), ATLAS, WIRED,
        feed("Eos", "https://eos.org/feed"), SMITHSONIAN,
    ], [
        ("Earthquakes and volcanoes",
         r"earthquake|volcan\w+|seismic|tsunami|magma|erupt\w+|fault|tecton\w+",
         "cat:physics.geo-ph", [
             daily("earth_climate/earthquakes"), daily("earth_climate/volcanoes"),
             feed("VolcanoCafe", "https://www.volcanocafe.org/feed/"),
             feed("The Watchers", "https://watchers.news/feed/", 0.8),
         ]),
        ("Rocks and geology",
         r"geolog\w+|rock|mineral|crust|mantle|sediment\w*|canyon|gemstone",
         None, [
             phys("earth-news/earth-sciences"), daily("earth_climate/geology"), frontiers("earth-science"),
         ]),
        ("Ice and polar regions",
         r"glacier|antarctic\w*|arctic|ice|polar|permafrost|sea level",
         None, [
             daily("earth_climate/snow_and_avalanches"), daily("earth_climate/global_warming"),
         ]),
        ("Maps and satellites",
         r"satellite|remote sensing|map\w*|gps|geospatial|earth observation|gis",
         'abs:"remote sensing"', [
             feed("Google Maps Mania", "https://googlemapsmania.blogspot.com/feeds/posts/default"),
             frontiers("remote-sensing"),
         ]),
    ]),
]


COMPANIES = "Latest company research"  # only from the companies themselves, so without general sources


def _name(title):
    return re.sub(r"\W+", "-", title.lower()).strip("-")


TOPICS = {_name(title): {"title": title, "group": group, "words": words, "general": general if title != COMPANIES else [],
                         "own": ([arxiv(search)] if search else []) + own}
          for group, general, topics in GROUPS for title, words, search, own in topics}
USUAL = ["computer-vision", "latest-company-research"]  # until the reader picks some


def write_grid(path):
    """Save the topics for the website's grid."""
    grid = [{"group": group, "topics": [{"id": _name(topic[0]), "title": topic[0]} for topic in topics]}
            for group, _, topics in GROUPS]
    Path(path).write_text(json.dumps(grid, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":  # python -m scraper.sources site/data/topics.json
    write_grid(sys.argv[1])
