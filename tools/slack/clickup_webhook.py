"""Create, list or delete the ClickUp webhook that makes the Slack posts instant.

ClickUp calls the webhook on every status change in Creative Forge. The URL is a Make
custom webhook, and Make starts slack.yml through GitHub's repository_dispatch
(event type "clickup"), because ClickUp can't send GitHub's auth header itself.

  python3 tools/slack/clickup_webhook.py list
  python3 tools/slack/clickup_webhook.py create https://hook.us1.make.com/...
  python3 tools/slack/clickup_webhook.py delete <webhook id>
"""
import json
import os
import sys
import urllib.request

LIST_ID = "1100330000174593"   # Creative Forge
EVENTS = ["taskStatusUpdated", "taskCreated"]


def api(method, path, body=None):
    req = urllib.request.Request(
        "https://api.clickup.com/api/v2" + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": os.environ["CLICKUP_TOKEN"], "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")


def team_id():
    space = api("GET", f"/list/{LIST_ID}")["space"]["id"]
    for t in api("GET", "/team")["teams"]:
        if any(s["id"] == space for s in api("GET", f"/team/{t['id']}/space").get("spaces", [])):
            return t["id"]
    sys.exit("Creative Forge workspace not found for this token")


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else "list"
    team = team_id()
    hooks = api("GET", f"/team/{team}/webhook").get("webhooks", [])
    if action == "create":
        url = sys.argv[2]
        if any(h.get("endpoint") == url for h in hooks):
            print("Already there:", url)
        else:
            h = api("POST", f"/team/{team}/webhook",
                    {"endpoint": url, "events": EVENTS, "list_id": int(LIST_ID)})
            print("Created webhook", h.get("id"), "->", url)
    elif action == "delete":
        api("DELETE", f"/webhook/{sys.argv[2]}")
        print("Deleted", sys.argv[2])
    for h in api("GET", f"/team/{team}/webhook").get("webhooks", []):
        print(h.get("id"), h.get("endpoint"), h.get("events"), "list", h.get("list_id"),
              "health", (h.get("health") or {}).get("status"))


if __name__ == "__main__":
    main()
