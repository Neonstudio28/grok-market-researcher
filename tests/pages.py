FILLER = (
    "We help small teams ship their reports on time with less manual work and fewer "
    "mistakes, using one shared workspace that everyone on the team can learn in a day."
)


def page(title, headline, price, cta="Start free trial", extra="", nav=""):
    return f"""<!doctype html><html><head><title>{title}</title>
<meta name="description" content="{title} description"></head><body>
<nav><a href="/">Home</a><a href="/pricing">Pricing</a>{nav}</nav>
<h1>{headline}</h1><p>{FILLER}</p>
<h3>Pro</h3><div><span>{price}</span><span>/month</span></div>
<a href="/signup">{cta}</a>{extra}
<script>var hidden = "$999 should never be read";</script></body></html>"""


FEED = """<?xml version="1.0"?><rss version="2.0"><channel><title>Blog</title>
{items}</channel></rss>"""


def item(slug, title):
    return f"<item><title>{title}</title><link>https://example.com/{slug}</link></item>"
