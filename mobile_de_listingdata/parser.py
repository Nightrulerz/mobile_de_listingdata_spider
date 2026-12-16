import json
import re
from html import unescape

_PUSH = "self.__next_f.push("
_CARD = re.compile(r"result-listing-\d+$")
_ROW_ID = re.compile(r"[0-9a-zA-Z_]*")
_DETAIL_HREF = re.compile(
    r'href="((?:https://suchen\.mobile\.de)?(?:/goto)?/fahrzeuge/details\.html\?id=(\d+)[^"]*)"'
)


def _flight_text(parsed_html):
    parts = []
    decoder = json.JSONDecoder()
    index = 0
    while True:
        start = parsed_html.find(_PUSH, index)
        if start < 0:
            break
        try:
            value, end = decoder.raw_decode(parsed_html, start + len(_PUSH))
        except json.JSONDecodeError:
            index = start + len(_PUSH)
            continue
        index = end
        if isinstance(value, list) and len(value) >= 2 and isinstance(value[1], str):
            parts.append(value[1])
    return "".join(parts)


def _flight_rows(parsed_html):
    text = _flight_text(parsed_html)
    rows = {}
    decoder = json.JSONDecoder()
    index, length = 0, len(text)
    while index < length:
        if text[index] == "\n":
            index += 1
            continue
        colon = text.find(":", index)
        if colon < 0:
            break
        row_id = text[index:colon]
        if not _ROW_ID.fullmatch(row_id):
            newline = text.find("\n", index)
            index = length if newline < 0 else newline + 1
            continue
        try:
            value, end = decoder.raw_decode(text, colon + 1)
        except json.JSONDecodeError:
            newline = text.find("\n", colon + 1)
            index = length if newline < 0 else newline + 1
            continue
        if row_id:
            rows[row_id] = value
        index = end
    return rows


def _resolve(node, rows, seen=None, depth=0):
    if seen is None:
        seen = set()
    if depth > 24:
        return node
    if isinstance(node, str) and node.startswith("$L"):
        row_id = node[2:]
        if _ROW_ID.fullmatch(row_id) and row_id not in seen and row_id in rows:
            seen.add(row_id)
            return _resolve(rows[row_id], rows, seen, depth + 1)
        return node
    if isinstance(node, list):
        return [_resolve(item, rows, seen, depth + 1) for item in node]
    if isinstance(node, dict):
        return {key: _resolve(value, rows, seen, depth + 1) for key, value in node.items()}
    return node


def _walk(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


def _visible_text(node):
    """Text a card actually renders. React elements are ["$", type, key, props]."""
    if isinstance(node, str):
        text = node.strip()
        if text and text not in {"•", "$undefined"} and not text.startswith("$"):
            return [text]
        return []
    if isinstance(node, (int, float)) and not isinstance(node, bool):
        return [str(node)]
    if isinstance(node, list):
        if len(node) >= 4 and node[0] == "$":
            if node[1] == "svg":
                return []
            return _visible_text(node[3])
        parts = []
        for item in node:
            parts.extend(_visible_text(item))
        return parts
    if isinstance(node, dict):
        return _visible_text(node.get("children"))
    return []


def _class_has(node, token):
    return isinstance(node, dict) and token in str(node.get("className") or "")


def _image_url(src):
    if not isinstance(src, str) or not src or src == "$undefined":
        return None
    if not src.startswith(("http://", "https://")):
        src = "https://" + src.lstrip("/")
    return src.split("?", 1)[0] + "?rule=mo-1600"


def _result_order(rows):
    for value in rows.values():
        if not (isinstance(value, list) and len(value) == 4 and isinstance(value[3], dict)):
            continue
        listings = (value[3].get("searchResults") or {}).get("listings")
        if isinstance(listings, list) and listings and isinstance(listings[0], dict) and "id" in listings[0]:
            return [item["id"] for item in listings]
    return []


def _detail_urls(parsed_html):
    urls = {}
    for match in _DETAIL_HREF.finditer(parsed_html):
        href = unescape(match.group(1))
        if href.startswith("/"):
            href = "https://suchen.mobile.de" + href
        urls.setdefault(int(match.group(2)), href)
    return urls


def _extract_card(card):
    title_node = next((
        node for node in _walk(card)
        if isinstance(node.get("testId"), str)
        and node["testId"].endswith("-title")
        and "title" in node
    ), {})
    price_node = next((node for node in _walk(card) if node.get("data-testid") == "price-label"), None)
    attributes_node = next((
        node for node in _walk(card)
        if node.get("data-testid") == "listing-details-attributes"
    ), None)
    highlights = []
    for item in _walk(card):
        if item.get("data-testid") != "highlights-item":
            continue
        text = " ".join(_visible_text(item)).strip()
        if text:
            highlights.append(text)
    seller_name = next((_visible_text(node) for node in _walk(card) if _class_has(node, "dealerName")), None)
    seller_location = next((_visible_text(node) for node in _walk(card) if _class_has(node, "dealerLocation")), None)
    rating_node = next((
        node for node in _walk(card)
        if isinstance(node.get("value"), (int, float)) and node.get("size") in {"small", "medium", "large"}
    ), None)
    rating_count = None
    for node in _walk(card):
        if not _class_has(node, "ratingCount"):
            continue
        for item in node.get("children") or []:
            if isinstance(item, int):
                rating_count = item
                break
        break
    image_node = next((
        node for node in _walk(card)
        if isinstance(node.get("testId"), str)
        and re.search(r"-image(-large)?$", node["testId"])
        and isinstance(node.get("src"), str)
    ), None)
    financing = next((
        node for node in _walk(card)
        if "monthlyRate" in node and "loanDuration" in node
    ), None)
    financing_rate = None
    if isinstance(financing, dict):
        example = financing.get("example")
        if isinstance(example, dict) and isinstance(example.get("monthlyRate"), str):
            financing_rate = example["monthlyRate"]
        elif isinstance(financing.get("monthlyRate"), (int, float)):
            financing_rate = financing["monthlyRate"]
    rating = next((node for node in _walk(card) if isinstance(node.get("ratingLabel"), str)), None)
    price_parts = _visible_text(price_node) if price_node else []
    return {
        "listing_id": card.get("listingId"),
        "listing_type": card.get("listingType"),
        "title": title_node.get("title"),
        "short_title": title_node.get("shortTitle"),
        "subtitle": title_node.get("subTitle"),
        "price": price_parts[0] if price_parts else None,
        "price_rating": rating.get("ratingLabel") if rating else None,
        "financing_monthly_rate": financing_rate,
        "attributes": _visible_text(attributes_node),
        "highlights": highlights,
        "seller_name": seller_name[0] if seller_name else None,
        "seller_location": seller_location[0] if seller_location else None,
        "rating_score": rating_node.get("value") if rating_node else None,
        "rating_count": rating_count,
        "image_url": _image_url(image_node.get("src")) if image_node else None,
    }


def extract_listings(parsed_html):
    """Return one dict per search-result card rendered in parsed_html."""
    rows = _flight_rows(parsed_html)
    cards = []
    seen = set()
    for value in rows.values():
        for node in _walk(value):
            test_id = node.get("testId")
            listing_id = node.get("listingId")
            if not (isinstance(test_id, str) and isinstance(listing_id, int) and _CARD.search(test_id)):
                continue
            if listing_id in seen:
                continue
            seen.add(listing_id)
            cards.append(node)

    extracted = {}
    for card in cards:
        item = _extract_card(_resolve(card, rows))
        extracted[item["listing_id"]] = item

    urls = _detail_urls(parsed_html)
    ordered = []
    for listing_id in _result_order(rows):
        item = extracted.pop(listing_id, None)
        if item is None:
            continue
        item["detail_url"] = urls.get(listing_id)
        ordered.append(item)
    for item in extracted.values():
        item["detail_url"] = urls.get(item["listing_id"])
        ordered.append(item)
    return ordered


_REF_ID = re.compile(
    r"refId=([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"
)


def search_ref_id(parsed_html):
    """refId for the next page. It is the searchId embedded in the result links."""
    match = _REF_ID.search(parsed_html)
    if match is None:
        raise ValueError("refId not found in parsed_html")
    return match.group(1)
