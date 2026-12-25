import json
import threading
import unittest
import urllib.request
from unittest import mock

from bagaoji import server
from bagaoji.models import MediaResult, VideoStream
from bagaoji.web import api, tasks
from bagaoji.web.state import ApiError


class WebServerSmokeTests(unittest.TestCase):
    def test_health_and_adapters(self):
        httpd = server.make_server("127.0.0.1", 0)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/api/health" % port, timeout=5) as r:
                health = json.loads(r.read().decode("utf-8"))
            self.assertTrue(health["ok"])
            self.assertIn("asr", health)
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/api/adapters" % port, timeout=5) as r:
                data = json.loads(r.read().decode("utf-8"))
            names = {a["name"] for a in data["adapters"]}
            self.assertIn("bilibili", names)
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=3)


class TranscribeApiTests(unittest.TestCase):
    def test_rejects_when_native_text_exists(self):
        payload = {
            "result": {
                "input_url": "https://www.bilibili.com/video/BV1234567890",
                "ok": True,
                "kind": "video",
                "title": "已有字幕",
                "transcript": "字幕文案",
                "extra": {"text_source": "subtitle"},
                "video_streams": [{"url": "https://cdn.example/v.mp4"}],
            }
        }
        ready = {"enabled": True, "reason": "", "model": "m"}
        with mock.patch.object(api, "asr_ready", return_value=ready):
            with self.assertRaises(ApiError) as ctx:
                api.transcribe_create(payload)
        self.assertIn("字幕", ctx.exception.message)
        self.assertIn("无需", ctx.exception.message)


class PlannedFilesTests(unittest.TestCase):
    def test_audio_only_counts_video_stream_extraction(self):
        res = MediaResult(
            input_url="https://www.douyin.com/video/1",
            ok=True,
            kind="video",
            video_streams=[VideoStream(url="https://cdn.example/v.mp4")],
        )
        self.assertEqual(tasks.planned_files([res], "audio", False), 1)
        self.assertEqual(tasks.planned_files([res], "image", False), 0)


if __name__ == "__main__":
    unittest.main()
