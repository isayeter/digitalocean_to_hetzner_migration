#!/usr/bin/env python3
"""
DigitalOcean - Reduces A record TTLs to 300 across all domains
python3 do_ttl_update.py
"""
import requests
import json
import time

DO_TOKEN = "YOUR_DIGITALOCEAN_API_TOKEN"
TARGET_TTL = 300
TARGET_IP = "NEW_SERVER_IP"

headers = {
    "Authorization": f"Bearer {DO_TOKEN}",
    "Content-Type": "application/json"
}

def get_all_domains():
    domains = []
    url = "https://api.digitalocean.com/v2/domains?per_page=200"
    while url:
        r = requests.get(url, headers=headers)
        data = r.json()
        domains.extend(data.get("domains", []))
        url = data.get("links", {}).get("pages", {}).get("next")
    return domains

def get_records(domain):
    records = []
    url = f"https://api.digitalocean.com/v2/domains/{domain}/records?per_page=200"
    while url:
        r = requests.get(url, headers=headers)
        data = r.json()
        records.extend(data.get("domain_records", []))
        url = data.get("links", {}).get("pages", {}).get("next")
    return records

def update_record_ttl(domain, record_id, record_type, name, data, ttl):
    url = f"https://api.digitalocean.com/v2/domains/{domain}/records/{record_id}"
    payload = {"ttl": ttl}
    r = requests.put(url, headers=headers, json=payload)
    if r.status_code == 200:
        print(f"  ✅ {record_type} {name} → TTL={ttl}")
    else:
        print(f"  ❌ {record_type} {name} ERROR: {r.status_code} {r.text}")

def main():
    print("Fetching domains...")
    domains = get_all_domains()
    print(f"Found {len(domains)} domains in total.\n")

    total_updated = 0

    for domain in domains:
        domain_name = domain["name"]
        records = get_records(domain_name)
        updated = 0

        for record in records:
            if record["type"] in ("A", "AAAA"):
                if record["ttl"] != TARGET_TTL:
                    update_record_ttl(
                        domain_name,
                        record["id"],
                        record["type"],
                        record["name"],
                        record.get("data", ""),
                        TARGET_TTL
                    )
                    updated += 1
                    time.sleep(0.1)  # rate limit

        if updated > 0:
            print(f"[{domain_name}] {updated} records updated")
        else:
            print(f"[{domain_name}] already at 300 TTL")

        total_updated += updated

    print(f"\n{total_updated} records updated in total.")

if __name__ == "__main__":
    main()