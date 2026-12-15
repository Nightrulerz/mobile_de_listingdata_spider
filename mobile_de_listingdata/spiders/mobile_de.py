import scrapy

from mobile_de_listingdata.headers import CATEGORIES, first_page_url, next_page_url
from mobile_de_listingdata.items import ListingPageData, NoData
from mobile_de_listingdata.parser import extract_listings, search_ref_id


class MobileDeListingSpider(scrapy.Spider):
    name = "mobile_de_listing"
    input_file = "mobile_de"

    def __init__(self, category=None, max_pages=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if category:
            self.categories = [category]
        else:
            self.categories = list(CATEGORIES)
        self.max_pages = int(max_pages) if max_pages else None

    def start_requests(self):
        for category in self.categories:
            yield scrapy.Request(
                first_page_url(category),
                callback=self.parse,
                meta={"category": category, "page_number": 1, "pagination": False},
                dont_filter=True,
            )

    def parse(self, response):
        category = response.meta["category"]
        page_number = response.meta["page_number"]
        if response.status != 200 or "listingId" not in response.text:
            self.logger.error("page %s of %s is not a listing page (status %s)", page_number, category, response.status)
            yield NoData(category=category, page_number=page_number, search_url=response.url)
            return

        listings = extract_listings(response.text)
        self.logger.info("%s page %s: %d listings", category, page_number, len(listings))
        for listing in listings:
            yield ListingPageData(
                category=category,
                page_number=page_number,
                search_url=response.url,
                **listing,
            )

        if not listings:
            return
        if self.max_pages is not None and page_number >= self.max_pages:
            return
        try:
            ref_id = search_ref_id(response.text)
        except ValueError:
            self.logger.info("no refId on %s page %s", category, page_number)
            return
        yield scrapy.Request(
            next_page_url(category, page_number + 1, ref_id),
            callback=self.parse,
            meta={"category": category, "page_number": page_number + 1, "pagination": True},
            dont_filter=True,
        )
