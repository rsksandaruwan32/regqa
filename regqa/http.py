import json, time, urllib.error, urllib.request


class Client:
    """Polite HTTP client: self-throttles, backs off on errors, honours Retry-After."""

    def __init__(self, min_interval=0.6, max_retries=5, timeout=40, ua="RegQA/1.0"):
        self.base = self.interval = min_interval
        self.max_retries, self.timeout, self.ua = max_retries, timeout, ua
        self._last = 0.0

    def _wait(self):
        d = self.interval - (time.monotonic() - self._last)
        if d > 0:
            time.sleep(d)

    def get(self, url, maxb=4_000_000):
        err = None
        for i in range(self.max_retries):
            self._wait()
            try:
                req = urllib.request.Request(url, headers={"User-Agent": self.ua})
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    data = r.read(maxb).decode("utf-8", "ignore")
                self._last = time.monotonic()
                self.interval = max(self.base, self.interval * 0.9)
                return data
            except urllib.error.HTTPError as e:
                err = e
                if e.code in (404, 410):
                    raise
                ra = e.headers.get("Retry-After") if e.headers else None
                pause = float(ra) if ra and ra.isdigit() else 2 ** i
            except Exception as e:
                err, pause = e, 2 ** i
            self._last = time.monotonic()
            self.interval = min(8.0, self.interval * 2)
            time.sleep(min(60, pause))
        raise RuntimeError(f"GET failed after retries: {url}: {err}")

    def json(self, url):
        return json.loads(self.get(url))
