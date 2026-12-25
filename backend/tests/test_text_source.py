import unittest
from unittest import mock

from bagaoji import textsource
from bagaoji.adapters import bilibili
from bagaoji.adapters.bilibili import BilibiliAdapter
from bagaoji.models import MediaResult, VideoStream


def view_payload():
    return {
        "code": 0,
        "data": {
            "bvid": "BV1234567890",
            "aid": 1001,
            "cid": 2002,
            "title": "字幕测试视频",
            "desc": "简介",
            "owner": {"name": "UP主"},
            "pic": "https://i0.hdslb.com/cover.jpg",
            "duration": 120,
            "pages": [{"cid": 2002, "part": "P1", "duration": 120}],
            "stat": {"view": 10, "like": 2},
        },
    }


def play_payload():
    return {
        "code": 0,
        "data": {
            "quality": 64,
            "accept_quality": [64],
            "accept_description": ["720P"],
            "durl": [{"url": "https://cdn.example/video.mp4",
                      "size": 1024, "backup_url": "https://cdn2.example/video.mp4"}],
        },
    }


def player_payload(subtitles):
    return {"code": 0, "data": {"subtitle": {"subtitles": subtitles}}}


def subtitle_payload():
    return {
        "body": [
            {"from": 0.0, "to": 1.5, "content": "第一句字幕"},
            {"from": 1.5, "to": 3.0, "content": "第二句字幕"},
        ]
    }


class TextSourceTests(unittest.TestCase):
    def test_set_transcript_clears_asr_required(self):
        res = MediaResult(input_url="u", ok=True, kind="video")
        res.video_streams.append(VideoStream(url="https://cdn/v.mp4"))
        self.assertTrue(textsource.mark_asr_required(res))
        self.assertIn("asr_required", res.extra)

        self.assertTrue(textsource.set_transcript(res, " 字幕正文 ", "subtitle"))
        self.assertEqual(res.transcript, "字幕正文")
        self.assertEqual(res.extra["text_source"], "subtitle")
        self.assertNotIn("asr_required", res.extra)

    def test_mark_asr_required_skips_when_no_video_stream(self):
        res = MediaResult(input_url="u", ok=True, kind="video")
        self.assertFalse(textsource.mark_asr_required(res))
        self.assertNotIn("asr_required", res.extra)

    def test_lyric_counts_as_native_text(self):
        res = MediaResult(input_url="u", ok=True, kind="audio")
        textsource.set_lyric(
            res, "[00:00.000]第一句\n[00:03.500]第二句\n[ar:测试]")
        self.assertEqual(res.extra["text_source"], "lyric")
        self.assertEqual(textsource.lrc_to_text(res.extra["lyric"]), "第一句\n第二句")
        text, source = textsource.content_text(res)
        self.assertEqual(text, "第一句\n第二句")
        self.assertEqual(source, "lyric")

    def test_content_text_prefers_transcript_then_desc(self):
        res = MediaResult(input_url="u", ok=True, kind="note",
                          desc="简介", transcript="正文")
        res.extra["text_source"] = "desc"
        self.assertEqual(textsource.content_text(res), ("正文", "desc"))
        res.transcript = None
        self.assertEqual(textsource.content_text(res), ("简介", "desc"))


class BilibiliSubtitleTests(unittest.TestCase):
    def test_subtitle_is_used_instead_of_asr(self):
        subtitles = [{
            "lan": "ai-zh",
            "lan_doc": "中文（AI）",
            "subtitle_url": "//i0.hdslb.com/sub.json",
        }]

        def fake_api(url, timeout=20, cookie=None):
            if "web-interface/view" in url:
                return view_payload()
            if "player/playurl" in url:
                return play_payload()
            if "player/v2" in url:
                return player_payload(subtitles)
            raise AssertionError(url)

        with mock.patch.object(bilibili, "api", side_effect=fake_api), \
                mock.patch.object(bilibili, "_fetch_subtitle_json",
                                  return_value=subtitle_payload()):
            res = BilibiliAdapter().parse(
                "https://www.bilibili.com/video/BV1234567890")

        self.assertTrue(res.ok)
        self.assertEqual(res.transcript, "第一句字幕\n第二句字幕")
        self.assertEqual(res.extra["text_source"], "subtitle")
        self.assertEqual(res.extra["subtitle_lang"], "中文（AI）")
        self.assertNotIn("asr_required", res.extra)

    def test_without_subtitle_falls_back_to_asr(self):
        def fake_api(url, timeout=20, cookie=None):
            if "web-interface/view" in url:
                return view_payload()
            if "player/playurl" in url:
                return play_payload()
            if "player/v2" in url:
                return player_payload([])
            raise AssertionError(url)

        with mock.patch.object(bilibili, "api", side_effect=fake_api):
            res = BilibiliAdapter().parse(
                "https://www.bilibili.com/video/BV1234567890")

        self.assertTrue(res.ok)
        self.assertIsNone(res.transcript)
        self.assertTrue(res.extra.get("asr_required"))
        self.assertNotIn("text_source", res.extra)

    def test_pick_subtitle_prefers_chinese(self):
        chosen = bilibili._pick_subtitle([
            {"lan": "en-US", "subtitle_url": "//en.json"},
            {"lan": "zh-CN", "subtitle_url": "//zh.json"},
        ])
        self.assertEqual(chosen["lan"], "zh-CN")


if __name__ == "__main__":
    unittest.main()
