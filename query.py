import requests

CH_URL = "http://172.27.3.180:8123/"
AUTH = ('default', 'default123')

queries = {
    "total": "SELECT count() FROM master.raghav_hosts",
    "emails_found": "SELECT count() FROM master.raghav_hosts WHERE emails != '' AND emails != 'NOT_FOUND'",
    "socials_found": "SELECT count() FROM master.raghav_hosts WHERE social_links != '' AND social_links != 'NOT_FOUND'",
    "enriched_emails_or_socials": "SELECT count() FROM master.raghav_hosts WHERE (emails != '' AND emails != 'NOT_FOUND') OR (social_links != '' AND social_links != 'NOT_FOUND')"
}

for name, q in queries.items():
    res = requests.post(CH_URL, data=q.encode(), auth=AUTH).text.strip()
    print(f"{name}: {res}")
