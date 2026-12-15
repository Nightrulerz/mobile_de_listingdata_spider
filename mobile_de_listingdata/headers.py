import random
from urllib.parse import urlencode

IMPERSONATE_TARGETS = (
    "firefox133",
    "firefox135",
    "firefox144",
    "firefox147",
    "firefox153",
    "firefox154",
    "firefox155",
    "firefox160",
    "chrome131",
    "chrome136",
    "chrome142",
    "chrome145",
    "chrome146",
    "chrome150",
    "chrome151",
    "chrome152",
    "chrome154",
)

# Chromium rotates the fake GREASE brand and brand order with the major version.
_GREASE_CHARS = (" ", "(", ":", "-", ".", "/", ")", ";", "=", "?", "_")
_GREASE_VERSIONS = ("8", "99", "24")
_BRAND_ORDERS = (
    (0, 1, 2),
    (0, 2, 1),
    (1, 0, 2),
    (1, 2, 0),
    (2, 0, 1),
    (2, 1, 0),
)

SEARCH_URL = "https://suchen.mobile.de/fahrzeuge/search.html"
# Router tree for a refetch of /fahrzeuge/search.html. The browser also sends
# `rsc: 1`; Akamai answers that header with 403, so pagination omits it and
# the response stays the HTML document the parser reads.
_NEXT_ROUTER_STATE_TREE = (
    "%5B%22%22%2C%7B%22children%22%3A%5B%22(srp)%22%2C%7B%22children%22%3A%5B%22(routes)%22%2C"
    "%7B%22children%22%3A%5B%22fahrzeuge%22%2C%7B%22children%22%3A%5B%22search.html%22%2C"
    "%7B%22children%22%3A%5B%22__PAGE__%22%2C%7B%7D%2Cnull%2C%22refetch%22%2C0%5D%7D%2Cnull%2Cnull%2C0%5D%7D%2C"
    "null%2Cnull%2C0%5D%7D%2Cnull%2Cnull%2C0%5D%7D%2Cnull%2Cnull%2C0%5D%7D%2Cnull%2Cnull%2C16%5D"
)

CATEGORIES = (
    "Cabrio",
    "OffRoad",
    "SmallCar",
    "EstateCar",
    "Limousine",
    "SportsCar",
    "Van",
    "OtherCar",
)


def _chrome_sec_ch_ua(major_version):
    grease_brand = (
        f"Not{_GREASE_CHARS[major_version % 11]}A"
        f"{_GREASE_CHARS[(major_version + 1) % 11]}Brand"
    )
    grease_version = _GREASE_VERSIONS[major_version % 3]
    grease_slot, chromium_slot, chrome_slot = _BRAND_ORDERS[major_version % 6]
    brands = [None, None, None]
    brands[grease_slot] = f'"{grease_brand}";v="{grease_version}"'
    brands[chromium_slot] = f'"Chromium";v="{major_version}"'
    brands[chrome_slot] = f'"Google Chrome";v="{major_version}"'
    return ", ".join(brands)


def first_page_url(category):
    params = {
        "c": category,
        "dam": "false",
        "isSearchRequest": "true",
        "od": "up",
        "ref": "dsp",
        "s": "Car",
        "sb": "rel",
        "vc": "Car",
    }
    return f"{SEARCH_URL}?{urlencode(params)}"


def next_page_url(c, page_number, ref_id):
    """Search URL for a later results page. c, page_number, and ref_id come from the caller."""
    params = {
        "c": c,
        "dam": "false",
        "isSearchRequest": "true",
        "od": "up",
        "pageNumber": str(page_number),
        "ref": "srpNextPage",
        "refId": ref_id,
        "s": "Car",
        "sb": "rel",
        "vc": "Car",
    }
    return f"{SEARCH_URL}?{urlencode(params)}"


def get_headers(pagination=False, c=None):
    """Return headers and a curl_cffi impersonate target for one random browser version.

    pagination=True builds the same-origin search refetch headers. `c` is the
    category used in the referer. Search listings only come back for Firefox
    impersonation; callers should discard a Chrome target.
    """
    impersonate = random.choice(IMPERSONATE_TARGETS)
    version = int(impersonate.removeprefix("firefox").removeprefix("chrome"))

    if pagination:
        referer = SEARCH_URL + "?" + urlencode({
            "c": c or "Cabrio",
            "dam": "false",
            "isSearchRequest": "true",
            "ref": "dsp",
            "s": "Car",
            "vc": "Car",
        })
        if impersonate.startswith("firefox"):
            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; "
                    f"rv:{version}.0) Gecko/20100101 Firefox/{version}.0"
                ),
                "Accept": "*/*",
                "Accept-Language": "en-US,en;q=0.9",
                "Next-Router-State-Tree": _NEXT_ROUTER_STATE_TREE,
                "Next-Url": "/fahrzeuge/search.html",
                "Referer": referer,
                "Sec-Fetch-Dest": "empty",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Site": "same-origin",
                "Priority": "u=1, i",
            }
        else:
            headers = {
                "accept": "*/*",
                "accept-language": "en-US,en;q=0.9",
                "next-router-state-tree": _NEXT_ROUTER_STATE_TREE,
                "next-url": "/fahrzeuge/search.html",
                "priority": "u=1, i",
                "referer": referer,
                "sec-ch-ua": _chrome_sec_ch_ua(version),
                "sec-ch-ua-mobile": "?0",
                "sec-ch-ua-platform": '"Linux"',
                "sec-fetch-dest": "empty",
                "sec-fetch-mode": "cors",
                "sec-fetch-site": "same-origin",
                "user-agent": (
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    f"(KHTML, like Gecko) Chrome/{version}.0.0.0 Safari/537.36"
                ),
            }
        return headers, impersonate

    if impersonate.startswith("firefox"):
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; "
                f"rv:{version}.0) Gecko/20100101 Firefox/{version}.0"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Sec-GPC": "1",
            "Connection": "keep-alive",
            "Referer": "https://www.mobile.de/",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-site",
            "Sec-Fetch-User": "?1",
            "Priority": "u=0, i",
        }
    else:
        headers = {
            "accept": (
                "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "image/jxl,image/avif,image/webp,image/apng,*/*;q=0.8,"
                "application/signed-exchange;v=b3;q=0.7"
            ),
            "accept-language": "en-US,en;q=0.9",
            "priority": "u=0, i",
            "referer": "https://www.mobile.de/",
            "sec-ch-ua": _chrome_sec_ch_ua(version),
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Linux"',
            "sec-fetch-dest": "document",
            "sec-fetch-mode": "navigate",
            "sec-fetch-site": "same-site",
            "sec-fetch-user": "?1",
            "upgrade-insecure-requests": "1",
            "user-agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                f"(KHTML, like Gecko) Chrome/{version}.0.0.0 Safari/537.36"
            ),
        }

    return headers, impersonate


def firefox_headers(pagination=False, c=None):
    """Headers whose impersonate target is Firefox. Chrome search requests are blocked."""
    headers, impersonate = get_headers(pagination=pagination, c=c)
    while not impersonate.startswith("firefox"):
        headers, impersonate = get_headers(pagination=pagination, c=c)
    return headers, impersonate
