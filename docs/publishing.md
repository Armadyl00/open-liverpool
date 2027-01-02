# Publishing on Cloudflare

The [Publish workflow](../.github/workflows/publish.yml) builds the site from `main` and sends it to Cloudflare as static files. [wrangler.jsonc](../wrangler.jsonc) holds the hosting settings. It runs after every merge to `main`, and it does nothing until `PUBLISH` is set.

## Set it up

1. Add your domain to Cloudflare, then put it in `wrangler.jsonc` under `routes`. Cloudflare creates the DNS record and HTTPS certificate on the first publish.
2. Create a Cloudflare API token with **Workers Scripts: Edit** and **Account Settings: Read** for your account, and **Workers Routes: Edit** and **DNS: Edit** for that domain only.
3. In **Settings → Environments**, create `cloudflare` and allow only the `main` branch. Add the secrets `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` to it.
4. In **Settings → Secrets and variables → Actions → Variables**, add:
   - `SITE_URL`: the site's full address, such as `https://example.org/`. It goes into the sitemap, link previews and each page's canonical address.
   - `PUBLISH`: `on`
5. In Cloudflare, turn on **Always Use HTTPS**. If you use `www`, add a proxied DNS record and a redirect rule for it.

Cloudflare Web Analytics is turned on in the Cloudflare dashboard. The workflow sets `ANALYTICS=cloudflare`, which lets browsers run its script. If you leave it off, remove that line and change the privacy note in `site/js/pages/sources.js`.

## Publish

Merging a pull request publishes it. The workflow doesn't run the tests, so protect `main` and require them to pass before merging. To publish again without a change, open **Actions → Publish → Run workflow** and choose `main`.

To go back to an earlier version, open the Worker's **Deployments** in Cloudflare and roll back. To stop publishing, delete `PUBLISH`. That leaves the current site up.

The Pages build stores runtime files in one content-addressed release directory. Each data registration must match the page release, so an older tab cannot silently load newer positional tables. If the old release is no longer deployed, reload the page. The source files and offline bundle are unchanged.
