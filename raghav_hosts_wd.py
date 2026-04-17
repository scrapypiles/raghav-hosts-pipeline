import os
import time
import datetime
import requests

CH_URL = "http://172.27.3.180:8123/"
AUTH = ('default', 'default123')

NUM_MAPS_WORKERS = 10
NUM_ENRICH_WORKERS = 40
MAX_IDLE_TIME = 180  # 3 minutes

print(f"[{datetime.datetime.now()}] Starting Raghav Hosts Watchdog...")

while True:
    try:
        # Check overall stats
        q_strat = "SELECT count() FROM master.raghav_hosts_strategy"
        q_strat_done = "SELECT count() FROM master.raghav_hosts_strategy WHERE status = 'COMPLETED'"
        q_hosts = "SELECT count() FROM master.raghav_hosts"
        q_enriched = "SELECT count() FROM master.raghav_hosts WHERE emails != '' AND emails != 'NOT_FOUND'"
        
        total_strat = requests.post(CH_URL, data=q_strat.encode(), auth=AUTH).text.strip()
        done_strat = requests.post(CH_URL, data=q_strat_done.encode(), auth=AUTH).text.strip()
        hosts = requests.post(CH_URL, data=q_hosts.encode(), auth=AUTH).text.strip()
        enriched = requests.post(CH_URL, data=q_enriched.encode(), auth=AUTH).text.strip()
        
        print(f"[{datetime.datetime.now()}] --- STATS ---")
        print(f"Strategy: {done_strat} / {total_strat} completed.")
        print(f"Hosts Scraped: {hosts}")
        print(f"Hosts Deep Enriched (Emails/Socials): {enriched}")
        print(f"-----------------------------------")
    except Exception as e:
        print(f"Error querying DB: {e}")

    maps_stalled = False
    enrich_stalled = False
    
    # Check running Maps workers
    running_maps = int(os.popen("pgrep -f raghav_hosts_worker.py | wc -l").read().strip())
    if running_maps < NUM_MAPS_WORKERS:
        print(f"[{datetime.datetime.now()}] [Watchdog] Found only {running_maps}/{NUM_MAPS_WORKERS} Maps workers. Restarting Maps fleet...")
        maps_stalled = True
    else:
        for i in range(1, NUM_MAPS_WORKERS + 1):
            log_file = f"/home/acharya-kln/.openclaw/workspace/raghav_hosts_maps_{i}.log"
            if os.path.exists(log_file):
                mtime = os.path.getmtime(log_file)
                if time.time() - mtime > MAX_IDLE_TIME:
                    print(f"[{datetime.datetime.now()}] [Watchdog] Maps Worker {i} stalled (log > 3m old). Restarting Maps fleet...")
                    maps_stalled = True
                    break

    # Check running Enrich workers
    running_enrich = int(os.popen("pgrep -f raghav_hosts_enricher.py | wc -l").read().strip())
    if running_enrich < NUM_ENRICH_WORKERS:
        print(f"[{datetime.datetime.now()}] [Watchdog] Found only {running_enrich}/{NUM_ENRICH_WORKERS} Enrich workers. Restarting Enrich fleet...")
        enrich_stalled = True
    else:
        for i in range(1, NUM_ENRICH_WORKERS + 1):
            log_file = f"/home/acharya-kln/.openclaw/workspace/raghav_hosts_enrich_{i}.log"
            if os.path.exists(log_file):
                mtime = os.path.getmtime(log_file)
                if time.time() - mtime > MAX_IDLE_TIME:
                    print(f"[{datetime.datetime.now()}] [Watchdog] Enrich Worker {i} stalled (log > 3m old). Restarting Enrich fleet...")
                    enrich_stalled = True
                    break

    if maps_stalled:
        os.system("pkill -9 -f raghav_hosts_worker.py")
        time.sleep(2)
        for i in range(1, NUM_MAPS_WORKERS + 1):
            os.system(f"cd /home/acharya-kln/.openclaw/workspace && nohup python3 -u raghav_hosts_worker.py > raghav_hosts_maps_{i}.log 2>&1 &")
            
    if enrich_stalled:
        os.system("pkill -9 -f raghav_hosts_enricher.py")
        time.sleep(2)
        for i in range(1, NUM_ENRICH_WORKERS + 1):
            # Pass {i} as worker ID for deterministic hash partitioning
            os.system(f"cd /home/acharya-kln/.openclaw/workspace && nohup python3 -u raghav_hosts_enricher.py {i} > raghav_hosts_enrich_{i}.log 2>&1 &")

    # Clear maps locks
    if maps_stalled:
        print(f"[{datetime.datetime.now()}] Clearing Strategy Locks...")
        requests.post(CH_URL, data="ALTER TABLE master.raghav_hosts_strategy UPDATE status = 'PENDING' WHERE status = 'PROCESSING'".encode(), auth=AUTH)

    # STAGING MERGE
    print(f"[{datetime.datetime.now()}] Merging Enrichment Staging Table...")
    try:
        merge_query = """
        ALTER TABLE master.raghav_hosts 
        UPDATE emails = e.emails, social_links = e.social_links 
        FROM (
            SELECT id, argMax(emails, updated_at) as emails, argMax(social_links, updated_at) as social_links 
            FROM master.raghav_hosts_enrichment 
            WHERE status = 'COMPLETED' 
            GROUP BY id
        ) AS e 
        WHERE master.raghav_hosts.id = e.id AND master.raghav_hosts.emails = ''
        """
        requests.post(CH_URL, data=merge_query.encode(), auth=AUTH)
        
        # Clean up old staging data
        requests.post(CH_URL, data="ALTER TABLE master.raghav_hosts_enrichment DELETE WHERE status = 'COMPLETED' AND updated_at < now() - INTERVAL 1 HOUR".encode(), auth=AUTH)
    except Exception as e:
        print(f"Error merging staging: {e}")

    try:
        print(f"[{datetime.datetime.now()}] Triggering Cross-Pollination...")
        os.system("python3 /home/acharya-kln/.openclaw/workspace/cross_pollinate.py")
    except Exception as e:
        print(f"Error during cross-pollinate call: {e}")
        
    time.sleep(600)
