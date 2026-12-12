"""PWA install contract: manifest, icons, service worker and Android copy."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app

BASE = Path(__file__).resolve().parent.parent


class ManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads(
            (BASE / "static" / "manifest.webmanifest").read_text(encoding="utf-8")
        )

    def test_installable_manifest_fields(self):
        self.assertEqual(self.manifest["name"], "The Unheard")
        self.assertEqual(self.manifest["start_url"], "/")
        self.assertEqual(self.manifest["scope"], "/")
        self.assertEqual(self.manifest["display"], "standalone")
        self.assertEqual(self.manifest["theme_color"], "#0A0816")

    def test_has_any_and_maskable_icons(self):
        icons = self.manifest["icons"]
        any_icons = {
            icon["sizes"]
            for icon in icons
            if icon["purpose"] == "any" and icon["type"] == "image/png"
        }
        maskable = {
            icon["sizes"]
            for icon in icons
            if icon["purpose"] == "maskable" and icon["type"] == "image/png"
        }
        self.assertIn("192x192", any_icons)
        self.assertIn("512x512", any_icons)
        self.assertIn("192x192", maskable)
        self.assertIn("512x512", maskable)

    def test_manifest_is_served_with_manifest_type(self):
        client = TestClient(app)
        response = client.get("/manifest.webmanifest")
        self.assertEqual(response.status_code, 200)
        self.assertIn("manifest", response.headers["content-type"])


class InstallUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (BASE / "static" / "index.html").read_text(encoding="utf-8")
        cls.js = (BASE / "static" / "js" / "app.js").read_text(encoding="utf-8")
        cls.sw = (BASE / "static" / "sw.js").read_text(encoding="utf-8")

    def test_capture_is_installed_before_the_module(self):
        head = self.html.split("/static/js/app.js", 1)[0]
        self.assertIn("beforeinstallprompt", head)
        self.assertIn("__unheardInstallPrompt", head)

    def test_android_copy_and_fallback_exist(self):
        self.assertIn("Android: Chrome menu", self.html)
        self.assertIn("Add to Home screen", self.js)
        self.assertIn("installPlatform", self.js)
        self.assertIn("appinstalled", self.js)

    def test_service_worker_controls_the_shell(self):
        self.assertIn("serviceWorker.register", self.js)
        self.assertRegex(self.sw, r"const CACHE = \"unheard-shell-v\d+\"")
        self.assertIn('"/manifest.webmanifest"', self.sw)
        self.assertIn('"/static/icons/icon-192.png"', self.sw)
        self.assertIn('"/static/icons/icon-512.png"', self.sw)

    def test_standalone_mode_is_detected(self):
        self.assertIn("display-mode: standalone", self.js)
        self.assertIn("navigator.standalone", self.js)


if __name__ == "__main__":
    unittest.main()
