#!/usr/bin/env python3

# python3 do_to_hetzner_bulk_dns_records_import.py

"""
DigitalOcean → Hetzner DNS Migration Script v5
- Domains fetched dynamically from DO API (paginated)
- Uses Hetzner Cloud API v1 with rrsets endpoint
"""

import json
import time
import urllib.request
import urllib.error

HETZNER_TOKEN = "YOUR_HETZNER_TOKEN"
DO_TOKEN = "YOUR_DIGITALOCEAN_API_TOKEN"
OLD_IPS = ["OLD_SERVER_IP_1", "OLD_SERVER_IP_2"]
NEW_IP = "NEW_SERVER_IP"


def do_request(url):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {DO_TOKEN}"})
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except Exception as e:
        print(f"  DO API ERROR: {e}")
        return None

def hetzner_request(url, method="GET", data=None, content_type="application/json"):
    headers = {"Authorization": f"Bearer {HETZNER_TOKEN}"}
    if data:
        headers["Content-Type"] = content_type
        if isinstance(data, dict):
            data = json.dumps(data).encode()
        elif isinstance(data, str):
            data = data.encode()
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())

def get_all_do_domains():
    """Fetch all domains from DigitalOcean API with pagination"""
    domains = []
    url = "https://api.digitalocean.com/v2/domains?per_page=200"

    while url:
        print(f"  Fetching: {url}")
        data = do_request(url)
        if not data:
            break

        for domain in data.get("domains", []):
            domains.append(domain["name"])

        # Pagination
        next_url = data.get("links", {}).get("pages", {}).get("next")
        url = next_url if next_url else None

    print(f"  Total domains found: {len(domains)}")
    return domains

def do_get_zone(domain):
    data = do_request(f"https://api.digitalocean.com/v2/domains/{domain}")
    if data:
        return data.get("domain", {}).get("zone_file")
    return None

def parse_zone_to_rrsets(zone_file, domain):
    rrsets = {}

    for old_ip in OLD_IPS:
        zone_file = zone_file.replace(old_ip, NEW_IP)

    zone_file = zone_file.replace("ns1.digitalocean.com.", "hydrogen.ns.hetzner.com.")
    zone_file = zone_file.replace("ns2.digitalocean.com.", "oxygen.ns.hetzner.com.")
    zone_file = zone_file.replace("ns3.digitalocean.com.", "helium.ns.hetzner.com.")

    lines = zone_file.split("\n")
    default_ttl = 3600

    for line in lines:
        line = line.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("$TTL"):
            try:
                default_ttl = int(line.split()[1])
            except:
                pass
            continue
        if line.startswith("$ORIGIN"):
            continue

        parts = line.split()
        if len(parts) < 4:
            continue

        try:
            idx = 0
            name = parts[idx]; idx += 1

            ttl = default_ttl
            if parts[idx].isdigit():
                ttl = int(parts[idx]); idx += 1

            if parts[idx].upper() == "IN":
                idx += 1

            rtype = parts[idx].upper(); idx += 1
            value = " ".join(parts[idx:])

            if rtype in ["SOA", "NS"]:
                continue

            if name == f"{domain}.":
                name = "@"
            elif name.endswith(f".{domain}."):
                name = name[:-len(f".{domain}.")]

            key = (name, rtype)
            if key not in rrsets:
                rrsets[key] = {"name": name, "type": rtype, "ttl": ttl, "records": []}

            if rtype == "TXT" and not value.startswith('"'):
                value = f'"{value}"'

            rrsets[key]["records"].append({"value": value})

        except Exception:
            continue

    return list(rrsets.values())

def get_or_create_zone(domain):
    # Check if zone already exists
    resp = hetzner_request(f"https://api.hetzner.cloud/v1/zones?name={domain}")
    if "zones" in resp and resp["zones"]:
        zone_id = resp["zones"][0]["id"]
        print(f"  Zone already exists: {zone_id}")
        return zone_id

    # Create new zone
    resp = hetzner_request("https://api.hetzner.cloud/v1/zones", method="POST",
                           data={"name": domain, "mode": "primary", "ttl": 86400})
    if "zone" in resp and resp["zone"].get("id"):
        return resp["zone"]["id"]

    print(f"  Zone create response: {resp}")
    return None

def create_rrset(zone_id, rrset):
    url = f"https://api.hetzner.cloud/v1/zones/{zone_id}/rrsets"
    resp = hetzner_request(url, method="POST", data=rrset)
    if "error" in resp:
        return False, resp["error"].get("message", "unknown")
    return True, "ok"

def main():
    print("Fetching all domains from DigitalOcean...")
    domains = get_all_do_domains()

    if not domains:
        print("No domains found!")
        return

    print(f"\nStarting migration of {len(domains)} domains...\n")

    success = 0
    failed = 0
    skipped = 0

    for i, domain in enumerate(domains, 1):
        print(f"\n[{i}/{len(domains)}] {'='*40}")
        print(f"Processing: {domain}")

        zone_file = do_get_zone(domain)
        if not zone_file:
            print(f"  SKIP: Could not get zone file")
            skipped += 1
            continue

        zone_id = get_or_create_zone(domain)
        if not zone_id:
            print(f"  FAILED: Could not create zone")
            failed += 1
            continue

        print(f"  Zone ID: {zone_id}")

        rrsets = parse_zone_to_rrsets(zone_file, domain)
        print(f"  Parsed {len(rrsets)} rrsets")

        ok_count = 0
        fail_count = 0
        for rrset in rrsets:
            ok, msg = create_rrset(zone_id, rrset)
            if ok:
                ok_count += 1
            else:
                fail_count += 1
                print(f"  WARN {rrset['name']} {rrset['type']}: {msg}")
            time.sleep(0.1)

        print(f"  Records: {ok_count} ok, {fail_count} failed")
        if fail_count == 0:
            print(f"  ✅ {domain}")
        else:
            print(f"  ⚠️  {domain} (partial)")
        success += 1
        time.sleep(0.3)

    print(f"\n{'='*50}")
    print(f"✅ Success: {success}")
    print(f"❌ Failed: {failed}")
    print(f"⏭️  Skipped: {skipped}")
    print(f"Total: {len(domains)}")

if __name__ == "__main__":
    main()