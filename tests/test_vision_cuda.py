import unittest
import cv2
import numpy as np
import torch


@unittest.skipUnless(torch.cuda.is_available(), "CUDA required")
class VisionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tools.vision_cuda import VisionCUDA
        rng = np.random.default_rng(101)
        cls.bank = rng.integers(256, size=(513, 32), dtype=np.uint8)
        cls.bank[1] = cls.bank[0]
        cls.engine = VisionCUDA(cls.bank)

    def test_hamming(self):
        for ids in [None, np.arange(0,513,2)]:
            q = self.bank[:150].copy()
            q[:,0] ^= 3
            bank = self.bank if ids is None else self.bank[ids]
            ref = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(q, bank, k=2)
            good = [(a.queryIdx, a.trainIdx if ids is None else ids[a.trainIdx])
                    for a,b in ref if a.distance < .8*b.distance]
            self.assertEqual(good, self.engine.match(q, ids, .8))

    def test_flow(self):
        rng = np.random.default_rng(697)
        a = rng.integers(256, size=(360,640), dtype=np.uint8)
        b = np.roll(a, (3, -5), axis=(0,1))
        p = rng.uniform((80,80),(560,280),(150,1,2)).astype(np.float32)
        # Check parity on subpixel samples of unfiltered noise, then
        # absolute accuracy on integer corner locations used by the pipeline.
        ref, _, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None)
        subpixel = self.engine.flow(a, b, p)[0]
        delta = np.linalg.norm(subpixel - ref, axis=-1)
        self.assertLess(np.median(delta), .01)
        p = p.round()
        end, ok, back, ok2 = self.engine.flow(a,b,p)
        valid = (ok.ravel()*ok2.ravel()).astype(bool)
        err = np.linalg.norm((end-p)-[-5,3], axis=-1).ravel()
        self.assertGreater((valid & (err<.1)).mean(), .95)
        self.assertLess(np.median(np.linalg.norm((back-p)[valid], axis=-1)), .1)
