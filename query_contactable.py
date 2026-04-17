import requests

CH_URL = "http://172.27.3.180:8123/"
AUTH = ('default', 'default123')

q_contactable = "SELECT count() FROM master.raghav_hosts WHERE phone != '' OR (emails != '' AND emails != 'NOT_FOUND') OR (social_links != '' AND social_links != 'NOT_FOUND')"
q_phone_only = "SELECT count() FROM master.raghav_hosts WHERE phone != ''"

print("Contactable (Phone/Email/Social):", requests.post(CH_URL, data=q_contactable.encode(), auth=AUTH).text.strip())
print("Has Phone:", requests.post(CH_URL, data=q_phone_only.encode(), auth=AUTH).text.strip())
