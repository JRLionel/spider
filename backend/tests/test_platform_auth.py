import os
import tempfile
import time
import unittest
from unittest import mock

from bagaoji import browser_login, platform_auth


class PlatformAuthTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "sessions.json")
        self.old_path = platform_auth.SESSIONS_PATH
        platform_auth.SESSIONS_PATH = self.path
        platform_auth.reset_runtime()

    def tearDown(self):
        platform_auth.reset_runtime()
        platform_auth.SESSIONS_PATH = self.old_path
        self.tmp.cleanup()

    def test_manual_cookie_is_verified_and_returned_without_persisting(self):
        row, record = platform_auth.build_cookie_record(
            "xhs", "a1=secret-value; web_session=session-value", remember=True
        )
        self.assertTrue(row["session_saved"])
        self.assertEqual(row["status"], "saved")
        self.assertNotIn("secret-value", str(row))
        self.assertEqual(record["cookie"], "a1=secret-value; web_session=session-value")
        self.assertFalse(os.path.exists(self.path))
        self.assertIsNone(platform_auth.resolve_cookie("xhs"))

        snap = platform_auth.snapshot({"xhs": record})
        saved = next(p for p in snap["platforms"] if p["name"] == "xhs")
        self.assertTrue(saved["session_saved"])
        self.assertEqual(saved["cookie_masked"], row["cookie_masked"])

    def test_soda_client_login_is_marked_unsupported(self):
        row = next(
            item for item in platform_auth.snapshot({})["platforms"]
            if item["name"] == "soda"
        )
        self.assertFalse(row["login_available"])
        self.assertEqual(row["login_modes"], [])
        self.assertEqual(row["status"], "unsupported")
        with self.assertRaises(platform_auth.PlatformAuthError):
            platform_auth.build_cookie_record("soda", "sessionid=not-supported")

    def test_netease_supports_browser_qr_and_cookie_login(self):
        row = next(
            item for item in platform_auth.snapshot({})["platforms"]
            if item["name"] == "netease"
        )
        self.assertIn("browser", row["login_modes"])
        self.assertIn("qr", row["login_modes"])
        self.assertIn("cookie", row["login_modes"])
        self.assertEqual(row["login_url"], "https://music.163.com/#/login")

    def test_cookie_platforms_use_their_official_login_pages(self):
        rows = {
            item["name"]: item
            for item in platform_auth.snapshot({})["platforms"]
        }
        self.assertIn("browser", rows["bilibili"]["login_modes"])
        self.assertIn("qr", rows["bilibili"]["login_modes"])
        self.assertEqual(
            rows["bilibili"]["login_url"],
            "https://passport.bilibili.com/login",
        )
        self.assertIn("browser", rows["douyin"]["login_modes"])
        self.assertEqual(
            rows["douyin"]["login_url"],
            "https://www.douyin.com/user/self",
        )
        self.assertIn("browser", rows["xhs"]["login_modes"])
        self.assertEqual(
            rows["xhs"]["login_url"],
            "https://www.xiaohongshu.com/explore",
        )
        self.assertEqual(platform_auth._BROWSER_COOKIE_NAMES["bilibili"], "SESSDATA")
        self.assertEqual(platform_auth._BROWSER_COOKIE_NAMES["douyin"], "sessionid")
        self.assertEqual(platform_auth._BROWSER_COOKIE_NAMES["xhs"], "web_session")

    def test_browser_login_returns_record_for_browser_storage(self):
        class FakeLauncher:
            cancelled = False

            def __init__(self, url, cookie_name, title, timeout=300, embed=None):
                self.url = url
                self.cookie_name = cookie_name

            def start(self):
                pass

            def wait(self):
                return [
                    {
                        "name": "MUSIC_U",
                        "value": "browser-secret",
                        "domain": ".music.163.com",
                    },
                    {
                        "name": "__csrf",
                        "value": "csrf-value",
                        "domain": ".163.com",
                    },
                    {
                        "name": "wrong",
                        "value": "ignored",
                        "domain": ".example.com",
                    },
                ]

            def cancel(self):
                self.cancelled = True

        with mock.patch.object(
            platform_auth.browser_login, "NativeWebLogin", FakeLauncher
        ), mock.patch.dict(
            platform_auth._VERIFIERS,
            {
                "netease": lambda cookie, timeout=15: {
                    "valid": True,
                    "account": {"id": "42", "name": "Cloud User"},
                }
            },
        ):
            started = platform_auth.start_browser_login("netease", remember=True)
            session_id = started["session_id"]
            result = None
            for _ in range(100):
                result = platform_auth.poll_browser_login("netease", session_id)
                if result["status"] in ("confirmed", "error", "cancelled"):
                    break
                time.sleep(0.01)

        self.assertEqual(result["status"], "confirmed")
        self.assertTrue(result["platform"]["logged_in"])
        self.assertEqual(result["platform"]["account"]["name"], "Cloud User")
        record = result["record"]
        self.assertIn("MUSIC_U=browser-secret", record["cookie"])
        self.assertIn("__csrf=csrf-value", record["cookie"])
        self.assertNotIn("ignored", record["cookie"])
        self.assertFalse(os.path.exists(self.path))
        snap = platform_auth.snapshot({"netease": record})
        row = next(p for p in snap["platforms"] if p["name"] == "netease")
        self.assertTrue(row["logged_in"])

    def test_browser_login_saves_platform_without_automatic_verifier(self):
        class FakeLauncher:
            cookie_name = ""
            cancelled = False

            def __init__(self, url, cookie_name, title, timeout=300, embed=None):
                type(self).cookie_name = cookie_name

            def start(self):
                pass

            def wait(self):
                return [
                    {
                        "name": "sessionid",
                        "value": "douyin-session",
                        "domain": ".douyin.com",
                    },
                    {
                        "name": "sessionid_ss",
                        "value": "douyin-session-ss",
                        "domain": ".douyin.com",
                    },
                ]

            def cancel(self):
                type(self).cancelled = True

        with mock.patch.object(
            platform_auth.browser_login, "NativeWebLogin", FakeLauncher
        ):
            started = platform_auth.start_browser_login("douyin", remember=True)
            session_id = started["session_id"]
            result = None
            for _ in range(100):
                result = platform_auth.poll_browser_login("douyin", session_id)
                if result["status"] in ("confirmed", "error", "cancelled"):
                    break
                time.sleep(0.01)

        self.assertEqual(FakeLauncher.cookie_name, "sessionid")
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(result["platform"]["status"], "saved")
        self.assertFalse(result["platform"]["logged_in"])
        record = result["record"]
        self.assertIn("sessionid=douyin-session", record["cookie"])
        self.assertIn("sessionid_ss=douyin-session-ss", record["cookie"])

    def test_browser_cookie_header_rejects_wrong_domain_and_control_chars(self):
        cookie = browser_login.cookie_header(
            [
                {"name": "MUSIC_U", "value": "ok", "domain": ".163.com"},
                {"name": "bad", "value": "x\r\ny", "domain": ".music.163.com"},
                {"name": "other", "value": "no", "domain": ".example.com"},
            ],
            "music.163.com",
        )
        self.assertEqual(cookie, "MUSIC_U=ok")

    def test_verifiable_cookie_records_account_and_login_status(self):
        with mock.patch.dict(
            platform_auth._VERIFIERS,
            {
                "bilibili": lambda cookie, timeout=15: {
                    "valid": True,
                    "account": {
                        "id": "42",
                        "name": "Demo User",
                        "avatar": "https://img.example/avatar.jpg",
                        "level": 6,
                    },
                }
            },
        ):
            row, record = platform_auth.build_cookie_record(
                "bilibili", "SESSDATA=secret; bili_jct=csrf", remember=True
            )
        self.assertTrue(row["logged_in"])
        self.assertEqual(row["status"], "logged_in")
        self.assertEqual(row["account"]["name"], "Demo User")
        self.assertNotIn("SESSDATA=secret", str(row))
        self.assertEqual(record["cookie"], "SESSDATA=secret; bili_jct=csrf")

    def test_verify_record_updates_status_without_side_effects(self):
        record = {
            "cookie": "SESSDATA=secret",
            "remember": True,
            "status": "saved",
            "account": {},
            "updated_at": 1,
        }
        with mock.patch.dict(
            platform_auth._VERIFIERS,
            {"bilibili": lambda cookie, timeout=15: {"valid": False, "message": "已失效"}},
        ):
            row, updated = platform_auth.verify_record("bilibili", record)
        self.assertEqual(row["status"], "expired")
        self.assertEqual(updated["status"], "expired")
        self.assertEqual(updated["message"], "已失效")
        self.assertEqual(record["status"], "saved")

    def test_qr_login_returns_record_on_confirm(self):
        polls = iter([
            {"status": "waiting", "message": "waiting"},
            {"status": "scanned", "message": "scanned"},
            {
                "status": "confirmed",
                "message": "ok",
                "cookie": "SESSDATA=qr-secret; bili_jct=csrf",
            },
        ])
        with mock.patch.dict(
            platform_auth._QR_PROVIDERS,
            {
                "bilibili": (
                    lambda timeout=15: ("qr-key", "https://example.com/qr"),
                    lambda key, timeout=15: next(polls),
                )
            },
        ), mock.patch.dict(
            platform_auth._VERIFIERS,
            {
                "bilibili": lambda cookie, timeout=15: {
                    "valid": True,
                    "account": {"id": "7", "name": "QR User", "avatar": ""},
                }
            },
        ):
            started = platform_auth.start_qr_login("bilibili", remember=True)
            sid = started["session_id"]
            self.assertEqual(started["qr_url"], "https://example.com/qr")
            self.assertEqual(platform_auth.poll_qr_login("bilibili", sid)["status"], "waiting")
            self.assertEqual(platform_auth.poll_qr_login("bilibili", sid)["status"], "scanned")
            done = platform_auth.poll_qr_login("bilibili", sid)
        self.assertEqual(done["status"], "confirmed")
        self.assertTrue(done["platform"]["logged_in"])
        self.assertEqual(done["platform"]["account"]["name"], "QR User")
        self.assertEqual(done["record"]["cookie"], "SESSDATA=qr-secret; bili_jct=csrf")
        self.assertFalse(os.path.exists(self.path))


if __name__ == "__main__":
    unittest.main()
