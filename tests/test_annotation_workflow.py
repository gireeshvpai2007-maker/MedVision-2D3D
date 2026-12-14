import unittest
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from backend.main import app


class AnnotationWorkflowTests(unittest.TestCase):
    def test_validate_landmark_using_uploaded_image_dimensions(self):
        with TestClient(app) as client, BytesIO() as buffer:
            Image.new("RGB", (80, 40)).save(buffer, format="PNG")
            upload = client.post(
                "/upload-image",
                files={"file": ("frame.png", buffer.getvalue(), "image/png")},
            )
            self.assertEqual(upload.status_code, 200, upload.text)

            metadata = upload.json()
            width, height = metadata["width"], metadata["height"]
            self.assertEqual((width, height), (80, 40))

            points = [None] * 20
            points[0] = [width - 1, height - 1]
            annotation = {"width": width, "height": height, "points": points}

            valid = client.post("/api/v1/annotations/validate", json=annotation)
            self.assertEqual(valid.status_code, 200, valid.text)
            self.assertEqual(valid.json(), {"valid": True, "labelled": 1})

            points[0] = [width - 1, height]
            invalid = client.post("/api/v1/annotations/validate", json=annotation)
            self.assertEqual(invalid.status_code, 422, invalid.text)
            self.assertIn("Landmark 1", invalid.json()["detail"])