#!/usr/bin/env python3
"""
GitLab - Lists webhooks across all projects and updates the old IP with the new IP.
python3 final_gitlab_webhook_update.py

"""

import requests
import json

GITLAB_URL = "https://your_gitlab_url.com"
GITLAB_TOKEN = "YOUR_GITLAB_API_TOKEN" # Settings → Access Tokens → API yetkisi

OLD_IP = "OLD_SERVER_IP"
NEW_IP = "NEW_SERVER_IP"

DOMAIN_PATTERNS = [
    "yourdomain.com",
]

DRY_RUN = True

headers = {
    "PRIVATE-TOKEN": GITLAB_TOKEN,
    "Content-Type": "application/json"
}

def get_all_projects():
    projects = []
    page = 1
    while True:
        r = requests.get(
            f"{GITLAB_URL}/api/v4/projects",
            headers=headers,
            params={"per_page": 100, "page": page, "membership": True}
        )
        data = r.json()
        if not data:
            break
        projects.extend(data)
        if len(data) < 100:
            break
        page += 1
    return projects

def get_project_hooks(project_id):
    r = requests.get(
        f"{GITLAB_URL}/api/v4/projects/{project_id}/hooks",
        headers=headers
    )
    if r.status_code == 200:
        return r.json()
    return []

def update_hook(project_id, hook_id, new_url, hook_data):
    payload = {
        "url": new_url,
        "push_events": hook_data.get("push_events", True),
        "issues_events": hook_data.get("issues_events", False),
        "merge_requests_events": hook_data.get("merge_requests_events", False),
        "tag_push_events": hook_data.get("tag_push_events", False),
        "note_events": hook_data.get("note_events", False),
        "confidential_note_events": hook_data.get("confidential_note_events", False),
        "job_events": hook_data.get("job_events", False),
        "pipeline_events": hook_data.get("pipeline_events", False),
        "wiki_page_events": hook_data.get("wiki_page_events", False),
        "enable_ssl_verification": hook_data.get("enable_ssl_verification", True),
    }
    if hook_data.get("token"):
        payload["token"] = hook_data["token"]

    r = requests.put(
        f"{GITLAB_URL}/api/v4/projects/{project_id}/hooks/{hook_id}",
        headers=headers,
        json=payload
    )
    return r.status_code == 200

def get_new_url(hook_url):
    """Update URL with new IP, preserving the port number"""
    # Replace if old IP exists
    if OLD_IP in hook_url:
        return hook_url.replace(OLD_IP, NEW_IP)
    # Check domain patterns
    for domain in DOMAIN_PATTERNS:
        if domain in hook_url:
            # http://domain:port → http://NEW_IP:port
            new_url = hook_url.replace(domain, NEW_IP)
            return new_url
    return None  # Nothing to change

def main():
    mode = "DRY RUN" if DRY_RUN else "LIVE MIGRATION"
    print(f"{'='*60}")
    print(f"  {mode}: GitLab Webhook Update")
    print(f"  Target IP: {NEW_IP}")
    print(f"{'='*60}\n")

    print("Fetching projects...")
    projects = get_all_projects()
    print(f"Found {len(projects)} projects in total.\n")

    total_found = 0
    total_updated = 0

    for project in projects:
        project_id = project["id"]
        project_name = project["path_with_namespace"]
        hooks = get_project_hooks(project_id)

        for hook in hooks:
            hook_url = hook.get("url", "")
            new_url = get_new_url(hook_url)

            if new_url:
                total_found += 1
                if DRY_RUN:
                    print(f"[TO BE UPDATED] {project_name}")
                    print(f"      Hook ID : {hook['id']}")
                    print(f"      Old     : {hook_url}")
                    print(f"      New     : {new_url}")
                else:
                    success = update_hook(project_id, hook["id"], new_url, hook)
                    if success:
                        total_updated += 1
                        print(f"[OK]  {project_name}")
                        print(f"      {hook_url} → {new_url}")
                    else:
                        print(f"[ERR] {project_name} → update failed!")
            else:
                print(f"[OTHER] {project_name} | Hook ID: {hook['id']} | URL: {hook_url}")

    print(f"\n{'='*60}")
    if DRY_RUN:
        print(f"{total_found} webhooks will be updated.")
        print(f"Set DRY_RUN = False for live update.")
    else:
        print(f"{total_found} webhooks found, {total_updated} updated.")
    print(f"{'='*60}")

if __name__ == "__main__":
    main()