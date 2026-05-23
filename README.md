# 🕷️ Enhanced Web Crawler

A powerful web crawler that searches for specified keywords in URLs, page content, and redirect chains across any website.

## Features

- **Keyword Detection** — finds keywords in URLs, page content, meta-redirects, and JS redirects
- **Affiliate Link Tracking** — follows URL shorteners, Awin links, and redirect chains
- **Three Crawl Modes** — Quick (5 pages), Standard (150), Complete (5,000)
- **CSV Export** — download a full report of all matches
- **Real-time Progress** — live crawl log and progress bar

## Deployment on Streamlit Community Cloud

1. Push this repository to GitHub.
2. Go to [share.streamlit.io](https://share.streamlit.io).
3. Click **New app** → select your repo → set **Main file path** to `acrawlerweb.py`.
4. Click **Deploy**.

## Run Locally

```bash
pip install -r requirements.txt
streamlit run acrawlerweb.py
```

## Files

| File | Purpose |
|------|---------|
| `acrawlerweb.py` | Main Streamlit app |
| `acrawler.py` | Original Tkinter version (reference) |
| `requirements.txt` | Python dependencies |
| `.streamlit/config.toml` | Theme & server config |
