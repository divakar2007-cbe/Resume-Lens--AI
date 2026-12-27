"""Shared, bounded HTTP and provider-result handling for live job sources."""
import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request


class ProviderError(Exception):
    """A safe, user-displayable provider failure."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def fetch_json(provider, url, params, timeout=8, headers=None):
    query = urllib.parse.urlencode(params, doseq=True)
    request_url = url + ("&" if "?" in url else "?") + query if query else url
    request_headers = {
        "Accept": "application/json",
        "User-Agent": "ResumeLens/2.0 (live job search)",
    }
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(request_url, headers=request_headers)

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(4_000_001)
        if len(body) > 4_000_000:
            raise ProviderError("invalid_response", f"{provider} returned an oversized response.")
        return json.loads(body.decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code == 429:
            raise ProviderError("rate_limit", f"{provider} is rate-limited. Try again later.") from None
        if error.code in (401, 403):
            raise ProviderError("authentication", f"{provider} rejected the request.") from None
        raise ProviderError("http_error", f"{provider} returned HTTP {error.code}.") from None
    except urllib.error.URLError as error:
        if isinstance(error.reason, (TimeoutError, socket.timeout)):
            raise ProviderError("timeout", f"{provider} did not respond in time.") from None
        raise ProviderError("unavailable", f"{provider} is currently unavailable.") from None
    except (TimeoutError, socket.timeout):
        raise ProviderError("timeout", f"{provider} did not respond in time.") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ProviderError("invalid_response", f"{provider} returned invalid JSON.") from None
    except OSError:
        raise ProviderError("unavailable", f"{provider} is currently unavailable.") from None


def provider_result(provider, jobs=None, error=None, configured=True, fetched_at=None):
    return {
        "provider": provider,
        "ok": error is None,
        "configured": configured,
        "jobs": list(jobs or []),
        "error_code": error.code if error else "",
        "error": error.message if error else "",
        "fetched_at": fetched_at if fetched_at is not None else int(time.time()),
    }
