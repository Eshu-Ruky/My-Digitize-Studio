# The Unlimited-SVG redraw service: one picture in, one SVG out, on an NVIDIA GPU.
# Used only by the Vectorize Artwork Upgrade, and only once it is switched on
# (deploy/google/vectorizer.sh). Build from the repository root:
#   docker build -f vectorizer/Dockerfile -t flossbox-vectorizer .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/home/app \
    MODEL_DIR=/models/unlimited-svg \
    # the weights are in the image: never reach for the internet at run time
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    HF_HUB_DISABLE_TELEMETRY=1

RUN useradd --create-home --home-dir /home/app app && mkdir -p /models && chown app /models
USER app
ENV VIRTUAL_ENV=/home/app/venv PATH=/home/app/venv/bin:$PATH
RUN python -m venv "$VIRTUAL_ENV"

WORKDIR /srv/vectorizer
# The default torch wheel for Linux brings its own CUDA libraries; Cloud Run
# supplies the NVIDIA driver.
COPY --chown=app vectorizer/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# The model (MIT licence, 6.7 GB) at one fixed revision of
# https://huggingface.co/baidu/Unlimited-SVG. To move to a newer one, change
# the revision here and compare a few redraws before deploying.
ARG MODEL_REVISION=63a509cb38ff64917dbc76662bf2fdf4856e47b2
COPY --chown=app vectorizer/scripts/fetch_model.py /tmp/fetch_model.py
RUN HF_HUB_OFFLINE=0 python /tmp/fetch_model.py "$MODEL_REVISION" "$MODEL_DIR"

COPY --chown=app vectorizer/app ./app

EXPOSE 8080
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
