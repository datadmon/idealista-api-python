# For coding agents

Ask first: does the person have an Idealista API key?

- Yes: `idealista_api.py`. Every search request counts against the request limit of their key. Start with `count`, then `search` with a `--max-requests` that they agreed to. Never print or store key, secret or token; they belong in the environment.
- No, one search: tell them to paste `browser_export.js` into the console of their own browser. You cannot do that step with `requests`; the site answers 403.
- No, many places or a daily feed: `hosted.py`. It costs money ($0.50 per 1,000 listings), so agree on `--max` and `--max-cost` before the first run. The `read` default is 50 listings, about $0.03 without features. The `new` default is all unseen listings within the cost limit.

Names differ between the official API and the CSV files. The table is in the README, the mapping in `COLUMNS` in `idealista_api.py`.

`rooms` means bedrooms in Spain and Portugal and all rooms in Italy. Do not compare the two.

Keep `hosted.py` and `apify_export.py` together. Use a different `--out` for each new paid order. Keep the receipt private. If a download breaks, retry the same command with the same receipt. For an uncertain start, check Console first. Recover with `python hosted.py reread DATASET_ID --out recovered.json`. Never treat a nonzero exit or `.partial.json` as a complete delivery.
