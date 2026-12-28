# AI redraw service (Unlimited-SVG)

An optional helper for the **Vectorize Artwork Upgrade**. It runs Baidu's
[Unlimited-SVG](https://github.com/baidu/Unlimited-SVG) model, which looks at a
JPG or PNG and draws it again as a clean SVG. The stitch worker sends it the
customer's picture, checks that the redraw still matches, and sews the
redraw's clean shapes instead of tracing the noisy original. How the worker uses it is described in
`ARCHITECTURE.md`, "AI redraw".

Model Studio (voidhats.com, another Google project) can use the same service:
`bash deploy/google/vectorizer.sh share cap-model-519102 us-east1 cap-studio-inkstitch`
gives its API permission and the address. There is one GPU and one bill, here.

It is **off** until someone runs `bash deploy/google/vectorizer.sh on`. Merging
or deploying the rest of the site never builds or starts it.

## What it needs and what it costs

| | |
|---|---|
| Model | `baidu/Unlimited-SVG`, MIT licence, 3.3 B parameters, 6.7 GB, pinned to one revision in the `Dockerfile` |
| Hardware | One NVIDIA L4 (24 GB), 4 CPUs, 16 GB memory: the smallest GPU Cloud Run rents |
| Price awake | About $1.05 an hour in us-central1 (GPU $0.67 + CPU $0.26 + memory $0.12; December 2026 list prices, no zonal redundancy) |
| Price asleep | Nothing to run. About $1 a month to store the image |
| When it is awake | While it draws, and up to 10 minutes after the last picture (Google's idle window for GPU services; it can't be shortened) |
| One picture at a time | `--concurrency 1 --max-instances 1`: a second picture waits its turn, and the bill can't run past one GPU |

So one upgrade preview on a quiet day costs about 20 cents (about two minutes
to wake and draw, then the ten idle minutes); previews that arrive close
together share the same awake time. A hundred a month, each on its own, is
about $21.

## Not yet tried on a real GPU

Everything here was run on a CPU (the model's own code with
`VECTORIZER_DEVICE=cpu`: same answers, about 1 to 2 minutes a picture). Until
the first run on an L4, these are estimates, not measurements:

* **Speed.** The model's authors call it real time; their demo assumes about
  40 tokens a second on a larger card. A logo is 200 to 1,000 tokens, so
  expect roughly 10 to 40 seconds a picture on an L4 once awake.
* **Waking up.** A sleeping service has to start and load 6.7 GB into the
  GPU before the first picture: expect one to two minutes. The worker waits
  up to `VECTORIZER_TIMEOUT_SECONDS` (240) and then carries on with the
  plain trace.
* **Memory.** As published, the model's picture encoder needs more than 6 GB
  for one table on top of the 7 GB of weights. `app/engine.py` computes the
  same thing in slices (checked equal to the original on CPU), which should
  leave the L4 plenty of room.
* **Driver.** The PyTorch 2.6 wheel brings CUDA 12.4 libraries; Cloud Run's
  NVIDIA driver (580, CUDA 13) is newer, which is the supported direction.

`bash deploy/google/vectorizer.sh test` sends one picture and prints how long the
model took: run it first after `on`.

## Try it without a GPU

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r vectorizer/requirements.txt --extra-index-url https://download.pytorch.org/whl/cpu
python vectorizer/scripts/fetch_model.py 63a509cb38ff64917dbc76662bf2fdf4856e47b2 /tmp/unlimited-svg
cd vectorizer
MODEL_DIR=/tmp/unlimited-svg VECTORIZER_DEVICE=cpu TIME_LIMIT_SECONDS=600 \
  uvicorn app.main:app --port 8080
curl -X POST --data-binary @logo.jpg http://localhost:8080/vectorize
```

Then point a local API at it with `VECTORIZER_URL=http://localhost:8080` and
`VECTORIZER_AUTH=none`. It needs about 12 GB of free memory.

## Safety

The model's code comes from Hugging Face and runs with
`trust_remote_code`. The service therefore gets its own Google account with
no access to the database, the files or the secrets, has the weights baked in
at a fixed revision, and is told never to go online at run time. It is
private: only the stitch worker's account may call it. The SVG it returns is
treated as untrusted and cleaned before use, by the CLI's `artwork redraw`.
