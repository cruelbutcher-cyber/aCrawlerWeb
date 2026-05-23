#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
acrawlerweb.py – Enhanced Web Crawler with Streamlit Web UI
Searches for specified keywords in URLs, content, and redirects on a website.
Deployed on Streamlit Community Cloud.
"""
import streamlit as st
import requests
from bs4 import BeautifulSoup, FeatureNotFound
from urllib.parse import urljoin, urlparse, parse_qs, unquote, urlunparse
from collections import deque
import csv
import datetime
import re
import time
from io import StringIO
import hashlib
import logging
import tldextract
from urllib3.util import Retry
from requests.adapters import HTTPAdapter
import threading

# ─── Page Config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Enhanced Web Crawler",
    page_icon="🕷️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
    html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
    .main-title {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text; -webkit-text-fill-color: transparent;
        font-size: 2.4rem; font-weight: 700; text-align: center; margin-bottom: 0.2rem;
    }
    .sub-title { text-align: center; color: #888; font-size: 1rem; margin-bottom: 1.5rem; }
    .result-card {
        background: linear-gradient(135deg, #1e1e2f 0%, #2a2a40 100%);
        border-left: 4px solid #667eea; border-radius: 10px;
        padding: 1rem 1.2rem; margin-bottom: 0.8rem; color: #e0e0e0;
    }
    .result-card .label { color: #a0a0c0; font-size: 0.82rem; font-weight: 600; text-transform: uppercase; }
    .result-card .value { color: #f0f0f0; word-break: break-all; }
    .metric-box {
        background: linear-gradient(135deg, #232340, #2d2d50); border-radius: 12px;
        padding: 1.2rem; text-align: center;
    }
    .metric-box .num { font-size: 2rem; font-weight: 700; color: #667eea; }
    .metric-box .lbl { font-size: 0.85rem; color: #999; }
    .stButton > button {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white; border: none; border-radius: 8px;
        padding: 0.55rem 2rem; font-weight: 600; transition: all 0.3s ease;
    }
    .stButton > button:hover { transform: translateY(-2px); box-shadow: 0 6px 20px rgba(102,126,234,0.4); }
</style>
""", unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════════════════════════
#  CRAWLER ENGINE  (preserved from acrawler.py)
# ═══════════════════════════════════════════════════════════════════════════════
class EnhancedWebCrawler:
    def __init__(self, start_url, crawl_mode="Standard", keywords=None,
                 status_callback=None, progress_callback=None):
        self.session = self._create_session()
        self.start_url = start_url
        self.keywords = keywords if keywords else ["gowithguide", "go with guide", "go-with-guide"]
        self.main_domain = urlparse(start_url).netloc
        self.crawl_mode = crawl_mode
        self.max_pages = {"Quick": 5, "Standard": 150, "Complete": 5000}[crawl_mode]
        self.visited = set()
        self.results = []
        self.queue = deque([start_url])
        self.user_stopped = False
        self.pages_crawled = 0
        self.redirect_cache = {}
        self.internal_links = set()
        self.known_shorteners = [
            'bit.ly', 'tinyurl.com', 'goo.gl', 't.co', 'ow.ly', 'is.gd',
            'buff.ly', 'adf.ly', 'bit.do', 'mcaf.ee', 'su.pr', 'tiny.cc',
            'tidd.ly', 'redirectingat.com', 'go.redirectingat.com', 'go.skimresources.com'
        ]
        self.awin_domains = ['awin1.com', 'zenaps.com']
        self.potential_affiliate_domains = [
            'track.', 'go.', 'click.', 'buy.', 'shop.', 'link.', 'visit.',
            'affiliate.', 'partners.', 'tracking.', 'redirect.', 'ref.'
        ]
        self.potential_affiliate_paths = [
            '/visit', '/go', '/goto', '/redirect', '/click', '/buy', '/shop',
            '/link', '/affiliate', '/partner', '/tracking', '/ref', '/out'
        ]
        self.potential_affiliate_params = [
            'site', 'url', 'link', 'goto', 'target', 'redirect', 'redirect_to',
            'dest', 'destination', 'u', 'to', 'out', 'away', 'href'
        ]
        self.crawled_pages_content = {}
        self.url_fragments_checked = set()
        self.status_callback = status_callback
        self.progress_callback = progress_callback
        self.setup_logger()

    def setup_logger(self):
        self.logger = logging.getLogger('crawler')
        self.logger.setLevel(logging.INFO)
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)

    def _create_session(self):
        session = requests.Session()
        retries = Retry(total=3, backoff_factor=0.5,
                        status_forcelist=[429, 500, 502, 503, 504],
                        allowed_methods=["GET", "HEAD"])
        adapter = HTTPAdapter(max_retries=retries)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Cache-Control': 'max-age=0'
        })
        return session

    def get_soup(self, html_content):
        try:
            return BeautifulSoup(html_content, 'lxml')
        except FeatureNotFound:
            return BeautifulSoup(html_content, 'html.parser')

    def is_same_domain(self, url):
        main = tldextract.extract(self.start_url)
        other = tldextract.extract(url)
        return main.domain == other.domain and main.suffix == other.suffix

    def is_subdomain_of(self, url_netloc):
        main_domain = self.main_domain.replace("www.", "").lower()
        url_netloc = url_netloc.replace("www.", "").lower()
        return url_netloc.endswith("." + main_domain) or url_netloc == main_domain

    def is_relevant_path(self, url):
        parsed_url = urlparse(url)
        path = parsed_url.path.lower()
        if re.search(r'\.(jpg|jpeg|png|gif|svg|pdf|zip|rar|css|js|xml|json)$', path):
            return False
        if re.search(r'/(login|logout|register|signin|signout|cart|checkout|privacy|terms)/?$', path):
            return False
        if re.search(r'/(post|article|blog|news|story|travel|guide|destination|affiliate)/', path):
            return True
        if len(parse_qs(parsed_url.query)) > 3:
            return False
        return True

    def normalize_url(self, url):
        parsed = urlparse(url)
        normalized = urlunparse((parsed.scheme, parsed.netloc, parsed.path,
                                 parsed.params, parsed.query, ''))
        if normalized.endswith('/'):
            normalized = normalized[:-1]
        return normalized

    def looks_like_affiliate_url(self, url):
        url_lower = url.lower()
        parsed_url = urlparse(url_lower)
        netloc = parsed_url.netloc
        path = parsed_url.path
        if any(s in netloc for s in self.known_shorteners):
            return True
        if any(t in netloc for t in self.potential_affiliate_domains):
            return True
        if any(d in netloc for d in self.awin_domains):
            qp = parse_qs(parsed_url.query)
            if qp.get('v', [''])[0] == '87121' or qp.get('awinmid', [''])[0] == '87121':
                return True
        if any(ap in path for ap in self.potential_affiliate_paths):
            return True
        qp = parse_qs(parsed_url.query)
        for p in ['aff', 'affid', 'affiliateid', 'ref', 'refid', 'referral',
                   'referralid', 'partner', 'partnerId', 'utm_source']:
            if p in qp:
                return True
        for p in self.potential_affiliate_params:
            if p in qp and any(k in qp[p][0].lower() for k in self.keywords):
                return True
        tracking = ['utm_', 'ref', 'aff', 'source', 'campaign', 'medium']
        if sum(1 for p in qp if any(t in p for t in tracking)) >= 2:
            return True
        if 'awc' in qp and '87121' in qp['awc'][0]:
            return True
        return False

    def extract_redirection_url(self, html_content, url):
        soup = self.get_soup(html_content)
        redirect_urls = []
        meta_refresh = soup.find('meta', attrs={'http-equiv': re.compile('^refresh$', re.I)})
        if meta_refresh and meta_refresh.get('content'):
            m = re.search(r'url=(.+)', meta_refresh['content'], re.I)
            if m:
                redirect_urls.append(urljoin(url, m.group(1).strip()))
        patterns = [
            r'window\.location(?:\.href)?\s*=\s*[\'"](.+?)[\'"]',
            r'window\.location\.replace\([\'"](.+?)[\'"]\)',
            r'window\.open\([\'"](.+?)[\'"]\)',
            r'location\.href\s*=\s*[\'"](.+?)[\'"]',
            r'location\.replace\([\'"](.+?)[\'"]\)',
            r'setTimeout\([\'"]window\.location\.href=[\'"](.+?)[\'"][\'"]',
            r'url:\s*[\'"](.+?)[\'"]',
            r'href=[\'"](.+?)[\'"]'
        ]
        for script in soup.find_all('script'):
            if script.string:
                for pat in patterns:
                    for match in re.findall(pat, script.string):
                        if len(match) > 10:
                            redirect_urls.append(urljoin(url, match))
        parsed_url = urlparse(url)
        qp = parse_qs(parsed_url.query)
        for p in ['redirect_to', 'redirect', 'url', 'link', 'goto', 'target', 'ued']:
            if p in qp:
                redirect_urls.append(urljoin(url, unquote(qp[p][0])))
        return redirect_urls

    def check_url_for_keywords(self, url, source_url):
        if not url or not isinstance(url, str):
            return
        url_hash = hashlib.md5(url.encode()).hexdigest()
        if url_hash in self.url_fragments_checked:
            return
        self.url_fragments_checked.add(url_hash)
        matched_kws = self.get_matched_keywords(url)
        if matched_kws:
            self.add_result(source_url, url, 'url', 'href', url, matched_kws, 'direct_url')
        if self.looks_like_affiliate_url(url):
            final_url, history = self.resolve_redirects(url)
            if final_url != url:
                m2 = self.get_matched_keywords(final_url)
                if m2:
                    self.add_result(source_url, final_url, 'url', 'href',
                                    f"Redirected from: {url} to: {final_url}", m2, 'redirected_url')
            for iurl in history:
                m3 = self.get_matched_keywords(iurl)
                if m3:
                    self.add_result(source_url, iurl, 'url', 'href',
                                    f"Redirect chain URL: {iurl}", m3, 'redirect_chain_url')

    def get_matched_keywords(self, text):
        if not text or not isinstance(text, str):
            return []
        text_lower = text.lower()
        return [kw for kw in self.keywords if kw.lower() in text_lower]

    def add_result(self, source_url, matched_url, element, attribute, content, keywords, location_type):
        result = {
            'source_url': source_url, 'matched_url': matched_url,
            'keyword': ', '.join(keywords), 'location_type': location_type,
            'element': element, 'attribute': attribute, 'content': content,
            'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        self.results.append(result)
        if self.status_callback:
            self.status_callback(f"✅ Match: {matched_url} (Keyword: {result['keyword']})")

    def resolve_redirects(self, url):
        if url in self.redirect_cache:
            return self.redirect_cache[url]
        history = []
        final_url = url
        try:
            resp = self.session.head(url, allow_redirects=True, timeout=5)
            if resp.history:
                history = [r.url for r in resp.history]
                final_url = resp.url
            self.redirect_cache[url] = (final_url, history)
        except requests.RequestException:
            self.redirect_cache[url] = (url, [])
        return self.redirect_cache[url]

    def process_url(self, url):
        if url in self.visited or self.pages_crawled >= self.max_pages or not url or self.user_stopped:
            return []
        self.visited.add(url)
        self.pages_crawled += 1
        if self.progress_callback:
            self.progress_callback(self.pages_crawled / self.max_pages)
        try:
            resp = self.session.get(url, timeout=20, allow_redirects=True)
            resp.raise_for_status()
            if 'text/html' not in resp.headers.get('content-type', '').lower():
                return []
            html_content = resp.text
            self.crawled_pages_content[url] = html_content
            soup = self.get_soup(html_content)
            matched_kws = self.get_matched_keywords(html_content)
            if matched_kws:
                self.add_result(url, url, 'page_content', 'text',
                                html_content[:200], matched_kws, 'content')
            for rurl in self.extract_redirection_url(html_content, url):
                self.check_url_for_keywords(rurl, url)
            links = []
            for a in soup.find_all('a', href=True):
                href = a.get('href')
                if not href:
                    continue
                abs_url = self.normalize_url(urljoin(url, href))
                if (self.is_same_domain(abs_url) or self.is_subdomain_of(urlparse(abs_url).netloc)) and self.is_relevant_path(abs_url):
                    links.append(abs_url)
                    self.internal_links.add(abs_url)
                self.check_url_for_keywords(abs_url, url)
            return links
        except requests.RequestException as e:
            sc = e.response.status_code if e.response is not None else None
            msg = self.get_user_friendly_error(sc, url)
            self.logger.warning(msg)
            if self.status_callback:
                self.status_callback(msg)
            return []

    def get_user_friendly_error(self, status_code, url):
        msgs = {400: "Bad Request", 401: "Unauthorized", 403: "Forbidden",
                404: "URL not found", 500: "Internal Server Error",
                502: "Bad Gateway", 503: "Service Unavailable", 504: "Gateway Timeout"}
        m = "Connection error" if status_code is None else msgs.get(status_code, f"HTTP {status_code}")
        return f"{m} for URL: {url}"

    def start_crawling(self):
        self.reset_state()
        if self.status_callback:
            self.status_callback(f"🚀 Starting crawl of {self.start_url} in {self.crawl_mode} mode")
        while self.queue and not self.user_stopped and self.pages_crawled < self.max_pages:
            url = self.queue.popleft()
            new_urls = self.process_url(url)
            for nu in new_urls:
                if nu not in self.visited and nu not in self.queue and self.pages_crawled < self.max_pages:
                    self.queue.append(nu)
            if self.progress_callback:
                self.progress_callback(min(self.pages_crawled / self.max_pages, 1.0))
        if self.status_callback:
            self.status_callback("🏁 Crawling completed")
        return self.results

    def reset_state(self):
        self.visited = set()
        self.queue = deque([self.start_url])
        self.results = []
        self.pages_crawled = 0
        self.redirect_cache = {}
        self.internal_links = set()
        self.crawled_pages_content = {}
        self.url_fragments_checked = set()


# ═══════════════════════════════════════════════════════════════════════════════
#  CSV HELPER
# ═══════════════════════════════════════════════════════════════════════════════
def generate_csv(results):
    csv_file = StringIO()
    writer = csv.DictWriter(csv_file, fieldnames=[
        'source_url', 'matched_url', 'keyword',
        'location_type', 'element', 'attribute',
        'content_sample', 'timestamp'
    ])
    writer.writeheader()
    for r in results:
        writer.writerow({
            'source_url': r['source_url'], 'matched_url': r['matched_url'],
            'keyword': r['keyword'], 'location_type': r['location_type'],
            'element': r['element'], 'attribute': r['attribute'],
            'content_sample': (r['content'] or '')[:300], 'timestamp': r['timestamp']
        })
    return csv_file.getvalue()


# ═══════════════════════════════════════════════════════════════════════════════
#  THREAD-SAFE SHARED STATE
# ═══════════════════════════════════════════════════════════════════════════════
class CrawlState:
    """Plain Python object that is safe to mutate from a background thread."""
    def __init__(self):
        self.log_messages = []
        self.progress = 0.0
        self.results = []
        self.running = True
        self.done = False
        self.crawler = None
        self.pages_crawled = 0
        self.max_pages = 150


def run_crawler_thread(state, url, mode, keywords):
    """Target for the background thread — writes only to `state`, never to st.session_state."""
    try:
        crawler = EnhancedWebCrawler(
            start_url=url,
            crawl_mode=mode,
            keywords=keywords,
            status_callback=lambda msg: state.log_messages.append(msg),
            progress_callback=lambda v: setattr(state, 'progress', v),
        )
        state.crawler = crawler
        state.max_pages = crawler.max_pages
        results = crawler.start_crawling()
        state.results = results
        state.pages_crawled = crawler.pages_crawled
    except Exception as e:
        state.log_messages.append(f"❌ Error: {e}")
    finally:
        state.running = False
        state.done = True


# ═══════════════════════════════════════════════════════════════════════════════
#  STREAMLIT UI
# ═══════════════════════════════════════════════════════════════════════════════

# --- Session state defaults ---
if "crawl_state" not in st.session_state:
    st.session_state.crawl_state = None

# ── Header ─────────────────────────────────────────────────────────────────────
st.markdown('<p class="main-title">🕷️ Enhanced Web Crawler</p>', unsafe_allow_html=True)
st.markdown('<p class="sub-title">Search for keywords in URLs, content, and redirects across any website</p>', unsafe_allow_html=True)

# ── Sidebar ────────────────────────────────────────────────────────────────────
cs = st.session_state.crawl_state  # shorthand (may be None)
is_running = cs is not None and cs.running

with st.sidebar:
    st.header("⚙️ Crawler Settings")
    url_input = st.text_input("🌐 Website URL", value="https://example.com",
                              help="Enter the full URL including https://")
    keyword_option = st.selectbox("🔑 Keyword Preset",
                                  ["gowithguide, go with guide, go-with-guide", "Custom"])
    if keyword_option == "Custom":
        custom_kw = st.text_input("Enter custom keyword(s)", help="Comma-separated keywords")
    else:
        custom_kw = ""
    crawl_mode = st.selectbox("🚀 Crawl Mode", ["Quick", "Standard", "Complete"],
                              index=1,
                              help="Quick: 5 pages · Standard: 150 pages · Complete: 5000 pages")
    mode_info = {"Quick": ("5 pages", "~30 sec"), "Standard": ("150 pages", "~5 min"),
                 "Complete": ("5000 pages", "~30 min")}
    mi = mode_info[crawl_mode]
    st.info(f"**{crawl_mode}** — up to {mi[0]}, est. {mi[1]}")

    st.divider()

    col_run, col_stop = st.columns(2)
    with col_run:
        run_clicked = st.button("▶ Run", disabled=is_running, use_container_width=True)
    with col_stop:
        stop_clicked = st.button("⏹ Stop", disabled=not is_running, use_container_width=True)

# ── Run / Stop logic ──────────────────────────────────────────────────────────
if run_clicked and not is_running:
    # Validate URL
    parsed = urlparse(url_input.strip())
    target_url = url_input.strip()
    if not parsed.scheme:
        target_url = f"https://{target_url}"
    elif parsed.scheme not in ('http', 'https'):
        st.sidebar.error("URL must start with http:// or https://")
        st.stop()

    # Resolve keywords
    if keyword_option == "Custom":
        if not custom_kw.strip():
            st.sidebar.warning("Please enter at least one custom keyword.")
            st.stop()
        keywords = [k.strip() for k in custom_kw.split(",") if k.strip()]
    else:
        keywords = ["gowithguide", "go with guide", "go-with-guide"]

    # Create fresh shared state and launch thread
    state = CrawlState()
    st.session_state.crawl_state = state

    t = threading.Thread(target=run_crawler_thread,
                         args=(state, target_url, crawl_mode, keywords),
                         daemon=True)
    t.start()
    st.rerun()

if stop_clicked and is_running:
    cs = st.session_state.crawl_state
    if cs and cs.crawler:
        cs.crawler.user_stopped = True
        cs.crawler.queue.clear()
    if cs:
        cs.running = False
        cs.done = True
    st.rerun()

# ── Re-read shared state after potential rerun ─────────────────────────────────
cs = st.session_state.crawl_state

# ── Progress area ──────────────────────────────────────────────────────────────
if cs is not None and cs.running:
    st.markdown("### ⏳ Crawling in progress…")
    st.progress(min(cs.progress, 1.0))
    last_logs = cs.log_messages[-20:]
    st.code("\n".join(last_logs) if last_logs else "Starting…", language="text")
    time.sleep(1.5)
    st.rerun()

# ── Results ────────────────────────────────────────────────────────────────────
if cs is not None and cs.done:
    results = cs.results

    # Metrics row
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(f'<div class="metric-box"><div class="num">{len(results)}</div>'
                     '<div class="lbl">Matches Found</div></div>', unsafe_allow_html=True)
    with c2:
        pages = cs.pages_crawled
        st.markdown(f'<div class="metric-box"><div class="num">{pages}</div>'
                     '<div class="lbl">Pages Crawled</div></div>', unsafe_allow_html=True)
    with c3:
        unique = len({r['matched_url'] for r in results})
        st.markdown(f'<div class="metric-box"><div class="num">{unique}</div>'
                     '<div class="lbl">Unique URLs</div></div>', unsafe_allow_html=True)

    st.divider()

    if results:
        # CSV download
        csv_data = generate_csv(results)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        st.download_button("📥 Download CSV Report", csv_data,
                           file_name=f"crawl_report_{ts}.csv", mime="text/csv")

        # Result cards
        st.markdown("### 🔍 Results")
        for i, r in enumerate(results, 1):
            content_preview = (r['content'] or '')[:120]
            if len(r['content'] or '') > 120:
                content_preview += "…"
            st.markdown(f"""
            <div class="result-card">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.5rem;">
                    <span style="font-weight:700;color:#667eea;">Match #{i}</span>
                    <span style="font-size:0.75rem;color:#777;">{r['timestamp']}</span>
                </div>
                <div><span class="label">Source URL:</span> <span class="value">{r['source_url']}</span></div>
                <div><span class="label">Matched URL:</span> <span class="value">{r['matched_url']}</span></div>
                <div><span class="label">Keyword:</span> <span class="value">{r['keyword']}</span></div>
                <div><span class="label">Location:</span> <span class="value">{r['location_type']}</span></div>
                <div><span class="label">Element:</span> <span class="value">{r['element']} [{r['attribute']}]</span></div>
                <div><span class="label">Content:</span> <span class="value">{content_preview}</span></div>
            </div>
            """, unsafe_allow_html=True)
    else:
        st.info("No matches found for the specified keywords.")

    # Crawl log expander
    with st.expander("📋 Crawl Log", expanded=False):
        st.code("\n".join(cs.log_messages) if cs.log_messages else "No log entries.", language="text")

# ── Footer ─────────────────────────────────────────────────────────────────────
st.divider()
st.markdown(
    '<p style="text-align:center;color:#666;font-size:0.8rem;">'
    'Enhanced Web Crawler · Built with Streamlit · © 2025</p>',
    unsafe_allow_html=True
)
