"""Isolated API tests. No product images, GPU, accounts or model weights required."""

import json
import os
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))


class InspectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import vision

        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        root = Path(temp.name)
        data = root / "server" / "data"
        (data / "refs").mkdir(parents=True)
        originals = ROOT / "server/data"
        for name in ["criteria.json", "reference.json"]:
            (data / name).write_bytes((originals / name).read_bytes())
        for r in json.loads((data / "reference.json").read_text())["refs"]:
            Image.new("RGB", (96, 96), "white").save(data / "refs" / (r["id"] + ".png"))
        cls.photo = (data / "refs/R000.png").read_bytes()
        env = patch.dict(
            os.environ,
            PHASERA_DB=str(root / "test.db"),
            PHASERA_AUTH_HASH="",
            PHASERA_BACKEND="local",
        )
        env.start()
        cls.addClassCleanup(env.stop)
        assets = patch.object(vision, "DATA", data)
        assets.start()
        cls.addClassCleanup(assets.stop)
        import app

        cls.api = app
        cls.client = TestClient(app.app, headers={"X-Phasera": "inspection"})
        cls.addClassCleanup(cls.client.close)

    def analyze(self):
        resp = self.client.post(
            "/api/analyze", files={"file": ("repeat.png", self.photo, "image/png")}
        )
        self.assertEqual(resp.status_code, 200)
        events = [json.loads(line) for line in resp.text.splitlines()]
        self.assertEqual(events[-1]["kind"], "result")
        return events[-1]["data"]

    def records(self):
        return self.client.get("/api/start").json()["records"]

    def test_repeat_with_distinct_decisions(self):
        old = self.records()
        api = self.api
        with (
            patch.object(api, "assess", return_value=("alloy", {})),
            patch.object(
                api, "segment", return_value=(Image.new("RGB", (512, 368)), [])
            ) as segment,
        ):
            first = self.analyze()
            path = "/api/approve/" + first["id"]
            self.assertEqual(self.client.post(path, json={}).status_code, 422)
            accepted = self.client.post(path, json={"checks": [api.CHECKS[0]]}).json()
            self.assertEqual(
                accepted,
                self.client.post(path, json={"checks": [api.CHECKS[-1]]}).json(),
            )
            second = self.analyze()
            self.assertEqual(segment.call_count, 2)
            self.assertNotEqual(first["id"], second["id"])
            self.assertEqual(self.records(), [accepted, *old])
            latest = self.client.post(
                "/api/approve/" + second["id"], json={"checks": [api.CHECKS[-1]]}
            ).json()
            self.assertNotEqual(accepted["number"], latest["number"])
            self.assertEqual(self.records(), [latest, accepted, *old])
            self.assertEqual(latest["verdict"], "test")

    def test_retrieval_and_manual_override(self):
        api = self.api
        with (
            patch.object(api, "assess", return_value=("bottle", {})),
            patch.object(api.inference, "ready", return_value=True),
            patch.object(
                api.inference,
                "infer",
                return_value={"suggestion": "normal", "reason": "test fixture"},
            ) as infer,
        ):
            first, second = self.analyze(), self.analyze()
            self.assertEqual(infer.call_count, 2)
            self.assertNotEqual(first["id"], second["id"])
            self.assertEqual(set(first["refs"]), {"R000", "R001"})
            self.assertEqual(len(infer.call_args.args[1]), 2)
            self.assertEqual(infer.call_args.args[2]["category"], "bottle")
            path = "/api/approve/" + first["id"]
            change = {"confirmed": True, "verdict": "review"}
            self.assertEqual(self.client.post(path, json=change).status_code, 422)
            change["note"] = "재촬영 요청"
            self.assertEqual(
                self.client.post(path, json=change).json()["verdict"], "review"
            )
            self.assertEqual(
                Image.open(
                    BytesIO(
                        self.client.get("/api/image/" + first["id"] + "/photo").content
                    )
                ).size,
                (96, 96),
            )

    def test_reject_non_image(self):
        resp = self.client.post("/api/analyze", files={"file": ("input.png", b"bad")})
        self.assertEqual(resp.status_code, 422)


if __name__ == "__main__":
    unittest.main()
