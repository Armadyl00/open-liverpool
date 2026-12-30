# Publishing on GitHub Pages

The [Publish workflow](../.github/workflows/publish.yml) builds the site from `main` and puts it on GitHub Pages. It only runs when someone starts it, and it does nothing until `PUBLISH` is set.

## Set it up

1. In the repository's **Settings → Pages**, set the source to **GitHub Actions**. On GitHub's free plan the repository has to be public.
2. In **Settings → Secrets and variables → Actions → Variables**, add:
   - `SITE_URL`: the site's full address, such as `https://example.org/`. It goes into the sitemap, link previews and each page's canonical address.
   - `PUBLISH`: `on`
3. For your own domain, enter it in **Settings → Pages** before adding its DNS records, then turn on **Enforce HTTPS**. A `CNAME` file isn't needed.

## Publish

Open **Actions → Publish → Run workflow** and choose `main`. The workflow doesn't run the tests, so only merge changes that have passed them.

To stop publishing, delete `PUBLISH`. That leaves the current site up. To take the site down, unpublish it in **Settings → Pages**.
