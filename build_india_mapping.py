import pandas as pd
import requests
import io
import re

print("Downloading India Pincode/Locality dataset...")
url = "https://raw.githubusercontent.com/arobindo/pincode-india-csv/main/indian-post-offices.csv"
response = requests.get(url)
print("Data downloaded!")

df = pd.read_csv(io.StringIO(response.text), low_memory=False)

def clean_locality(name):
    if not isinstance(name, str): return ""
    name = str(name).strip()
    name = re.sub(r'\s*\(.*?\)', '', name)  # Remove parentheticals like (Bengaluru)
    name = re.sub(r'\b(B\.O|S\.O|H\.O|B O|S O|H O|BO|SO|HO|M.D.G|MDG|NDTS|Head Office)\b', '', name, flags=re.IGNORECASE)
    return name.title().strip()

df['state'] = df['statename'].str.title()
df['city'] = df['district'].str.title()
df['locality'] = df['officename'].apply(clean_locality)

df = df.dropna(subset=['state', 'city', 'locality'])
df = df.drop_duplicates(subset=['state', 'city', 'locality'])
df = df[df['locality'] != ""]

CH_URL = "http://172.27.3.180:8123/"
AUTH = ('default', 'default123')

print("Setting up ClickHouse table...")
q_create = """
CREATE TABLE IF NOT EXISTS master.citylocationmapping (
    state String,
    city String,
    locality String,
    pincode String,
    created_at DateTime DEFAULT now()
) ENGINE = MergeTree()
ORDER BY (state, city, locality)
"""
requests.post(CH_URL, data=q_create.encode(), auth=AUTH)
requests.post(CH_URL, data="TRUNCATE TABLE master.citylocationmapping".encode(), auth=AUTH)

print("Uploading to ClickHouse...")
batch_size = 10000
for i in range(0, len(df), batch_size):
    chunk = df[i:i+batch_size]
    data_json = chunk[['state', 'city', 'locality', 'pincode']].to_json(orient='records', lines=True)
    requests.post(
        f"{CH_URL}?query=INSERT INTO master.citylocationmapping FORMAT JSONEachRow",
        data=data_json.encode('utf-8'),
        auth=AUTH
    )

print("Upload complete! Stats:")
print(requests.post(CH_URL, data="SELECT count() FROM master.citylocationmapping".encode(), auth=AUTH).text.strip())
