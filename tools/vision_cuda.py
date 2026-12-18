"""Optional CUDA 12.6 / PyTorch 2.14 runtime kernels for auto_kf."""
from pathlib import Path
import numpy as np
import torch


class VisionCUDA:
    def __init__(self, descriptors):
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA device required")
        import torch.utils.cpp_extension as cpp
        # Header-free kernels use NVRTC bundled with torch. Its wrapper
        # queries CUDA_HOME for include paths even without any includes.
        home = cpp.CUDA_HOME
        src = Path(__file__).with_name("vision.cu").read_text(encoding="ascii")
        try:
            if home is None:
                cpp.CUDA_HOME = str(Path(torch.__file__).parent)
            for name in ("hamming", "down", "lk"):
                setattr(self, name, torch.cuda._compile_kernel(src, name))
        finally:
            cpp.CUDA_HOME = home
        self.bank = self.upload(descriptors)
        self.previous = None

    @staticmethod
    def upload(desc):
        if desc.ndim != 2 or desc.shape[1] != 32 or desc.dtype != np.uint8:
            raise ValueError("Expected 256-bit ORB descriptors")
        return torch.as_tensor(np.ascontiguousarray(desc).view(np.int32), device="cuda")

    def match(self, desc, subset, ratio):
        query = self.upload(desc)
        bank = self.bank
        if subset is not None:
            ids = torch.as_tensor(subset, dtype=torch.long, device="cuda")
            bank = bank.index_select(0, ids)
        n = len(bank)
        if n < 2 or len(query) == 0:
            return []
        if n >= 2**22:
            raise ValueError("Too many descriptors")
        result = torch.empty((len(query), 3), device="cuda", dtype=torch.int32)
        self.hamming(grid=(len(query),1,1), block=(128,1,1),
                     args=[query, bank.T.contiguous(), n, result])
        index, first, second = result.cpu().numpy().T
        keep = np.flatnonzero(first < ratio * second)
        target = index[keep] if subset is None else subset[index[keep]]
        return list(zip(keep.tolist(), target.tolist()))

    def pyramid(self, img):
        if img.ndim != 2 or img.dtype != np.uint8 or min(img.shape) < 24:
            raise ValueError("Expected grayscale uint8 frames at least 24x24")
        levels = [torch.as_tensor(np.ascontiguousarray(img), device="cuda")]
        for _ in range(3):
            h, w = levels[-1].shape
            if min((h+1)//2, (w+1)//2) <= 21:
                break
            dst = torch.empty(((h+1)//2, (w+1)//2), dtype=torch.uint8, device="cuda")
            self.down(grid=((dst.numel()+255)//256,1,1), block=(256,1,1),
                      args=[levels[-1], dst, w, h])
            levels.append(dst)
        return levels

    def track(self, old, new, points):
        out = torch.empty_like(points)
        ok = torch.empty((len(points), 1), dtype=torch.int32, device="cuda")
        for level in reversed(range(len(old))):
            h, w = old[level].shape
            self.lk(grid=(len(points),1,1), block=(128,1,1),
                    args=[old[level],new[level],w,h,points,out,ok,level,int(level==len(old)-1)])
        return out, ok

    def flow(self, prev, current, points):
        if prev.shape != current.shape or points.shape[1:] != (1,2) or not len(points):
            raise ValueError("Invalid flow input")
        old = self.previous[1] if self.previous and self.previous[0] is prev else self.pyramid(prev)
        new = self.pyramid(current)
        self.previous = (current, new)
        q = torch.as_tensor(np.ascontiguousarray(points), dtype=torch.float32, device="cuda")
        end, ok = self.track(old, new, q)
        back, ok_back = self.track(new, old, end)
        return tuple(t.cpu().numpy() for t in (end, ok, back, ok_back))
