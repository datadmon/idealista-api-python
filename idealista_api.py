"""Client for Idealista's official Search API (version 3.5). You need the key and secret that Idealista gives you.

Python 3.9+, standard library only.

    export IDEALISTA_API_KEY=...  IDEALISTA_API_SECRET=...
    python idealista_api.py count  --center 40.4168,-3.7038 --distance 1500 --operation rent      # one request
    python idealista_api.py search --center 40.4168,-3.7038 --distance 1500 --operation rent --max-requests 5 --csv rent.csv
    python idealista_api.py new    --location 0-EU-ES-28 --operation sale --max-requests 3 --csv new.csv

Your key has a request limit. Every command prints how many search requests it used and stops at --max-requests.
`new` asks for the newest adverts first and stops at the first page that holds nothing it has not seen before.
It remembers adverts only after they are saved, so give it --csv or --json.
"""
import argparse
import base64
import csv
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.idealista.com"
PAGE = 50                                   # the largest page the API gives
# official name -> the name used in sample/ and by the hosted Actor
COLUMNS = {
    "propertyCode": "listingId", "url": "url", "operation": "transaction", "propertyType": "propertySubtype", "price": "price",
    "priceByArea": "pricePerSqm", "size": "areaSqm", "rooms": "rooms", "bathrooms": "bathrooms", "floor": "floorText",
    "exterior": "isExterior", "hasLift": "hasElevator", "status": "condition", "newDevelopment": "isNewDevelopment",
    "address": "street", "neighborhood": "neighborhood", "district": "district", "municipality": "city", "province": "province",
    "latitude": "latitude", "longitude": "longitude", "numPhotos": "imageCount", "hasPlan": "hasFloorPlan", "hasVideo": "hasVideo",
}


class Idealista:
    def __init__(self, key, secret, max_requests=10, pause=1.1):
        self.key, self.secret, self.left, self.used, self.pause, self.token = key, secret, max_requests, 0, pause, None

    def _post(self, path, authorization, params, in_body=False):
        text = urllib.parse.urlencode(params)
        url = f"{API}{path}" + ("" if in_body else f"?{text}")
        request = urllib.request.Request(url, text.encode() if in_body else b"", {
            "Authorization": authorization, "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"})
        with urllib.request.urlopen(request, timeout=60) as answer:
            return json.load(answer)

    def login(self):
        pair = base64.b64encode(f"{self.key}:{self.secret}".encode()).decode()
        try:
            answer = self._post("/oauth/token", f"Basic {pair}", {"grant_type": "client_credentials", "scope": "read"}, in_body=True)
        except urllib.error.HTTPError as error:
            raise SystemExit(f"No token, HTTP {error.code}: {error.read().decode('utf-8', 'replace')[:300]}")
        self.token = answer["access_token"]

    def page(self, country, number=1, size=PAGE, **params):
        """One search request. A token that has run out is renewed once."""
        if self.left <= 0:
            raise BudgetUsed
        if not self.token:
            self.login()
        params = {k: v for k, v in params.items() if v not in (None, "")}
        for attempt in (1, 2):
            self.left, self.used = self.left - 1, self.used + 1
            try:
                return self._post(f"/3.5/{country}/search", f"Bearer {self.token}", {"country": country, "maxItems": size, "numPage": number, **params})
            except urllib.error.HTTPError as error:
                message = error.read().decode("utf-8", "replace")[:300]
                if error.code == 401 and attempt == 1 and self.left > 0:
                    self.login()
                    continue
                raise SystemExit(f"Idealista answered HTTP {error.code}: {message}")

    def search(self, country, **params):
        """All pages, each advert once. Adverts move between pages while you read, so the ids are compared."""
        seen, number = set(), 1
        while True:
            answer = self.page(country, number, **params)
            for home in answer.get("elementList") or []:
                if home["propertyCode"] not in seen:
                    seen.add(home["propertyCode"])
                    yield home
            if number >= answer.get("totalPages", 1):
                return
            number += 1
            time.sleep(self.pause)


class BudgetUsed(Exception):
    pass


def row(home):
    out = {ours: home.get(theirs) for theirs, ours in COLUMNS.items()}
    out["parking"] = (home.get("parkingSpace") or {}).get("hasParkingSpace")
    return out


def main():
    ap = argparse.ArgumentParser(description="Idealista Search API")
    ap.add_argument("what", choices=["count", "search", "new"])
    ap.add_argument("--country", choices=["es", "it", "pt"], default="es")
    ap.add_argument("--operation", choices=["sale", "rent"], required=True)
    ap.add_argument("--type", default="homes", choices=["homes", "offices", "premises", "garages", "bedrooms"])
    ap.add_argument("--center", help="latitude,longitude")
    ap.add_argument("--distance", type=int, help="metres around the center")
    ap.add_argument("--location", help="Idealista location id instead of a center, for example 0-EU-ES-28")
    ap.add_argument("--min-price", type=int)
    ap.add_argument("--max-price", type=int)
    ap.add_argument("--since", choices=["T", "Y", "W", "M"], help="last day (T), 2 days (Y), week (W) or month (M)")
    ap.add_argument("--filter", action="append", default=[], metavar="NAME=VALUE", help="any other parameter, for example minSize=60")
    ap.add_argument("--locale", help="language of the texts: es, it, pt, en, ca")
    ap.add_argument("--max-requests", type=int, default=5)
    ap.add_argument("--seen", default="idealista_seen.json", help="new: file with the ids already delivered")
    ap.add_argument("--csv")
    ap.add_argument("--json", help="the adverts exactly as the API sends them")
    a = ap.parse_args()
    if bool(a.location) == bool(a.center and a.distance):
        ap.error("give either --location or --center with --distance")
    params = {"operation": a.operation, "propertyType": a.type, "center": a.center, "distance": a.distance, "locationId": a.location,
              "minPrice": a.min_price, "maxPrice": a.max_price, "sinceDate": a.since, "locale": a.locale}
    params.update(f.split("=", 1) for f in a.filter)
    try:
        api = Idealista(os.environ["IDEALISTA_API_KEY"], os.environ["IDEALISTA_API_SECRET"], a.max_requests)
    except KeyError as missing:
        sys.exit(f"Set {missing.args[0]}. You get key and secret from Idealista after your application.")

    if a.what == "count":
        total = api.page(a.country, size=1, **params)["total"]
        print(f"{total:,} adverts. Reading all of them takes {-(-total // PAGE)} more requests of {PAGE}.")
        return
    homes, complete = [], True
    try:
        if a.what == "search":
            for home in api.search(a.country, **params):
                homes.append(home)
        else:
            store = pathlib.Path(a.seen)
            seen = set(json.loads(store.read_text())) if store.exists() else set()
            number = 1
            while True:
                answer = api.page(a.country, number, order="publicationDate", sort="desc", **params)
                fresh = [h for h in answer.get("elementList") or [] if h["propertyCode"] not in seen]
                homes += fresh
                seen.update(h["propertyCode"] for h in fresh)
                if not fresh or number >= answer.get("totalPages", 1):
                    break
                number += 1
                time.sleep(api.pause)
    except BudgetUsed:
        complete = False
    print(f"{len(homes):,} adverts with {api.used} requests" + ("" if complete else ". Stopped at --max-requests, there is more."
          + (" The next `new` does not go back to it." if a.what == "new" else "")))
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(homes, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.csv and homes:
        with open(a.csv, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, row(homes[0]))
            w.writeheader()
            w.writerows(row(h) for h in homes)
    if a.what == "new" and (a.csv or a.json):                # last, so that a run that fails loses nothing
        store.write_text(json.dumps(sorted(seen)))


if __name__ == "__main__":
    main()
