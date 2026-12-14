"""Follow the automatic browser check in record page integration tests."""

import hashlib
import re

from starlette.testclient import TestClient

from maya.core.search_challenge import DIFFICULTY, VERIFY_PATH


def get_record(app, path):
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        response = client.get(path)
        token_input = re.search(r'name="token" value="([^"]+)"', response.text)
        if not token_input or 'id="challenge"' not in response.text:
            return response
        token = token_input[1]
        for solution in range(1000000):
            digest = hashlib.sha256(f"{token}:{solution}".encode()).hexdigest()
            if digest.startswith("0" * DIFFICULTY):
                return client.post(VERIFY_PATH, data={"token": token, "solution": str(solution)})
        raise AssertionError("Record verification proof not found")
