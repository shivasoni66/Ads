# Trace & Thread — Static Technology Blog

A lightweight, static HTML5/CSS3/Vanilla JS technology blog built for programming tutorials, IoT/electronics builds, and drone engineering guides, structured for Cloudflare Pages Direct Upload and Google AdSense integration.

## Folder Structure

- `dist/` — **Final static deployment folder.** Zip the *contents* inside `dist/` (or drag and drop `dist/` directly) in Cloudflare Pages Direct Upload. `index.html` sits at the root of `dist/`.
- `site.json` — Site-wide settings (`site_name`, `base_url`, `contact_email`, `adsense_client`, categories).
- `templates/layout.html` — Shared HTML5 page shell with SEO tags, Google AdSense `<head>` script, navigation, and footer.
- `content/pages/` — Static page fragments (`about.html`, `contact.html`, `privacy-policy.html`, `disclaimer.html`, `404.html`).
- `content/articles/` — Article HTML files with a top `<!--META {...} -->` JSON block.
- `static/` — CSS, Vanilla JS, SVG diagrams, and Cloudflare Pages `_headers`.
- `build.py` — Zero-dependency Python 3 script that regenerates `dist/`, `sitemap.xml`, `robots.txt`, tables of contents, and JSON-LD structured data.
- `verify.py` — Automated check verifying internal links, AdSense `<head>` script presence (exact once per page), SEO metadata, image attributes, and sitemap coverage.

## Deploying to Cloudflare Pages (ZIP Upload)

1. Update `base_url` and `contact_email` in `site.json` to match your Cloudflare Pages URL (or custom domain) and real email address, then run:
   ```powershell
   python build.py
   ```
2. Open the **dist** folder, select everything inside `dist/` (`index.html`, `404.html`, `assets/`, `blog/`, `articles/`, etc.), and compress them into a `.zip` file so `index.html` is at the root of the ZIP archive.
   ```powershell
   Compress-Archive -Path .\dist\* -DestinationPath .\cloudflare-upload.zip -Force
   ```
3. In the Cloudflare Dashboard, go to **Workers & Pages -> Create -> Pages -> Upload assets**, upload the ZIP (or drag the `dist/` folder directly), and deploy.

## Adding a New Article

1. Create a new file in `content/articles/<your-slug>.html` starting with a `<!--META { ... } -->` header (copy an existing article as a template).
2. Run `python build.py` and `python verify.py`.
3. Re-upload the updated `dist/` contents to Cloudflare Pages.

## Google AdSense Notes

- The publisher script (`ca-pub-5356297137891029`) is embedded once in `<head>` of every generated HTML page.
- Marked advertisement containers (`<aside class="ad-container">`) include commented `<ins class="adsbygoogle">` blocks ready to activate after Google reviews and approves the live domain.
