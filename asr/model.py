"""Loading and calling AI4Bharat IndicConformer 600M multilingual (MIT licence, gated on Hugging Face).

Checked against the model's remote code, model_onnx.py at MODEL_REVISION (git blob a9814bda...):
- AutoModel.from_pretrained(MODEL_ID, trust_remote_code=True) builds IndicASRModel, whose own from_pretrained
  snapshot-downloads the whole repository (ONNX encoder/decoders + assets, about 2.4 GB) using `token`;
- model(wav, lang, decoding) -> str, where wav is a float tensor shaped (1, samples) of 16 kHz mono audio
  (batch size 1 only), lang is one of the 22 codes in languages.MODEL_LANGUAGES, decoding is "ctc" or "rnnt";
- the remote code picks its own device: CUDA if available, otherwise CPU (ONNX Runtime CPU on Apple Silicon;
  it has no MPS path).
"""

import numpy as np

MODEL_ID = "ai4bharat/indic-conformer-600m-multilingual"
# Pins the remote code executed with trust_remote_code to the revision that was reviewed. Override with
# ASR_MODEL_REVISION (e.g. "main"). Note: upstream's from_pretrained downloads the assets from the default branch.
MODEL_REVISION = "2a77d305038dfc502fd9464e7d028b90381976cb"
MODEL_URL = f"https://huggingface.co/{MODEL_ID}"
DECODERS = ("ctc", "rnnt")


class Engine:
    """The loaded model behind a numpy-in, text-out call."""

    def __init__(self, model):
        self.model = model
        self.device = str(getattr(model, "d", "cpu"))

    def transcribe(self, samples: np.ndarray, lang: str, decoder: str) -> str:
        import torch

        wav = torch.from_numpy(np.ascontiguousarray(samples, dtype=np.float32)).unsqueeze(0)
        with torch.no_grad():
            text = self.model(wav, lang, decoder)
        if not isinstance(text, str):
            raise RuntimeError(f"unexpected model output type: {type(text).__name__}")
        return text.strip()


def load_engine(token: str | None, revision: str = MODEL_REVISION, from_pretrained=None) -> Engine:
    """Download (first run) and load the model. token=None defers to huggingface_hub's own login lookup."""
    if from_pretrained is None:
        from transformers import AutoModel

        from_pretrained = AutoModel.from_pretrained
    model = from_pretrained(MODEL_ID, trust_remote_code=True, token=token, revision=revision)
    if hasattr(model, "eval"):
        model = model.eval() or model
    return Engine(model)


def _names(exc: BaseException) -> set[str]:
    """Class names across the exception, its bases and its cause/context chain (transformers wraps hub errors)."""
    names, seen = set(), set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        names.update(cls.__name__ for cls in type(exc).__mro__)
        exc = exc.__cause__ or exc.__context__
    return names


def describe_load_error(exc: BaseException, token_set: bool) -> str:
    """A clear, secret-free reason for /health and 503s. Never includes the exception's own message."""
    names = _names(exc)
    no_token = "HF_TOKEN is not set: create a read token on Hugging Face, accept the model's terms, put HF_TOKEN in .env"
    if "LocalTokenNotFoundError" in names:
        return no_token
    if "GatedRepoError" in names:
        return no_token if not token_set else (  # Hugging Face answers the same for a wrong token and unaccepted terms
            f"access to the gated model was refused: check that HF_TOKEN is a valid read token and that its "
            f"account has accepted the terms at {MODEL_URL}")
    if names & {"RepositoryNotFoundError", "RevisionNotFoundError", "HfHubHTTPError", "HTTPError"}:
        return no_token if not token_set else (
            "Hugging Face rejected the request: check that HF_TOKEN is a valid read token and that "
            "ASR_MODEL_REVISION (if set) exists")
    if names & {"LocalEntryNotFoundError", "OfflineModeIsEnabled", "ConnectionError", "Timeout", "TimeoutError"}:
        return "could not download the model (about 2.4 GB on first run): check the internet connection and retry"
    if "ImportError" in names:
        missing = getattr(exc, "name", None)
        what = f"Python package {missing!r} is missing" if missing else "a Python package the model needs is missing"
        return f"{what}: pip install -r asr/requirements.txt"
    if "MemoryError" in names:
        return "not enough memory to load the model (it needs roughly 3 GB of RAM)"
    return f"model failed to load ({type(exc).__name__}); see the sidecar's console"
