import os
import tempfile
import unittest
from unittest import mock

from bagaoji import history
from bagaoji.adapters.audius import AudiusAdapter
from bagaoji.adapters.douyin import DouyinAdapter, aweme_id_of
from bagaoji.engine import pick_adapter
from bagaoji.models import MediaResult


def video_detail():
    return {
        "aweme_id": "7123456789012345678",
        "desc": "Demo clip",
        "author": {"nickname": "Demo Author", "uid": "42"},
        "video": {
            "duration": 12500,
            "width": 1080,
            "height": 1920,
            "data_size": 123456,
            "play_addr": {
                "uri": "v0200-demo",
                "width": 1080,
                "height": 1920,
                "data_size": 123456,
                "url_list": ["http://v26-web.example/playwm/?token=1"],
            },
            "bit_rate": [
                {
                    "bit_rate": 900000,
                    "gear_name": "normal_720",
                    "play_addr": {
                        "width": 720,
                        "height": 1280,
                        "data_size": 100000,
                        "url_list": ["https://cdn.example/normal.mp4"],
                    },
                },
                {
                    "bit_rate": 1800000,
                    "gear_name": "normal_1080",
                    "play_addr": {
                        "width": 1080,
                        "height": 1920,
                        "data_size": 200000,
                        "url_list": ["https://cdn.example/high.mp4"],
                    },
                },
            ],
            "origin_cover": {"url_list": ["https://img.example/cover.jpg"]},
        },
        "statistics": {
            "play_count": 100,
            "digg_count": 20,
            "comment_count": 3,
            "share_count": 4,
            "collect_count": 5,
        },
        "music": {
            "title": "BGM",
            "author": "Composer",
            "play_url": {"url_list": ["https://cdn.example/bgm.mp3"]},
            "cover_thumb": {"url_list": ["https://img.example/bgm.jpg"]},
        },
    }


def image_detail():
    return {
        "aweme_id": "7123456789012345679",
        "desc": "Demo photos",
        "author": {"nickname": "Photo Author"},
        "images": [
            {
                "url_list": [
                    "https://img.example/one.jpg",
                    "https://img.example/one-fallback.jpg",
                ],
                "width": 1080,
                "height": 1440,
                "video": {
                    "play_addr": {
                        "url_list": ["https://v26-web.example/live/playwm/one.mp4"]
                    }
                },
            }
        ],
    }


class DouyinAdapterTests(unittest.TestCase):
    def test_douyin_does_not_steal_soda_links(self):
        self.assertEqual(
            pick_adapter("https://qishui.douyin.com/s/demo").name, "soda"
        )
        self.assertEqual(
            pick_adapter("https://music.douyin.com/qishui/share/track?track_id=1").name,
            "soda",
        )
        self.assertEqual(
            pick_adapter("https://www.douyin.com/qishui/track/1").name, "soda"
        )
        self.assertEqual(
            pick_adapter("https://www.douyin.com/video/7123456789012345678").name,
            "douyin",
        )

    def test_aweme_id_from_common_links(self):
        self.assertEqual(
            aweme_id_of("https://www.douyin.com/video/7123456789012345678"),
            "7123456789012345678",
        )
        self.assertEqual(
            aweme_id_of("https://www.douyin.com/note/7123456789012345679"),
            "7123456789012345679",
        )
        self.assertEqual(
            aweme_id_of(
                "https://www.douyin.com/user/1?modal_id=7123456789012345678"
            ),
            "7123456789012345678",
        )
        self.assertIsNone(aweme_id_of("https://www.douyin.com/video/not-an-id"))

    @mock.patch("bagaoji.adapters.douyin.fetch_detail")
    def test_video_is_public_and_has_original_stream(self, fetch):
        fetch.return_value = video_detail()
        res = DouyinAdapter().parse(
            "https://www.douyin.com/video/7123456789012345678"
        )
        self.assertTrue(res.ok)
        self.assertEqual(res.kind, "video")
        self.assertEqual(res.title, "Demo clip")
        self.assertEqual(res.author, "Demo Author")
        self.assertEqual(res.duration, 12.5)
        self.assertEqual(res.stats["播放"], "100")
        self.assertEqual(len(res.video_streams), 3)
        self.assertEqual(res.video_streams[0].quality, "original")
        self.assertIn("aweme.snssdk.com/aweme/v1/play", res.video_streams[0].url)
        self.assertEqual(res.video_streams[1].quality, "normal_1080")
        self.assertIn("normal.mp4", " ".join(res.video_streams[0].backups))
        self.assertEqual(res.extra["access"]["mode"], "full")
        self.assertFalse(res.extra["access"]["login_required"])
        self.assertFalse(res.extra["access"]["membership_required"])
        self.assertEqual(res.extra["music"]["title"], "BGM")

    @mock.patch("bagaoji.adapters.douyin.fetch_detail")
    def test_photo_post_supports_original_images_and_live_photo(self, fetch):
        fetch.return_value = image_detail()
        res = DouyinAdapter().parse(
            "https://www.douyin.com/note/7123456789012345679"
        )
        self.assertTrue(res.ok)
        self.assertEqual(res.kind, "note")
        self.assertEqual(len(res.image_items), 1)
        self.assertTrue(res.image_items[0].live_photo)
        self.assertEqual(
            res.image_items[0].fallback_url,
            "https://img.example/one-fallback.jpg",
        )
        self.assertEqual(
            res.extra["live_photos"][0]["video"],
            "https://v26-web.example/live/play/one.mp4",
        )
        self.assertEqual(res.extra["access"]["mode"], "full")

    @mock.patch("bagaoji.adapters.douyin.fetch_detail")
    def test_metadata_only_when_detail_has_no_media(self, fetch):
        detail = video_detail()
        detail["video"] = {}
        fetch.return_value = detail
        res = DouyinAdapter().parse(
            "https://www.douyin.com/video/7123456789012345678"
        )
        self.assertTrue(res.ok)
        self.assertEqual(res.extra["access"]["mode"], "metadata_only")
        self.assertFalse(res.video_streams)


def audius_track():
    return {
        "id": "mWB22",
        "title": "Ambient Snow",
        "description": "Public track",
        "duration": 509,
        "permalink": "/blopin/ambient-snow",
        "genre": "Experimental",
        "mood": "Peaceful",
        "release_date": "2022-02-22T18:41:50Z",
        "artwork": {"1000x1000": "https://img.example/cover.jpg"},
        "user": {"name": "Blop", "handle": "blopin"},
        "play_count": 12872,
        "favorite_count": 341,
        "repost_count": 296,
        "is_streamable": True,
        "is_available": True,
        "is_stream_gated": False,
        "stream_conditions": None,
        "stream": {"url": "https://cdn.example/audius-track"},
    }


class AudiusAdapterTests(unittest.TestCase):
    @mock.patch("bagaoji.adapters.audius.resolve_track")
    def test_public_track_is_full_without_login_or_membership(self, resolve):
        resolve.return_value = audius_track()
        res = AudiusAdapter().parse("https://audius.co/blopin/ambient-snow")
        self.assertTrue(res.ok)
        self.assertEqual(res.kind, "audio")
        self.assertEqual(res.audio_url, "https://cdn.example/audius-track")
        self.assertEqual(res.item_url, "https://audius.co/blopin/ambient-snow")
        self.assertEqual(res.author, "Blop")
        self.assertEqual(res.stats["播放"], "12872")
        self.assertEqual(res.extra["access"]["mode"], "full")
        self.assertFalse(res.extra["access"]["login_required"])
        self.assertFalse(res.extra["access"]["membership_required"])

    @mock.patch("bagaoji.adapters.audius.resolve_track")
    def test_gated_track_returns_metadata_only(self, resolve):
        track = audius_track()
        track["is_stream_gated"] = True
        track["stream_conditions"] = {"usdc_purchase": {"price": 100}}
        resolve.return_value = track
        res = AudiusAdapter().parse("https://audius.co/blopin/ambient-snow")
        self.assertTrue(res.ok)
        self.assertIsNone(res.audio_url)
        self.assertEqual(res.extra["access"]["mode"], "metadata_only")
        self.assertTrue(res.extra["access"]["membership_required"])


class HistoryAudioTests(unittest.TestCase):
    def test_history_filters_and_counts_audio_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_path, old_initialized = history.DB_PATH, set(history._INITIALIZED)
            try:
                history.DB_PATH = os.path.join(tmp, "history.db")
                history._INITIALIZED.clear()
                audio = MediaResult(
                    input_url="https://audius.co/blopin/ambient-snow",
                    ok=True,
                    platform="audius",
                    platform_label="Audius",
                    kind="audio",
                    title="Ambient Snow",
                    item_id="mWB22",
                    audio_url="https://cdn.example/audius-track",
                )
                note = MediaResult(
                    input_url="https://www.douyin.com/note/7123456789012345679",
                    ok=True,
                    platform="douyin",
                    platform_label="Douyin",
                    kind="note",
                    title="Demo photos",
                    item_id="7123456789012345679",
                )
                history.save_results([audio, note])
                stats = history.list_items()["stats"]
                self.assertEqual(stats["audio"], 1)
                self.assertEqual(stats["note"], 1)
                audio_rows = history.list_items(kind="audio")
                note_rows = history.list_items(kind="note")
                self.assertEqual(audio_rows["total"], 1)
                self.assertEqual(audio_rows["items"][0]["kind"], "audio")
                self.assertEqual(note_rows["total"], 1)
                self.assertEqual(note_rows["items"][0]["kind"], "note")
            finally:
                history.DB_PATH = old_path
                history._INITIALIZED.clear()
                history._INITIALIZED.update(old_initialized)


if __name__ == "__main__":
    unittest.main()
