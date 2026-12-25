import argparse
import os
import tempfile
import unittest
from unittest import mock

from bagaoji import cli, downloader
from bagaoji.models import MediaResult, VideoStream


def preview_result():
    return MediaResult(
        input_url="https://example.com/song",
        ok=True,
        platform="soda",
        platform_label="Soda",
        kind="audio",
        title="Preview Song",
        audio_url="https://cdn.example/preview",
        extra={
            "access": {
                "mode": "preview",
                "login_required": False,
                "membership_required": True,
                "message": "Public preview only",
            }
        },
    )


def video_result():
    return MediaResult(
        input_url="https://www.bilibili.com/video/BV1test",
        ok=True,
        platform="bilibili",
        platform_label="B站",
        kind="video",
        title="测试视频",
        author="作者",
        video_streams=[VideoStream(
            url="https://cdn.example/v.mp4",
            width=1920,
            height=1080,
            backups=["https://backup.example/v.mp4"],
        )],
        extra={"access": {"mode": "full"}},
    )


class AudioOutputTests(unittest.TestCase):
    def test_audio_download_name_includes_title_and_artist(self):
        res = preview_result()
        res.title = "我不难过"
        res.author = "孙燕姿"
        self.assertEqual(downloader.download_base_name(res), "我不难过 - 孙燕姿")

    def test_cli_displays_audio_kind_access_and_url(self):
        res = preview_result()
        text = cli._emit(res, argparse.Namespace(json=False, mode="both"))
        self.assertIn("音频", text)
        self.assertNotIn("图文笔记", text)
        self.assertIn("试听片段", text)
        self.assertIn(res.audio_url, text)

    def test_markdown_contains_audio_section_and_access(self):
        markdown = cli.to_markdown(preview_result())
        self.assertIn("Public preview only", markdown)
        self.assertIn("Preview Song", markdown)
        self.assertIn("https://cdn.example/preview", markdown)

    def test_preview_download_uses_explicit_suffix(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls = []

            def fake_download(url, dest, **kwargs):
                calls.append((url, dest, kwargs))
                return True, 12, None, dest

            with mock.patch("bagaoji.downloader.download_file", side_effect=fake_download):
                saved = downloader.download_media(
                    preview_result(), tmp, timeout=10, verbose=False
                )
            self.assertEqual(len(calls), 1)
            self.assertIn("试听片段", calls[0][1])
            self.assertEqual(saved[0]["access_mode"], "preview")


class VideoAudioExtractTests(unittest.TestCase):
    def test_only_audio_extracts_track_from_video_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            extract_calls = []

            def fake_extract(source, dest, **kwargs):
                extract_calls.append((source, dest, kwargs))
                with open(dest, "wb") as f:
                    f.write(b"aac-data")
                return dest

            with mock.patch("bagaoji.downloader.download_file") as dl, \
                    mock.patch("bagaoji.downloader.extract_audio_track",
                               side_effect=fake_extract):
                saved = downloader.download_media(
                    video_result(), tmp, timeout=10, verbose=False, only="audio"
                )

            dl.assert_not_called()
            self.assertEqual([f["kind"] for f in saved], ["audio"])
            self.assertEqual(extract_calls[0][0], "https://cdn.example/v.mp4")
            self.assertEqual(
                extract_calls[0][1],
                os.path.join(tmp, "测试视频 - 作者_音频.m4a"),
            )
            self.assertEqual(saved[0]["url"], "https://cdn.example/v.mp4")
            self.assertTrue(os.path.isfile(saved[0]["path"]))

    def test_all_mode_does_not_extract_audio_for_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            def fake_download(url, dest, **kwargs):
                with open(dest, "wb") as f:
                    f.write(b"video-data")
                return True, 10, None, dest

            with mock.patch("bagaoji.downloader.download_file",
                            side_effect=fake_download), \
                    mock.patch("bagaoji.downloader.extract_audio_track") as extract:
                saved = downloader.download_media(
                    video_result(), tmp, timeout=10, verbose=False
                )

            extract.assert_not_called()
            self.assertEqual([f["kind"] for f in saved], ["video"])


if __name__ == "__main__":
    unittest.main()
