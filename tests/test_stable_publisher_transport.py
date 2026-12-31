"""Offline transport-boundary tests for scripts/stable_publisher.py.

Only a deterministic fake http.client.HTTPSConnection and a dummy GH_TOKEN are
used. No socket, DNS, real GitHub API or real credential is touched.
"""
import http.client
import socket
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from scripts import stable_publisher as p

TOKEN = "dummy-gh-token-not-real"
DATA = b"PK\x03\x04tested-archive\x00\xff"
API_PREFIX = "/repos/" + p.REPO


class FakeResponse:
    def __init__(self, status=200, body=b"", headers=None, read_value=None):
        self.status = status
        self.body = body
        self.headers = dict(headers or {})
        self.read_value = read_value
        self.read_calls = []

    def getheader(self, name, default=None):
        for key, value in self.headers.items():
            if key.lower() == name.lower():
                return value
        return default

    def read(self, amt=None):
        self.read_calls.append(amt)
        if self.read_value is not None:
            return self.read_value
        if amt is None:
            return self.body
        return self.body[:amt]


class Oversized:
    def __init__(self, size):
        self._size = size

    def __len__(self):
        return self._size


class FakeConnection:
    def __init__(self, host, timeout, events, responses, request_error=None):
        self.host = host
        self.timeout = timeout
        self.events = events
        self.responses = list(responses)
        self.request_error = request_error
        self.requests = []
        self.close_count = 0
        self.events.append(("connect", host))

    def request(self, method, url, body=None, headers=None):
        self.requests.append((method, url, body, headers))
        self.events.append(("request", self.host, method, url))
        if self.request_error is not None:
            raise self.request_error

    def getresponse(self):
        if not self.responses:
            raise AssertionError("unexpected getresponse without prepared response")
        self.events.append(("getresponse", self.host))
        return self.responses.pop(0)

    def close(self):
        self.close_count += 1
        self.events.append(("close", self.host))


def connection(*responses, request_error=None):
    return {"responses": list(responses), "request_error": request_error}


def headers_dict(headers):
    return {str(key).lower(): value for key, value in (headers or {}).items()}


class TransportBoundary(unittest.TestCase):
    @contextmanager
    def transport(self, specs):
        created = []
        events = []
        prepared = list(specs)

        def factory(host, timeout=None):
            index = len(created)
            if index >= len(prepared):
                raise AssertionError("unexpected HTTPSConnection to %r" % (host,))
            spec = prepared[index]
            conn = FakeConnection(host, timeout, events, spec["responses"],
                                  spec.get("request_error"))
            created.append(conn)
            return conn

        with patch.dict(p.os.environ, {"GH_TOKEN": TOKEN}, clear=False), \
                patch.object(p.http.client, "HTTPSConnection", factory), \
                patch.object(socket, "socket",
                             side_effect=AssertionError("real socket forbidden")), \
                patch.object(socket, "create_connection",
                             side_effect=AssertionError("real connection forbidden")), \
                patch.object(socket, "getaddrinfo",
                             side_effect=AssertionError("real DNS forbidden")):
            yield created, events


class RedirectBoundary(TransportBoundary):
    def test_archive_redirect_strips_authorization_and_closes_first_connection(self):
        storage = "productionresultssa123.blob.core.windows.net"
        first = FakeResponse(302, headers={
            "Location": f"https://{storage}/artifacts/123.zip?sig=abc&se=1"})
        second = FakeResponse(200, body=b"signed-archive-bytes")
        with self.transport([connection(first), connection(second)]) as (created, events):
            result = p.GitHub().request("/actions/artifacts/10/zip", archive=True)

        self.assertEqual(result, b"signed-archive-bytes")
        self.assertEqual(len(created), 2)
        self.assertEqual([c.host for c in created], ["api.github.com", storage])
        self.assertEqual([c.timeout for c in created], [30, 30])

        method, url, body, headers = created[0].requests[0]
        self.assertEqual(method, "GET")
        self.assertEqual(url, API_PREFIX + "/actions/artifacts/10/zip")
        self.assertIsNone(body)
        first_headers = headers_dict(headers)
        self.assertEqual(first_headers["authorization"], "Bearer " + TOKEN)
        self.assertEqual(first_headers["user-agent"], "rhapsodia-stable")
        self.assertEqual(first_headers["content-type"], "application/json")

        self.assertEqual(len(created[1].requests), 1)
        method, url, body, headers = created[1].requests[0]
        self.assertEqual(method, "GET")
        self.assertEqual(url, "/artifacts/123.zip?sig=abc&se=1")
        self.assertIsNone(body)
        self.assertNotIn("authorization", headers_dict(headers))
        self.assertNotIn(TOKEN, repr(created[1].requests))

        self.assertEqual(created[0].close_count, 1)
        self.assertEqual(created[1].close_count, 1)
        self.assertLess(events.index(("close", "api.github.com")),
                        events.index(("connect", storage)))

    def test_archive_redirect_accepts_actions_githubusercontent_host(self):
        storage = "pipelines.actions.githubusercontent.com"
        first = FakeResponse(302, headers={
            "Location": f"https://{storage}/v1/file?token=xyz"})
        second = FakeResponse(200, body=b"signed")
        with self.transport([connection(first), connection(second)]) as (created, _):
            result = p.GitHub().request("/actions/artifacts/10/zip", archive=True)

        self.assertEqual(result, b"signed")
        self.assertEqual([c.host for c in created], ["api.github.com", storage])
        self.assertNotIn("authorization", headers_dict(created[1].requests[0][3]))
        self.assertNotIn(TOKEN, repr(created[1].requests))

    def test_archive_redirect_rejects_non_https_before_second_connection(self):
        for location in (
            "http://production.blob.core.windows.net/a?sig=1",
            "ftp://production.blob.core.windows.net/a?sig=1",
            "//production.blob.core.windows.net/a?sig=1",
        ):
            with self.subTest(location=location):
                first = FakeResponse(302, headers={"Location": location})
                with self.transport([connection(first)]) as (created, _):
                    with self.assertRaises(p.Hold):
                        p.GitHub().request("/actions/artifacts/10/zip", archive=True)
                self.assertEqual(len(created), 1)
                self.assertEqual(created[0].host, "api.github.com")
                self.assertEqual(created[0].close_count, 1)

    def test_archive_redirect_rejects_nonapproved_host_before_second_connection(self):
        for location in (
            "https://evil.example.com/artifacts/1?sig=1",
            "https://blob.core.windows.net/artifacts/1?sig=1",
            "https://evilblob.core.windows.net/artifacts/1?sig=1",
            "https://foo.blob.core.windows.net.evil.com/artifacts/1?sig=1",
            "https://evil.com/foo.blob.core.windows.net/artifacts/1?sig=1",
            "https://foo.blob.core.windows.net@evil.com/artifacts/1?sig=1",
            "https://actions.githubusercontent.com.evil.com/artifacts/1",
        ):
            with self.subTest(location=location):
                first = FakeResponse(302, headers={"Location": location})
                with self.transport([connection(first)]) as (created, _):
                    with self.assertRaises(p.Hold):
                        p.GitHub().request("/actions/artifacts/10/zip", archive=True)
                self.assertEqual(len(created), 1)
                self.assertEqual(created[0].host, "api.github.com")
                self.assertEqual(created[0].close_count, 1)

    def test_archive_redirect_requires_302(self):
        for status in (200, 201, 301, 303, 307):
            with self.subTest(status=status):
                first = FakeResponse(status, headers={
                    "Location": "https://foo.blob.core.windows.net/a?sig=1"})
                with self.transport([connection(first)]) as (created, _):
                    with self.assertRaises(p.Hold):
                        p.GitHub().request("/actions/artifacts/10/zip", archive=True)
                self.assertEqual(len(created), 1)
                self.assertEqual(created[0].close_count, 1)

    def test_archive_second_response_must_be_200(self):
        for status in (201, 206, 301, 403, 500):
            with self.subTest(status=status):
                first = FakeResponse(302, headers={
                    "Location": "https://foo.blob.core.windows.net/a?sig=1"})
                second = FakeResponse(status, body=b"error")
                with self.transport([connection(first), connection(second)]) as (created, _):
                    with self.assertRaises(p.Hold):
                        p.GitHub().request("/actions/artifacts/10/zip", archive=True)
                self.assertEqual(len(created), 2)
                self.assertEqual(created[0].close_count, 1)
                self.assertEqual(created[1].close_count, 1)
                self.assertEqual(second.read_calls, [])


class BoundedReadBoundary(TransportBoundary):
    def test_archive_read_is_bounded_to_limit_plus_one(self):
        first = FakeResponse(302, headers={
            "Location": "https://foo.blob.core.windows.net/a?sig=1"})
        second = FakeResponse(200, body=b"ok")
        with self.transport([connection(first), connection(second)]) as (created, _):
            self.assertEqual(p.GitHub().request("/actions/artifacts/10/zip",
                                                archive=True), b"ok")
        self.assertEqual(created[1].requests[0][0], "GET")
        self.assertEqual(second.read_calls, [p.LIMIT + 1])

        # An oversized signed archive is rejected after the exact bound read.
        first = FakeResponse(302, headers={
            "Location": "https://foo.blob.core.windows.net/a?sig=1"})
        oversized = FakeResponse(200, read_value=Oversized(p.LIMIT + 1))
        with self.transport([connection(first), connection(oversized)]) as (created, _):
            with self.assertRaises(p.Hold):
                p.GitHub().request("/actions/artifacts/10/zip", archive=True)
        self.assertEqual(oversized.read_calls, [p.LIMIT + 1])
        self.assertEqual([c.close_count for c in created], [1, 1])

    def test_json_get_read_is_bounded_and_oversize_rejected(self):
        response = FakeResponse(200, body=b'{"ref": "refs/heads/main"}')
        with self.transport([connection(response)]) as (created, _):
            result = p.GitHub().request("/git/ref/heads/main")
        self.assertEqual(result, {"ref": "refs/heads/main"})
        self.assertEqual(response.read_calls, [p.LIMIT + 1])
        self.assertEqual(created[0].host, "api.github.com")

        oversize = FakeResponse(200, read_value=Oversized(p.LIMIT + 1))
        with self.transport([connection(oversize)]) as (_, __):
            with self.assertRaises(p.Hold):
                p.GitHub().request("/git/ref/heads/main")
        self.assertEqual(oversize.read_calls, [p.LIMIT + 1])

    def test_write_response_read_is_capped_at_two_mib(self):
        response = FakeResponse(201, body=b'{"id": 27}')
        with self.transport([connection(response)]) as (_, __):
            result = p.GitHub().request("/releases", "POST", {"tag_name": "v1.0.0"})
        self.assertEqual(result, {"id": 27})
        self.assertEqual(response.read_calls, [2 << 20])

        # A valid JSON document larger than the cap is truncated and rejected.
        huge = FakeResponse(201, body=b'{"x": "' + b"a" * (2 << 20) + b'"}')
        with self.transport([connection(huge)]) as (_, __):
            result = p.GitHub().request("/releases", "POST", {"tag_name": "v1.0.0"})
        self.assertIs(result, False)
        self.assertEqual(huge.read_calls, [2 << 20])


class WriteBoundary(TransportBoundary):
    def test_write_5xx_is_ambiguous_oserror_and_unread(self):
        for method, status in (
            ("POST", 500), ("POST", 502), ("POST", 599),
            ("PATCH", 500), ("PATCH", 503), ("PATCH", 599),
        ):
            with self.subTest(method=method, status=status):
                response = FakeResponse(status, body=b'{"id": 9}')
                with self.transport([connection(response)]) as (created, _):
                    with self.assertRaises(OSError):
                        p.GitHub().request("/releases/9", method, {"draft": False})
                self.assertEqual(response.read_calls, [])
                self.assertEqual(created[0].close_count, 1)

    def test_write_success_status_is_method_specific(self):
        cases = (
            ("POST", 201, True),
            ("POST", 200, False),
            ("PATCH", 200, True),
            ("PATCH", 201, False),
        )
        for method, status, accepted in cases:
            with self.subTest(method=method, status=status):
                response = FakeResponse(status, body=b'{"ok": true}')
                with self.transport([connection(response)]) as (_, __):
                    result = p.GitHub().request("/releases/9", method, {"a": 1})
                if accepted:
                    self.assertEqual(result, {"ok": True})
                    self.assertEqual(response.read_calls, [2 << 20])
                else:
                    self.assertIs(result, False)
                    self.assertEqual(response.read_calls, [])

    def test_write_malformed_or_non_dict_response_returns_false(self):
        bodies = (
            b"", b"not-json", b"{", b"}", b"[1,2]", b'"text"',
            b"null", b"42", b"true", b"NaN",
        )
        for method, status in (("POST", 201), ("PATCH", 200)):
            for body in bodies:
                with self.subTest(method=method, body=body):
                    response = FakeResponse(status, body=body)
                    with self.transport([connection(response)]) as (_, __):
                        result = p.GitHub().request("/releases/9", method, {"a": 1})
                    self.assertIs(result, False)
                    self.assertEqual(response.read_calls, [2 << 20])

    def test_write_non_success_non_5xx_status_returns_false(self):
        for method, status in (
            ("POST", 302), ("POST", 400), ("POST", 401), ("POST", 403),
            ("POST", 404), ("POST", 409), ("POST", 422), ("POST", 429),
            ("PATCH", 404), ("PATCH", 409),
        ):
            with self.subTest(method=method, status=status):
                response = FakeResponse(status, body=b'{"id": 9}')
                with self.transport([connection(response)]) as (created, _):
                    result = p.GitHub().request("/releases/9", method, {"a": 1})
                self.assertIs(result, False)
                self.assertEqual(response.read_calls, [])
                self.assertEqual(created[0].close_count, 1)

    def test_get_requires_200_status(self):
        for status in (201, 202, 204, 301, 403, 404):
            with self.subTest(status=status):
                response = FakeResponse(status, body=b'{"ok": true}')
                with self.transport([connection(response)]) as (created, _):
                    with self.assertRaises(p.Hold):
                        p.GitHub().request("/git/ref/heads/main")
                self.assertEqual(response.read_calls, [])
                self.assertEqual(created[0].close_count, 1)


class TransportShape(TransportBoundary):
    def test_upload_uses_uploads_host_exact_path_and_zip_content_type(self):
        version = "1.10.0"
        response = FakeResponse(201, body=b'{"id": 27, "name": "asset"}')
        path = f"/releases/9/assets?name=rhapsodia-{version}.zip"
        with self.transport([connection(response)]) as (created, _):
            result = p.GitHub().request(path, "POST", DATA)

        self.assertEqual(result, {"id": 27, "name": "asset"})
        self.assertEqual(len(created), 1)
        conn = created[0]
        self.assertEqual(conn.host, "uploads.github.com")
        self.assertEqual(conn.timeout, 30)
        self.assertEqual(len(conn.requests), 1)
        method, url, body, headers = conn.requests[0]
        self.assertEqual(method, "POST")
        self.assertEqual(url, API_PREFIX + "/releases/9/assets?name=rhapsodia-1.10.0.zip")
        self.assertIs(body, DATA)
        h = headers_dict(headers)
        self.assertEqual(h["authorization"], "Bearer " + TOKEN)
        self.assertEqual(h["user-agent"], "rhapsodia-stable")
        self.assertEqual(h["content-type"], "application/zip")
        self.assertEqual(conn.close_count, 1)

    def test_json_body_uses_api_host_canonical_payload_and_json_type(self):
        payload = {"b": 1, "a": {"d": 2, "c": 3}}
        response = FakeResponse(200, body=b'{"ok": true}')
        with self.transport([connection(response)]) as (created, _):
            result = p.GitHub().request("/releases/9", "PATCH", payload)

        self.assertEqual(result, {"ok": True})
        conn = created[0]
        self.assertEqual(conn.host, "api.github.com")
        method, url, body, headers = conn.requests[0]
        self.assertEqual(method, "PATCH")
        self.assertEqual(url, API_PREFIX + "/releases/9")
        self.assertEqual(body, b'{"a":{"c":3,"d":2},"b":1}')
        h = headers_dict(headers)
        self.assertEqual(h["content-type"], "application/json")
        self.assertEqual(h["authorization"], "Bearer " + TOKEN)

    def test_none_body_get_uses_api_host_and_no_payload(self):
        response = FakeResponse(200, body=b'[]')
        with self.transport([connection(response)]) as (created, _):
            result = p.GitHub().request("/releases?per_page=100")

        self.assertEqual(result, [])
        conn = created[0]
        self.assertEqual(conn.host, "api.github.com")
        method, url, body, headers = conn.requests[0]
        self.assertEqual(method, "GET")
        self.assertEqual(url, API_PREFIX + "/releases?per_page=100")
        self.assertIsNone(body)
        h = headers_dict(headers)
        self.assertEqual(h["content-type"], "application/json")
        self.assertEqual(h["authorization"], "Bearer " + TOKEN)
        self.assertEqual(conn.close_count, 1)

    def test_request_exception_still_closes_connection(self):
        for error in (OSError("boom"), http.client.HTTPException("boom")):
            with self.subTest(error=type(error).__name__):
                with self.transport([connection(request_error=error)]) as (created, _):
                    with self.assertRaises(type(error)):
                        p.GitHub().request("/git/ref/heads/main")
                self.assertEqual(created[0].close_count, 1)
                self.assertEqual(created[0].requests[0][0], "GET")


if __name__ == "__main__":
    unittest.main()
