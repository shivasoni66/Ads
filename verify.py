#!/usr/bin/env python3
"""Verify static output in dist/ for links, SEO, AdSense script count, and assets."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
DIST_DIR = ROOT / "dist"
SITE = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
ADSENSE_SRC = (
    f'https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={SITE["adsense_client"]}'
)


class PageInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.h1_count = 0
        self.title = ""
        self._in_title = False
        self.meta_desc = None
        self.canonical = None
        self.og_title = None
        self.og_desc = None
        self.og_url = None
        self.og_image = None
        self.adsense_scripts: list[str] = []
        self.json_ld_blocks: list[str] = []
        self._in_json_ld = False
        self._current_ld: list[str] = []
        self.links: list[str] = []
        self.images: list[dict] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if "id" in attr_map and attr_map["id"]:
            self.ids.add(attr_map["id"])

        if tag == "h1":
            self.h1_count += 1
        elif tag == "title":
            self._in_title = True
        elif tag == "meta":
            name = (attr_map.get("name") or "").lower()
            prop = (attr_map.get("property") or "").lower()
            content = attr_map.get("content") or ""
            if name == "description":
                self.meta_desc = content
            elif prop == "og:title":
                self.og_title = content
            elif prop == "og:description":
                self.og_desc = content
            elif prop == "og:url":
                self.og_url = content
            elif prop == "og:image":
                self.og_image = content
        elif tag == "link":
            rel = (attr_map.get("rel") or "").lower()
            if rel == "canonical":
                self.canonical = attr_map.get("href")
        elif tag == "script":
            src = attr_map.get("src") or ""
            if "adsbygoogle.js" in src:
                self.adsense_scripts.append(src)
            if (attr_map.get("type") or "").lower() == "application/ld+json":
                self._in_json_ld = True
                self._current_ld = []
        elif tag == "a":
            href = attr_map.get("href")
            if href:
                self.links.append(href)
        elif tag == "img":
            self.images.append(attr_map)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "script" and self._in_json_ld:
            self._in_json_ld = False
            self.json_ld_blocks.append("".join(self._current_ld))

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        elif self._in_json_ld:
            self._current_ld.append(data)


def resolve_local_target(href: str, current_html: Path) -> Path | None:
    parsed = urlparse(href)
    if parsed.scheme in ("http", "https", "mailto", "tel") or href.startswith("#"):
        return None
    path_str = parsed.path
    if path_str.startswith("/"):
        candidate = DIST_DIR / path_str.lstrip("/")
    else:
        candidate = current_html.parent / path_str

    if path_str.endswith("/") or candidate.is_dir():
        return candidate / "index.html"
    return candidate


def verify() -> None:
    assert DIST_DIR.is_dir(), "dist/ folder does not exist"
    assert (DIST_DIR / "index.html").is_file(), "dist/index.html missing"
    assert (DIST_DIR / "404.html").is_file(), "dist/404.html missing"
    assert (DIST_DIR / "sitemap.xml").is_file(), "dist/sitemap.xml missing"
    assert (DIST_DIR / "robots.txt").is_file(), "dist/robots.txt missing"

    html_files = sorted(DIST_DIR.rglob("*.html"))
    assert len(html_files) == 16, f"Expected 16 HTML pages (10 core + 5 articles + 404), got {len(html_files)}"

    seen_titles: set[str] = set()
    seen_descriptions: set[str] = set()
    seen_canonicals: set[str] = set()
    page_ids: dict[Path, set[str]] = {}

    for html_path in html_files:
        raw = html_path.read_text(encoding="utf-8")
        inspector = PageInspector()
        inspector.feed(raw)
        rel = html_path.relative_to(DIST_DIR).as_posix()

        assert inspector.h1_count == 1, f"{rel}: expected 1 <h1>, found {inspector.h1_count}"
        assert inspector.title.strip(), f"{rel}: empty <title>"
        assert inspector.meta_desc and len(inspector.meta_desc.strip()) >= 40, f"{rel}: missing/short meta description"
        assert inspector.canonical, f"{rel}: missing canonical URL"
        assert inspector.og_title and inspector.og_desc and inspector.og_url and inspector.og_image, (
            f"{rel}: missing Open Graph tags"
        )

        # Unique title, description, canonical across pages
        assert inspector.title not in seen_titles, f"{rel}: duplicate title {inspector.title!r}"
        assert inspector.meta_desc not in seen_descriptions, f"{rel}: duplicate meta description"
        assert inspector.canonical not in seen_canonicals, f"{rel}: duplicate canonical {inspector.canonical}"
        seen_titles.add(inspector.title)
        seen_descriptions.add(inspector.meta_desc)
        seen_canonicals.add(inspector.canonical)

        # Exact single AdSense script in <head>
        head_match = re.search(r"<head>(.*?)</head>", raw, flags=re.DOTALL | re.IGNORECASE)
        assert head_match, f"{rel}: missing <head>"
        assert len(inspector.adsense_scripts) == 1, (
            f"{rel}: expected 1 AdSense script, found {len(inspector.adsense_scripts)}"
        )
        assert inspector.adsense_scripts[0] == ADSENSE_SRC, (
            f"{rel}: unexpected AdSense src {inspector.adsense_scripts[0]}"
        )
        assert ADSENSE_SRC in head_match.group(1), f"{rel}: AdSense script must be inside <head>"

        # Valid JSON-LD where present
        for ld_raw in inspector.json_ld_blocks:
            parsed_ld = json.loads(ld_raw)
            assert "@context" in parsed_ld and "@type" in parsed_ld, f"{rel}: invalid JSON-LD"

        # Image attributes & existence
        for img in inspector.images:
            src = img.get("src", "")
            assert img.get("alt", "").strip(), f"{rel}: image missing alt text ({src})"
            assert img.get("width") and img.get("height"), f"{rel}: image missing width/height ({src})"
            target = resolve_local_target(src, html_path)
            assert target is not None and target.is_file(), f"{rel}: broken image src {src}"

        page_ids[html_path] = inspector.ids

    # Second pass: verify every internal link & anchor fragment resolves
    for html_path in html_files:
        inspector = PageInspector()
        inspector.feed(html_path.read_text(encoding="utf-8"))
        rel = html_path.relative_to(DIST_DIR).as_posix()
        for href in inspector.links:
            parsed = urlparse(href)
            if parsed.scheme in ("http", "https", "mailto", "tel"):
                continue
            if href.startswith("#"):
                frag = href[1:]
                assert frag in page_ids[html_path], f"{rel}: missing local anchor #{frag}"
                continue
            target = resolve_local_target(href, html_path)
            assert target is not None and target.exists(), f"{rel}: broken link {href} -> {target}"
            if parsed.fragment and target in page_ids:
                assert parsed.fragment in page_ids[target], (
                    f"{rel}: broken anchor {href} (missing #{parsed.fragment})"
                )

    # Verify sitemap.xml matches all 15 indexable pages (10 core + 5 articles, excluding 404.html)
    tree = ET.parse(DIST_DIR / "sitemap.xml")
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [el.text for el in tree.findall("sm:url/sm:loc", ns)]
    assert len(locs) == 15, f"Expected 15 sitemap URLs, got {len(locs)}"
    base = SITE["base_url"].rstrip("/")
    for loc in locs:
        assert loc and loc.startswith(base), f"Bad sitemap loc: {loc}"
        rel_part = loc[len(base):]
        local_target = DIST_DIR / rel_part.lstrip("/") / "index.html"
        assert local_target.is_file(), f"Sitemap URL missing file: {loc} -> {local_target}"

    robots_txt = (DIST_DIR / "robots.txt").read_text(encoding="utf-8")
    assert f"Sitemap: {base}/sitemap.xml" in robots_txt, "robots.txt missing Sitemap directive"

    svg_files = sorted(DIST_DIR.rglob("*.svg"))
    assert len(svg_files) >= 5, "Expected SVG assets in dist/"
    for svg_path in svg_files:
        ET.fromstring(svg_path.read_text(encoding="utf-8"))

    print(f"VERIFICATION PASSED: {len(html_files)} HTML pages, {len(locs)} sitemap URLs, {len(svg_files)} SVGs, 0 broken links.")


if __name__ == "__main__":
    verify()
