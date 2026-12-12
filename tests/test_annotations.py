import unittest

from fastapi.testclient import TestClient

from backend.main import app


class AnnotationTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.points = [None] * 20

    def validate(self):
        return self.client.post(
            "/api/v1/annotations/validate",
            json={"width": 256, "height": 128, "points": self.points},
        )

    def test_last_pixel_is_valid(self):
        self.points[0] = [255, 127]
        response = self.validate()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"valid": True, "labelled": 1})

    def test_point_outside_crop(self):
        for point in ([256, 80], [100, 128], [-1, 0], [0, -1]):
            with self.subTest(point=point):
                self.points[0] = point
                response = self.validate()
                self.assertEqual(response.status_code, 422, response.text)
                self.assertIn("Landmark 1", response.json()["detail"])

    def test_landmark_13_is_rejected_for_anterior_crop(self):
        self.points[0] = [10, 10]
        self.points[12] = [20, 20]
        response = self.validate()
        self.assertEqual(response.status_code, 422, response.text)
        self.assertIn("Landmark 13", response.json()["detail"])