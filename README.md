# Idealista API in Python: the official Search API, and what to do without a key

Idealista has an official Search API, but no open one: you send a form at developers.idealista.com, describe your project, and Idealista decides who gets a key and a secret. With a key, `idealista_api.py` in this repository reads searches for Spain, Italy and Portugal into CSV or JSON and watches your request limit; without one, `browser_export.js` saves a search that you have open in your own browser.

| Your situation | Use | Cost | Limit |
|---|---|---|---|
| You have key and secret | `idealista_api.py` | the access page names no price | the number of requests Idealista grants you |
| You need one search today | `browser_export.js` | free | 1,800 listings per search |
| You need data for a model or a course | [idealista18](https://github.com/paezha/idealista18): 189,923 listings of Madrid, Barcelona and Valencia | free | year 2018, prices and coordinates slightly altered |
| You need whole cities, or new adverts every day | [Idealista Scraper](https://apify.com/data_daemon/idealista-scraper), which I run | $0.50 per 1,000 listings | asking prices, as on the site |

## With a key

```bash
export IDEALISTA_API_KEY=...  IDEALISTA_API_SECRET=...

# how big is this search? one request
python idealista_api.py count --center 40.4168,-3.7038 --distance 1500 --operation rent --max-price 1500

# read it, but never with more than 5 requests
python idealista_api.py search --center 40.4168,-3.7038 --distance 1500 --operation rent --max-price 1500 --max-requests 5 --csv sol.csv

# only adverts you have not had before, for a province
python idealista_api.py new --location 0-EU-ES-28 --operation sale --filter minSize=60 --max-requests 3 --csv new.csv
```

Python 3.9 or newer, no packages.

A page holds 50 adverts at most, and each page counts as a request. That is the whole economy of this API: 1,000 adverts are 20 requests. So the script

- answers `count` with a page of one advert,
- stops at `--max-requests` and tells you that there is more,
- in `new`, sorts by publication date and stops at the first page without anything new, which on a daily run is often one or two requests (the next `new` does not go back to pages that `--max-requests` left unread),
- renews the token once when it has run out, and compares ids, because adverts move to the next page while you read.

I do not quote a number for the limit, because I could not check one. Ask Idealista what your key allows and set `--max-requests` accordingly.

### The requests underneath

```bash
TOKEN=$(curl -s -u "$IDEALISTA_API_KEY:$IDEALISTA_API_SECRET" https://api.idealista.com/oauth/token \
  -d "grant_type=client_credentials&scope=read" | python -c "import json,sys;print(json.load(sys.stdin)['access_token'])")

curl -s -X POST -H "Authorization: Bearer $TOKEN" \
  "https://api.idealista.com/3.5/es/search?country=es&operation=sale&propertyType=homes&center=40.4168,-3.7038&distance=1500&maxItems=50&numPage=1"
```

| Parameter | Values |
|---|---|
| country (in the path and as parameter) | `es`, `it`, `pt` |
| `operation` | `sale`, `rent` |
| `propertyType` | `homes`, `offices`, `premises`, `garages`, `bedrooms` |
| `center` with `distance`, or `locationId` | `40.4168,-3.7038` and metres, or `0-EU-ES-28` (province of Madrid) |
| `maxItems`, `numPage` | up to 50, page from 1 |
| `minPrice`, `maxPrice`, `minSize`, `maxSize` | whole numbers |
| `sinceDate` | `T` last day, `Y` last two days, `W` week, `M` month |
| `order`, `sort` | for example `publicationDate`, `price`, `distance`; `asc` or `desc` |

The answer has `total`, `totalPages`, `actualPage` and the adverts in `elementList`.

**What is tested and what is not.** On 24 December 2026 the two addresses answered: a wrong key gets HTTP 401 with "Bad credentials", a search without a token gets "authentication data was not found". I have no key of my own. Paging, the request count, the token renewal and `new` were tested against a local stand-in, and the parameter names come from public clients that work with a key, such as [yagueto/idealista-api](https://github.com/yagueto/idealista-api). If something differs with your key, please open an issue with the message, without the key.

## Without a key: the search in your browser

A plain `requests.get()` on a results page gets HTTP 403. Your browser has the page already, so read it there:

1. Open a search on idealista.com, .it or .pt.
2. Press F12, choose **Console**, paste the content of [`browser_export.js`](browser_export.js), press Enter.
3. Wait. It takes one page of 30 adverts every four seconds and then saves `homes.json`.

The last line in the console shows the number in the page title and the number saved. They should match. A search never shows more than 1,800 adverts. For a larger one, put a price range into the search and run the script once per range, each range starting one euro above the last one. Split by price, not by quarter, because some adverts name no quarter.

## Same data, three sets of names

`sample/` holds 40 adverts of 22 December 2026 as CSV and JSON: 20 homes for sale in Madrid and 20 for rent in Milan, one per quarter, agencies only. Names of agencies, streets, coordinates, texts and photos are left out. These are the columns you will use most, and what they are called elsewhere:

| In `sample/` and from the Actor | Official API | Meaning |
|---|---|---|
| `listingId` | `propertyCode` | number of the advert, also in its address |
| `price`, `pricePerSqm` | `price`, `priceByArea` | euros; rent per month |
| `areaSqm` | `size` | built area |
| `rooms`, `bathrooms` | same | in Italy `rooms` counts all rooms, in Spain and Portugal bedrooms |
| `floorText`, `hasElevator`, `isExterior` | `floor`, `hasLift`, `exterior` | |
| `neighborhood`, `city` | `neighborhood`, `municipality` | |
| `condition` | `status` | new, good, to renovate |
| `propertySubtype` | `propertyType` | flat, penthouse, duplex, studio, chalet |
| `previousPrice`, `priceDropPercent` | not in the public clients I read | last price cut |

`idealista_api.py --csv` already writes the names on the left; `--json` keeps the official ones.

All of these are asking prices. What people paid is in the statistics of the notaries and the land registries.

## The hosted route

The [Idealista Scraper](https://apify.com/data_daemon/idealista-scraper) on Apify needs no Idealista key. It splits large searches itself (all 20,148 homes for sale in Madrid on 22 December 2026 in one run), can deliver only what is new, and costs **$0.50 per 1,000 listings, $1 with bathrooms, condition and energy rating, plus $0.001 per run** (24 December 2026). The listing prices are the same on every Apify plan; the run fee is a little lower on Scale and Business. Apify's free plan includes $5 of usage a month, which is almost 10,000 listings.

```bash
python hosted.py read "Cádiz" --max 0 --max-cost 1 --out cadiz.json
```

The `read` command defaults to 50 listings. The `new` command defaults to all unseen listings within your budget. Both honor `--max` when supplied. For the next delivery, keep the same filters and `--name` and change `--out`. Keep any partial file because the feed may already remember those listings.

Keep `apify_export.py` next to `hosted.py`. Set `APIFY_TOKEN` in the environment. Each paid order needs an explicit `--max-cost` in USD. Use a fresh `--out` file for **each new order**. Keep its `.receipt.json` private. It contains your inputs and the run and dataset IDs once confirmed.

If the connection breaks, repeat the exact command from the same folder with its receipt intact. It can finish downloading the same run. If the start was unconfirmed, check Apify Console before ordering again. To recover a known dataset, use `python hosted.py reread DATASET_ID --out recovered.json`. This starts no Actor.

Existing files are preserved. A failed run, a charge limit or an unverified count gives a nonzero exit. If rows were recovered, look for `.partial.json` and check the run message before using them.

For an MCP client: `https://mcp.apify.com/?tools=data_daemon/idealista-scraper`, bearer token = Apify token.

If prices per quarter are all you want, there is a [free table for 250 neighbourhoods of Madrid, Valencia and Seville](https://datadmon.github.io/guides/idealista-price-per-m2-madrid-valencia-seville/) with its CSV file.

MIT licence for the code. Not connected with Idealista.
