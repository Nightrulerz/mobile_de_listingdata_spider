# mobile.de listing spider

Scrapy spider for search-result cards on `mobile.de`. It collects one JSON record per listing (title, price, seller, image, detail URL, and the other fields rendered on the card) and follows pagination.

The crawl uses two different request methods on purpose. A real Firefox window is opened only to obtain cookies. Every search page is then a `curl_cffi` GET that reuses those cookies. There is no proxy in this project.

## Project layout

```
mobile_de_listingdata/
├── scrapy.cfg
├── outputs/
│   ├── mobile_de_ListingPageData.json
│   ├── mobile_de_InputData.json
│   └── mobile_de_NoData.json
└── mobile_de_listingdata/
    ├── settings.py          # concurrency 1, retries, no proxy middleware
    ├── cookies.py           # Camoucat homepage load, including the reload
    ├── headers.py           # Firefox document headers and pagination headers
    ├── middlewares.py       # curl_cffi fetch, cookie reuse, retry
    ├── parser.py            # Next.js flight data -> listing dicts
    ├── items.py
    ├── pipelines.py         # JSON files, one array per item class
    └── spiders/mobile_de.py
```

## Why two request methods

Akamai sits in front of mobile.de. A plain HTTP client, and a Chrome TLS fingerprint, receives `403 Zugriff verweigert / Access denied` (a short page with no `listingId`). A Firefox TLS fingerprint plus a cookie jar taken after the homepage has actually finished loading receives the search HTML.

So the spider splits the work:

| Step | Method | What it does |
| --- | --- | --- |
| Cookie harvest | Camoucat (Playwright Firefox), `page.goto` | Runs the homepage and the Akamai sensor in a real browser. Returns the cookie jar. |
| Search page 1 and later pages | `curl_cffi.requests.get` with a Firefox `impersonate` target | Sends the search URL with those cookies and matching Firefox headers. Parses the HTML. |

Scrapy does not download the search pages itself. `MobileDeDownloadMiddleware.process_request` runs `curl.get` in a worker thread (`threads.deferToThread`) and hands Scrapy an `HtmlResponse`. Scrapy's `RetryMiddleware` and `HttpProxyMiddleware` are turned off in `settings.py` because both the retry and the cookie refresh have to happen inside that one fetch.

Chrome impersonation targets exist in `headers.py` so the header builder matches a real Chrome client, but `firefox_headers()` throws them away. Search requests that impersonate Chrome are blocked.

## How the block on the homepage is handled

The first document response from `https://www.mobile.de/` is often already a 403. That response is not a failure to discard. Akamai uses it to plant the sensor cookies (`_abck`, `bm_s`, `bm_so`, `bm_sz`). The page's sensor script then POSTs and sets `ak_bmsc`. Cookies copied at `domcontentloaded` are taken while that script is still running. The search page rejects that jar: the HTTP status can be 200 and the body still has no listings. `_abck` by itself is also rejected, and its status field stays `-1` even after a successful homepage, so the spider does not wait for that flag to change.

`cookies.py` therefore reloads the homepage and waits for proof that the real page ran:

1. `page.goto("https://www.mobile.de/", wait_until="domcontentloaded")`.
2. If that response is missing or not 200, wait until `ak_bmsc` is in the jar, then `page.goto` the same URL again with `wait_until="load"`.
3. If the first response was already 200, still `wait_for_load_state("load")`. `domcontentloaded` is too early.
4. Wait until the homepage sets `vi`. The deny page does not set `vi`.
5. Wait until `document.title` is set and does not start with `Loading `.
6. Return the full cookie jar (name to value).

That second navigation is the reload. It runs only when the first answer was the Akamai block. After `ak_bmsc` exists, the second load is the real homepage and the jar is the one the search page accepts.

`CAMOUCAT_OPTIONS` keeps the browser on the host OS (`linux`) with `geoip=True`, so timezone, locale, and geolocation follow this machine's public IP. The window is not headless. Telemetry prefs are off. Nothing in these options sets a proxy.

## How the block on a search page is handled

`_fetch` in `middlewares.py` keeps one jar and reuses it for every search request. A response is valid only when all of these are true:

- HTTP status is 200
- the body does not contain `Access denied` or `Zugriff verweigert`
- the body contains `listingId`

Anything else (403, a deny page, a 200 with no listings, or a connection error) drops the jar. The next attempt calls `harvest_cookies()` again, which opens a new browser, reloads through the homepage flow above, and retries the same search URL. `RETRY_TIMES` is 4, so one URL gets up to 5 attempts. The attempts share a lock so two requests cannot harvest at the same time.

If every attempt is still invalid, the last response is passed to the spider. `parse` then writes a `NoData` item and does not follow pagination.

A valid jar is kept. Pages 2, 3, and so on do not open the browser again unless a later response fails the check above.

## Proxy

Proxy is not used. `curl.get` is called with the URL, headers, cookies, impersonate target, and timeout only. There is no `proxies=` argument, no `PROXY_LIST`, and no proxy middleware. `HttpProxyMiddleware` is set to `None` in `settings.py`. Cookie harvest uses the machine's own IP (`geoip=True` reads that IP for the browser fingerprint).

## Run

```bash
cd /home/ganesh/Code/Spiders/sail_ai/Spiders/mobile_de_listingdata
scrapy crawl mobile_de_listing -a category=Cabrio -a max_pages=5
```

Omit `-a category` to walk every body style. Omit `-a max_pages` to follow pagination until a page has no listings or no `refId`.

Output is `outputs/mobile_de_ListingPageData.json`. Image URLs are stored with `?rule=mo-1600`.
