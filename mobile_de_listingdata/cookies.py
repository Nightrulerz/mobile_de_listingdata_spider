import asyncio
from typing import Any

from camoucat.async_api import AsyncCamoucat

FIREFOX_USER_PREFS = {
    "toolkit.telemetry.enabled": False,
    "toolkit.telemetry.unified": False,
    "datareporting.healthreport.uploadEnabled": False,
    "datareporting.policy.dataSubmissionEnabled": False,
    "app.shield.optoutstudies.enabled": False,
    "browser.shell.checkDefaultBrowser": False,
}

CAMOUCAT_OPTIONS: dict[str, Any] = {
    "headless": False,
    "persistent_context": False,
    "passthrough": False,
    "telemetry": False,
    "debug": False,
    "os": "linux",
    "geoip": True,
    "humanize": {"seed": 20261215},
    "block_webrtc": False,
    "block_webgl": False,
    "block_images": False,
    "enable_cache": False,
    "disable_coop": False,
    "main_world_eval": False,
    "firefox_user_prefs": FIREFOX_USER_PREFS,
    "i_know_what_im_doing": False,
}


async def _wait_for_cookie(context, name, timeout_ms=20000):
    waited = 0
    while waited < timeout_ms:
        cookies = await context.cookies()
        if any(cookie["name"] == name for cookie in cookies):
            return True
        await asyncio.sleep(0.25)
        waited += 250
    return False


async def _get_cookies():
    """Open mobile.de and return its cookies after the homepage has loaded.

    domcontentloaded fires while the sensor is still running. Cookies taken
    then are rejected by the search page. A 403 is Akamai's first answer:
    wait for ak_bmsc, then load the page again. `vi` is set by the homepage
    only after that load finishes.
    """
    async with AsyncCamoucat(**CAMOUCAT_OPTIONS) as browser:
        context = await browser.new_context()
        page = await context.new_page()
        response = await page.goto(
            "https://www.mobile.de/",
            wait_until="domcontentloaded",
            timeout=60000,
        )
        if response is None or response.status != 200:
            await _wait_for_cookie(context, "ak_bmsc")
            response = await page.goto(
                "https://www.mobile.de/",
                wait_until="load",
                timeout=60000,
            )
        else:
            await page.wait_for_load_state("load")
        await _wait_for_cookie(context, "vi")
        await page.wait_for_function(
            "() => document.title && !document.title.startsWith('Loading ')",
            timeout=20000,
        )
        return {cookie["name"]: cookie["value"] for cookie in await context.cookies()}


def harvest_cookies():
    return asyncio.run(_get_cookies())
