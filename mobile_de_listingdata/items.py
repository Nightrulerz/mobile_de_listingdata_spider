import scrapy


class ListingPageData(scrapy.Item):
    category = scrapy.Field()
    page_number = scrapy.Field()
    search_url = scrapy.Field()
    listing_id = scrapy.Field()
    listing_type = scrapy.Field()
    title = scrapy.Field()
    short_title = scrapy.Field()
    subtitle = scrapy.Field()
    price = scrapy.Field()
    price_rating = scrapy.Field()
    financing_monthly_rate = scrapy.Field()
    attributes = scrapy.Field()
    highlights = scrapy.Field()
    seller_name = scrapy.Field()
    seller_location = scrapy.Field()
    rating_score = scrapy.Field()
    rating_count = scrapy.Field()
    image_url = scrapy.Field()
    detail_url = scrapy.Field()


class InputData(scrapy.Item):
    category = scrapy.Field()
    search_url = scrapy.Field()


class NoData(scrapy.Item):
    category = scrapy.Field()
    page_number = scrapy.Field()
    search_url = scrapy.Field()
