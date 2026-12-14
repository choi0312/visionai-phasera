import io
import time
import zipfile
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from torch import nn

p = Path(__file__).resolve().parents[1] / "server" / "data"
palette = np.array([[153, 127, 76], [76, 178, 76], [25, 76, 153], [204, 204, 204]])
torch.manual_seed(14)
np.random.seed(14)
W, H = 512, 368


class Net(nn.Module):
    def __init__(self):
        super().__init__()

        def block(i, o):
            return nn.Sequential(
                nn.Conv2d(i, o, 3, padding=1, bias=False),
                nn.BatchNorm2d(o),
                nn.ReLU(),
                nn.Conv2d(o, o, 3, padding=1, bias=False),
                nn.BatchNorm2d(o),
                nn.ReLU(),
            )

        self.layers = nn.ModuleList(
            [
                block(1, 8),
                block(8, 16),
                block(16, 24),
                block(24, 32),
                block(56, 24),
                block(40, 16),
                block(24, 8),
                nn.Conv2d(8, 4, 1),
            ]
        )

    def forward(self, x):
        a, b, c, d, e, f, g, out = self.layers
        y = a(x)
        z = b(F.max_pool2d(y, 2))
        w = c(F.max_pool2d(z, 2))
        center = d(F.max_pool2d(w, 2))

        def join(x, y):
            return torch.cat([F.interpolate(x, scale_factor=2, mode="nearest"), y], 1)

        return out(g(join(f(join(e(join(center, w)), z)), y)))


def load(k):
    xs = []
    ys = []
    names = []
    with zipfile.ZipFile(k) as zz:
        for a in sorted([a for a in zz.namelist() if a.endswith("_image.png")]):
            names.append(Path(a).name)
            x = (
                Image.open(io.BytesIO(zz.read(a)))
                .convert("L")
                .resize((W, H), Image.Resampling.BILINEAR)
            )
            m = (
                Image.open(
                    io.BytesIO(
                        zz.read(
                            a.replace("/images/", "/masks/").replace("_image", "_mask")
                        )
                    )
                )
                .convert("RGB")
                .resize((W, H), Image.Resampling.NEAREST)
            )
            xs.append(np.array(x))
            ys.append(
                np.all(np.array(m)[:, :, None, :] == palette[None, None, :, :], axis=-1)
                .argmax(-1)
                .astype("uint8")
            )
    x = torch.tensor(np.stack(xs), dtype=torch.float32).unsqueeze(1)
    x = (x - x.mean([2, 3], keepdim=True)) / x.std([2, 3], keepdim=True).clamp(min=10)
    return x, torch.tensor(np.stack(ys)), names


def export(net):
    net = net.cpu().eval()
    with open(p / "weights.bin", "wb") as f:
        for layer in net.layers[:-1]:
            for i in (0, 3):
                conv, bn = layer[i], layer[i + 1]
                scale = bn.weight / torch.sqrt(bn.running_var + bn.eps)
                for a in (
                    (conv.weight * scale[:, None, None, None]).permute(2, 3, 1, 0),
                    bn.bias - scale * bn.running_mean,
                ):
                    a.detach().numpy().astype("<f4").tofile(f)
        conv = net.layers[-1]
        conv.weight.detach().permute(2, 3, 1, 0).numpy().astype("<f4").tofile(f)
        conv.bias.detach().numpy().astype("<f4").tofile(f)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Train and export a four-class U-Net")
    parser.add_argument("train", type=Path)
    args = parser.parse_args()
    t = time.time()
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    torch.set_num_threads(4)
    x, y, _ = load(args.train)
    print(time.ctime(), dev, x.shape, np.bincount(y.numpy().ravel()))
    net = Net().to(dev)
    optim = torch.optim.AdamW(net.parameters(), lr=0.003)
    steps = 1250
    bs = 10
    sz = 128
    sched = torch.optim.lr_scheduler.OneCycleLR(
        optim, 0.0035, total_steps=steps, pct_start=0.075
    )
    for step in range(steps):
        xx = []
        yy = []
        for i, j, k in zip(
            np.random.randint(len(x), size=bs),
            np.random.randint(H - sz, size=bs),
            np.random.randint(W - sz, size=bs),
        ):
            x0 = x[i, :, j : j + sz, k : k + sz]
            y0 = y[i, j : j + sz, k : k + sz]
            r = np.random.randint(4)
            if r:
                x0 = x0.rot90(r, (-2, -1))
                y0 = y0.rot90(r, (-2, -1))
            if np.random.rand() < 0.5:
                x0 = x0.flip(-1)
                y0 = y0.flip(-1)
            xx.append(x0)
            yy.append(y0)
        xb = torch.stack(xx)
        yb = torch.stack(yy).long()
        xb = xb * (0.92 + 0.16 * torch.rand(bs, 1, 1, 1)) + 0.09 * torch.randn(
            bs, 1, 1, 1
        )
        oh = F.one_hot(yb, 4).permute(0, 3, 1, 2).float().to(dev)
        xb = xb.to(dev)
        yb = yb.to(dev)
        optim.zero_grad(set_to_none=True)
        out = net(xb)
        probs = out.softmax(1)
        inter = (probs * oh).sum((0, 2, 3))
        den = (probs + oh).sum((0, 2, 3))
        dice = 1 - ((2 * inter + 1) / (den + 1)).mean()
        loss = 0.46 * F.cross_entropy(out, yb) + 0.54 * dice
        loss.backward()
        optim.step()
        sched.step()
        if (step + 1) % 100 == 0 or step in (0, 14, 49, steps - 1):
            print(step + 1, round(loss.item(), 4), round(time.time() - t, 1))
            torch.save(net.state_dict(), p / "light.pt")
    export(net)
