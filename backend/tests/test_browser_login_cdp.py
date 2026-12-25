import glob
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from bagaoji import browser_login, web_login_cdp


def _find_headless_browser():
    candidates = [os.environ.get("BAGAOJI_TEST_BROWSER") or ""]
    candidates += [
        shutil.which("chromium") or "",
        shutil.which("google-chrome") or "",
        shutil.which("chrome-headless-shell") or "",
    ]
    candidates += glob.glob(
        "/root/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell"
    )
    for item in candidates:
        if item and os.path.isfile(item):
            return item
    return ""


class _LoginPageHandler(BaseHTTPRequestHandler):
    def _html(self, body):
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/set"):
            self._html(
                "<!doctype html><meta charset='utf-8'><title>login</title>"
                "<script>document.cookie='MUSIC_U=cdp-secret; path=/';"
                "document.cookie='__csrf=csrf-token; path=/';</script>"
                "<h1>login ok</h1>"
            )
            return
        if self.path.startswith("/click"):
            self._html(
                "<!doctype html><meta charset='utf-8'><title>click</title>"
                "<style>body{margin:0}button{position:fixed;left:0;top:0;"
                "width:200px;height:60px;font-size:18px}</style>"
                "<button onclick=\"document.cookie='MUSIC_U=clicked; path=/'\">"
                "点这里登录</button>"
            )
            return
        if self.path.startswith("/input"):
            self._html(
                "<!doctype html><meta charset='utf-8'><title>input</title>"
                "<style>body{margin:0}input{position:fixed;left:0;top:0;"
                "width:300px;height:60px;font-size:18px}</style>"
                "<input oninput=\"document.cookie='MUSIC_U='+this.value+'; path=/'\">"
            )
            return
        self._html("<!doctype html><title>waiting</title><h1>no cookie</h1>")

    def log_message(self, *args):
        pass


class CdpWebLoginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.browser = _find_headless_browser()
        if not cls.browser or not shutil.which("openssl"):
            raise unittest.SkipTest("缺少 Chromium 内核浏览器或 openssl，跳过 CDP 登录测试")
        cls.tmp = tempfile.mkdtemp(prefix="bagaoji-cdp-test-")
        cls.cert = os.path.join(cls.tmp, "cert.pem")
        cls.key = os.path.join(cls.tmp, "key.pem")
        subprocess.run(
            [
                "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                "-days", "2", "-keyout", cls.key, "-out", cls.cert,
                "-subj", "/CN=127.0.0.1",
                "-addext", "subjectAltName=IP:127.0.0.1",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _LoginPageHandler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cls.cert, cls.key)
        cls.server.socket = context.wrap_socket(cls.server.socket, server_side=True)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "server"):
            cls.server.shutdown()
            cls.server.server_close()
        if hasattr(cls, "tmp"):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.old_env = {
            key: os.environ.get(key)
            for key in (
                "BAGAOJI_LOGIN_BROWSER",
                "BAGAOJI_LOGIN_NO_APP",
                "BAGAOJI_LOGIN_EXTRA_ARGS",
                "BAGAOJI_HEADLESS_BROWSER",
                "BAGAOJI_HEADLESS_EXTRA_ARGS",
                "DISPLAY",
                "WAYLAND_DISPLAY",
            )
        }
        os.environ["BAGAOJI_LOGIN_BROWSER"] = self.browser
        os.environ["BAGAOJI_LOGIN_NO_APP"] = "1"
        os.environ["BAGAOJI_LOGIN_EXTRA_ARGS"] = (
            "--no-sandbox --disable-gpu --ignore-certificate-errors"
        )
        os.environ["BAGAOJI_HEADLESS_BROWSER"] = self.browser
        os.environ["BAGAOJI_HEADLESS_EXTRA_ARGS"] = "--ignore-certificate-errors"
        os.environ["DISPLAY"] = ":0"

    def tearDown(self):
        for key, value in self.old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_browser_available_uses_override(self):
        self.assertTrue(web_login_cdp.browser_available())
        if sys.platform != "darwin":
            os.environ["DISPLAY"] = ":0"
            self.assertTrue(browser_login.native_supported())
            os.environ.pop("DISPLAY", None)
            os.environ.pop("WAYLAND_DISPLAY", None)
            self.assertFalse(browser_login.native_supported())
            self.assertTrue(browser_login.embedded_supported())

    def test_cdp_login_returns_target_cookies(self):
        login = browser_login.NativeWebLogin(
            "https://127.0.0.1:%d/set" % self.port, "MUSIC_U", "测试登录", timeout=30
        )
        login.start()
        try:
            cookies = login.wait()
        finally:
            login.cancel()
        names = {item["name"]: item["value"] for item in cookies}
        self.assertEqual(names.get("MUSIC_U"), "cdp-secret")
        self.assertEqual(names.get("__csrf"), "csrf-token")
        header = browser_login.cookie_header(cookies, "127.0.0.1")
        self.assertIn("MUSIC_U=cdp-secret", header)

    def test_cancel_closes_browser(self):
        login = browser_login.NativeWebLogin(
            "https://127.0.0.1:%d/nocookie" % self.port, "MUSIC_U", "测试登录", timeout=30
        )
        login.start()
        errors = []

        def run_wait():
            try:
                login.wait()
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        worker = threading.Thread(target=run_wait)
        worker.start()
        time.sleep(2.0)
        login.cancel()
        worker.join(timeout=10)
        self.assertFalse(worker.is_alive())
        self.assertTrue(errors)
        self.assertIsInstance(errors[0], browser_login.BrowserLoginCancelled)

    def test_embedded_login_streams_frames_and_forwards_click(self):
        os.environ.pop("DISPLAY", None)
        os.environ.pop("WAYLAND_DISPLAY", None)
        login = browser_login.NativeWebLogin(
            "https://127.0.0.1:%d/click" % self.port, "MUSIC_U", "内嵌登录", timeout=30
        )
        login.start()
        self.assertTrue(login.embedded)
        result = {}
        frames = []

        def run_wait():
            try:
                result["cookies"] = login.wait()
            except Exception as e:  # noqa: BLE001
                result["error"] = e

        worker = threading.Thread(target=run_wait)
        worker.start()
        try:
            stream = login.frame_stream()
            deadline = time.time() + 12
            while time.time() < deadline:
                frame = next(stream)
                if frame:
                    frames.append(frame)
                    break
            self.assertTrue(frames, "应当收到至少一帧登录画面")
            self.assertTrue(frames[0]["image"])
            self.assertEqual(frames[0]["width"], web_login_cdp.EMBED_WIDTH)
            # 点击页面左上角“点这里登录”按钮，页面 JS 会写入 MUSIC_U
            login.dispatch_input({"type": "click", "x": 40, "y": 25})
            worker.join(timeout=15)
        finally:
            login.cancel()
        self.assertFalse(worker.is_alive())
        self.assertNotIn("error", result)
        names = {item["name"]: item["value"] for item in result["cookies"]}
        self.assertEqual(names.get("MUSIC_U"), "clicked")

    def test_embedded_login_forwards_text_input(self):
        os.environ.pop("DISPLAY", None)
        os.environ.pop("WAYLAND_DISPLAY", None)
        login = browser_login.NativeWebLogin(
            "https://127.0.0.1:%d/input" % self.port, "MUSIC_U", "内嵌输入", timeout=30
        )
        login.start()
        result = {}

        def run_wait():
            try:
                result["cookies"] = login.wait()
            except Exception as e:  # noqa: BLE001
                result["error"] = e

        worker = threading.Thread(target=run_wait)
        worker.start()
        try:
            stream = login.frame_stream()
            deadline = time.time() + 12
            while time.time() < deadline:
                frame = next(stream)
                if frame:
                    break
            time.sleep(0.4)
            login.dispatch_input({"type": "click", "x": 60, "y": 25})
            time.sleep(0.4)
            login.dispatch_input({"type": "text", "text": "9527"})
            worker.join(timeout=15)
        finally:
            login.cancel()
        self.assertFalse(worker.is_alive())
        self.assertNotIn("error", result)
        names = {item["name"]: item["value"] for item in result["cookies"]}
        self.assertEqual(names.get("MUSIC_U"), "9527")


if __name__ == "__main__":
    unittest.main()
