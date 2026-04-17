import requests

CH_URL = "http://172.27.3.180:8123/"
AUTH = ('default', 'default123')

queries = {
    "Total Strategy Completed": "SELECT count() FROM master.raghav_hosts_strategy WHERE status = 'COMPLETED'",
    "Total Strategy Regions": "SELECT count() FROM master.raghav_hosts_strategy",
    "Total Hosts Scraped": "SELECT count() FROM master.raghav_hosts",
    "Total Contactable": "SELECT count() FROM master.raghav_hosts WHERE phone != '' OR (emails != '' AND emails != 'NOT_FOUND') OR (social_links != '' AND social_links != 'NOT_FOUND')",
    "Has Phone": "SELECT count() FROM master.raghav_hosts WHERE phone != ''",
    "Has Email": "SELECT count() FROM master.raghav_hosts WHERE emails != '' AND emails != 'NOT_FOUND'",
    "Has Socials": "SELECT count() FROM master.raghav_hosts WHERE social_links != '' AND social_links != 'NOT_FOUND'"
}

for name, q in queries.items():
    try:
        res = requests.post(CH_URL, data=q.encode(), auth=AUTH).text.strip()
        print(f"{name}: {res}")
    except Exception as e:
        print(f"{name}: Error {e}")
