import unittest
from tools.adaptive_schedule import AdaptiveSchedule


class Scheduling(unittest.TestCase):
    def test_lock_strength(self):
        s = AdaptiveSchedule(30)
        self.assertEqual(s.plan(0, False, False, 0), "full")
        s.observe(0, "full", True, 55)
        self.assertEqual(s.plan(5, True, True, 100), "skip")
        self.assertEqual(s.plan(6, True, True, 100), "local")
        s.observe(6, "local", True, 19)
        self.assertEqual(s.plan(9, True, True, 100), "local")

    def test_motion_loss_and_reset(self):
        s = AdaptiveSchedule(30)
        s.observe(0, "full", True, 70)
        self.assertEqual(s.plan(1, True, True, 12), "local")
        self.assertEqual(s.plan(2, True, False, 0), "local")
        self.assertEqual(s.plan(30, True, True, 100), "full")
        s.reset()
        self.assertEqual(s.plan(31, False, False, 0), "full")

    def test_recovery(self):
        s = AdaptiveSchedule(30)
        s.observe(0, "full", True, 50)
        for idx in (30, 60):
            self.assertEqual(s.plan(idx, True, True, 100), "guided")
            s.observe(idx, "guided", False, 0)
        self.assertEqual(s.plan(90, True, True, 100), "full")


class Ranking(unittest.TestCase):
    def test_batched_and_serial_agree_with_unequal_tile_sizes(self):
        import torch
        from tools.learned_map import LearnedMap

        model = LearnedMap.__new__(LearnedMap)
        model.torch = torch
        model.dev = torch.device("cpu")
        rng = torch.Generator().manual_seed(42)
        def features(n):
            return {"descriptors": torch.randn(1, n, 16, generator=rng)}
        model.bank = [(None, features(n)) for n in [64]*18 + [40, 50]]
        query = features(48)
        serial = model.rank(query, 5)
        model.prepare_index()
        self.assertEqual(model.rank(query, 5), serial)
