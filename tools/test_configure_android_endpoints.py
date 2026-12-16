from __future__ import annotations

import unittest

import configure_android_endpoints as configure


class ConfigureAndroidEndpointsTests(unittest.TestCase):
    def test_rejects_insecure_endpoint(self) -> None:
        with self.assertRaises(SystemExit):
            configure.validate("API", "http://api.example.com")

    def test_accepts_https_endpoint(self) -> None:
        self.assertEqual(
            configure.validate("API", "https://api.example.com/"),
            "https://api.example.com",
        )

    def test_sets_existing_wise_city_setting(self) -> None:
        source = '[wise_city]\napi_base_url=""\ncontent_manifest_url=""\n'
        updated = configure.set_setting(source, "api_base_url", "https://api.example.com")
        self.assertIn('api_base_url="https://api.example.com"', updated)
        self.assertIn('content_manifest_url=""', updated)

    def test_adds_missing_wise_city_section(self) -> None:
        source = '[application]\nconfig/name="WISE CITY RP"\n'
        updated = configure.set_setting(source, "api_base_url", "https://api.example.com")
        self.assertIn("[wise_city]", updated)
        self.assertIn('api_base_url="https://api.example.com"', updated)


if __name__ == "__main__":
    unittest.main()
