import hashlib
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx

AGENT = "maalai-collector/0.1 (+https://github.com/venkat200709/maalai-live)"
MAX_BYTES = 20_000_000
MAX_SECONDS = 90.0
MAX_WAIT = 30.0
RETRY = {429, 500, 502, 503, 504}


class FetchError(Exception):
    pass


class MissingError(FetchError):
    pass


@dataclass(frozen=True)
class Answer:
    url: str
    body: bytes
    received_at: datetime
    last_modified: datetime | None = None

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.body).hexdigest()


def wait_for(retry_after: str | None, attempt: int) -> float:
    if retry_after and retry_after.isdigit():
        return float(retry_after)
    return float(4**attempt)


def written_at(last_modified: str | None) -> datetime | None:
    try:
        return parsedate_to_datetime(last_modified).astimezone(UTC) if last_modified else None
    except ValueError:
        return None


class Web:
    def __init__(self, client: httpx.Client | None = None, attempts: int = 3) -> None:
        self.client = client or httpx.Client(
            timeout=40, follow_redirects=True, headers={"User-Agent": AGENT, "Accept-Encoding": "gzip"}
        )
        self.attempts = attempts

    def get(self, url: str, params: dict[str, str] | None = None) -> Answer:
        problem = "no answer"
        for attempt in range(self.attempts):
            pause = wait_for(None, attempt)
            try:
                with self.client.stream("GET", url, params=params) as response:
                    if response.status_code == 200:
                        return self.read(response)
                    if response.status_code == 404:
                        raise MissingError(f"{url}: HTTP 404")
                    problem = f"HTTP {response.status_code}"
                    if response.status_code not in RETRY:
                        break
                    pause = wait_for(response.headers.get("retry-after"), attempt)
            except httpx.HTTPError as error:
                problem = type(error).__name__
            if pause > MAX_WAIT:
                break
            if attempt + 1 < self.attempts:
                time.sleep(pause)
        raise FetchError(f"{url}: {problem}")

    def read(self, response: httpx.Response) -> Answer:
        body = bytearray()
        started = time.monotonic()
        for chunk in response.iter_bytes():
            body += chunk
            if len(body) > MAX_BYTES:
                raise FetchError(f"{response.url}: larger than {MAX_BYTES} bytes")
            if time.monotonic() - started > MAX_SECONDS:
                raise FetchError(f"{response.url}: slower than {MAX_SECONDS:.0f} seconds")
        return Answer(
            url=str(response.url),
            body=bytes(body),
            received_at=datetime.now(UTC),
            last_modified=written_at(response.headers.get("last-modified")),
        )
