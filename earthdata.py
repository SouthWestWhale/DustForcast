"""NASA LP DAAC science granules. Use the existing local Earthdata login only."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
from pathlib import Path
import re
import threading
import time
from urllib.parse import urlencode
import requests

from observations import ROOT, atomic, fetch

CACHE = ROOT / "local"
POOL = threading.local()
PRODUCTS = ["MCD19A2", "MYD11A1"]
HOST = "https://data.lpdaac.earthdatacloud.nasa.gov/lp-prod-protected/"


def search(product, start, end):
    query = urlencode({"short_name": product, "version": "061", "point": "100.77,13.73",
                       "page_size": 1000, "temporal": f"{start}T00:00:00Z,{end}T23:59:59Z"})
    response = fetch("https://cmr.earthdata.nasa.gov/search/granules.json?" + query)
    hits = {}
    for item in json.loads(response)["feed"]["entry"]:
        name = item["title"]
        if not re.fullmatch(product + r"\.A\d{7}\.h27v07\.061\.\d+", name):
            continue
        url = f"{HOST}{product}.061/{name}/{name}.hdf"
        if not any(link["href"] == url for link in item["links"]):
            continue
        day = datetime.strptime(name[9:16], "%Y%j").date().isoformat()
        hits[day] = url
    return hits


def download(url):
    path = CACHE / url.split("/")[-1]
    if path.exists():
        return path
    if not hasattr(POOL, "session"):
        POOL.session = requests.Session()
    for i in range(3):
        try:
            r = POOL.session.get(url, timeout=(10, 45))
            if r.status_code in (401, 403):
                return None
            if r.status_code == 200 and r.content.startswith(b"\x0e\x03\x13\x01"):
                atomic(path, r.content)
                return path
        except requests.RequestException:
            pass  # Signed redirect URLs must not appear in logs.
        time.sleep(2 ** i)
    return None


def catalog(start, end):
    scenes = {}
    for product in PRODUCTS:
        for day, url in search(product, start, end).items():
            scenes.setdefault(day, {})[product] = url
    return dict(sorted(scenes.items(), reverse=True))


if __name__ == "__main__":
    import sys
    scenes = catalog(*sys.argv[1:])
    links = [url for item in scenes.values() for url in item.values()]
    print("Granules", len(links), flush=True)
    with ThreadPoolExecutor(4) as pool:
        for i, (url, result) in enumerate(zip(links, pool.map(download, links)), 1):
            if result is None:
                print("Unavailable", url.split("/")[-1], flush=True)
            if i % 10 == 0:
                print(i, flush=True)
