"""Online matcher selection. Only accepted measurements count as locks."""


class MatcherRouter:
    def __init__(self):
        self.active = "ORB"
        self.next_probe = 0
        self.misses = 0

    def try_orb(self, idx):
        return self.active == "ORB" or idx >= self.next_probe

    def try_lg(self, idx, initialized, motion_ok):
        if self.active == "LG" or not initialized:
            return True
        return (self.misses >= 2 or not motion_ok) and idx >= self.next_probe

    def observe(self, idx, accepted, orb_attempt, lg_attempt):
        if accepted and accepted != self.active:
            self.active = accepted
            self.misses = 0
            self.next_probe = idx + (30 if accepted == "LG" else 3)
            return
        primary = orb_attempt if self.active == "ORB" else lg_attempt
        if primary:
            self.misses = 0 if accepted else self.misses + 1
        if self.active == "ORB":
            if lg_attempt:
                self.next_probe = idx + 12
        else:
            if orb_attempt:
                self.next_probe = idx + 30
            if self.misses >= 2:
                self.next_probe = min(self.next_probe, idx + 4)
