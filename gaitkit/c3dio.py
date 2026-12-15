"""Minimal, dependency-free C3D reader (numpy only).

Supports Intel and DEC processor formats, integer and float data,
POINT/ANALOG LABELS2.. continuation parameters and the EVENT group.
Spec: https://www.c3d.org/HTML/default.htm
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

BLOCK = 512


def _dec_to_ieee(raw: bytes) -> bytes:
    """Convert DEC (VAX F) 4-byte floats to IEEE little-endian."""
    # VAX F: swap the two 16-bit words to get an IEEE pattern, then divide by 4.
    words = np.frombuffer(raw, dtype="<u2").reshape(-1, 2)[:, ::-1].copy()
    return (words.view("<f4").ravel() / 4.0).astype("<f4").tobytes()


@dataclass
class Param:
    name: str
    type: int
    dims: tuple
    value: object
    desc: str = ""


@dataclass
class C3D:
    path: Path
    point_rate: float
    analog_rate: float
    first_frame: int
    last_frame: int
    point_labels: list
    analog_labels: list
    points: np.ndarray | None  # (frames, n_points, 4) x,y,z,residual
    analog: np.ndarray | None  # (frames*spf, n_analog)
    params: dict = field(default_factory=dict)

    @property
    def n_frames(self) -> int:
        return self.last_frame - self.first_frame + 1

    def param(self, group: str, name: str, default=None):
        return self.params.get(group.upper(), {}).get(name.upper(), Param(name, 0, (), default)).value

    def marker(self, label: str) -> np.ndarray:
        """(frames, 3) xyz with NaN where the marker is invalid."""
        i = self.point_labels.index(label)
        xyz = self.points[:, i, :3].astype(float).copy()
        xyz[self.points[:, i, 3] < 0] = np.nan
        return xyz

    def events(self) -> list[dict]:
        ctx = self.param("EVENT", "CONTEXTS", []) or []
        lab = self.param("EVENT", "LABELS", []) or []
        times = self.param("EVENT", "TIMES")
        if times is None or not len(lab):
            return []
        t = np.asarray(times, dtype=float).reshape(-1, 2)
        return [
            {"context": c, "label": l, "time": float(tt[0] * 60 + tt[1])}
            for c, l, tt in zip(ctx, lab, t)
        ]


def _read_params(buf: bytes, start_block: int, proc: int) -> dict:
    off = (start_block - 1) * BLOCK
    nblocks = buf[off + 2]
    end = off + nblocks * BLOCK
    p = off + 4
    groups: dict[int, str] = {}
    pending: list[tuple[int, Param]] = []
    i16 = "<h"
    while p < end:
        nchar = struct.unpack("b", buf[p:p + 1])[0]
        gid = struct.unpack("b", buf[p + 1:p + 2])[0]
        if nchar == 0:
            break
        nchar = abs(nchar)
        name = buf[p + 2:p + 2 + nchar].decode("latin-1").strip().upper()
        q = p + 2 + nchar
        nxt = struct.unpack(i16, buf[q:q + 2])[0]
        q += 2
        if gid < 0:
            groups[-gid] = name
        else:
            ptype = struct.unpack("b", buf[q:q + 1])[0]
            ndim = buf[q + 1]
            dims = tuple(buf[q + 2:q + 2 + ndim])
            q += 2 + ndim
            esize = abs(ptype)
            n = int(np.prod(dims)) if ndim else 1
            raw = buf[q:q + n * esize]
            q += n * esize
            if ptype == -1:
                if ndim <= 1:
                    val = raw.decode("latin-1").strip()
                else:
                    w = dims[0]
                    val = [raw[k:k + w].decode("latin-1").strip() for k in range(0, len(raw), w)]
            elif ptype == 1:
                val = np.frombuffer(raw, dtype="u1").copy()
            elif ptype == 2:
                val = np.frombuffer(raw, dtype="<i2").copy()
            else:
                if proc == 85:
                    raw = _dec_to_ieee(raw)
                val = np.frombuffer(raw, dtype="<f4").copy()
            if ptype != -1 and ndim == 0:
                val = val[0].item()
            elif ptype != -1 and ndim > 1:
                val = val.reshape(dims[::-1])
            pending.append((gid, Param(name, ptype, dims, val)))
        if nxt == 0:
            break
        p = p + 2 + nchar + nxt
    out: dict[str, dict[str, Param]] = {}
    for gid, prm in pending:
        out.setdefault(groups.get(gid, f"G{gid}"), {})[prm.name] = prm
    return out


def _labels(params: dict, group: str, n: int) -> list[str]:
    g = params.get(group, {})
    labs: list[str] = []
    for key in ["LABELS"] + [f"LABELS{k}" for k in range(2, 20)]:
        if key in g:
            v = g[key].value
            labs.extend([v] if isinstance(v, str) else v)
    labs = labs[:n]
    labs += [f"{group}{k}" for k in range(len(labs), n)]
    return labs


def read_c3d(path, load_data: bool = True) -> C3D:
    path = Path(path)
    buf = path.read_bytes()
    pstart = buf[0]
    proc = buf[(pstart - 1) * BLOCK + 3]
    if proc not in (84, 85):
        raise ValueError(f"{path.name}: unsupported processor type {proc} (big-endian MIPS)")
    h = struct.unpack("<" + "h" * 12, buf[:24])
    n_pts, n_an_total, first, last = h[1], h[2], h[3], h[4]
    if proc == 85:
        scale = np.frombuffer(_dec_to_ieee(buf[12:16]), "<f4")[0]
        rate = np.frombuffer(_dec_to_ieee(buf[20:24]), "<f4")[0]
    else:
        scale = struct.unpack("<f", buf[12:16])[0]
        rate = struct.unpack("<f", buf[20:24])[0]
    data_start = struct.unpack("<H", buf[16:18])[0]
    spf = struct.unpack("<h", buf[18:20])[0] or 1

    params = _read_params(buf, pstart, proc)
    pt = params.get("POINT", {})
    an = params.get("ANALOG", {})
    n_pts = int(pt["USED"].value) if "USED" in pt else n_pts
    if "DATA_START" in pt:
        data_start = int(pt["DATA_START"].value)
    if "SCALE" in pt:
        scale = float(pt["SCALE"].value)
    if "RATE" in pt:
        rate = float(pt["RATE"].value)
    if "FRAMES" in pt:
        fr = int(pt["FRAMES"].value)
        if fr < 0:
            fr += 65536
        last = first + fr - 1
    n_an = int(an["USED"].value) if "USED" in an else (n_an_total // spf if spf else 0)
    a_rate = float(an["RATE"].value) if "RATE" in an else rate * spf
    if n_an and rate:
        spf = max(1, int(round(a_rate / rate)))

    # Vicon prefixes point labels with "<subject name>:" when SUBJECTS:USES_PREFIXES
    # is set; strip it so labels are comparable across files (the subject name can
    # also contain personal data).
    point_labels = [l.split(":", 1)[-1] for l in _labels(params, "POINT", n_pts)]
    c = C3D(path, rate, a_rate, first, last, point_labels,
            _labels(params, "ANALOG", n_an), None, None, params)
    if not load_data:
        return c

    nf = last - first + 1
    is_float = scale < 0
    dt = np.dtype("<f4") if is_float else np.dtype("<i2")
    per_frame = n_pts * 4 + n_an * spf
    off = (data_start - 1) * BLOCK
    count = nf * per_frame
    raw = buf[off:off + count * dt.itemsize]
    nf = len(raw) // (per_frame * dt.itemsize)
    raw = raw[: nf * per_frame * dt.itemsize]
    if is_float and proc == 85:
        raw = _dec_to_ieee(raw)
    arr = np.frombuffer(raw, dtype=dt).reshape(nf, per_frame)
    pts = arr[:, : n_pts * 4].reshape(nf, n_pts, 4).astype(np.float32)
    if not is_float:
        pts[..., :3] *= abs(scale)
    c.points = pts
    if n_an:
        a = arr[:, n_pts * 4:].reshape(nf * spf, n_an).astype(np.float64)
        offs = np.asarray(an["OFFSET"].value, float).ravel()[:n_an] if "OFFSET" in an else np.zeros(n_an)
        scl = np.asarray(an["SCALE"].value, float).ravel()[:n_an] if "SCALE" in an else np.ones(n_an)
        gen = float(an["GEN_SCALE"].value) if "GEN_SCALE" in an else 1.0
        if len(offs) < n_an:
            offs = np.pad(offs, (0, n_an - len(offs)))
        if len(scl) < n_an:
            scl = np.pad(scl, (0, n_an - len(scl)), constant_values=1)
        c.analog = (a - offs) * scl * gen
    c.last_frame = first + nf - 1
    return c
