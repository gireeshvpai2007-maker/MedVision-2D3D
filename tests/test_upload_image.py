import unittest
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from backend.main import app


class UploadImageTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def upload(self, contents):
        return self.client.post(
            "/upload-image",
            files={"file": ("knee.png", contents, "image/png")},
        )

    def test_valid_png_returns_dimensions(self):
        with BytesIO() as buffer:
            Image.new("RGB", (32, 16)).save(buffer, format="PNG")
            response = self.upload(buffer.getvalue())

        self.assertEqual(response.status_code, 200, response.text)
        metadata = response.json()
        self.assertEqual(metadata["format"], "PNG")
        self.assertEqual((metadata["width"], metadata["height"]), (32, 16))

    def test_empty_file_is_rejected(self):
        response = self.upload(b"")
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["detail"], "Uploaded file is empty")

    def test_invalid_image_is_rejected(self):
        response = self.upload(b"This file contains plain text.")
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["detail"], "Invalid image file")

    def test_file_one_byte_over_limit_is_rejected(self):
        response = self.upload(b"x" * (10 * 1024 * 1024 + 1))
        self.assertEqual(response.status_code, 413, response.text)