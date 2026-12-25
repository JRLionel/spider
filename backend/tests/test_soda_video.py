import os
import tempfile
import unittest
from unittest import mock

from bagaoji import downloader
from bagaoji.adapters.soda import SodaAdapter, video_option
from bagaoji.models import MediaResult, VideoStream


def video_options():
    return {
        "video_id": "7611748643720855423",
        "url": "https://cdn.example/soda.mp4",
        "videoName": "测试汽水视频",
        "artistName": "A_C",
        "coverURL": "https://cdn.example/cover.jpg",
        "duration": 205.534,
        "width": 2560,
        "height": 1440,
        "group_playable_level": "pay",
        "previewStart": 0,
        "previewEnd": 205.534,
    }


def video_result():
    return MediaResult(
        input_url="https://qishui.douyin.com/s/demo/",
        ok=True,
        platform="soda",
        platform_label="汽水音乐",
        kind="audio",
        title="测试汽水视频",
        author="A_C",
        duration=205.534,
        audio_url="https://cdn.example/soda.mp4",
        video_streams=[VideoStream(
            url="https://cdn.example/soda.mp4",
            width=2560,
            height=1440,
            duration=205.534,
            quality="2560x1440",
        )],
        extra={
            "audio_from_video": True,
            "audio_ext": ".m4a",
            "access": {"mode": "full", "message": "ok"},
        },
    )


class SodaVideoParseTests(unittest.TestCase):
    def test_video_option_locates_ugc_page(self):
        data = {"loaderData": {"ugc_video_page": {"videoOptions": video_options()}}}
        self.assertEqual(video_option(data)["video_id"], "7611748643720855423")

    def test_parse_video_gives_stream_and_audio_entry(self):
        res = MediaResult(input_url="u", platform="soda", platform_label="汽水音乐")
        out = SodaAdapter()._parse_video(res, video_options())
        self.assertTrue(out.ok)
        self.assertEqual(out.kind, "audio")
        self.assertEqual(len(out.video_streams), 1)
        self.assertEqual(out.video_streams[0].url, "https://cdn.example/soda.mp4")
        self.assertEqual(out.video_streams[0].width, 2560)
        self.assertEqual(out.video_streams[0].height, 1440)
        self.assertEqual(out.audio_url, out.video_streams[0].url)
        self.assertTrue(out.extra["audio_from_video"])
        self.assertEqual(out.extra["audio_ext"], ".m4a")
        self.assertEqual(out.extra["access"]["mode"], "full")


class SodaVideoDownloadTests(unittest.TestCase):
    def test_download_extracts_audio_from_downloaded_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            download_calls = []
            extract_calls = []

            def fake_download(url, dest, **kwargs):
                download_calls.append((url, dest))
                with open(dest, "wb") as f:
                    f.write(b"fake-video")
                return True, 10, None, dest

            def fake_extract(source, dest, **kwargs):
                extract_calls.append((source, dest, kwargs))
                with open(dest, "wb") as f:
                    f.write(b"aac-data")
                return dest

            with mock.patch("bagaoji.downloader.download_file", side_effect=fake_download), \
                    mock.patch("bagaoji.downloader.extract_audio_track", side_effect=fake_extract):
                saved = downloader.download_media(
                    video_result(), tmp, timeout=10, verbose=False)

            kinds = [f["kind"] for f in saved]
            self.assertEqual(kinds, ["video", "audio"])
            video_file = saved[0]["path"]
            audio_file = saved[1]["path"]
            self.assertEqual(audio_file, os.path.join(tmp, "测试汽水视频 - A_C_音频.m4a"))
            # 视频只下载一次，音频从本地视频提取，不重复拉远程直链
            self.assertEqual(len(download_calls), 1)
            self.assertEqual(len(extract_calls), 1)
            self.assertEqual(extract_calls[0][0], video_file)
            self.assertEqual(extract_calls[0][1], audio_file)
            self.assertEqual(os.path.getsize(audio_file), 8)

    def test_only_audio_extracts_from_remote_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            extract_calls = []

            def fake_extract(source, dest, **kwargs):
                extract_calls.append((source, dest, kwargs))
                with open(dest, "wb") as f:
                    f.write(b"aac-data")
                return dest

            with mock.patch("bagaoji.downloader.download_file") as dl, \
                    mock.patch("bagaoji.downloader.extract_audio_track", side_effect=fake_extract):
                saved = downloader.download_media(
                    video_result(), tmp, timeout=10, verbose=False, only="audio")

            dl.assert_not_called()
            self.assertEqual([f["kind"] for f in saved], ["audio"])
            self.assertEqual(extract_calls[0][0], "https://cdn.example/soda.mp4")
            self.assertTrue(saved[0]["path"].endswith("_音频.m4a"))


if __name__ == "__main__":
    unittest.main()
