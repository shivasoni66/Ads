# Trace & Thread — Static Technology Blog

A lightweight HTML5, CSS3, and Vanilla JavaScript technology blog covering programming guides, IoT & electronics builds, and drone technology, structured directly at the repository root for zero-build Cloudflare Pages Git deployment.

## Repository Structure

```text
Ads/
├── index.html
├── about.html
├── contact.html
├── privacy-policy.html
├── terms-and-conditions.html
├── disclaimer.html
├── 404.html
├── robots.txt
├── sitemap.xml
├── ads.txt
├── _headers
├── assets/
│   ├── css/
│   │   └── style.css
│   ├── js/
│   │   └── script.js
│   └── images/
├── articles/
│   ├── index.html
│   └── [article directories]
├── blog/
├── tutorials/
├── programming/
├── iot-electronics/
└── drone-technology/
```

## Cloudflare Pages Deployment Settings (Git Integration)

- **Production branch:** `main`
- **Build command:** `exit 0`
- **Build output directory:** `.`
- **Root directory:** `/` (repository root)

No Node.js, Python, or bundler build step is required to serve or deploy this repository.

## Google AdSense Integration

- Publisher ID `ca-pub-5356297137891029` is embedded once in `<head>` across every HTML page and declared in `ads.txt`.
- Marked `.ad-container` slots include commented `<ins class="adsbygoogle">` templates ready for live `data-ad-slot` unit IDs after Google AdSense approval.
