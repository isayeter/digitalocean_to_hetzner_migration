#!/usr/bin/env python3
"""
DigitalOcean Cutover Script
python3 do_cutover_to_new_ip.py
"""

import requests
import time

DO_TOKEN = "YOUR_DIGITALOCEAN_API_TOKEN"
OLD_IP = "OLD_SERVER_IP"
NEW_IP = "NEW_SERVER_IP"
DRY_RUN = True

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

def update_record_ip(domain, record_id, name, new_ip):
    url = f"https://api.digitalocean.com/v2/domains/{domain}/records/{record_id}"
    payload = {"data": new_ip}
    r = requests.put(url, headers=headers, json=payload)
    if r.status_code == 200:
        print(f"  ✅ {domain} → {name} → {new_ip}")
    else:
        print(f"  ❌ {domain} → {name} ERROR: {r.status_code} {r.text}")

def main():
    mode = "DRY RUN" if DRY_RUN else "LIVE MIGRATION"
    print(f"{'='*60}")
    print(f"  {mode}: {OLD_IP} → {NEW_IP}")
    print(f"{'='*60}\n")

    domains = get_all_domains()
    total = 0

    for domain in sorted(domains, key=lambda d: d["name"]):
        domain_name = domain["name"]
        records = get_records(domain_name)

        for record in records:
            if record["type"] == "A" and record["data"] == OLD_IP:
                name = record["name"]
                if DRY_RUN:
                    print(f"  [DRY] {domain_name} → {name} → {NEW_IP}")
                else:
                    update_record_ip(domain_name, record["id"], name, NEW_IP)
                    time.sleep(0.1)
                total += 1

    print(f"\nTotal {total} records {'will be updated' if DRY_RUN else 'updated'}.")
    if DRY_RUN:
        print("\nTo go live, set DRY_RUN = False")

if __name__ == "__main__":
    main()