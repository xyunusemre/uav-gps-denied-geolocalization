"""Test coordinate recovery without network access or pretrained weights."""
import unittest
import numpy as np
import cv2
from tools.learned_map import LearnedMap
from tools.oracle_match import rotate_keep


class LearnedGeometry(unittest.TestCase):
    def setUp(self):
        import torch
        self.torch = torch
        self.model = m = LearnedMap.__new__(LearnedMap)
        m.torch = torch
        m.calls = m.compared = 0
        m.minimum = 15
        self.frame = np.zeros((720, 1280, 3), np.uint8)
        self.origin = np.array([400, 500])
        m.centres = np.array([[656, 756]])
        self.xy = np.float32([(x, y) for x in range(200, 1100, 150) for y in range(50, 640, 100)])
        pairs = torch.arange(len(self.xy)).repeat(2, 1).T
        m.lg = lambda _: {"matches": [pairs]}

    def locate(self, ratio):
        _, R = rotate_keep(self.frame[:650:2, ::2], -60)
        small = (self.xy + .5) * .5 - .5
        rot = cv2.transform(small[None], R)
        self.model._feats = lambda _: {"keypoints": self.torch.tensor(rot)}
        self.model.bank = [(self.origin, {"keypoints": self.torch.tensor(rot*ratio + 50)})]
        return self.model.locate(self.frame, .25, [656, 756], [np.sqrt(3), -1], 5, 650)

    def test_geometry(self):
        H, n, pts = self.locate(1)
        self.assertEqual(n, len(self.xy))
        np.testing.assert_allclose(pts, self.xy, atol=.001)
        self.assertAlmostEqual(np.linalg.norm(H[:2, 0]), .25, places=5)
        centre = H @ [640, 360, 1]
        _, R = rotate_keep(self.frame[:650:2, ::2], -60)
        np.testing.assert_allclose(centre[:2], self.origin + ((R @ [319.75, 179.75, 1])+50.5)/2-.5, atol=.001)

    def test_wrong_scale(self):
        self.assertIsNone(self.locate(1.5)[0])


if __name__ == "__main__":
    unittest.main()
