import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import av


class FourViews(unittest.TestCase):
    def test_alignment(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = []
            for i, rate in enumerate([10, 5, 10, 10]):
                paths.append(root / f"{i}.mp4")
                with av.open(str(paths[-1]), "w") as video:
                    stream = video.add_stream("mpeg4", rate=rate)
                    stream.width = stream.height = 32
                    for _ in range(2 if i == 3 else 5):
                        frame = av.VideoFrame(32, 32, "yuv420p")
                        for plane in frame.planes:
                            plane.update(bytes(plane.buffer_size))
                        video.mux(stream.encode(frame))
                    video.mux(stream.encode())
            out = root / "result.jsonl"
            script = Path(__file__).resolve().parents[1] / "tools/multiview_video.py"
            cmd = [sys.executable, script, *paths, "--offset-ms", "0", "100", "0", "--output", out]
            subprocess.run(cmd, check=True)
            rows = [json.loads(line)["views"] for line in out.read_text().splitlines()]
            self.assertEqual(len(rows), 5)
            self.assertIsNone(rows[0]["left"])
            self.assertEqual(rows[1]["left"]["frame_index"], 0)
            self.assertIsNone(rows[1]["rear"])
            self.assertEqual(rows[2]["rear"]["frame_index"], 1)
            self.assertIsNone(rows[2]["right"])
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            out.unlink()
            paths[3].write_bytes(b"invalid")
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertFalse(out.exists())

    def test_shared_model(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from PIL import Image
        tools = Path(__file__).resolve().parents[1] / "tools"
        with tempfile.TemporaryDirectory() as directory, patch.object(sys, "path", [str(tools), *sys.path]):
            import multiview_video as mv
            import predict_anterior_video as predictor
            root = Path(directory)
            Image.new("L", (8, 8), 255).save(root / "mask.png")
            config = root / "views.json"
            config.write_text(json.dumps({v: dict(mask="mask.png", roi=[i, 0, 8, 8])
                                          for i, v in enumerate(mv.VIEWS)}))
            frame = SimpleNamespace(pts=0, time_base=1, width=16, height=16,
                                    to_image=lambda: Image.new("RGB", (16, 16)))
            video = SimpleNamespace(streams=SimpleNamespace(video=[1]), decode=lambda video: [frame])
            with patch.object(predictor, "load_model") as load, patch.object(
                    predictor, "predict_landmarks", side_effect=lambda *a: [{"point": [1, 1]}]) as infer:
                streams = mv.shared_streams([video]*4, "model.pt", config)
                self.assertEqual([next(s)["landmarks"][0]["point"] for s in streams],
                                 [[1, 1], [2, 1], [3, 1], [4, 1]])
                load.assert_called_once_with("model.pt")
                self.assertEqual(infer.call_count, 4)
                self.assertTrue(all(c.args[0] is load.return_value for c in infer.call_args_list))
