# News Hub

One page with the latest stories from your websites, refreshed every hour by GitHub Actions.

## Put it online
1. Push this folder to a GitHub repository (branch `main`). A private repository needs a paid plan for Pages.
2. In the repository: Settings → Pages → Source: **GitHub Actions**.
3. Actions tab → "Update news" → Run workflow.

## The two account timelines
`channels.py` decides what appears under InterestingAF and AmazingNature. Edit its word lists to tune them.

## Experimental tab and the Update button
`experimental.json` lists the hundreds of feeds behind the Experimental tab.
Update reloads the newest published news. To make it collect new stories on demand, create a
fine-grained token (GitHub → Settings → Developer settings) limited to this repository with
"Actions: Read and write", then use "Set up instant updates" at the bottom of the page.

## Add a website
Add a line to `sources.json` under `sources`. The feed is found from the website's address if the site advertises one:

    {"name": "My site", "url": "https://example.org/", "section": "nature"}

`section` is `nature` or `interesting`. If you know the feed address, add it as `"feed"`.

## Run locally
    pip install -r requirements.txt
    python fetch.py
    python -m http.server -d site
