import logging
import threading

from curl_cffi import requests as curl
from scrapy import signals
from scrapy.downloadermiddlewares.retry import RetryMiddleware
from scrapy.http import HtmlResponse, Request
from twisted.internet import threads

from mobile_de_listingdata.cookies import harvest_cookies
from mobile_de_listingdata.headers import firefox_headers


class MobileDeDownloadMiddleware(RetryMiddleware):
    """Fetch with curl_cffi. Reuse one cookie jar until a response is invalid, then harvest a new jar and retry."""

    def __init__(self, settings):
        super().__init__(settings)
        self.timeout = settings.getfloat("CURL_TIMEOUT", 60.0)
        self.logger = logging.getLogger("scrapy.mobilede")
        self._cookies = None
        self._lock = threading.Lock()

    @classmethod
    def from_crawler(cls, crawler):
        middleware = cls(crawler.settings)
        crawler.signals.connect(middleware.spider_opened, signal=signals.spider_opened)
        return middleware

    def spider_opened(self, spider):
        spider.logger.info("mobile.de downloader ready; cookies are reused until a response has no listings")

    def process_request(self, request: Request, spider):
        return threads.deferToThread(self._fetch, request, spider)

    def process_response(self, request, response, spider):
        return response

    def _cookies_for_request(self, spider):
        with self._lock:
            if self._cookies is None:
                spider.logger.info("harvesting mobile.de cookies")
                self._cookies = harvest_cookies()
                spider.logger.info("cookie jar has %d names", len(self._cookies))
            return dict(self._cookies)

    def _drop_cookies(self):
        with self._lock:
            self._cookies = None

    def _fetch(self, request: Request, spider):
        last_response = None
        for attempt in range(self.max_retry_times + 1):
            cookies = self._cookies_for_request(spider)
            headers, impersonate = firefox_headers(
                pagination=bool(request.meta.get("pagination")),
                c=request.meta.get("category"),
            )
            request.meta["impersonate"] = impersonate
            try:
                resp = curl.get(
                    request.url,
                    headers=headers,
                    cookies=cookies,
                    impersonate=impersonate,
                    timeout=self.timeout,
                )
            except Exception as exc:
                self.logger.warning(
                    "request error on attempt %d/%d for %s: %s",
                    attempt + 1,
                    self.max_retry_times + 1,
                    request.url,
                    exc,
                )
                self._drop_cookies()
                continue

            last_response = resp
            if _valid_listing_response(resp):
                self.logger.info(
                    "%s %s bytes=%d impersonate=%s",
                    resp.status_code,
                    request.url,
                    len(resp.content),
                    impersonate,
                )
                resp_headers = [(k.encode(), v.encode()) for k, v in resp.headers.items()]
                return HtmlResponse(
                    url=str(resp.url),
                    status=resp.status_code,
                    headers=resp_headers,
                    body=resp.content,
                    request=request,
                    encoding=resp.encoding or "utf-8",
                )

            self.logger.warning(
                "invalid response status=%s bytes=%d on attempt %d/%d for %s; dropping cookies",
                resp.status_code,
                len(resp.content),
                attempt + 1,
                self.max_retry_times + 1,
                request.url,
            )
            self._drop_cookies()

        if last_response is not None:
            resp_headers = [(k.encode(), v.encode()) for k, v in last_response.headers.items()]
            return HtmlResponse(
                url=request.url,
                status=last_response.status_code,
                headers=resp_headers,
                body=last_response.content,
                request=request,
                encoding=last_response.encoding or "utf-8",
            )
        return HtmlResponse(url=request.url, status=503, body=b"", request=request, encoding="utf-8")


def _valid_listing_response(resp):
    if resp.status_code != 200:
        return False
    text = resp.text
    if "Access denied" in text or "Zugriff verweigert" in text:
        return False
    return "listingId" in text
