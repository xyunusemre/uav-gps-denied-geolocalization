import unittest
from tools.matcher_router import MatcherRouter


class TestRouter(unittest.TestCase):
    def test_cold_start_and_return(self):
        r = MatcherRouter()
        self.assertTrue(r.try_orb(0))
        self.assertTrue(r.try_lg(0, False, False))
        r.observe(0, "LG", True, True)
        self.assertFalse(r.try_orb(29))
        self.assertTrue(r.try_orb(30))
        r.observe(30, "ORB", True, False)
        self.assertEqual(r.active, "ORB")

    def test_probe_delay_and_rejection(self):
        r = MatcherRouter()
        for i in (1, 2):
            self.assertFalse(r.try_lg(i, True, True))
            r.observe(i, "", True, False)
        self.assertTrue(r.try_lg(3, True, True))
        r.observe(3, "", True, True)
        self.assertEqual(r.active, "ORB")
        self.assertFalse(r.try_lg(4, True, True))
        self.assertTrue(r.try_lg(15, True, True))
        r.observe(15, "LG", True, True)
        self.assertEqual(r.active, "LG")

    def test_skipped_frames_are_not_misses(self):
        r = MatcherRouter()
        r.observe(0, "LG", True, True)
        r.observe(1, "", False, False)
        self.assertEqual(r.misses, 0)
        r.observe(2, "", False, True)
        r.observe(3, "", False, True)
        self.assertTrue(r.try_orb(7))
        r.observe(7, "", True, False)
        self.assertEqual(r.active, "LG")
