"""Idealista listings without an Idealista key, through the hosted Actor on Apify (paid per listing).

Python 3.9+, standard library only. Set APIFY_TOKEN (Apify Console > Settings > API & Integrations).

    python hosted.py read "Cádiz" --max 0 --max-cost 1                       # for sale in Cádiz, up to the USD limit
    python hosted.py read "Milano" --country it --rent --features --max 200 --max-cost 0.25  # with bathrooms, condition, energy rating
    python hosted.py new "Chamberí, Madrid" --rent --name chamberi --max-cost 1   # only adverts not delivered before
    python hosted.py reread DATASET_ID                                       # a finished run again, no charge

$0.50 per 1,000 listings, $1 per 1,000 with --features, $0.001 per run (24 December 2026).
"""
import argparse

from apify_export import add_options, execute, main_guard, record

ACTOR = "data_daemon~idealista-scraper"
ACTOR_ID = "kVyXvHbeTBOpRYN48"
EVENTS = ("listing", "listing-with-features")

def complete(run, count, job):
    report = record(run)
    memory = report.get("onlyNewMemory")
    notes = report["status"].lower()
    return (report["new"] == count and not any(report["stoppedEarly"].values())
            and not any(report.get(key) for key in ("failures", "skippedUnprocessable", "incomplete",
                                                     "notReceived", "notes"))
            and (memory is None or (memory["written"] and not memory["dropped"]))
            and "maximum cost" not in notes and "without features" not in notes
            and "did not confirm" not in notes and "stopped early" not in notes
            and ("stopped at maxresults" not in notes or bool(job and job["maxResults"] == count > 0)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job", choices=["read", "new", "reread"])
    ap.add_argument("places", nargs="+", help="cities, quarters with their city, postal codes, or addresses of results pages")
    ap.add_argument("--country", choices=["es", "it", "pt"], default="es")
    ap.add_argument("--rent", action="store_true", help="for rent instead of for sale")
    ap.add_argument("--features", action="store_true", help="bathrooms, condition, energy rating, terrace, pool ...")
    ap.add_argument("--max", type=int, help="listings to save, 0 = all")
    ap.add_argument("--name", help="new: name of the memory, one per search")
    add_options(ap)
    a = ap.parse_args()
    order = (a, ACTOR, ACTOR_ID, "idealista", EVENTS, complete)
    if a.job == "reread":
        if len(a.places) != 1:
            ap.error("reread needs exactly one dataset id")
        return execute(*order, dataset=a.places[0])
    if not all(place.strip() for place in a.places) or (a.max is not None and a.max < 0):
        ap.error("supply a location and use 0 or a positive number for --max")
    if a.max is None:
        a.max = 0 if a.job == "new" else 50
    job = {"country": a.country, "transaction": "rent" if a.rent else "sale", "locations": a.places, "maxResults": a.max,
           "includeFeatures": a.features, "includeImages": False}
    if a.job == "new":
        job["onlyNewSinceLastRun"] = True
        if a.name:
            job["stateName"] = a.name
    execute(*order, job=job)


if __name__ == "__main__":
    main_guard(main)
