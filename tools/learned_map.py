"""Map-wide ALIKED retrieval and local LightGlue tracking. No pose labels."""
import cv2
import numpy as np
from tools.oracle_match import AlikedLightGlue, rotate_keep


class LearnedMap(AlikedLightGlue):
    def __init__(self, image, tiles, side, limit, minimum):
        super().__init__(max_kp=limit)
        print("ALIKED + LightGlue:", self.dev, flush=True)
        self.minimum = minimum
        self.bank = []
        self.calls = self.compared = 0
        for tile in tiles:
            x, y = tile["x0"], tile["y0"]
            crop = image[y:y+side, x:x+side]
            f = self._feats(cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC))
            if f["keypoints"].shape[1] >= minimum:
                self.bank.append((np.array([x, y]), f))
        if not self.bank:
            raise ValueError("No map tile has enough features")
        self.centres = np.array([p + side/2 for p, _ in self.bank])
        self.count = sum(f["keypoints"].shape[1] for _, f in self.bank)
        print("Map ready:", len(self.bank), "tiles,", self.count, "features", flush=True)

    def prepare_index(self):
        # Cache equal-size tile banks for batched descriptor scoring.
        groups = {}
        for i, (_, f) in enumerate(self.bank):
            groups.setdefault(f["descriptors"].shape[1], []).append(i)
        self.groups = []
        for ids in groups.values():
            for start in range(0, len(ids), 16):
                batch = ids[start:start+16]
                desc = self.torch.cat([self.bank[i][1]["descriptors"] for i in batch])
                self.groups.append((self.torch.tensor(batch, device=self.dev), desc))

    def rank(self, query, k):
        # Score each tile by the mean of its strongest descriptor similarities.
        q = query["descriptors"][0][:256]
        if hasattr(self, "groups"):
            scores = q.new_empty(len(self.bank))
            for ids, desc in self.groups:
                sim = (q @ desc.transpose(1, 2)).amax(dim=2)
                scores[ids] = sim.topk(min(40, len(q)), dim=1).values.mean(dim=1)
            return scores.topk(min(k, len(scores))).indices.tolist()
        scores = []
        for _, f in self.bank:
            sim = (q @ f["descriptors"][0].T).amax(dim=1)
            scores.append(sim.topk(min(40, len(sim))).values.mean())
        return self.torch.stack(scores).topk(min(k, len(scores))).indices.tolist()

    def locate(self, frame, scale, prior, direction, topk, mask_y, guided=False):
        crop = frame[:mask_y]
        small = cv2.resize(crop, None, fx=2*scale, fy=2*scale, interpolation=cv2.INTER_AREA)
        if prior is None and not guided:
            angles = range(0, 360, 30)
        else:
            angles = [np.degrees(np.arctan2(direction[0], -direction[1]))]
        best = (None, 0, [])
        with self.torch.inference_mode():
            def candidates():
                deferred = []
                for angle in angles:
                    rot, R = rotate_keep(small, -float(angle))
                    q = self._feats(rot)
                    if q["keypoints"].shape[1] < self.minimum:
                        continue
                    if prior is None:
                        ids = self.rank(q, topk)
                    else:
                        ids = np.argsort(np.linalg.norm(self.centres-prior, axis=1))[:2]
                    if prior is None and not guided and hasattr(self, "groups"):
                        # Check the strongest tile for each heading before the rest.
                        deferred.append((q, R, ids[1:]))
                        ids = ids[:1]
                    yield q, R, ids
                yield from deferred

            for q, R, ids in candidates():
                for i in ids:
                    origin, f = self.bank[i]
                    self.calls += 1
                    self.compared += f["keypoints"].shape[1]
                    pairs = self.lg({"image0": q, "image1": f})["matches"][0]
                    if len(pairs) < self.minimum:
                        continue
                    a = q["keypoints"][0, pairs[:, 0]].cpu().numpy()
                    b = f["keypoints"][0, pairs[:, 1]].cpu().numpy()
                    a = (cv2.transform(a[None], cv2.invertAffineTransform(R))[0]+0.5)/(2*scale)-0.5
                    b = (b+0.5)/2-0.5+origin
                    # Nadir camera: reject reflections and nonphysical scale changes.
                    M, mask = cv2.estimateAffinePartial2D(a, b, method=cv2.RANSAC,
                                                         ransacReprojThreshold=3.0)
                    if M is None or not 0.8*scale < np.linalg.norm(M[:, 0]) < 1.2*scale:
                        continue
                    n = int(mask.sum())
                    if n >= self.minimum and n > best[1]:
                        best = np.vstack([M, [0., 0., 1.]]), n, a[mask.ravel().astype(bool)]
                        if prior is not None or n >= 35:
                            return best
        return best
