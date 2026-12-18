"""Download the Unlimited-SVG weights into the image at one pinned revision.

Run once while the image is built, so the running service never needs the
internet and a new upload to Hugging Face can't change what it draws.

    python fetch_model.py <revision> <target dir>

The weights file as published carries no metadata block, and transformers
4.46 then refuses to load it the memory-saving way (it reads
`metadata["format"]`). The model card's workaround loads everything twice,
which needs more memory than the 16 GB a Cloud Run GPU instance has. So this
script stamps `{"format": "pt"}` into the file's header instead; the tensors
are copied through untouched.
"""
import json
import struct
import sys
from pathlib import Path

from huggingface_hub import snapshot_download

REPO = "baidu/Unlimited-SVG"
KEEP = ["*.json", "*.py", "*.safetensors", "LICENSE"]


def stamp_format(path: Path) -> bool:
    """Add the metadata block to a .safetensors file. Returns False if it had one."""
    with path.open("rb") as src:
        (size,) = struct.unpack("<Q", src.read(8))
        header = json.loads(src.read(size))
        if (header.get("__metadata__") or {}).get("format"):
            return False
        header["__metadata__"] = {**(header.get("__metadata__") or {}), "format": "pt"}
        blob = json.dumps(header, separators=(",", ":")).encode("utf-8")
        blob += b" " * (-len(blob) % 8)          # the format wants the header padded to 8 bytes
        tmp = path.with_suffix(".tmp")
        with tmp.open("wb") as dst:
            dst.write(struct.pack("<Q", len(blob)))
            dst.write(blob)
            while chunk := src.read(64 * 1024 * 1024):
                dst.write(chunk)
    tmp.replace(path)
    return True


def main(revision: str, target: str) -> None:
    out = Path(target)
    snapshot_download(REPO, revision=revision, local_dir=out, allow_patterns=KEEP)
    for weights in sorted(out.glob("*.safetensors")):
        print(f"{weights.name}: {'stamped' if stamp_format(weights) else 'already has metadata'}")
    # the sharded-weights index points at the published file names; one file needs none
    cache = out / ".cache"
    if cache.exists():
        import shutil
        shutil.rmtree(cache)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
