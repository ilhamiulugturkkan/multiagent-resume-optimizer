# Runs on the server, sent there by visits.sh. Counts page views in Caddy's log.
import glob
import gzip
import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

LOGS = os.environ.get("LOGS", "/var/lib/docker/volumes/resumeopt_caddy/_data/visits*")
BOTS = re.compile(r"bot|crawl|spider|slurp|preview|scan|monitor|curl|wget|python|go-http|java/"
                  r"|headless|okhttp|axios|node|libwww|facebookexternal", re.I)
PAGES = re.compile(r"/|/new|/runs/.*")
first = (datetime.now(timezone.utc) - timedelta(days=int(os.environ["DAYS"]) - 1)).date().isoformat()

people, views, bots, sites = defaultdict(set), Counter(), Counter(), Counter()
for name in glob.glob(LOGS):
    with (gzip.open if name.endswith(".gz") else open)(name, "rt", errors="replace") as f:
        for line in f:
            try:
                entry = json.loads(line)
                request = entry["request"]
                day = datetime.fromtimestamp(entry["ts"], timezone.utc).date().isoformat()
            except (ValueError, KeyError, TypeError):
                continue
            if day < first or not PAGES.fullmatch(request.get("uri", "")):
                continue
            headers = request.get("headers", {})
            agent = headers.get("User-Agent", [""])[0]
            # Many bots copy a browser's name, but not the headers every current browser sends
            browser = "Accept-Language" in headers and headers.get("Sec-Fetch-Mode") == ["navigate"]
            if not browser or not agent or BOTS.search(agent):
                bots[day] += 1
                continue
            views[day] += 1
            people[day].add((request.get("client_ip"), agent))  # an estimate: no cookies
            source = re.sub(r"^https?://(www\.)?", "", headers.get("Referer", [""])[0])
            if re.fullmatch(r"[\w.:-]{1,60}", source) and source.split(":")[0] != "resumeopt.com":
                sites[source] += 1

print(f"{'day':<12}{'visitors':>9}{'page views':>12}{'bots':>7}")
for day in sorted(views.keys() | bots.keys(), reverse=True):
    print(f"{day:<12}{len(people[day]):>9}{views[day]:>12}{bots[day]:>7}")
if not views and not bots:
    print("No visits yet.")
if sites:
    print("\nCame from: " + ", ".join(f"{s} ({n})" for s, n in sites.most_common(8)))
