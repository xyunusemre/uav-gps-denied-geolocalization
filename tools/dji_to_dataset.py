"""DJI video (+ embedded telemetry) -> dataset folder in the layout of this repository.

Reads the per-frame telemetry track ("djmd", handler "HAL meta") that recent DJI
aircraft (tested: DJI Air 3S, firmware 01.00.14.00) write into their MP4 files,
and writes

    <out>/frames/<name>.<NNNN>.png     selected frames, resized
    <out>/ground_truth.csv             one row per written frame (same columns the
                                       pipeline reads: frame, lat, lon, heading_deg, ...)
    <out>/telemetry_all.csv            telemetry of every video frame
    <out>/sensors.csv                  barometric altitude per written frame (no GNSS)
    <out>/meta.json                    source, camera, assumptions, pipeline settings

No ffmpeg is needed: the MP4 boxes are parsed in Python and the frames are read
with OpenCV. The telemetry is protobuf; it is decoded without the .proto schema
using the field numbers listed in FIELDS (found by inspection; check them again
for other aircraft or firmware).

Example (nadir part of the hover/climb video, every 5th frame, 1280 px wide):
    python tools/dji_to_dataset.py DJI_20261103092543_0021_D.MP4 \
        --out datasets/real_basket_0021 --stride 5 --width 1280 --nadir-only
"""
import argparse
import csv
import json
import math
import os
import struct
import sys

# ----------------------------------------------------------------------------
# MP4 box parsing (only what is needed to locate the samples of one track)
# ----------------------------------------------------------------------------
CONTAINERS = {b'moov', b'trak', b'mdia', b'minf', b'stbl', b'edts', b'dinf', b'udta'}


def iter_boxes(f, start, end):
    pos = start
    while pos + 8 <= end:
        f.seek(pos)
        size, typ = struct.unpack('>I4s', f.read(8))
        hdr = 8
        if size == 1:
            size = struct.unpack('>Q', f.read(8))[0]
            hdr = 16
        elif size == 0:
            size = end - pos
        if size < hdr:
            break
        yield typ, pos, pos + hdr, pos + size
        pos += size


def find_child(f, start, end, typ):
    for t, _, body, stop in iter_boxes(f, start, end):
        if t == typ:
            return body, stop
    return None


def read_tracks(path):
    """Return a list of tracks: dict(handler, fourcc, timescale, offsets, sizes, times)."""
    tracks = []
    with open(path, 'rb') as f:
        f.seek(0, 2)
        fsize = f.tell()
        moov = find_child(f, 0, fsize, b'moov')
        if moov is None:
            raise ValueError('no moov box: not an MP4/MOV file?')
        for t, _, body, stop in iter_boxes(f, *moov):
            if t != b'trak':
                continue
            mdia = find_child(f, body, stop, b'mdia')
            if mdia is None:
                continue
            tr = {}
            mdhd = find_child(f, *mdia, b'mdhd')
            f.seek(mdhd[0]); ver = f.read(1)[0]
            f.seek(mdhd[0] + (20 if ver == 1 else 12))
            tr['timescale'] = struct.unpack('>I', f.read(4))[0]
            hdlr = find_child(f, *mdia, b'hdlr')
            f.seek(hdlr[0] + 8); tr['handler'] = f.read(4).decode('latin1')
            f.seek(hdlr[0] + 24); tr['handler_name'] = f.read(hdlr[1] - hdlr[0] - 24).split(b'\0')[0].decode('latin1', 'replace')
            minf = find_child(f, *mdia, b'minf')
            stbl = find_child(f, *minf, b'stbl')
            stsd = find_child(f, *stbl, b'stsd')
            f.seek(stsd[0] + 12); tr['fourcc'] = f.read(4).decode('latin1')
            # sample sizes
            body_, _ = find_child(f, *stbl, b'stsz')
            f.seek(body_ + 4)
            fixed, count = struct.unpack('>II', f.read(8))
            sizes = [fixed] * count if fixed else list(struct.unpack(f'>{count}I', f.read(4 * count)))
            # chunk offsets
            co = find_child(f, *stbl, b'stco')
            if co:
                f.seek(co[0] + 4); n = struct.unpack('>I', f.read(4))[0]
                chunk_off = list(struct.unpack(f'>{n}I', f.read(4 * n)))
            else:
                co = find_child(f, *stbl, b'co64')
                f.seek(co[0] + 4); n = struct.unpack('>I', f.read(4))[0]
                chunk_off = list(struct.unpack(f'>{n}Q', f.read(8 * n)))
            # sample-to-chunk
            sc = find_child(f, *stbl, b'stsc')
            f.seek(sc[0] + 4); n = struct.unpack('>I', f.read(4))[0]
            stsc = [struct.unpack('>III', f.read(12)) for _ in range(n)]
            offsets, s = [], 0
            for i, (first, per_chunk, _) in enumerate(stsc):
                last = stsc[i + 1][0] - 1 if i + 1 < len(stsc) else len(chunk_off)
                for c in range(first - 1, last):
                    o = chunk_off[c]
                    for _ in range(per_chunk):
                        if s >= len(sizes):
                            break
                        offsets.append(o); o += sizes[s]; s += 1
            # decoding times
            st = find_child(f, *stbl, b'stts')
            f.seek(st[0] + 4); n = struct.unpack('>I', f.read(4))[0]
            times, tcur = [], 0
            for _ in range(n):
                cnt, delta = struct.unpack('>II', f.read(8))
                for _ in range(cnt):
                    times.append(tcur / tr['timescale']); tcur += delta
            tr.update(offsets=offsets, sizes=sizes[:len(offsets)], times=times[:len(offsets)])
            tracks.append(tr)
    return tracks


def read_samples(path, track):
    with open(path, 'rb') as f:
        for o, n in zip(track['offsets'], track['sizes']):
            f.seek(o)
            yield f.read(n)


# ----------------------------------------------------------------------------
# Schema-free protobuf decoding
# ----------------------------------------------------------------------------
def _varint(b, i):
    r = s = 0
    while True:
        c = b[i]; i += 1
        r |= (c & 0x7F) << s; s += 7
        if c < 0x80:
            return r, i


def pb_parse(b, depth=0):
    i, out = 0, []
    try:
        while i < len(b):
            key, i = _varint(b, i)
            fn, wt = key >> 3, key & 7
            if fn == 0:
                return None
            if wt == 0:
                v, i = _varint(b, i)
            elif wt == 1:
                v = struct.unpack_from('<d', b, i)[0]; i += 8
            elif wt == 5:
                v = struct.unpack_from('<f', b, i)[0]; i += 4
            elif wt == 2:
                n, i = _varint(b, i)
                if i + n > len(b):
                    return None
                raw = b[i:i + n]; i += n
                sub = pb_parse(raw, depth + 1) if (depth < 8 and n) else None
                v = sub if sub else raw
            else:
                return None
            out.append((fn, v))
    except (IndexError, struct.error):
        return None
    return out


def pb_flat(tree, prefix=''):
    d = {}
    for fn, v in tree:
        p = f'{prefix}.{fn}' if prefix else str(fn)
        if isinstance(v, list):
            d.update(pb_flat(v, p))
        else:
            d.setdefault(p, v)
    return d


def s64(v):
    return v - (1 << 64) if isinstance(v, int) and v >= 1 << 63 else v


# DJI Air 3S, dvtm_Air3s.proto (by inspection). Missing field = protobuf default 0.
FIELDS = {
    'lat_rad': '3.3.4.1.2',        # double, radians
    'lon_rad': '3.3.4.1.3',        # double, radians
    'abs_alt_mm': '3.3.4.2',       # varint, millimetres
    'rel_alt_mm': '3.3.5.1',       # float, millimetres above take-off point
    'ac_roll': '3.3.3.1', 'ac_pitch': '3.3.3.2', 'ac_yaw': '3.3.3.3',          # 0.1 deg
    'vx': '3.3.2.1', 'vy': '3.3.2.2', 'vz': '3.3.2.3',                          # m/s
    'gb_pitch': '3.4.3.1', 'gb_roll': '3.4.3.2', 'gb_yaw': '3.4.3.3',          # 0.1 deg
    'zoom': '3.2.23.1',
    'model': '1.1.10', 'proto': '1.1.1', 'camera': '3.2.1.4',
}


def decode_telemetry(path):
    tracks = read_tracks(path)
    meta = [t for t in tracks if t['fourcc'] == 'djmd']
    if not meta:
        raise ValueError('no djmd telemetry track (only recent DJI MP4 files have one; '
                         'MOV files re-encoded by an editor do not)')
    tr = meta[0]
    rows, info = [], {}
    for k, (t, b) in enumerate(zip(tr['times'], read_samples(path, tr))):
        tree = pb_parse(b)
        if tree is None:
            continue
        d = pb_flat(tree)
        g = lambda key: d.get(FIELDS[key], 0)
        for key in ('model', 'proto', 'camera'):
            if key not in info and isinstance(d.get(FIELDS[key]), bytes):
                info[key] = d[FIELDS[key]].decode('latin1')
        lat, lon = g('lat_rad'), g('lon_rad')
        rows.append(dict(
            src_frame=k, t_s=round(t, 4),
            lat=math.degrees(lat) if lat else float('nan'),
            lon=math.degrees(lon) if lon else float('nan'),
            abs_alt_m=g('abs_alt_mm') / 1000.0, rel_alt_m=g('rel_alt_mm') / 1000.0,
            ac_roll_deg=s64(g('ac_roll')) / 10, ac_pitch_deg=s64(g('ac_pitch')) / 10,
            ac_yaw_deg=s64(g('ac_yaw')) / 10,
            vx=g('vx'), vy=g('vy'), vz=g('vz'),
            gimbal_pitch_deg=s64(g('gb_pitch')) / 10, gimbal_roll_deg=s64(g('gb_roll')) / 10,
            gimbal_yaw_deg=s64(g('gb_yaw')) / 10, zoom=g('zoom') or 1.0,
        ))
    return rows, info


# ----------------------------------------------------------------------------
# Camera assumptions
# ----------------------------------------------------------------------------
# DJI lists only the diagonal FOV (84 deg, 24 mm equivalent) of the Air 3S wide camera.
# For a 4:3 sensor the horizontal FOV is then about 71.6 deg; 16:9 video is assumed to
# use the full sensor width. Calibrate before trusting it (see meta.json note).
def hfov_from_diag(diag_deg, aspect_w=4, aspect_h=3):
    t = math.tan(math.radians(diag_deg) / 2) * aspect_w / math.hypot(aspect_w, aspect_h)
    return math.degrees(2 * math.atan(t))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('video')
    ap.add_argument('--out', required=True, help='output dataset folder')
    ap.add_argument('--stride', type=int, default=5, help='keep every N-th frame (25 fps / 5 = 5 fps)')
    ap.add_argument('--width', type=int, default=1280, help='output frame width (0 = keep)')
    ap.add_argument('--nadir-only', action='store_true', help='keep only frames with gimbal pitch <= --nadir-deg')
    ap.add_argument('--nadir-deg', type=float, default=-85.0)
    ap.add_argument('--start', type=float, default=0.0, help='first second to use')
    ap.add_argument('--end', type=float, default=1e9, help='last second to use')
    ap.add_argument('--diag-fov', type=float, default=84.0, help='diagonal FOV of the camera (deg)')
    ap.add_argument('--telemetry-only', action='store_true', help='write CSVs only, no frames')
    args = ap.parse_args()

    rows, info = decode_telemetry(args.video)
    name = os.path.splitext(os.path.basename(args.video))[0]
    os.makedirs(args.out, exist_ok=True)
    hfov = hfov_from_diag(args.diag_fov)

    with open(os.path.join(args.out, 'telemetry_all.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)

    keep = [r for r in rows
            if r['src_frame'] % args.stride == 0 and args.start <= r['t_s'] <= args.end
            and (not args.nadir_only or r['gimbal_pitch_deg'] <= args.nadir_deg)
            and not math.isnan(r['lat'])]
    keep_idx = {r['src_frame']: i for i, r in enumerate(keep)}

    written = 0
    out_w = out_h = None
    if not args.telemetry_only and keep:
        import cv2
        fdir = os.path.join(args.out, 'frames')
        os.makedirs(fdir, exist_ok=True)
        cap = cv2.VideoCapture(args.video)
        k, last = 0, max(keep_idx)
        while k <= last:
            ok = cap.grab()
            if not ok:
                break
            if k in keep_idx:
                ok, img = cap.retrieve()
                if not ok:
                    break
                if args.width and img.shape[1] != args.width:
                    h = int(round(img.shape[0] * args.width / img.shape[1]))
                    img = cv2.resize(img, (args.width, h), interpolation=cv2.INTER_AREA)
                out_h, out_w = img.shape[:2]
                cv2.imwrite(os.path.join(fdir, f'{name}.{keep_idx[k]:04d}.png'), img)
                written += 1
            k += 1
        cap.release()
        keep = keep[:written]

    gt_cols = ['frame', 'src_frame', 't_s', 'lat', 'lon', 'heading_deg', 'height_m', 'abs_alt_m',
               'gimbal_pitch_deg', 'gimbal_roll_deg', 'gimbal_yaw_deg',
               'ac_roll_deg', 'ac_pitch_deg', 'ac_yaw_deg', 'vx', 'vy', 'vz', 'hfov_deg']
    with open(os.path.join(args.out, 'ground_truth.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=gt_cols)
        w.writeheader()
        for i, r in enumerate(keep):
            w.writerow(dict(frame=i, src_frame=r['src_frame'], t_s=r['t_s'], lat=r['lat'], lon=r['lon'],
                            heading_deg=r['gimbal_yaw_deg'] % 360.0, height_m=r['rel_alt_m'],
                            abs_alt_m=r['abs_alt_m'], gimbal_pitch_deg=r['gimbal_pitch_deg'],
                            gimbal_roll_deg=r['gimbal_roll_deg'], gimbal_yaw_deg=r['gimbal_yaw_deg'],
                            ac_roll_deg=r['ac_roll_deg'], ac_pitch_deg=r['ac_pitch_deg'],
                            ac_yaw_deg=r['ac_yaw_deg'], vx=r['vx'], vy=r['vy'], vz=r['vz'],
                            hfov_deg=round(hfov, 3)))

    # Sensor file the pipeline may read (--alt-source sensors). Kept apart from ground_truth.csv on
    # purpose: a barometer works without GNSS, the GNSS position must never reach the localizer.
    with open(os.path.join(args.out, 'sensors.csv'), 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['frame', 't_s', 'baro_alt_m', 'gimbal_pitch_deg'])
        for i, r in enumerate(keep):
            w.writerow([i, r['t_s'], r['rel_alt_m'], r['gimbal_pitch_deg']])
    alts = sorted(r['rel_alt_m'] for r in keep) or [0.0]

    meta = dict(source_video=os.path.basename(args.video), aircraft=info.get('model'),
                telemetry_proto=info.get('proto'), camera=info.get('camera'),
                frames_in_video=len(rows), frames_written=written if not args.telemetry_only else 0,
                gt_rows=len(keep), stride=args.stride, nadir_only=args.nadir_only,
                frame_size=[out_w, out_h], hfov_deg_assumed=round(hfov, 3), diag_fov_deg=args.diag_fov,
                pipeline={'hfov_deg': round(hfov, 3), 'alt_m': round(alts[len(alts) // 2], 1),
                          'mask_bottom_y': None, 'sensors': 'sensors.csv'},
                notes=['Ground truth is the aircraft GNSS position (consumer GNSS, metre-level), '
                       'not survey-grade: real-data errors below a few metres are not meaningful.',
                       'heading_deg = gimbal yaw (camera heading). The Air 3S gimbal pans +-27 deg, '
                       'so the aircraft yaw can differ from the camera heading.',
                       'height_m = height above the take-off point (barometric). The pipeline may use '
                       'it as an altitude prior (sensors.csv): a barometer works without GNSS.',
                       'hfov_deg_assumed is derived from the 84 deg diagonal FOV assuming a 4:3 sensor '
                       'and no crop in 16:9 video. Calibrate it (checkerboard or map matching).'])
    with open(os.path.join(args.out, 'meta.json'), 'w') as fh:
        json.dump(meta, fh, indent=2, ensure_ascii=False)
    print(json.dumps({k: v for k, v in meta.items() if k != 'notes'}, ensure_ascii=False))


if __name__ == '__main__':
    sys.exit(main())
