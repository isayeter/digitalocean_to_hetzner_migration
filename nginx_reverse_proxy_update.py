#!/usr/bin/env python3
# python3 nginx_reverse_proxy_update.py

"""
Converts all nginx site configs on the old server to reverse proxy configs.
Works correctly even if a single file contains multiple server blocks.
Original configs are preserved with a .backup extension.
"""

import os
import re
import shutil

SITES_DIR = "/etc/nginx/sites-available"
NEW_SERVER_IP = "NEW_SERVER_IP"
DRY_RUN = True  # Test with True first, set to False for live run

SKIP_FILES = {'php_and_nginx_status'}

def extract_server_blocks(content):
    blocks = []
    depth = 0
    start = None
    for i, char in enumerate(content):
        if char == '{':
            if depth == 0:
                start = i
            depth += 1
        elif char == '}':
            depth -= 1
            if depth == 0 and start is not None:
                prefix = content[max(0, start-20):start].strip()
                if 'server' in prefix:
                    blocks.append(content[start:i+1])
                start = None
    return blocks

def parse_block(block):
    server_names = re.findall(r'server_name\s+([^;]+);', block)
    ssl_certs = re.findall(r'ssl_certificate\s+([^;]+);', block)
    ssl_keys = re.findall(r'ssl_certificate_key\s+([^;]+);', block)
    listens = re.findall(r'listen\s+([^;]+);', block)
    has_return = bool(re.search(r'return\s+301', block))
    has_php = bool(re.search(r'fastcgi_pass', block))
    has_proxy = bool(re.search(r'proxy_pass', block))

    names = []
    if server_names:
        names = server_names[0].strip().split()

    is_ssl = any('443' in l or 'ssl' in l for l in listens)
    ssl_cert = ssl_certs[0].strip() if ssl_certs else None
    ssl_key = ssl_keys[0].strip() if ssl_keys else None

    return {
        'names': names,
        'is_ssl': is_ssl,
        'ssl_cert': ssl_cert,
        'ssl_key': ssl_key,
        'has_return': has_return,
        'has_php': has_php,
        'has_proxy': has_proxy,
    }

def is_main_block(info):
    if info['has_return']:
        return False
    if not info['names'] or info['names'] == ['_']:
        return False
    if info['has_php'] or info['has_proxy']:
        return True
    if info['is_ssl'] and info['ssl_cert']:
        return True
    return False

def generate_proxy_block(info):
    all_names = ' '.join(info['names'])
    main_name = info['names'][0]

    if info['is_ssl'] and info['ssl_cert']:
        return f"""# HTTPS Proxy → Hetzner ({main_name})
server {{
    listen 443 ssl;
    server_name {all_names};

    ssl_certificate {info['ssl_cert']};
    ssl_certificate_key {info['ssl_key']};
    include /etc/letsencrypt/options-ssl-nginx.conf;
    ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;

    client_max_body_size 1024M;

    location / {{
        proxy_pass https://{NEW_SERVER_IP};
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Connection "";
        proxy_ssl_verify off;
        proxy_read_timeout 150;
        proxy_connect_timeout 10;
        client_max_body_size 1024M;
    }}

    location ~ /\\.git {{
        deny all;
    }}
}}"""
    else:
        return f"""# HTTP Proxy → Hetzner ({main_name})
server {{
    listen 80;
    server_name {all_names};

    location / {{
        proxy_pass http://{NEW_SERVER_IP};
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Connection "";
        proxy_read_timeout 150;
        proxy_connect_timeout 10;
        client_max_body_size 1024M;
    }}
}}"""

def generate_redirect_blocks(main_blocks):
    redirects = []
    for info in main_blocks:
        if not info['is_ssl'] or not info['ssl_cert']:
            continue

        non_www = [n for n in info['names'] if not n.startswith('www.')]
        if not non_www:
            continue
        domain = non_www[0]

        redirects.append(f"""# HTTP → HTTPS ({domain})
server {{
    listen 80;
    server_name {domain} www.{domain};
    return 301 https://{domain}$request_uri;
}}""")

        www_names = [n for n in info['names'] if n.startswith('www.')]
        if www_names:
            redirects.append(f"""# HTTPS www → non-www ({domain})
server {{
    listen 443 ssl;
    server_name www.{domain};
    ssl_certificate {info['ssl_cert']};
    ssl_certificate_key {info['ssl_key']};
    include /etc/letsencrypt/options-ssl-nginx.conf;
    ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
    return 301 https://{domain}$request_uri;
}}""")

    return redirects

def process_file(filepath):
    with open(filepath, 'r') as f:
        content = f.read()

    blocks = extract_server_blocks(content)
    parsed = [parse_block(b) for b in blocks]
    main_blocks = [p for p in parsed if is_main_block(p)]

    if not main_blocks:
        return None, []

    proxy_blocks = [generate_proxy_block(info) for info in main_blocks]
    redirect_blocks = generate_redirect_blocks(main_blocks)
    all_blocks = proxy_blocks + redirect_blocks
    new_config = '\n\n'.join(all_blocks) + '\n'

    return new_config, main_blocks

def main():
    mode = "DRY RUN" if DRY_RUN else "LIVE MIGRATION"
    print(f"{'='*60}")
    print(f"  {mode}: Nginx configs → Reverse Proxy")
    print(f"  Target: {NEW_SERVER_IP}")
    print(f"{'='*60}\n")

    files = sorted(os.listdir(SITES_DIR))

    for filename in files:
        if filename in SKIP_FILES or filename.endswith('.backup'):
            print(f"[SKIP] {filename}")
            continue

        filepath = os.path.join(SITES_DIR, filename)
        if not os.path.isfile(filepath):
            continue

        new_config, main_blocks = process_file(filepath)

        if not new_config:
            print(f"[WARN] {filename} - no main block found, skipped")
            continue

        if DRY_RUN:
            print(f"[DRY] {filename}")
            for info in main_blocks:
                ssl = info['ssl_cert'].split('/')[-2] if info['ssl_cert'] else 'NO SSL'
                print(f"      → {' '.join(info['names'])} | SSL: {ssl}")
        else:
            backup_path = filepath + '.backup'
            shutil.copy2(filepath, backup_path)
            with open(filepath, 'w') as f:
                f.write(new_config)
            domains = [info['names'][0] for info in main_blocks]
            print(f"[OK] {filename} → {', '.join(domains)}")

    if DRY_RUN:
        print(f"\nSet DRY_RUN = False for live migration.")
        print(f"Then run: nginx -t && systemctl reload nginx")

if __name__ == "__main__":
    main()