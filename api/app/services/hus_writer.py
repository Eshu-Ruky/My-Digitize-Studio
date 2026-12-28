"""Husqvarna Viking HUS files (pyembroidery reads them but cannot write them).

Ported from the shared editor's writer (editor/src/formats/hus.ts and embCompress.ts in the
cli-anything-inkstitch repository), which follows pyembroidery's HusReader (MIT License,
Copyright (c) 2018 Tatarize): a 0x2A-byte header, one 16-bit palette number per color, then three
separately compressed streams (commands, x moves, y moves).
"""
from __future__ import annotations

import struct

MAGIC = 0x00C8AF5B
MAX_MOVE = 127
STITCH, JUMP, COLOR, TRIM, END = 0x80, 0x81, 0x84, 0x88, 0x90
MAX_BLOCK = 0xFFFF


def _compress(data: bytes) -> bytes:
    """"Stored" blocks: every byte as it is, behind the 45-bit header the reader expects
    (count, then a code table in which all 256 bytes have 8-bit codes, and an unused one)."""
    bits: list[str] = []
    for start in range(0, len(data) or 1, MAX_BLOCK):
        chunk = data[start:start + MAX_BLOCK]
        bits.append(f"{len(chunk):016b}{0:05b}{10:05b}{256:09b}{0:05b}{0:05b}")
        bits.extend(f"{b:08b}" for b in chunk)
    stream = "".join(bits)
    stream += "0" * (-len(stream) % 8)
    return int(stream, 2).to_bytes(len(stream) // 8, "big")


def write_hus(pattern) -> bytes:
    """A pyembroidery pattern as HUS. A stop is a change to the same thread; HUS has nothing else for it."""
    from pyembroidery import COLOR_CHANGE, COMMAND_MASK, STOP
    from pyembroidery import END as P_END
    from pyembroidery import JUMP as P_JUMP
    from pyembroidery import STITCH as P_STITCH
    from pyembroidery import TRIM as P_TRIM
    from pyembroidery.EmbThreadHus import get_thread_set

    records: list[tuple[int, int, int]] = []
    x = y = 0

    def move(code: int, tx: int, ty: int) -> None:
        nonlocal x, y
        far = max(abs(tx - x), abs(ty - y))
        steps = max(1, -(-far // MAX_MOVE))
        x0, y0 = x, y
        for k in range(1, steps + 1):
            nx, ny = x0 + round((tx - x0) * k / steps), y0 + round((ty - y0) * k / steps)
            records.append((code, nx - x, ny - y))
            x, y = nx, ny

    blocks, waiting, up, sewn = 0, True, True, False
    for px, py, command in pattern.stitches:
        command &= COMMAND_MASK
        tx, ty = round(px), round(py)
        if command == P_STITCH:
            if waiting:
                if blocks:
                    records.append((COLOR, 0, 0))
                blocks, waiting = blocks + 1, False
            if up and (tx, ty) != (x, y):
                move(JUMP, tx, ty)
            move(STITCH, tx, ty)
            up, sewn = False, True
        elif command == P_JUMP:
            if (tx, ty) != (x, y):
                move(JUMP, tx, ty)
            up = True
        elif command == P_TRIM and sewn:
            records.append((TRIM, 0, 0))
            up, sewn = True, False
        elif command in (COLOR_CHANGE, STOP):
            waiting = up = True
        elif command == P_END:
            break
    records.append((END, 0, 0))

    palette = get_thread_set()
    threads = pattern.threadlist
    colors = [_nearest(threads[i], palette) if i < len(threads) else i % len(palette)
              for i in range(max(1, blocks))]

    xs = ys = 0
    box = [0, 0, 0, 0]  # min x, min y, max x, max y of the needle points
    first = True
    for code, dx, dy in records:
        xs, ys = xs + dx, ys + dy
        if code == STITCH:
            box = [xs, ys, xs, ys] if first else [min(box[0], xs), min(box[1], ys), max(box[2], xs), max(box[3], ys)]
            first = False

    commands = _compress(bytes(r[0] for r in records))
    moves_x = _compress(bytes(r[1] & 0xFF for r in records))
    moves_y = _compress(bytes(-r[2] & 0xFF for r in records))
    start = 0x2A + 2 * len(colors)
    head = struct.pack("<IIIHHHHIII8sH", MAGIC, len(records), len(colors),
                       box[2] & 0xFFFF, -box[1] & 0xFFFF, box[0] & 0xFFFF, -box[3] & 0xFFFF,
                       start, start + len(commands), start + len(commands) + len(moves_x), b"", 0)
    return head + struct.pack(f"<{len(colors)}H", *colors) + commands + moves_x + moves_y


def _nearest(thread, palette) -> int:
    def far(p) -> float:
        dr, dg, db = (thread.get_red() - p.get_red(), thread.get_green() - p.get_green(),
                      thread.get_blue() - p.get_blue())
        mean = (thread.get_red() + p.get_red()) / 2  # the "redmean" distance pyembroidery uses too
        return (2 + mean / 256) * dr * dr + 4 * dg * dg + (2 + (255 - mean) / 256) * db * db

    return min((i for i, p in enumerate(palette) if p is not None), key=lambda i: far(palette[i]))
