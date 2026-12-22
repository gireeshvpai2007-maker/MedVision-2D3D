import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from backend.main import app


class RegistryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        env = patch.dict(os.environ, MEDVISION_DATA_DIR=folder.name)
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(app)

    def patient(self):
        response = self.client.post("/patients")
        self.assertEqual(response.status_code, 201)
        key = response.json()["patient_id"]
        self.assertEqual(UUID(key).version, 4)
        return "/patients/" + key

    def test_separate_records_and_visits(self):
        first, second = self.patient(), self.patient()
        self.assertNotEqual(first, second)
        for side in ("left", "right"):
            response = self.client.post(first + "/sessions", json={"knee": side})
            self.assertEqual(response.status_code, 201)
        rows = self.client.get(first).json()["sessions"]
        self.assertEqual([r["knee"] for r in rows], ["left", "right"])
        self.assertNotEqual(rows[0]["session_id"], rows[1]["session_id"])
        self.assertEqual(self.client.get(second).json()["sessions"], [])
        self.assertEqual(set(rows[0]["cameras"]), {"front", "rear", "left", "right"})
        (self.root / rows[0]["cameras"]["front"]["path"]).touch()
        (self.root / rows[0]["results"]["path"]).touch()
        sessions = TestClient(app).get(first).json()["sessions"]
        self.assertTrue(sessions[0]["cameras"]["front"]["present"])
        self.assertTrue(sessions[0]["results"]["present"])
        self.assertFalse(sessions[1]["results"]["present"])

    def test_invalid_requests(self):
        self.assertEqual(self.client.get("/patients/invalid").status_code, 422)
        self.assertEqual(self.client.post(f"/patients/{uuid4()}/sessions",
                                         json={"knee": "both"}).status_code, 404)
        patient = self.patient()
        for data in ({"knee": "unknown"}, {"knee": "left", "name": "Test"}):
            self.assertEqual(self.client.post(patient + "/sessions", json=data).status_code, 422)
        self.assertEqual(self.client.get(patient).json()["sessions"], [])
        self.assertEqual(self.client.get("/health").status_code, 200)
