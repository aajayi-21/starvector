"""A transport that sends nothing: the provider cache alone answers.

Spec: docs/specs/image-bias.md section 5. An offline analysis command
gives this transport to the HTTP client of a provider. A vector that
is in the response cache is read as before, because a cache hit sends
no POST. A vector that is not in the cache makes the provider send a
POST, and this transport raises in its position: no socket opens, no
retry follows, and no vector comes from a different source.
"""

import httpx

# The key that a cache-only client gets. A provider client refuses an
# empty key, and this transport sends no header to a network.
PLACEHOLDER_KEY = "cache-only-no-key"


class ProviderCacheMiss(LookupError):
    """A provider vector is not in the cache, and nothing was sent.

    The text names the method and the path of the POST that the
    provider tried. It holds no key and no input.
    """


class CacheOnlyTransport(httpx.BaseTransport):
    """An HTTP transport that raises ProviderCacheMiss for each message.

    ProviderCacheMiss is not an httpx error, thus the retry loop of a
    provider client does not catch it and it goes to the caller.
    """

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        raise ProviderCacheMiss(
            f"a provider vector is not in the cache, and the cache-only "
            f"transport sends no {request.method} to "
            f"{request.url.host}{request.url.path}")
