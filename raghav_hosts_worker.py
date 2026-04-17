import requests
import json
import time
import random
import uuid
import re
import urllib.parse
from playwright.sync_api import sync_playwright

CH_URL = "http://172.27.3.180:8123/"
AUTH = ('default', 'default123')
WORKER_ID = str(uuid.uuid4())[:8]

def fetch_batch(limit=5):
    res = requests.post(
        CH_URL, 
        data=f"SELECT id, search_string, category, state, city, locality FROM master.raghav_hosts_strategy WHERE status = 'PENDING' ORDER BY rand() LIMIT {limit} FORMAT JSON".encode('utf-8'), 
        auth=AUTH
    )
    if res.status_code == 200:
        return json.loads(res.text).get('data', [])
    return []

def mark_processing(ids):
    if not ids: return
    id_list = ",".join([f"'{i}'" for i in ids])
    q = f"ALTER TABLE master.raghav_hosts_strategy UPDATE status = 'PROCESSING', worker_id = '{WORKER_ID}', locked_at = now() WHERE id IN ({id_list})"
    requests.post(f"{CH_URL}?mutations_sync=1", data=q.encode('utf-8'), auth=AUTH)

def mark_completed(ids):
    if not ids: return
    id_list = ",".join([f"'{i}'" for i in ids])
    q = f"ALTER TABLE master.raghav_hosts_strategy UPDATE status = 'COMPLETED' WHERE id IN ({id_list})"
    requests.post(f"{CH_URL}?mutations_sync=1", data=q.encode('utf-8'), auth=AUTH)

def insert_results(results):
    if not results: return
    with open(f"temp_hosts_{WORKER_ID}.jsonl", "w") as f:
        for r in results:
            f.write(json.dumps(r) + "\n")
    with open(f"temp_hosts_{WORKER_ID}.jsonl", "rb") as f:
        res = requests.post(f"{CH_URL}?query=INSERT INTO master.raghav_hosts FORMAT JSONEachRow", data=f, auth=AUTH)
        if res.status_code != 200:
            print("INSERT ERROR:", res.text)

print(f"Starting Raghav Hosts Stealth Worker [{WORKER_ID}]...")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
    
    while True:
        batch = fetch_batch(5)
        if not batch:
            print("Queue empty. Sleeping...")
            time.sleep(30)
            continue
            
        ids = [b['id'] for b in batch]
        mark_processing(ids)
        
        all_results = []
        
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1366, "height": 768},
            locale="en-US"
        )
        context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        page = context.new_page()
        page.route("**/*", lambda route: route.abort() if route.request.resource_type in ["image", "media"] else route.continue_())

        for job in batch:
            search_str = job['search_string']
            print(f"[{WORKER_ID}] Scraping: {search_str}")
            
            try:
                q_enc = urllib.parse.quote(search_str)
                page.goto(f"https://www.google.com/maps/search/{q_enc}", timeout=30000)
                
                try:
                    accept_btn = page.locator("button:has-text('Accept all')").first
                    if accept_btn.is_visible(timeout=2000):
                        accept_btn.click()
                except:
                    pass
                
                try:
                    page.wait_for_selector(".Nv2PK, .Q2v09c, .m6QErb.DxyBCb, div:has-text('No results found')", timeout=10000)
                except Exception:
                    pass
                
                time.sleep(2)
                
                # Scroll a bit to load more than just the first 5
                try:
                    scrollable = page.locator(".m6QErb.DxyBCb.kA9KIf.dS8AEf.ecceSd").first
                    for _ in range(3):
                        scrollable.evaluate("el => el.scrollTop = el.scrollHeight")
                        time.sleep(1.5)
                except:
                    pass
                
                elements = page.query_selector_all(".Nv2PK")
                
                for el in elements:
                    name = el.query_selector(".qBF1Pd")
                    name_text = name.inner_text() if name else ""
                    if not name_text: continue
                    
                    details = el.query_selector_all(".W4Efsd span")
                    texts = [d.inner_text() for d in details if d.inner_text().strip()]
                    phone = next((t for t in texts if "+" in t or re.match(r'[0-9\s-]{8,}', t)), "")
                    
                    rating = 0.0
                    reviews = 0
                    for t in texts:
                        m = re.match(r'^([\d\.]+)(?:\(([\d,]+)\))?', t)
                        if m and float(m.group(1)) <= 5.0:
                            rating = float(m.group(1))
                            if m.group(2):
                                reviews = int(m.group(2).replace(',', ''))
                            break
                    
                    website = ""
                    web_link = el.query_selector("a[data-value='Website']")
                    if web_link:
                        website = web_link.get_attribute("href") or ""
                        
                    address = ""
                    for t in texts:
                        if "·" in t and "km" not in t and "min" not in t and not re.match(r'^[\d\.]+$', t):
                            parts = t.split("·")
                            if len(parts) > 1 and len(parts[1].strip()) > 3:
                                address = parts[1].strip()
                                break
                    
                    all_results.append({
                        "id": str(uuid.uuid4()),
                        "strategy_id": job['id'],
                        "search_string": search_str,
                        "business_name": name_text,
                        "category": job['category'],
                        "state": job['state'],
                        "city": job['city'],
                        "locality": job['locality'],
                        "address": address,
                        "phone": phone,
                        "website": website,
                        "rating": float(rating),
                        "reviews_count": int(reviews)
                    })
                
                time.sleep(random.uniform(1.5, 3.0))
                
            except Exception as e:
                print(f"[{WORKER_ID}] Error in batch: {e}")
                
        context.close()
        
        insert_results(all_results)
        mark_completed(ids)
        print(f"[{WORKER_ID}] Finished batch. Extracted {len(all_results)} hosts.")