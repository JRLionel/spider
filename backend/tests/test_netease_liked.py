import unittest
from unittest import mock

from bagaoji import netease_liked
from bagaoji.web import api
from bagaoji.web.state import ApiError


def _track(song_id, name, artist, album="专辑A", fee=0):
    return {
        "id": song_id,
        "name": name,
        "ar": [{"name": artist}],
        "al": {"name": album, "picUrl": "http://p1.music.126.net/cover.jpg"},
        "dt": 215000,
        "fee": fee,
    }


ACCOUNT = {
    "account": {"id": 42, "userName": "fallback"},
    "profile": {"nickname": "小明"},
}
PLAYLISTS = {
    "code": 200,
    "playlist": [
        {"id": 1, "name": "别的歌单", "specialType": 0, "userId": 42, "trackCount": 1},
        {"id": 999, "name": "我喜欢的音乐", "specialType": 5, "userId": 42, "trackCount": 3},
    ],
}
TRACKS = [
    _track(101, "晴天", "周杰伦", fee=1),
    _track(102, "Runaway", "陶喆"),
    _track(103, "蝴蝶", "陶喆", album="黑色柳丁"),
]
DETAIL = {
    "code": 200,
    "playlist": {"id": 999, "trackCount": 3, "tracks": TRACKS},
}


class NeteaseLikedTests(unittest.TestCase):
    def test_requires_login(self):
        with self.assertRaises(netease_liked.NeteaseLikedError) as ctx:
            netease_liked.list_liked()
        self.assertEqual(ctx.exception.status, 401)
        self.assertIn("登录", ctx.exception.message)

    def test_lists_paginates_searches_and_fetches_every_call(self):
        calls = []

        def fake_request(url, cookie, timeout=20):
            calls.append(url)
            if url.startswith(netease_liked.ACCOUNT_API):
                return ACCOUNT
            if url.startswith(netease_liked.PLAYLIST_API):
                return PLAYLISTS
            if url.startswith(netease_liked.DETAIL_API):
                return DETAIL
            raise AssertionError(url)

        with mock.patch.object(
            netease_liked, "_request_json", side_effect=fake_request
        ):
            page1 = netease_liked.list_liked(
                offset=0, limit=2, cookie="MUSIC_U=secret"
            )
            self.assertTrue(page1["ok"])
            self.assertEqual(page1["account"], {"id": "42", "name": "小明"})
            self.assertEqual(page1["playlist"]["id"], "999")
            self.assertEqual(page1["total"], 3)
            self.assertEqual(page1["liked_total"], 3)
            self.assertNotIn("cached", page1)
            self.assertEqual([s["id"] for s in page1["items"]], ["101", "102"])
            first = page1["items"][0]
            self.assertEqual(first["artists"], ["周杰伦"])
            self.assertEqual(first["duration"], 215.0)
            self.assertEqual(first["url"], "https://music.163.com/song?id=101")
            self.assertEqual(first["fee"], 1)
            self.assertEqual(len(calls), 3)

            page2 = netease_liked.list_liked(
                offset=2, limit=2, cookie="MUSIC_U=secret"
            )
            self.assertEqual([s["id"] for s in page2["items"]], ["103"])
            self.assertEqual(len(calls), 6)

            everything = netease_liked.list_liked(
                limit=100000, cookie="MUSIC_U=secret"
            )
            self.assertEqual([s["id"] for s in everything["items"]], ["101", "102", "103"])
            self.assertEqual(len(calls), 9)

            searched = netease_liked.list_liked(
                keyword="陶喆", cookie="MUSIC_U=secret"
            )
            self.assertEqual(searched["total"], 2)
            self.assertEqual([s["id"] for s in searched["items"]], ["102", "103"])

            artist_search = netease_liked.list_liked(
                keyword="周杰伦", cookie="MUSIC_U=secret"
            )
            self.assertEqual(artist_search["total"], 1)

    def test_expired_login_is_reported(self):
        with mock.patch.object(
            netease_liked, "_request_json", return_value={"code": 200}
        ):
            with self.assertRaises(netease_liked.NeteaseLikedError) as ctx:
                netease_liked.list_liked(cookie="MUSIC_U=secret")
        self.assertEqual(ctx.exception.status, 401)
        self.assertIn("失效", ctx.exception.message)

    def test_falls_back_to_like_ids_when_detail_is_truncated(self):
        def fake_request(url, cookie, timeout=20):
            if url.startswith(netease_liked.ACCOUNT_API):
                return ACCOUNT
            if url.startswith(netease_liked.PLAYLIST_API):
                return PLAYLISTS
            if url.startswith(netease_liked.DETAIL_API):
                return {"code": 200, "playlist": {"tracks": TRACKS[:1]}}
            if url.startswith(netease_liked.LIKE_API):
                return {"code": 200, "ids": [102, 101, 103]}
            if url.startswith(netease_liked.SONG_DETAIL_API):
                return {
                    "code": 200,
                    "songs": [
                        {
                            "id": 102,
                            "name": "Runaway",
                            "artists": [{"name": "陶喆"}],
                            "album": {"name": "专辑A", "picUrl": "https://x/1.jpg"},
                            "duration": 100000,
                        },
                        {
                            "id": 101,
                            "name": "晴天",
                            "artists": [{"name": "周杰伦"}],
                            "album": {"name": "专辑A", "picUrl": "https://x/2.jpg"},
                            "duration": 200000,
                        },
                    ],
                }
            raise AssertionError(url)

        with mock.patch.object(
            netease_liked, "_request_json", side_effect=fake_request
        ):
            result = netease_liked.list_liked(cookie="MUSIC_U=secret")
        self.assertEqual([s["id"] for s in result["items"]], ["102", "101"])

    def test_api_maps_error_status(self):
        with self.assertRaises(ApiError) as ctx:
            api.netease_liked({})
        self.assertEqual(ctx.exception.status, 401)


if __name__ == "__main__":
    unittest.main()
