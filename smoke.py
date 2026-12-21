"""Exercise a disposable local installation. Leaves two synthetic accounts."""
import json
import secrets
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def call(path, status, method="GET", data=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = json.dumps(data).encode() if data else None
    req = Request("http://127.0.0.1:8061" + path, body, headers, method=method)
    try:
        response = urlopen(req, timeout=10)
    except HTTPError as exc:
        response = exc
    with response:
        print(method, path, response.code)
        if response.code != status:
            raise RuntimeError(f"Expected {status}, got {response.code}")
        return json.load(response) if status != 204 else None


def tester():
    data = {"email": secrets.token_hex(8) + "@example.org", "password": secrets.token_hex(16)}
    call("/auth/register", 201, "POST", data)
    return call("/auth/login", 200, "POST", data)["access_token"]


if __name__ == "__main__":
    call("/health", 200)
    a, b = tester(), tester()
    bug = dict(title="Pause crash", build="0.4", steps="Pause during load",
               expected="Menu", actual="Crash")
    path = "/bugs/" + str(call("/bugs", 201, "POST", bug, a)["id"])
    assert call(path, 200, token=a)["title"] == bug["title"]
    assert call(path, 403, token=b)["error"]["status"] == 403
    call(path, 204, "DELETE", token=a)
    call(path, 404, token=a)
