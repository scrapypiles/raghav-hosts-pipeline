import sys
import json
import time
import datetime
import re
import asyncio
import aiohttp
import requests

CH_URL = "http://172.27.3.180:8123/"
AUTH = ('default', 'default123')

WORKER_ID = int(sys.argv[1]) if len(sys.argv) > 1 else 1
NUM_WORKERS = 40

SOCIAL_DOMAINS = ['facebook.com', 'instagram.com', 'booking.com', 'agoda.com', 'makemytrip.com', 'twitter.com', 'linkedin.com', 'tripadvisor.com']

def get_batch():
    # cityHash64(id) % NUM_WORKERS ensures strict deterministic partitioning, zero overlap!
    # Staging table eliminates race conditions entirely.
    q = f"""
    SELECT id, website 
    FROM master.raghav_hosts 
    WHERE website != '' AND emails = '' AND social_links = ''
      AND cityHash64(id) % {NUM_WORKERS} = {WORKER_ID % NUM_WORKERS}
      AND id NOT IN (SELECT id FROM master.raghav_hosts_enrichment)
    LIMIT 50
    FORMAT JSONEachRow
    """
    try:
        res = requests.post(CH_URL, data=q.encode('utf-8'), auth=AUTH)
        lines = res.text.strip().split('\n')
        return [json.loads(l) for l in lines if l]
    except Exception as e:
        print(f"Fetch Error: {e}")
        return []

def extract_info(html):
    if not html: return "", ""
    emails = set(re.findall(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+', html))
    socials = set(re.findall(r'https?://(?:www\.)?(?:facebook|instagram|twitter|linkedin)\.com/[^"\'\s<>]+', html))
    
    # filter out images/assets
    clean_emails = {e for e in emails if not e.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp', '.css', '.js'))}
    
    # clean socials (remove trailing quotes or braces if caught)
    clean_socials = {s.rstrip('"/\\;}{][') for s in socials}
    
    return ",".join(clean_emails), ",".join(clean_socials)

async def fetch_and_extract(session, row):
    url = row['website']
    row_id = row['id']
    
    # CONSTRAINT 2: Filter out social/booking domains and map directly
    is_social_or_booking = any(domain in url.lower() for domain in SOCIAL_DOMAINS)
    if is_social_or_booking:
        return {
            'id': row_id,
            'emails': 'NOT_FOUND',
            'social_links': url,
            'status': 'COMPLETED'
        }

    if not url.startswith('http'):
        url = 'http://' + url

    try:
        async with session.get(url, timeout=10, ssl=False) as response:
            html = await response.text()
            emails, socials = extract_info(html)
            return {
                'id': row_id,
                'emails': emails if emails else 'NOT_FOUND',
                'social_links': socials if socials else 'NOT_FOUND',
                'status': 'COMPLETED'
            }
    except Exception as e:
        return {
            'id': row_id,
            'emails': 'NOT_FOUND',
            'social_links': 'NOT_FOUND',
            'status': 'COMPLETED'
        }

async def process_batch_async(batch):
    # Real User-Agent to avoid blocks
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(verify_ssl=False), headers=headers) as session:
        tasks = [fetch_and_extract(session, row) for row in batch]
        return await asyncio.gather(*tasks)

def main():
    print(f"[{datetime.datetime.now()}] Started Async Enricher Worker {WORKER_ID}")
    while True:
        try:
            batch = get_batch()
            if not batch:
                time.sleep(5)
                continue
                
            # CONSTRAINT 1: Insert processing locks into STAGING TABLE (raghav_hosts_enrichment)
            lock_data = "\n".join([json.dumps({'id': b['id'], 'emails': '', 'social_links': '', 'status': 'PROCESSING'}) for b in batch])
            requests.post(f"{CH_URL}?query=INSERT INTO master.raghav_hosts_enrichment FORMAT JSONEachRow", data=lock_data.encode('utf-8'), auth=AUTH)
            
            # Async process the batch of 50
            results = asyncio.run(process_batch_async(batch))
            
            # Insert completed results into STAGING TABLE
            result_data = "\n".join([json.dumps(r) for r in results])
            requests.post(f"{CH_URL}?query=INSERT INTO master.raghav_hosts_enrichment FORMAT JSONEachRow", data=result_data.encode('utf-8'), auth=AUTH)
            
            print(f"[{datetime.datetime.now()}] Worker {WORKER_ID} processed {len(batch)} URLs.")
            
        except Exception as e:
            print(f"[{datetime.datetime.now()}] Worker {WORKER_ID} Error: {e}")
            time.sleep(5)

if __name__ == "__main__":
    main()
