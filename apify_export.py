"""Download one Actor order safely. Python 3.9+, standard library.

An output path identifies one order. Keep the receipt for recovery. An
unconfirmed start needs a check in Console before placing another order.
"""
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import urllib.parse
import urllib.request

API = "https://api.apify.com/v2"
BUSY = {"READY", "RUNNING", "TIMING-OUT", "ABORTING"}
PAGE = 1000


class DeliveryError(Exception):
    """The order or the saved file needs attention."""


def add_options(parser):
    parser.add_argument("--max-cost", help="USD limit, required for a paid order, e.g. 0.50")
    parser.add_argument("--timeout", type=int, help="positive Actor timeout in seconds")
    parser.add_argument("--out", type=Path, help="choose a new JSON file for each order, repeat the path to recover")


def check_dates(first, last):
    for value in (first, last):
        if value is not None:
            try:
                if dt.date.fromisoformat(value).isoformat() != value:
                    raise ValueError
            except ValueError:
                raise DeliveryError("Use YYYY-MM-DD for dates.") from None
    if first and last and last < first:
        raise DeliveryError("Put the earlier date first.")


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        raise DeliveryError("Expected an Apify ID. Check the run or dataset in Console.")
    return value


def api(method, path, body=None, **query):
    token = os.environ.get("APIFY_TOKEN")
    if not token:
        raise DeliveryError("Set APIFY_TOKEN in the environment first.")
    url = API + path + ("?" + urllib.parse.urlencode(query) if query else "")
    data = None if body is None else json.dumps(body, allow_nan=False).encode()
    req = urllib.request.Request(url, data, {"Authorization": "Bearer " + token,
                                 "Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=120) as response:
        value = json.load(response)
        if "offset" in query:
            offset = response.headers.get("X-Apify-Pagination-Offset")
            if offset is not None and int(offset) != query["offset"]:
                raise DeliveryError("Unexpected page offset. Retry the download from the same dataset.")
        return value


def wait(run_id, dataset_id, actor_id):
    while True:
        run = api("GET", "/actor-runs/" + identifier(run_id), waitForFinish=60)["data"]
        if (run.get("id"), run.get("actId"), run.get("defaultDatasetId")) != (run_id, actor_id, dataset_id):
            raise DeliveryError("The run, Actor and dataset do not match.")
        if run["status"] not in BUSY:
            print(run["status"], "|", run.get("statusMessage") or "", file=sys.stderr)
            return run


def get_info(dataset_id):
    meta = api("GET", "/datasets/" + identifier(dataset_id))["data"]
    if meta.get("id") != dataset_id or type(meta.get("itemCount")) is not int or meta["itemCount"] < 0:
        raise DeliveryError("Missing or invalid dataset metadata.")
    return meta


def write_json(stream, value):
    json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
    stream.write("\n")
    stream.flush()
    os.fsync(stream.fileno())


def remember(path, value):
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        draft = Path(folder) / "receipt.json"
        with draft.open("w", encoding="utf-8") as stream:
            write_json(stream, value)
        # A simultaneous reader may briefly keep the receipt open on Windows.
        # Retry just the local rename. Never retry the order.
        for attempt in range(6):
            try:
                draft.replace(path)
                return
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(0.01 * 2 ** attempt)


def launch(path, actor, job, query):
    """Save the intent before the one permitted POST, even if the response gets lost."""
    order = {"actor": actor, "input": job, "options": query}
    try:
        with path.open("x", encoding="utf-8") as stream:
            write_json(stream, order)
    except FileExistsError:
        receipt = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(receipt, dict) or any(receipt.get(k) != v for k, v in order.items()):
            raise DeliveryError(f"Another order uses {path}. Choose a new --out for a different order.")
        if not receipt.get("runId"):
            raise DeliveryError(f"Unknown start in {path}. Check Console before ordering again. Use reread DATASET_ID.")
        return receipt
    try:
        started = api("POST", f"/acts/{actor}/runs", job, **query)["data"]
        order.update(runId=identifier(started["id"]), datasetId=identifier(started["defaultDatasetId"]))
    except Exception as exc:
        raise DeliveryError(f"Could not confirm the start ({type(exc).__name__}). "
                            "Check Console. Use reread DATASET_ID to avoid paying again.") from None
    print("Run", order["runId"], "| dataset", order["datasetId"], file=sys.stderr, flush=True)
    try:
        remember(path, order)
    except OSError:
        raise DeliveryError(f"Run {order['runId']} started but the receipt could not be updated. "
                            f"Use reread {order['datasetId']} --out recovered.json.") from None
    return order


def record(run, name="RUN-SUMMARY"):
    store = identifier(run["defaultKeyValueStoreId"])
    data = api("GET", f"/key-value-stores/{store}/records/{name}")
    if not isinstance(data, dict):
        raise DeliveryError(f"Check {name} in Console before continuing.")
    return data


def quote(actor, actor_id, job, query):
    started = api("POST", f"/acts/{actor}/runs", job, **query)["data"]
    run = wait(started["id"], started["defaultDatasetId"], actor_id)
    if run["status"] != "SUCCEEDED":
        raise DeliveryError("Quote failed. Check the dates and filters.")
    estimate = record(run, "ESTIMATE")
    print(json.dumps(estimate, indent=2, ensure_ascii=False, allow_nan=False))
    message = (run.get("statusMessage") or "").lower()
    if (estimate.get("complete") is not True or estimate.get("saleDaysWithoutCount")
            or estimate.get("notCounted") or estimate.get("errors") or estimate.get("warnings")
            or "input notes:" in message or "nothing was counted" in message or "notes:" in message):
        raise DeliveryError("Check quote coverage and input notes before ordering.")


def verify(run, n, events, complete):
    if run["status"] != "SUCCEEDED":
        return "The run did not succeed."
    counts = run.get("chargedEventCounts") or {}
    if counts and (not isinstance(counts, dict) or sum(counts.get(key, 0) for key in events) != n):
        return "The number billed differs from the dataset count."
    try:
        if complete(run, n):
            return None
    except (OSError, KeyError, TypeError, ValueError, AttributeError, DeliveryError):
        return "Could not check the run summary."
    return "The run reported a limit, a warning or an unconfirmed count. Check Console."


def partial_file(path):
    return path.with_name(path.stem + ".partial" + path.suffix)


def install(source, dest):
    # On Windows rename refuses an existing destination. On POSIX, link is exclusive.
    if os.name == "nt":
        source.rename(dest)
    else:
        os.link(source, dest)


def preflight(target):
    if not target.name or not target.parent.is_dir():
        raise DeliveryError("Choose an output filename in an existing folder.")
    for path in (target, partial_file(target)):
        if os.path.lexists(path):
            raise DeliveryError(f"Preserved {path}. Use a new --out only for a new order or a reread.")
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        source = Path(folder) / "test"
        source.touch()
        install(source, source.with_suffix(".ok"))


def download(run, events, complete, target):
    key = identifier(run["defaultDatasetId"])
    meta = get_info(key)
    if meta.get("actRunId") != run["id"]:
        raise DeliveryError("The dataset belongs to a different run.")
    expected = meta["itemCount"]
    reason = verify(run, expected, events, complete)
    offset = 0
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        draft = Path(folder) / "download.json"
        with draft.open("w", encoding="utf-8", newline="\n") as stream:
            stream.write("[")
            while True:
                rows = api("GET", f"/datasets/{key}/items", format="json", clean=1, offset=offset, limit=PAGE)
                if not isinstance(rows, list) or len(rows) > PAGE or offset + len(rows) > expected:
                    raise DeliveryError("The dataset count changed. Retry the same download.")
                if not rows:
                    break
                for item in rows:
                    if not isinstance(item, dict) or not item:
                        reason = "Unexpected dataset row."
                    stream.write(",\n" if offset else "\n")
                    json.dump(item, stream, ensure_ascii=False, allow_nan=False)
                    offset += 1
            stream.write("\n]\n")
            stream.flush()
            os.fsync(stream.fileno())
        after = get_info(key)
        if offset != expected or any(after.get(k) != meta.get(k) for k in ("itemCount", "actRunId", "modifiedAt")):
            raise DeliveryError("Dataset incomplete or changing. Retry the same download after the count settles.")
        if reason and not offset:
            raise DeliveryError(reason + " No rows to save.")
        dest = partial_file(target) if reason else target
        # Exclusive creation on the same filesystem. Never replace an earlier good file.
        install(draft, dest)
    print(f"{offset:,} saved rows -> {dest}")
    if reason:
        raise DeliveryError(reason + " Treat this file as partial. Do not reorder the saved rows.")


def execute(args, actor, actor_id, stem, events, complete, job=None, dataset=None):
    if not os.environ.get("APIFY_TOKEN"):
        raise DeliveryError("Set APIFY_TOKEN in the environment first.")
    query = {}
    if args.timeout is not None:
        if args.timeout < 1 or dataset is not None:
            raise DeliveryError("Use a positive --timeout in seconds for a run.")
        query["timeout"] = args.timeout
    if job and job.get("estimateOnly"):
        if args.out is not None:
            raise DeliveryError("A quote prints JSON. Use shell redirection to save it separately.")
        if args.max_cost is not None:
            raise DeliveryError("A quote needs no --max-cost.")
        return quote(actor, actor_id, job, query)
    target = args.out or Path(stem + ".json")
    preflight(target)
    state = target.with_name(target.name + ".receipt.json")
    if dataset is not None:
        if os.path.lexists(state):
            raise DeliveryError("A receipt already exists. Use a fresh --out path for reread.")
        if args.max_cost is not None:
            raise DeliveryError("A reread uses no --max-cost.")
        info = get_info(dataset)
        run_id = identifier(info.get("actRunId"))
    else:
        if not job or state.is_symlink():
            raise DeliveryError("Use a fresh --out path for this order.")
        cost = args.max_cost or ""
        if not re.fullmatch(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", cost) or not 0 < float(cost) < math.inf:
            raise DeliveryError("Specify a positive USD limit with --max-cost before any paid run.")
        query["maxTotalChargeUsd"] = cost
        receipt = launch(state, actor, job, query)
        run_id, dataset = receipt["runId"], receipt["datasetId"]
    print("Reading run", run_id, "| dataset", dataset, file=sys.stderr, flush=True)
    run = wait(run_id, dataset, actor_id)
    if job:
        receipt.update(status=run["status"], message=run.get("statusMessage") or "")
        remember(state, receipt)
    download(run, events, lambda r, n: complete(r, n, job), target)


def main_guard(main):
    try:
        main()
    except DeliveryError as exc:
        sys.exit(str(exc))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        sys.exit(f"Download or receipt error ({type(exc).__name__}). Check the output path and Console. "
                 "Recover the same dataset with reread and a fresh --out file.")
