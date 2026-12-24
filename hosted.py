"""Idealista listings without an Idealista key, through the hosted Actor on Apify (paid per listing).

Python 3.9+, standard library only. Set APIFY_TOKEN (Apify Console > Settings > API & Integrations).

    python hosted.py read "Cádiz" --max 0 --max-cost 1                       # all homes for sale in Cádiz
    python hosted.py read "Milano" --country it --rent --features --max 200  # with bathrooms, condition, energy rating
    python hosted.py new "Chamberí, Madrid" --rent --name chamberi --max-cost 1   # only adverts not delivered before
    python hosted.py reread DATASET_ID                                       # a finished run again, no charge

$0.50 per 1,000 listings, $1 per 1,000 with --features, $0.001 per run (24 December 2026).
"""
import argparse
import json
import os
import pathlib
import sys
import urllib.parse
import urllib.request

API = "https://api.apify.com/v2"
ACTOR = "data_daemon~idealista-scraper"


def api(method, path, body=None, **query):
    token = os.environ.get("APIFY_TOKEN") or sys.exit("Set APIFY_TOKEN first.")
    url = f"{API}{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
    request = urllib.request.Request(url, None if body is None else json.dumps(body).encode(),
                                     {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(request, timeout=120) as answer:
        return json.load(answer)


def run(actor_input, max_cost):
    job = api("POST", f"/acts/{ACTOR}/runs", actor_input, maxTotalChargeUsd=max_cost)["data"]
    while job["status"] in ("READY", "RUNNING", "TIMING-OUT", "ABORTING"):
        job = api("GET", f"/actor-runs/{job['id']}", waitForFinish=60)["data"]
    print(f"{job['status']}. {job.get('statusMessage') or ''} Dataset {job['defaultDatasetId']}", file=sys.stderr)
    return api("GET", f"/datasets/{job['defaultDatasetId']}/items", clean=1, format="json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job", choices=["read", "new", "reread"])
    ap.add_argument("places", nargs="+", help="cities, quarters with their city, postal codes, or addresses of results pages")
    ap.add_argument("--country", choices=["es", "it", "pt"], default="es")
    ap.add_argument("--rent", action="store_true", help="for rent instead of for sale")
    ap.add_argument("--features", action="store_true", help="bathrooms, condition, energy rating, terrace, pool ...")
    ap.add_argument("--max", type=int, default=50, help="listings to save, 0 = all")
    ap.add_argument("--name", help="new: name of the memory, one per search")
    ap.add_argument("--max-cost", type=float, default=0.25, help="most the run may cost, in USD")
    ap.add_argument("--out", default="idealista.json")
    a = ap.parse_args()
    if a.job == "reread":
        rows = api("GET", f"/datasets/{a.places[0]}/items", clean=1, format="json")
    else:
        job = {"country": a.country, "transaction": "rent" if a.rent else "sale", "locations": a.places, "maxResults": a.max,
               "includeFeatures": a.features, "includeImages": False}
        if a.job == "new":
            job.update({"onlyNewSinceLastRun": True, "maxResults": 0, **({"stateName": a.name} if a.name else {})})
        rows = run(job, a.max_cost)
    pathlib.Path(a.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(rows):,} listings -> {a.out}")


if __name__ == "__main__":
    main()
