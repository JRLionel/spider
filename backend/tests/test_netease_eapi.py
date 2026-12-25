import unittest

from bagaoji.adapters import netease


class NeteaseEapiTests(unittest.TestCase):
    def test_aes128_ecb_matches_fips_vector(self):
        key = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
        block = bytes.fromhex("00112233445566778899aabbccddeeff")
        out = netease._aes128_encrypt_block(block, netease._aes128_round_keys(key))
        self.assertEqual(out.hex(), "69c4e0d86a7b0430d8cdb78070b4c55a")

    def test_aes128_cbc_matches_nist_vector(self):
        key = bytes.fromhex("2b7e151628aed2a6abf7158809cf4f3c")
        iv = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
        plain = bytes.fromhex("6bc1bee22e409f96e93d7e117393172a")
        out = netease._aes_cbc_encrypt_pure(key, iv, plain)
        self.assertEqual(out[:16].hex(), "7649abac8119b246cee98e9b12e9197d")

    def test_weapi_params_shape(self):
        params = netease.weapi_params({"key": "abc", "type": 1})
        self.assertEqual(set(params.keys()), {"params", "encSecKey"})
        self.assertTrue(params["params"])
        self.assertEqual(len(params["encSecKey"]), 256)
        self.assertTrue(all(c in "0123456789abcdef" for c in params["encSecKey"]))

    def test_eapi_params_is_padded_hex(self):
        payload = {
            "ids": [277775],
            "level": "standard",
            "encodeType": "flac",
            "header": '{"os": "pc"}',
        }
        params = netease._eapi_params(netease.EAPI_URL, payload)
        self.assertTrue(params)
        self.assertEqual(len(params) % 32, 0)
        self.assertTrue(all(c in "0123456789abcdef" for c in params))


if __name__ == "__main__":
    unittest.main()
