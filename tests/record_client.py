"""Follow the automatic browser check in record page integration tests."""

import hashlib
import re

from starlette.testclient import TestClient

from maya.core.search_challenge import DIFFICULTY, VERIFY_PATH


def record_proof(response):
    token_input = re.search(r'name="token" value="([^"]+)"', response.text)
    if not token_input:
        raise AssertionError("Missing record verification token")
    token = token_input[1]
    for solution in range(1000000):
        digest = hashlib.sha256(f"{token}:{solution}".encode()).hexdigest()
        if digest.startswith("0" * DIFFICULTY):
            return {"token": token, "solution": str(solution)}
    raise AssertionError("Record verification proof not found")


def get_record(app, path):
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        # JSON endpoints require the cookie issued by the corresponding record page.
        page, _, _ = path.partition("/json/")
        response = client.get(page)
        if 'id="challenge"' not in response.text:
            return response if page == path else client.get(path)
        verified = client.post(VERIFY_PATH, data=record_proof(response), follow_redirects=False)
        if verified.status_code != 303:
            raise AssertionError(f"Record verification failed with HTTP {verified.status_code}")
        return client.get(path)
