#!/usr/bin/env python3
"""
DigitalOcean - Lists all domains' A records with their IP and TTL
python3 do_list_domains_ttl.py
"""

import requests

DO_TOKEN = "YOUR_DIGITALOCEAN_API_TOKEN"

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

def main():
    print(f"{'DOMAIN':<40} {'NAME':<20} {'IP':<20} {'TTL'}")
    print("-" * 100)

    domains = get_all_domains()

    for domain in sorted(domains, key=lambda d: d["name"]):
        domain_name = domain["name"]
        records = get_records(domain_name)

        a_records = [r for r in records if r["type"] == "A"]

        if not a_records:
            print(f"{domain_name:<40} {'(A record not found)':<20}")
            continue

        for record in a_records:
            name = record["name"]
            ip = record["data"]
            ttl = record["ttl"]
            print(f"{domain_name:<40} {name:<20} {ip:<20} {ttl}")

if __name__ == "__main__":
    main()