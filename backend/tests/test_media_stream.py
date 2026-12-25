import json
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from bagaoji import server
from bagaoji.web import media
from bagaoji.web.state import ApiError


class _OriginHandler(BaseHTTPRequestHandler):
    payload = b"fake-video-bytes" * 1024

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", str(len(self.payload)))
        self.end_headers()
        self.wfile.write(self.payload)

    def log_message(self, *args):
        pass


class MediaStreamTests(unittest.TestCase):
    def setUp(self):
        self.origin = ThreadingHTTPServer(("127.0.0.1", 0), _OriginHandler)
        self.origin_port = self.origin.server_address[1]
        threading.Thread(target=self.origin.serve_forever, daemon=True).start()
        self.httpd = server.make_server("127.0.0.1", 0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.origin.shutdown()
        self.origin.server_close()

    def test_rejects_private_address(self):
        with self.assertRaises(ApiError):
            media._ensure_public_url("http://127.0.0.1:8080/secret")
        with self.assertRaises(ApiError):
            media._ensure_public_url("file:///etc/passwd")

    def test_streams_upstream_bytes(self):
        url = "http://127.0.0.1:%d/v.mp4" % self.origin_port
        body = json.dumps({"url": url, "timeout": 10}).encode("utf-8")
        with mock.patch.object(media, "_ensure_public_url", side_effect=lambda value: value):
            req = urllib.request.Request(
                "http://127.0.0.1:%d/api/media/fetch" % self.port,
                data=body,
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = resp.read()
                ctype = resp.headers.get("Content-Type")
                length = resp.headers.get("Content-Length")
        self.assertEqual(data, _OriginHandler.payload)
        self.assertEqual(ctype, "video/mp4")
        self.assertEqual(length, str(len(_OriginHandler.payload)))


if __name__ == "__main__":
    unittest.main()
