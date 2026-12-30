"""Downloads files over HTTPS."""

import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path

USER_AGENT = "mountain-buddy-data"
ATTEMPTS = 4


def download(url: str, target: Path) -> bool:
    """Saves `url` as `target`. Returns False if the server has no such file."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    partial = target.with_name(target.name + ".part")
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with (
                urllib.request.urlopen(request, timeout=120) as response,
                partial.open("wb") as out,
            ):
                shutil.copyfileobj(response, out, length=1 << 20)
            partial.replace(target)
            return True
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return False
            if error.code < 500 and error.code != 429:
                raise
            if attempt == ATTEMPTS:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == ATTEMPTS:
                raise
        time.sleep(2**attempt)
    raise AssertionError("unreachable")


def require_download(url: str, target: Path) -> None:
    if not download(url, target):
        raise FileNotFoundError(f"Not found on the server: {url}")
