"""Loads Unlimited-SVG and redraws one picture as SVG.

Follows the model card's `infer_hf.py` and Baidu's demo Space (both MIT):
the picture is fitted on a grey 2048 x 2048 canvas, the prompt is
"<image> SVG:", decoding is greedy. Three things differ, each for a reason:

* Inputs are built here instead of by the model's `infer()`, which writes
  files and prints; the steps are the same ones.
* The picture encoder's four full-attention layers are run one head and 1024
  rows at a time (`lean_attention`). As published they build a
  12 x 16384 x 16384 table, 6 GB and more on top of the 7 GB model, which is
  too close to the 24 GB of the L4 card Cloud Run rents. Same maths, a
  fraction of the memory.
* Drawing stops at a time limit as well as a token limit, so one runaway
  picture can't hold the GPU (and the customer) for minutes.
"""
from __future__ import annotations

import logging
import math
import os
import re
import sys
import threading
import time

import torch
from PIL import Image, ImageOps

log = logging.getLogger("vectorizer")

MODEL_DIR = os.environ.get("MODEL_DIR", "/models/unlimited-svg")
PROMPT = "<image> SVG:"
INPUT_PX = 2048
PATCH_PX = 16
DOWNSAMPLE = 4
IMAGE_TOKEN_ID = 128815          # from the model card's own code
MAX_NEW_TOKENS = int(os.environ.get("MAX_NEW_TOKENS", "8192"))
TIME_LIMIT_SECONDS = float(os.environ.get("TIME_LIMIT_SECONDS", "150"))
# "cuda" in production. "cpu" exists so the service can be tried without a
# GPU: the same answers, about a minute and a half a picture on 4 fast cores.
DEVICE = os.environ.get("VECTORIZER_DEVICE") or ("cuda" if torch.cuda.is_available() else "")

SVG_RE = re.compile(r"<svg\b.*?</svg>", re.DOTALL)


class Incomplete(Exception):
    """The model ran out of tokens or time before it closed the drawing."""

    def __init__(self, tokens: int, seconds: float):
        super().__init__(f"no complete SVG after {tokens} tokens in {seconds:.0f}s")
        self.tokens, self.seconds = tokens, seconds


def flatten_alpha(image: Image.Image) -> Image.Image:
    """See-through pixels on white, so they don't turn black."""
    if image.mode not in ("RGBA", "LA", "PA") and "transparency" not in image.info:
        return image.convert("RGB")
    rgba = image.convert("RGBA")
    white = Image.new("RGB", rgba.size, (255, 255, 255))
    white.paste(rgba, mask=rgba.getchannel("A"))
    return white


def lean_attention(encoder_module) -> None:
    """Swap the picture encoder's attention for a version that works in slices."""

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        B, H, W, _ = x.shape
        n = H * W
        qkv = self.qkv(x).reshape(B, n, 3, self.num_heads, -1).permute(2, 0, 3, 1, 4)
        q, k, v = qkv.reshape(3, B * self.num_heads, n, -1).unbind(0)
        rel_h = rel_w = None
        if self.use_rel_pos:
            rel_h, rel_w = encoder_module.add_decomposed_rel_pos(q, self.rel_pos_h, self.rel_pos_w, (H, W), (H, W))
        out = torch.empty_like(q)
        for head in range(q.shape[0]):
            keys, values = k[head].float().transpose(0, 1), v[head].float()
            for start in range(0, n, 1024):
                rows = slice(start, start + 1024)
                scores = (q[head, rows].float() * self.scale) @ keys
                if rel_h is not None:
                    scores = scores + (rel_h[head, rows].float() + rel_w[head, rows].float()).reshape(scores.shape[0], n)
                out[head, rows] = (scores.softmax(-1) @ values).to(out.dtype)
        x = out.view(B, self.num_heads, H, W, -1).permute(0, 2, 3, 1, 4).reshape(B, H, W, -1)
        return self.proj(x)

    encoder_module.Attention.forward = forward


class _Deadline:
    """A transformers StoppingCriteria: stop when the clock runs out."""

    def __init__(self, seconds: float):
        self.at = time.monotonic() + seconds

    def __call__(self, input_ids, scores, **kwargs) -> bool:
        return time.monotonic() >= self.at


class Engine:
    def __init__(self) -> None:
        if DEVICE not in ("cuda", "cpu"):
            raise RuntimeError("No GPU found. This service needs an NVIDIA GPU "
                               "(set VECTORIZER_DEVICE=cpu only to try it without one).")
        if DEVICE == "cpu":
            # the model's code moves tensors with .cuda() in a few places
            torch.Tensor.cuda = lambda self, *a, **k: self
            torch.nn.Module.cuda = lambda self, *a, **k: self
        from transformers import AutoModel, AutoTokenizer

        started = time.monotonic()
        self.tokenizer = AutoTokenizer.from_pretrained(MODEL_DIR, trust_remote_code=True, local_files_only=True)
        model = AutoModel.from_pretrained(
            MODEL_DIR, trust_remote_code=True, use_safetensors=True, local_files_only=True,
            torch_dtype=torch.bfloat16, attn_implementation="eager", low_cpu_mem_usage=True).eval()
        self.model = model.to(DEVICE)
        self._module = sys.modules[type(model).__module__]
        lean_attention(next(m for name, m in sys.modules.items() if name.endswith(".deepencoder")))
        self._lock = threading.Lock()
        log.info("model ready on %s in %.0fs", DEVICE, time.monotonic() - started)

    def _inputs(self, picture: Image.Image):
        m, tok = self._module, self.tokenizer
        prompt = m.format_messages(
            conversations=[{"role": "<|User|>", "content": PROMPT, "images": ["picture"]},
                           {"role": "<|Assistant|>", "content": ""}],
            sft_format="plain", system_prompt="")
        transform = m.BasicImageTransform(mean=(0.5, 0.5, 0.5), std=(0.5, 0.5, 0.5), normalize=True)
        side = math.ceil((INPUT_PX // PATCH_PX) / DOWNSAMPLE)          # 32 -> 1057 picture tokens
        before, after = prompt.split("<image>")
        ids = m.text_encode(tok, before, bos=False, eos=False)
        mask = [False] * len(ids)
        picture_tokens = ([IMAGE_TOKEN_ID] * side + [IMAGE_TOKEN_ID]) * side + [IMAGE_TOKEN_ID]
        ids += picture_tokens
        mask += [True] * len(picture_tokens)
        tail = m.text_encode(tok, after, bos=False, eos=False)
        ids += tail
        mask += [False] * len(tail)
        return (torch.LongTensor([0] + ids), torch.tensor([False] + mask),
                transform(picture).to(torch.bfloat16).unsqueeze(0))

    def redraw(self, image: Image.Image) -> dict:
        """{"svg", "tokens", "seconds"} for one picture. Raises Incomplete."""
        picture = ImageOps.pad(flatten_alpha(ImageOps.exif_transpose(image)), (INPUT_PX, INPUT_PX),
                               method=Image.Resampling.BICUBIC, color=(127, 127, 127))
        ids, mask, pixels = self._inputs(picture)
        with self._lock:                                              # one picture at a time on one GPU
            started = time.monotonic()
            with torch.inference_mode(), torch.autocast(DEVICE, dtype=torch.bfloat16, enabled=DEVICE == "cuda"):
                out = self.model.generate(
                    input_ids=ids.unsqueeze(0).to(DEVICE),
                    images=[(torch.zeros((1, 3, INPUT_PX, INPUT_PX), dtype=torch.bfloat16, device=DEVICE),
                             pixels.to(DEVICE))],
                    images_seq_mask=mask.unsqueeze(0).to(DEVICE),
                    images_spatial_crop=torch.tensor([[1, 1]], dtype=torch.long),   # stays on the CPU, as in infer()
                    eos_token_id=self.tokenizer.eos_token_id, pad_token_id=self.tokenizer.eos_token_id,
                    max_new_tokens=MAX_NEW_TOKENS, use_cache=True,
                    do_sample=False, no_repeat_ngram_size=0, repetition_penalty=1.0,
                    stopping_criteria=[_Deadline(TIME_LIMIT_SECONDS)])
            seconds = time.monotonic() - started
        new = out[0, ids.shape[0]:] if out.shape[1] > ids.shape[0] else out[0]
        text = self.tokenizer.decode(new, skip_special_tokens=True)
        found = SVG_RE.search(text)
        if found is None:
            raise Incomplete(int(new.shape[0]), seconds)
        return {"svg": found.group(), "tokens": int(new.shape[0]), "seconds": round(seconds, 1)}
