"""Schedule map updates from online tracking evidence only."""


class AdaptiveSchedule:
    def __init__(self, retry):
        self.retry = retry
        self.reset()

    def reset(self):
        self.last_lock = None
        self.next_check = 0
        self.next_global = 0
        self.weak_motion = False

    def plan(self, idx, initialized, motion_ok, tracks):
        if not initialized or self.last_lock is None:
            return "full"
        if not motion_ok:
            self.weak_motion = True
            return "full" if idx >= self.next_global else "local"
        if idx >= self.next_global:
            return "full" if self.weak_motion or idx - self.last_lock >= 3*self.retry else "guided"
        if tracks < 45:
            return "local"
        return "local" if idx >= self.next_check else "skip"

    def observe(self, idx, search, accepted, inliers):
        if search == "skip":
            return
        if accepted:
            self.last_lock = idx
            self.next_global = idx + self.retry
            self.weak_motion = False
            interval = 6 if inliers >= 50 else 3
        else:
            if search in ("guided", "full"):
                self.next_global = idx + self.retry
            interval = 3
        self.next_check = idx + interval
