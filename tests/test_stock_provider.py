import unittest
from unittest.mock import patch

from pipeline import stock


class WikimediaSearchTests(unittest.TestCase):
    def test_query_variants_fall_back_to_named_region(self):
        variants = stock._query_variants("Rajasthan stepwell aerial")
        self.assertEqual(variants[-1], "Rajasthan")

    @patch("pipeline.stock._get")
    def test_wikimedia_uses_search_list_and_returns_licensed_image(self, get):
        get.side_effect = [
            {"query": {"search": [{"pageid": 123, "title": "File:Rajasthan fort.jpg"}]}},
            {"query": {"pages": {"123": {"pageid": 123, "imageinfo": [{
                "mime": "image/jpeg",
                "url": "https://upload.wikimedia.org/full.jpg",
                "thumburl": "https://upload.wikimedia.org/thumb.jpg",
                "width": 2400,
                "height": 1600,
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Rajasthan_fort.jpg",
                "extmetadata": {
                    "LicenseShortName": {"value": "CC BY 4.0"},
                    "Artist": {"value": "Example Photographer"},
                },
            }]}}}},
        ]

        assets = stock.wikimedia("Rajasthan fort", "photo", "portrait", 8)

        self.assertEqual(len(assets), 1)
        self.assertEqual(assets[0].provider, "wikimedia")
        self.assertEqual(assets[0].kind, "photo")
        self.assertEqual(assets[0].url, "https://upload.wikimedia.org/thumb.jpg")
        self.assertEqual(assets[0].licence, "CC BY 4.0")
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args_list[0].kwargs["params"]["list"], "search")
        self.assertNotIn("generator", get.call_args_list[0].kwargs["params"])

    @patch("pipeline.stock._get")
    def test_wikimedia_rejects_noncommercial_and_sharealike_licences(self, get):
        get.side_effect = [
            {"query": {"search": [{"pageid": 123}, {"pageid": 124}]}},
            {"query": {"pages": {
                "123": {"pageid": 123, "imageinfo": [{
                    "mime": "image/jpeg", "url": "https://example.com/a.jpg",
                    "width": 2000, "height": 1200,
                    "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"}},
                }]},
                "124": {"pageid": 124, "imageinfo": [{
                    "mime": "image/jpeg", "url": "https://example.com/b.jpg",
                    "width": 2000, "height": 1200,
                    "extmetadata": {"LicenseShortName": {"value": "CC BY-NC 4.0"}},
                }]},
            }}},
        ]

        self.assertEqual(stock.wikimedia("Rajasthan", "photo", "portrait", 8), [])


if __name__ == "__main__":
    unittest.main()
