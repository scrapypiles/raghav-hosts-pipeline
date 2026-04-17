import requests

CH_URL = "http://172.27.3.180:8123/"
AUTH = ('default', 'default123')

print("Fixing the audience column for UAE_SUPPLY based on intelligent mapping...")

# We will use clickhouse's multiIf and ilike to map 'CORPORATE' or 'LEISURE' based on the subCategory and vertical
query = """
ALTER TABLE master.beehive_master_reporting 
UPDATE audience = multiIf(
    subCategory ILIKE '%corporate%' OR subCategory ILIKE '%business%' OR subCategory ILIKE '%team%' OR 
    subCategory ILIKE '%meeting%' OR subCategory ILIKE '%conference%' OR subCategory ILIKE '%b2b%' OR 
    subCategory ILIKE '%executive%' OR subCategory ILIKE '%networking%' OR subCategory ILIKE '%trade%' OR 
    subCategory ILIKE '%exhibition%' OR subCategory ILIKE '%mice%' OR subCategory ILIKE '%retreat%' OR 
    subCategory ILIKE '%offsite%' OR subCategory ILIKE '%investor%' OR subCategory ILIKE '%strategy%' OR
    title ILIKE '%corporate%' OR title ILIKE '%business%' OR title ILIKE '%meeting%' OR title ILIKE '%conference%' OR
    title ILIKE '%exhibition%', 'CORPORATE',
    
    vertical IN ('Stay', 'Transport') AND (
        title ILIKE '%executive%' OR title ILIKE '%business%' OR title ILIKE '%corporate%'
    ), 'CORPORATE',
    
    'LEISURE'
)
WHERE source_system = 'UAE_SUPPLY'
"""

res = requests.post(CH_URL, data=query.encode(), auth=AUTH)
if res.status_code == 200:
    print("Update command sent successfully. Waiting for mutations to complete...")
else:
    print("Error:", res.text)

import time
time.sleep(2)

stats_query = "SELECT audience, count() FROM master.beehive_master_reporting WHERE source_system = 'UAE_SUPPLY' GROUP BY audience"
stats = requests.post(CH_URL, data=stats_query.encode(), auth=AUTH).text.strip()
print(f"New Audience Distribution for UAE_SUPPLY:\n{stats}")
