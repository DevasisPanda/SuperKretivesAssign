"""Request-layer regression tests. The provider always uses local fixture mode."""

import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app

ROOT = Path(__file__).resolve().parents[1]
ROLE = json.loads((ROOT / "demo-data/approved.json").read_text(encoding="utf-8"))


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, {"APP_MODE": "fixture"})
        self.environment.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.environment.stop()

    def test_health_and_response_headers(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.json(), {"status": "ok", "mode": "fixture", "contract": 1})
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")
        self.assertIn("frame-ancestors 'none'", response.headers["content-security-policy"])

    def test_foreign_origin_cannot_submit(self):
        response = self.client.post("/api/posting", json={"role": ROLE},
                                    headers={"Origin": "https://other.example"})
        self.assertEqual(response.status_code, 403)

    def test_raw_body_and_multipart_limits(self):
        response = self.client.post("/api/role", content=b"x" * (64 * 1024 + 1),
                                    headers={"Content-Type": "application/json"})
        self.assertEqual(response.status_code, 413)
        files = [("files", ("resume.txt", b"Supported the operations team.", "text/plain"))]
        response = self.client.post("/api/screen", files=files,
                                    data={"role": json.dumps(ROLE), "score": "100"})
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("Supported the operations team", response.text)

    def test_arbitrary_binary_is_held(self):
        files = [
            ("files", ("new.pdf", b"%PDF-1.5\nUnknown source", "application/pdf")),
            ("files", ("sample.txt", b"Deployed a dashboard using Docker for internal staff.", "text/plain")),
        ]
        response = self.client.post("/api/screen", data={"role": json.dumps(ROLE)}, files=files)
        self.assertEqual(response.status_code, 200)
        result = response.json()
        by_index = {row["index"]: row for row in result["results"]}
        self.assertEqual(by_index[0], {"index": 0, "status": "manual", "reason": "unsupported"})
        self.assertEqual(by_index[1]["status"], "reviewed")
        for preview in result["previews"]:
            self.assertEqual([entry["index"] for entry in preview["order"]], [1])


if __name__ == "__main__":
    unittest.main()
