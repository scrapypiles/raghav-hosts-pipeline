import requests
import json

CH_URL = "http://172.27.3.180:8123/"
AUTH = ('default', 'default123')

def run_query(query):
    res = requests.post(CH_URL, data=query.encode('utf-8'), auth=AUTH)
    if res.status_code != 200:
        print(f"Error: {res.text}")
    return res.text.strip()

print("1. Creating Tables for Raghav_hosts...")

run_query("""
CREATE TABLE IF NOT EXISTS master.raghav_hosts_strategy (
    id UUID DEFAULT generateUUIDv4(),
    search_string String,
    state String,
    city String,
    locality String,
    category String,
    status String DEFAULT 'PENDING',
    worker_id String DEFAULT '',
    locked_at Nullable(DateTime),
    created_at DateTime DEFAULT now()
) ENGINE = MergeTree() ORDER BY id
""")

run_query("""
CREATE TABLE IF NOT EXISTS master.raghav_hosts (
    id UUID DEFAULT generateUUIDv4(),
    strategy_id UUID,
    search_string String,
    business_name String,
    category String,
    state String,
    city String,
    locality String,
    address String,
    phone String,
    website String,
    rating Float32,
    reviews_count UInt32,
    emails String DEFAULT '',
    social_links String DEFAULT '',
    source_system String DEFAULT 'RAGHAV_HOSTS',
    created_at DateTime DEFAULT now()
) ENGINE = MergeTree() ORDER BY id
""")

# Wipe strategy if rerunning
run_query("TRUNCATE TABLE master.raghav_hosts_strategy")

print("2. Generating Strategy for Top 100 New-Age Tourist Cities...")

# Hand-picked list of top Indian districts/cities known for youth tourism, backpacking, homestays, cafes
top_cities = [
    "North Goa", "South Goa", 
    "Kullu", "Kangra", "Shimla", "Lahaul And Spiti", "Kinnaur", "Solan", # Himachal (Manali, Kasol, Dharamshala, Spiti)
    "Dehradun", "Nainital", "Almora", "Pauri Garhwal", "Tehri Garhwal", "Rudraprayag", "Chamoli", "Uttarkashi", # Uttarakhand (Rishikesh, Mussoorie)
    "Jaipur", "Udaipur", "Jaisalmer", "Jodhpur", "Ajmer", "Sawai Madhopur", # Rajasthan (Pushkar, etc)
    "Mumbai Suburban", "Mumbai City", "Pune", "Raigad", "Ratnagiri", "Sindhudurg", "Nashik", "Satara", # Maharashtra
    "Bengaluru Urban", "Mysuru", "Kodagu", "Chikmagalur", "Hassan", "Udupi", "Dakshina Kannada", "Uttara Kannada", # Karnataka (Coorg, Gokarna)
    "Wayanad", "Idukki", "Ernakulam", "Alappuzha", "Thiruvananthapuram", "Kottayam", # Kerala (Munnar, Varkala, Kochi)
    "Nilgiris", "Coimbatore", "Dindigul", "Kanyakumari", "Chennai", # Tamil Nadu (Ooty, Kodaikanal)
    "Pondicherry", 
    "Darjeeling", "Kalimpong", "Jalpaiguri", # West Bengal
    "East Sikkim", "North Sikkim", "South Sikkim", "West Sikkim", # Sikkim
    "East Khasi Hills", # Meghalaya (Shillong)
    "Tawang", # Arunachal
    "Kamrup Metropolitan", # Assam (Guwahati)
    "Puri", "Khordha", # Odisha
    "Visakhapatnam", # Andhra
    "Kutch", "Junagadh", "Ahmadabad", # Gujarat
    "New Delhi", "South Delhi", "South West Delhi", # Delhi
    "Hyderabad", # Telangana
    "Agra", "Varanasi", "Mathura" # UP
]

categories = [
    "hostel", 
    "backpackers hostel", 
    "homestay", 
    "cafe with stay", 
    "guesthouse", 
    "boutique hotel",
    "eco retreat",
    "glamping"
]

# Create a massive INSERT query based on citylocationmapping
cities_sql_list = ", ".join([f"'{c.lower()}'" for c in top_cities])
cats_sql = ", ".join([f"'{c}'" for c in categories])

insert_query = f"""
INSERT INTO master.raghav_hosts_strategy (search_string, state, city, locality, category)
SELECT 
    concat(cat_table.c, ' in ', locality, ', ', city, ', ', state) as search_string,
    state,
    city,
    locality,
    cat_table.c as category
FROM master.citylocationmapping
CROSS JOIN (
    SELECT arrayJoin([{cats_sql}]) AS c
) AS cat_table
WHERE lower(city) IN ({cities_sql_list})
"""

run_query(insert_query)

total_strats = run_query("SELECT count() FROM master.raghav_hosts_strategy")
print(f"3. Strategy Generated! Total Hyperlocal Search Combinations: {total_strats}")
