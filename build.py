#!/usr/bin/env python3
"""Minimal zero-dependency static site generator for Trace & Thread."""

from __future__ import annotations

import html
import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
CONTENT_DIR = ROOT / "content"
ARTICLES_DIR = CONTENT_DIR / "articles"
PAGES_DIR = CONTENT_DIR / "pages"
TEMPLATES_DIR = ROOT / "templates"
STATIC_DIR = ROOT / "static"
DIST_DIR = ROOT / "dist"


def load_site_config() -> dict:
    return json.loads((ROOT / "site.json").read_text(encoding="utf-8"))


def slugify(text: str) -> str:
    clean = re.sub(r"<[^>]+>", "", text)
    clean = html.unescape(clean).lower().strip()
    clean = re.sub(r"[^a-z0-9]+", "-", clean).strip("-")
    return clean or "section"


def format_date(iso_date: str) -> str:
    dt = datetime.strptime(iso_date, "%Y-%m-%d")
    return dt.strftime("%b %d, %Y").replace(" 0", " ")


def estimate_reading_time(html_body: str) -> int:
    text = re.sub(r"<[^>]+>", " ", html_body)
    words = len(text.split())
    return max(1, round(words / 200))


def word_count(html_body: str) -> int:
    text = re.sub(r"<[^>]+>", " ", html_body)
    return len(text.split())


def inject_heading_ids_and_toc(body_html: str) -> tuple[str, list[dict]]:
    headings: list[dict] = []
    seen_ids: dict[str, int] = {}

    def replace_heading(match: re.Match[str]) -> str:
        tag = match.group(1)
        attrs = match.group(2) or ""
        inner = match.group(3)
        plain = html.unescape(re.sub(r"<[^>]+>", "", inner)).strip()
        id_match = re.search(r'\bid=["\']([^"\']+)["\']', attrs)
        if id_match:
            hid = id_match.group(1)
        else:
            base = slugify(plain)
            count = seen_ids.get(base, 0) + 1
            seen_ids[base] = count
            hid = base if count == 1 else f"{base}-{count}"
            attrs = f'{attrs} id="{hid}"'
        headings.append({"level": int(tag[1]), "id": hid, "text": plain})
        return f"<{tag}{attrs}>{inner}</{tag}>"

    updated = re.sub(
        r"<(h[23])([^>]*)>(.*?)</\1>",
        replace_heading,
        body_html,
        flags=re.DOTALL | re.IGNORECASE,
    )
    return updated, headings


def render_toc(headings: list[dict]) -> str:
    if len(headings) < 3:
        return ""
    items = []
    for item in headings:
        cls = "toc-sub" if item["level"] == 3 else "toc-main"
        items.append(
            f'<li class="{cls}"><a href="#{html.escape(item["id"])}">'
            f'{html.escape(item["text"])}</a></li>'
        )
    return (
        '<nav class="toc" aria-label="Table of contents">\n'
        '  <p class="toc-title">In this article</p>\n'
        '  <ol class="toc-list">\n'
        + "\n".join(f"    {i}" for i in items)
        + "\n  </ol>\n</nav>"
    )


def parse_article(path: Path, site: dict) -> dict:
    raw = path.read_text(encoding="utf-8")
    match = re.match(r"^\s*<!--META\s*(\{.*?\})\s*-->\s*(.*)$", raw, flags=re.DOTALL)
    if not match:
        raise ValueError(f"Article missing <!--META {{...}} --> header: {path}")
    meta = json.loads(match.group(1))
    body_raw = match.group(2).strip()
    body_html, headings = inject_heading_ids_and_toc(body_raw)

    cat_map = {c["slug"]: c for c in site["categories"]}
    cat_slug = meta["category_slug"]
    if cat_slug not in cat_map:
        raise ValueError(f"Unknown category_slug '{cat_slug}' in {path}")
    cat = cat_map[cat_slug]

    slug = meta["slug"]
    url = f"/articles/{slug}/"
    return {
        "slug": slug,
        "url": url,
        "canonical_url": f'{site["base_url"].rstrip("/")}{url}',
        "title": meta["title"],
        "description": meta["description"],
        "excerpt": meta.get("excerpt", meta["description"]),
        "author": meta.get("author", site["author_name"]),
        "published_date": meta["published_date"],
        "updated_date": meta.get("updated_date", ""),
        "category_slug": cat_slug,
        "category_name": cat["name"],
        "category_url": cat["url"],
        "is_tutorial": bool(meta.get("is_tutorial", False)),
        "featured": bool(meta.get("featured", False)),
        "difficulty": meta.get("difficulty", "Intermediate"),
        "image": meta.get("image", "/assets/images/og-cover.svg"),
        "image_alt": meta.get("image_alt", meta["title"]),
        "image_caption": meta.get("image_caption", ""),
        "image_width": int(meta.get("image_width", 800)),
        "image_height": int(meta.get("image_height", 400)),
        "reading_time": estimate_reading_time(body_html),
        "word_count": word_count(body_html),
        "headings": headings,
        "toc_html": render_toc(headings),
        "body_html": body_html,
    }


def render_ad_slot(slot_name: str, site: dict) -> str:
    client = html.escape(site["adsense_client"])
    label = html.escape(slot_name)
    return (
        f'<aside class="ad-container" aria-label="Advertisement">\n'
        f'  <span class="ad-label">Advertisement</span>\n'
        f'  <div class="ad-slot-box" data-ad-position="{label}">\n'
        f'    <p class="ad-placeholder-note">Google AdSense display unit ({label})</p>\n'
        f'    <!-- Replace the placeholder above with an AdSense ad unit after approval:\n'
        f'    <ins class="adsbygoogle"\n'
        f'         style="display:block"\n'
        f'         data-ad-client="{client}"\n'
        f'         data-ad-slot="YOUR_AD_SLOT_ID"\n'
        f'         data-ad-format="auto"\n'
        f'         data-full-width-responsive="true"></ins>\n'
        f'    <script>\n'
        f'         (adsbygoogle = window.adsbygoogle || []).push({{}});\n'
        f'    </script>\n'
        f'    -->\n'
        f'  </div>\n'
        f'</aside>'
    )


def render_article_card(article: dict, show_image: bool = False, lazy_image: bool = True) -> str:
    img_html = ""
    if show_image:
        lazy_attr = ' loading="lazy"' if lazy_image else ""
        img_html = (
            f'<a class="card-media" href="{article["url"]}">'
            f'<img src="{html.escape(article["image"])}" '
            f'alt="{html.escape(article["image_alt"])}" '
            f'width="{article["image_width"]}" height="{article["image_height"]}"'
            f'{lazy_attr} decoding="async"></a>'
        )
    tutorial_badge = (
        '<span class="tag tag-tutorial">Tutorial</span>'
        if article["is_tutorial"]
        else ""
    )
    return (
        f'<article class="article-card" data-category="{html.escape(article["category_slug"])}" '
        f'data-tutorial="{str(article["is_tutorial"]).lower()}">\n'
        f'  {img_html}\n'
        f'  <div class="card-body">\n'
        f'    <div class="card-meta">\n'
        f'      <a class="tag" href="{article["category_url"]}">{html.escape(article["category_name"])}</a>\n'
        f'      {tutorial_badge}\n'
        f'      <time datetime="{article["published_date"]}">{format_date(article["published_date"])}</time>\n'
        f'      <span>&middot; {article["reading_time"]} min read</span>\n'
        f'    </div>\n'
        f'    <h3 class="card-title"><a href="{article["url"]}">{html.escape(article["title"])}</a></h3>\n'
        f'    <p class="card-excerpt">{html.escape(article["excerpt"])}</p>\n'
        f'  </div>\n'
        f'</article>'
    )


def render_nav_links(active_url: str) -> str:
    nav_items = [
        ("Home", "/"),
        ("Blog", "/blog/"),
        ("Tutorials", "/tutorials/"),
        ("Programming", "/programming/"),
        ("IoT & Electronics", "/iot-electronics/"),
        ("Drone Technology", "/drone-technology/"),
        ("About", "/about/"),
        ("Contact", "/contact/"),
    ]
    out = []
    for label, href in nav_items:
        current = ' aria-current="page"' if active_url == href else ""
        cls = ' class="is-active"' if active_url == href else ""
        out.append(f'<li><a href="{href}"{cls}{current}>{html.escape(label)}</a></li>')
    return "\n          ".join(out)


def json_ld_script(data: dict | list) -> str:
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    return f'<script type="application/ld+json">\n{payload}\n</script>'


def render_page(
    layout: str,
    site: dict,
    *,
    rel_path: str,
    url_path: str,
    title: str,
    description: str,
    content: str,
    og_type: str = "website",
    og_image: str = "/assets/images/og-cover.svg",
    article_og_meta: str = "",
    structured_data: str = "",
    robots_meta: str = '<meta name="robots" content="index, follow">',
) -> str:
    base = site["base_url"].rstrip("/")
    canonical_url = f"{base}{url_path}"
    full_og_image = og_image if og_image.startswith("http") else f"{base}{og_image}"
    replacements = {
        "{{lang}}": html.escape(site["language"]),
        "{{title}}": html.escape(title),
        "{{og_title}}": html.escape(title),
        "{{description}}": html.escape(description),
        "{{robots_meta}}": robots_meta,
        "{{canonical_url}}": html.escape(canonical_url),
        "{{og_type}}": html.escape(og_type),
        "{{site_name}}": html.escape(site["site_name"]),
        "{{og_image}}": html.escape(full_og_image),
        "{{article_og_meta}}": article_og_meta,
        "{{adsense_client}}": html.escape(site["adsense_client"]),
        "{{structured_data}}": structured_data,
        "{{nav_links}}": render_nav_links(url_path),
        "{{content}}": content,
        "{{tagline}}": html.escape(site["tagline"]),
        "{{contact_email}}": html.escape(site["contact_email"]),
        "{{copyright_year}}": html.escape(site["copyright_year"]),
    }
    output = re.sub(
        r"\{\{([a-z_]+)\}\}",
        lambda m: replacements.get(m.group(0), m.group(0)),
        layout,
    )

    target = DIST_DIR / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(output, encoding="utf-8")
    return canonical_url


def read_page_fragment(name: str, site: dict) -> str:
    raw = (PAGES_DIR / name).read_text(encoding="utf-8")
    return (
        raw.replace("{{site_name}}", html.escape(site["site_name"]))
        .replace("{{contact_email}}", html.escape(site["contact_email"]))
        .replace("{{base_url}}", html.escape(site["base_url"].rstrip("/")))
    )


def select_related(article: dict, all_articles: list[dict], limit: int = 3) -> list[dict]:
    others = [a for a in all_articles if a["slug"] != article["slug"]]
    others.sort(
        key=lambda a: (
            a["category_slug"] == article["category_slug"],
            a["is_tutorial"] == article["is_tutorial"],
            a["published_date"],
        ),
        reverse=True,
    )
    return others[:limit]


def render_share_links(article: dict) -> str:
    encoded_url = quote(article["canonical_url"], safe="")
    encoded_title = quote(article["title"], safe="")
    return (
        '<div class="share-bar" aria-label="Share this article">\n'
        '  <span class="share-label">Share:</span>\n'
        f'  <a class="share-btn" href="https://twitter.com/intent/tweet?url={encoded_url}&amp;text={encoded_title}" '
        f'target="_blank" rel="noopener noreferrer">X / Twitter</a>\n'
        f'  <a class="share-btn" href="https://www.linkedin.com/sharing/share-offsite/?url={encoded_url}" '
        f'target="_blank" rel="noopener noreferrer">LinkedIn</a>\n'
        f'  <a class="share-btn" href="https://www.reddit.com/submit?url={encoded_url}&amp;title={encoded_title}" '
        f'target="_blank" rel="noopener noreferrer">Reddit</a>\n'
        f'  <a class="share-btn" href="mailto:?subject={encoded_title}&amp;body={encoded_url}">Email</a>\n'
        f'  <button class="share-btn copy-link-btn" type="button" data-copy-url="{html.escape(article["canonical_url"])}">Copy link</button>\n'
        '  <span class="copy-status" role="status" aria-live="polite"></span>\n'
        '</div>'
    )


def build_home_content(site: dict, articles: list[dict]) -> str:
    featured = [a for a in articles if a["featured"]][:2]
    latest = articles[:5]
    tutorials = [a for a in articles if a["is_tutorial"]][:3]

    cat_counts: dict[str, int] = {}
    for a in articles:
        cat_counts[a["category_slug"]] = cat_counts.get(a["category_slug"], 0) + 1

    featured_cards = "\n".join(
        render_article_card(a, show_image=True, lazy_image=(i > 0))
        for i, a in enumerate(featured)
    )
    latest_cards = "\n".join(render_article_card(a, show_image=False) for a in latest)
    tutorial_cards = "\n".join(render_article_card(a, show_image=False) for a in tutorials)

    cat_cards = []
    for cat in site["categories"]:
        count = cat_counts.get(cat["slug"], 0)
        label = "article" if count == 1 else "articles"
        cat_cards.append(
            f'<a class="category-card" href="{cat["url"]}">\n'
            f'  <h3>{html.escape(cat["name"])}</h3>\n'
            f'  <p>{html.escape(cat["description"])}</p>\n'
            f'  <span class="category-count">{count} {label} &rarr;</span>\n'
            f'</a>'
        )

    return f"""
<section class="hero container">
  <p class="eyebrow">Engineering &amp; Hardware Notes</p>
  <h1>{html.escape(site["site_name"])}</h1>
  <p class="lead">{html.escape(site["tagline"])}</p>
  <div class="hero-actions">
    <a class="btn btn-primary" href="/blog/">Browse all articles</a>
    <a class="btn btn-secondary" href="/tutorials/">Step-by-step tutorials</a>
  </div>
</section>

<section class="section container">
  <div class="section-header">
    <h2>Featured Articles</h2>
    <a class="section-link" href="/blog/">View archive &rarr;</a>
  </div>
  <div class="grid-2">
    {featured_cards}
  </div>
</section>

<div class="container">
  {render_ad_slot("home-mid-leaderboard", site)}
</div>

<section class="section container">
  <div class="section-header">
    <h2>Latest Articles</h2>
    <a class="section-link" href="/blog/">All posts ({len(articles)}) &rarr;</a>
  </div>
  <div class="article-list">
    {latest_cards}
  </div>
</section>

<section class="section container">
  <div class="section-header">
    <h2>Technology Categories</h2>
  </div>
  <div class="grid-3">
    {"".join(cat_cards)}
  </div>
</section>

<section class="section container">
  <div class="section-header">
    <h2>Popular Tutorials</h2>
    <a class="section-link" href="/tutorials/">All tutorials &rarr;</a>
  </div>
  <div class="grid-3">
    {tutorial_cards}
  </div>
</section>
""".strip()


def build_blog_content(site: dict, articles: list[dict]) -> str:
    cards = "\n".join(
        render_article_card(a, show_image=True, lazy_image=(i >= 2))
        for i, a in enumerate(articles)
    )
    return f"""
<section class="page-header container">
  <p class="eyebrow">Archive</p>
  <h1>All Technical Articles</h1>
  <p class="lead">Complete index of programming guides, IoT builds, and autonomous flight tutorials.</p>
</section>

<section class="container">
  <div class="filter-bar" role="region" aria-label="Filter articles">
    <div class="filter-buttons">
      <button class="filter-btn is-active" type="button" data-filter="all">All ({len(articles)})</button>
      <button class="filter-btn" type="button" data-filter="programming">Programming</button>
      <button class="filter-btn" type="button" data-filter="iot-electronics">IoT &amp; Electronics</button>
      <button class="filter-btn" type="button" data-filter="drone-technology">Drone Technology</button>
      <button class="filter-btn" type="button" data-filter="tutorial">Tutorials Only</button>
    </div>
    <div class="filter-search">
      <label class="sr-only" for="article-search">Search articles</label>
      <input id="article-search" type="search" placeholder="Filter by keyword (e.g. ESP32, Pixhawk, C++)">
    </div>
  </div>

  {render_ad_slot("blog-top-leaderboard", site)}

  <div class="grid-2" id="blog-article-grid">
    {cards}
  </div>
  <p id="no-filter-results" class="empty-state" hidden>No articles matched your current filter. Try clearing the search box.</p>
</section>
""".strip()


def build_collection_content(
    site: dict,
    *,
    eyebrow: str,
    title: str,
    lead: str,
    intro_html: str,
    articles: list[dict],
    slot_name: str,
) -> str:
    cards = "\n".join(
        render_article_card(a, show_image=True, lazy_image=(i >= 2))
        for i, a in enumerate(articles)
    )
    return f"""
<section class="page-header container">
  <p class="eyebrow">{html.escape(eyebrow)}</p>
  <h1>{html.escape(title)}</h1>
  <p class="lead">{html.escape(lead)}</p>
  {intro_html}
</section>

<div class="container">
  {render_ad_slot(slot_name, site)}
</div>

<section class="section container">
  <div class="section-header">
    <h2>Published Guides ({len(articles)})</h2>
  </div>
  <div class="grid-2">
    {cards}
  </div>
</section>
""".strip()


def build_article_page(article: dict, all_articles: list[dict], site: dict) -> tuple[str, str, str]:
    updated_html = ""
    modified_og = ""
    if article["updated_date"]:
        updated_html = (
            f'<span>&middot; Updated <time datetime="{article["updated_date"]}">'
            f'{format_date(article["updated_date"])}</time></span>'
        )
        modified_og = f'<meta property="article:modified_time" content="{article["updated_date"]}">'

    article_og = (
        f'<meta property="article:published_time" content="{article["published_date"]}">\n'
        f'  <meta property="article:section" content="{html.escape(article["category_name"])}">'
        + (f"\n  {modified_og}" if modified_og else "")
    )

    caption_html = (
        f'<figcaption>{html.escape(article["image_caption"])}</figcaption>'
        if article["image_caption"]
        else ""
    )

    related = select_related(article, all_articles, limit=3)
    related_cards = "\n".join(render_article_card(r, show_image=False) for r in related)

    content = f"""
<article class="article-shell container">
  <nav class="breadcrumbs" aria-label="Breadcrumb">
    <a href="/">Home</a>
    <span aria-hidden="true">/</span>
    <a href="{article["category_url"]}">{html.escape(article["category_name"])}</a>
    <span aria-hidden="true">/</span>
    <span aria-current="page">{html.escape(article["title"])}</span>
  </nav>

  <header class="article-header">
    <div class="article-tags">
      <a class="tag" href="{article["category_url"]}">{html.escape(article["category_name"])}</a>
      { '<span class="tag tag-tutorial">Tutorial</span>' if article["is_tutorial"] else '' }
    </div>
    <h1>{html.escape(article["title"])}</h1>
    <p class="article-subtitle">{html.escape(article["description"])}</p>
    <div class="article-meta">
      <span>By <strong>{html.escape(article["author"])}</strong></span>
      <span>&middot; Published <time datetime="{article["published_date"]}">{format_date(article["published_date"])}</time></span>
      {updated_html}
      <span>&middot; {article["reading_time"]} min read</span>
    </div>
  </header>

  <figure class="article-figure">
    <img src="{html.escape(article["image"])}" alt="{html.escape(article["image_alt"])}"
         width="{article["image_width"]}" height="{article["image_height"]}" decoding="async">
    {caption_html}
  </figure>

  {render_ad_slot("article-top-banner", site)}

  <div class="article-layout">
    <div class="article-content">
      {article["toc_html"]}
      {article["body_html"]}
      <hr class="section-divider">
      {render_share_links(article)}
    </div>
  </div>

  {render_ad_slot("article-bottom-banner", site)}

  <section class="related-section" aria-label="Related articles">
    <h2>Related Articles</h2>
    <div class="grid-3">
      {related_cards}
    </div>
  </section>
</article>
""".strip()

    base = site["base_url"].rstrip("/")
    blog_posting_ld = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": article["title"],
        "description": article["description"],
        "image": f'{base}{article["image"]}',
        "datePublished": article["published_date"],
        "dateModified": article["updated_date"] or article["published_date"],
        "author": {
            "@type": "Organization",
            "name": article["author"],
        },
        "publisher": {
            "@type": "Organization",
            "name": site["site_name"],
            "url": base,
            "logo": {
                "@type": "ImageObject",
                "url": f"{base}/assets/images/favicon.svg",
            },
        },
        "mainEntityOfPage": {
            "@type": "WebPage",
            "@id": article["canonical_url"],
        },
        "articleSection": article["category_name"],
        "wordCount": article["word_count"],
    }
    breadcrumb_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{base}/"},
            {
                "@type": "ListItem",
                "position": 2,
                "name": article["category_name"],
                "item": f'{base}{article["category_url"]}',
            },
            {
                "@type": "ListItem",
                "position": 3,
                "name": article["title"],
                "item": article["canonical_url"],
            },
        ],
    }
    ld_html = json_ld_script(blog_posting_ld) + "\n  " + json_ld_script(breadcrumb_ld)
    return content, article_og, ld_html


def write_sitemap_and_robots(site: dict, urls: list[tuple[str, str, str]]) -> None:
    base = site["base_url"].rstrip("/")
    entries = []
    for loc, lastmod, priority in urls:
        entries.append(
            "  <url>\n"
            f"    <loc>{html.escape(loc)}</loc>\n"
            f"    <lastmod>{lastmod}</lastmod>\n"
            f"    <priority>{priority}</priority>\n"
            "  </url>"
        )
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(entries)
        + "\n</urlset>\n"
    )
    (DIST_DIR / "sitemap.xml").write_text(sitemap, encoding="utf-8")

    robots = (
        "User-agent: *\n"
        "Allow: /\n\n"
        f"Sitemap: {base}/sitemap.xml\n"
    )
    (DIST_DIR / "robots.txt").write_text(robots, encoding="utf-8")


def main() -> None:
    site = load_site_config()
    layout = (TEMPLATES_DIR / "layout.html").read_text(encoding="utf-8")

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copytree(STATIC_DIR, DIST_DIR, dirs_exist_ok=True)

    articles = [parse_article(p, site) for p in sorted(ARTICLES_DIR.glob("*.html"))]
    articles.sort(key=lambda a: a["published_date"], reverse=True)
    latest_date = articles[0]["published_date"] if articles else "2026-12-07"

    base = site["base_url"].rstrip("/")
    sitemap_urls: list[tuple[str, str, str]] = []

    # 1. Home
    home_ld = json_ld_script(
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": site["site_name"],
            "url": f"{base}/",
            "description": site["description"],
        }
    ) + "\n  " + json_ld_script(
        {
            "@context": "https://schema.org",
            "@type": "Organization",
            "name": site["site_name"],
            "url": f"{base}/",
            "email": site["contact_email"],
            "logo": f"{base}/assets/images/favicon.svg",
        }
    )
    url = render_page(
        layout,
        site,
        rel_path="index.html",
        url_path="/",
        title=f'{site["site_name"]} — Programming, IoT & Drone Engineering Blog',
        description=site["description"],
        content=build_home_content(site, articles),
        structured_data=home_ld,
    )
    sitemap_urls.append((url, latest_date, "1.0"))

    # 2. Blog
    url = render_page(
        layout,
        site,
        rel_path="blog/index.html",
        url_path="/blog/",
        title=f'Blog — All Technical Articles | {site["site_name"]}',
        description="Browse all technical articles covering C, C++, Java, JavaScript, ESP32 IoT electronics, and Pixhawk drone systems.",
        content=build_blog_content(site, articles),
    )
    sitemap_urls.append((url, latest_date, "0.9"))

    # 3. Tutorials
    tutorial_articles = [a for a in articles if a["is_tutorial"]]
    url = render_page(
        layout,
        site,
        rel_path="tutorials/index.html",
        url_path="/tutorials/",
        title=f'Step-by-Step Technical Tutorials | {site["site_name"]}',
        description="Hands-on engineering tutorials covering C++ memory safety, ESP32 MQTT sensors, and Pixhawk flight controller calibration.",
        content=build_collection_content(
            site,
            eyebrow="Tutorials",
            title="Step-by-Step Technical Tutorials",
            lead="Practical walkthroughs with complete wiring diagrams, reproducible code, and bench verification steps.",
            intro_html='<p class="intro-note">Each tutorial lists prerequisites, hardware safety notes, and common failure modes alongside working source examples.</p>',
            articles=tutorial_articles,
            slot_name="tutorials-leaderboard",
        ),
    )
    sitemap_urls.append((url, latest_date, "0.8"))

    # 4, 5, 6. Categories: Programming, IoT & Electronics, Drone Technology
    cat_intros = {
        "programming": '<p class="intro-note">Topics covered: C, C++ memory &amp; RAII, Java concurrency and Virtual Threads, and JavaScript async internals.</p>',
        "iot-electronics": '<p class="intro-note">Topics covered: ESP32, Arduino, I2C/SPI sensor interfacing, low-power sleep budgets, and MQTT telemetry.</p>',
        "drone-technology": '<p class="intro-note">Topics covered: Pixhawk flight controllers, GNSS/compass calibration, telemetry links, and safe pre-arm verification.</p>',
    }
    for cat in site["categories"]:
        cat_articles = [a for a in articles if a["category_slug"] == cat["slug"]]
        rel = f'{cat["slug"]}/index.html'
        url = render_page(
            layout,
            site,
            rel_path=rel,
            url_path=cat["url"],
            title=f'{cat["name"]} Guides & Articles | {site["site_name"]}',
            description=cat["description"],
            content=build_collection_content(
                site,
                eyebrow="Category",
                title=cat["name"],
                lead=cat["description"],
                intro_html=cat_intros.get(cat["slug"], ""),
                articles=cat_articles,
                slot_name=f'{cat["slug"]}-leaderboard',
            ),
        )
        sitemap_urls.append((url, latest_date, "0.8"))

    # 7, 8, 9, 10. Info & Policy pages
    static_pages = [
        (
            "about/index.html",
            "/about/",
            "about.html",
            f'About Us | {site["site_name"]}',
            f'Learn about {site["site_name"]}, our engineering focus on programming, embedded electronics, and drone systems, and our editorial standards.',
            "0.6",
        ),
        (
            "contact/index.html",
            "/contact/",
            "contact.html",
            f'Contact Us | {site["site_name"]}',
            f'Get in touch with {site["site_name"]} for technical corrections, article feedback, or general inquiries.',
            "0.6",
        ),
        (
            "privacy-policy/index.html",
            "/privacy-policy/",
            "privacy-policy.html",
            f'Privacy Policy | {site["site_name"]}',
            f'Privacy policy for {site["site_name"]}, detailing cookies, Google AdSense advertising, hosting logs, and user privacy rights.',
            "0.4",
        ),
        (
            "disclaimer/index.html",
            "/disclaimer/",
            "disclaimer.html",
            f'Disclaimer | {site["site_name"]}',
            f'Educational disclaimer, electronics and UAV safety notice, and advertising disclosure for {site["site_name"]}.',
            "0.4",
        ),
    ]
    for rel_path, url_path, frag, title, desc, prio in static_pages:
        url = render_page(
            layout,
            site,
            rel_path=rel_path,
            url_path=url_path,
            title=title,
            description=desc,
            content=read_page_fragment(frag, site),
        )
        sitemap_urls.append((url, latest_date, prio))

    # 11. Articles
    for article in articles:
        content_html, article_og, ld_html = build_article_page(article, articles, site)
        url = render_page(
            layout,
            site,
            rel_path=f'articles/{article["slug"]}/index.html',
            url_path=article["url"],
            title=f'{article["title"]} | {site["site_name"]}',
            description=article["description"],
            content=content_html,
            og_type="article",
            og_image=article["image"],
            article_og_meta=article_og,
            structured_data=ld_html,
        )
        sitemap_urls.append(
            (url, article["updated_date"] or article["published_date"], "0.9")
        )

    # 12. Custom 404 page
    render_page(
        layout,
        site,
        rel_path="404.html",
        url_path="/404.html",
        title=f'Page Not Found (404) | {site["site_name"]}',
        description="The requested page could not be found. Browse our latest programming, IoT, and drone technology articles.",
        content=read_page_fragment("404.html", site),
        robots_meta='<meta name="robots" content="noindex, follow">',
    )

    write_sitemap_and_robots(site, sitemap_urls)
    print(f"Built {len(sitemap_urls)} indexable pages + 404.html into {DIST_DIR}")


if __name__ == "__main__":
    main()
