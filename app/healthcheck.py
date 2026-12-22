"""Container healthcheck for the api: python -m app.healthcheck."""

import sys
import urllib.request

try:
    with urllib.request.urlopen("http://127.0.0.1:8000/healthz", timeout=4) as reply:
        sys.exit(reply.status != 200)
except OSError:
    sys.exit(1)
