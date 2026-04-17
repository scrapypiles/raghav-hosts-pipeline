import requests
import datetime
import time

CH_URL = "http://172.27.3.180:8123/"
AUTH = ('default', 'default123')

def cross_pollinate():
    print(f"[{datetime.datetime.now()}] Starting Cross-Pollination Sweep...")
    
    # 1. Fetch all distinct business names and their best emails/socials
    # We use argMax to grab the longest non-empty string for a business
    fetch_query = """
    SELECT business_name, argMax(emails, length(emails)), argMax(social_links, length(social_links))
    FROM master.raghav_hosts 
    WHERE (emails != '' AND emails != 'PROCESSING' AND emails != 'NOT_FOUND') 
       OR (social_links != '' AND social_links != 'PROCESSING' AND social_links != 'NOT_FOUND')
    GROUP BY business_name
    FORMAT TSV
    """
    
    try:
        response = requests.post(CH_URL, data=fetch_query.encode('utf-8'), auth=AUTH)
        response.raise_for_status()
        rows = response.text.strip().split('\n')
        
        updates = []
        for row in rows:
            if not row: continue
            parts = row.split('\t')
            if len(parts) == 3:
                b_name, email, social = parts
                b_name_escaped = b_name.replace("'", "\\'")
                email_escaped = email.replace("'", "\\'")
                social_escaped = social.replace("'", "\\'")
                
                # Only construct update if there is actually data to propagate
                if email_escaped or social_escaped:
                    # STRICT RULE: Only update rows where emails and social_links are BOTH empty
                    # Do not overwrite existing 'NOT_FOUND' or partial data
                    update_q = f"ALTER TABLE master.raghav_hosts UPDATE emails = '{email_escaped}', social_links = '{social_escaped}' WHERE business_name = '{b_name_escaped}' AND emails = '' AND social_links = ''"
                    updates.append(update_q)
                    
        print(f"[{datetime.datetime.now()}] Found {len(updates)} potential cross-pollination groups.")
        
        # 2. Execute the mutations
        # ClickHouse mutations are heavy, we fire them off and let them process in background
        batch_size = 50
        for i in range(0, len(updates), batch_size):
            batch = updates[i:i+batch_size]
            for q in batch:
                requests.post(CH_URL, data=q.encode('utf-8'), auth=AUTH)
            time.sleep(2) # Give CH a breather between mutation batches
            
        print(f"[{datetime.datetime.now()}] Cross-Pollination Sweep Complete! Fired {len(updates)} mutations.")

    except Exception as e:
        print(f"[{datetime.datetime.now()}] Error during cross-pollination: {e}")

if __name__ == "__main__":
    cross_pollinate()
