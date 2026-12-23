import argparse
import tempfile
import unittest
from unittest import mock

from bagaoji import cli, downloader
from bagaoji.models import MediaResult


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


if __name__ == "__main__":
    unittest.main()
