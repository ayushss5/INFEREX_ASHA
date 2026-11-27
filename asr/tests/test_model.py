import numpy as np
import pytest

from asr.model import DECODERS, MODEL_ID, MODEL_REVISION, Engine, describe_load_error, load_engine
from asr.tests.helpers import named_error

# token-shaped but fake; built at runtime so secret scanners do not mistake it for a leaked token
SECRET = "hf_" + "testonlynotarealtoken" + "0123456789abc"


def test_model_identity():
    assert MODEL_ID == "ai4bharat/indic-conformer-600m-multilingual"
    assert len(MODEL_REVISION) == 40
    assert DECODERS == ("ctc", "rnnt")


class FakeModel:
    def __init__(self, out="  नमस्ते  ", d="cpu"):
        self.out, self.d, self.calls, self.evaluated = out, d, [], False

    def eval(self):
        self.evaluated = True
        return self

    def __call__(self, wav, lang, decoding):
        self.calls.append((wav, lang, decoding))
        return self.out


def test_load_engine_uses_remote_code_token_and_pinned_revision():
    seen = {}

    def from_pretrained(name, **kwargs):
        seen.update(name=name, **kwargs)
        return FakeModel()

    engine = load_engine(SECRET, from_pretrained=from_pretrained)
    assert seen == {"name": MODEL_ID, "trust_remote_code": True, "token": SECRET, "revision": MODEL_REVISION}
    assert engine.model.evaluated and engine.device == "cpu"


def test_load_engine_without_token_defers_to_huggingface_login():
    seen = {}
    load_engine(None, revision="main", from_pretrained=lambda name, **kw: seen.update(kw) or FakeModel())
    assert seen["token"] is None and seen["revision"] == "main"


def test_engine_calls_model_with_1xN_float32_tensor_lang_and_decoder():
    torch = pytest.importorskip("torch")
    model = FakeModel(d=torch.device("cpu"))
    engine = Engine(model)
    samples = np.linspace(-0.5, 0.5, 16000, dtype=np.float32)
    assert engine.transcribe(samples, "ta", "rnnt") == "नमस्ते"
    wav, lang, decoding = model.calls[0]
    assert isinstance(wav, torch.Tensor) and wav.dtype == torch.float32 and tuple(wav.shape) == (1, 16000)
    assert lang == "ta" and decoding == "rnnt"
    assert engine.device == "cpu"


def test_engine_rejects_non_text_output():
    pytest.importorskip("torch")
    engine = Engine(FakeModel(out=None))
    with pytest.raises(RuntimeError):
        engine.transcribe(np.zeros(1600, dtype=np.float32), "hi", "ctc")


def chained(outer: Exception, inner: Exception) -> Exception:
    try:
        try:
            raise inner
        except Exception as e:
            raise outer from e
    except Exception as e:
        return e


@pytest.mark.parametrize("exc, token_set, expected", [
    (named_error("GatedRepoError"), True, "accept"),
    (chained(OSError("gated repo"), named_error("GatedRepoError")), True, "accept"),
    (named_error("GatedRepoError"), False, "HF_TOKEN is not set"),
    (named_error("RepositoryNotFoundError"), True, "rejected"),
    (named_error("LocalTokenNotFoundError"), False, "HF_TOKEN is not set"),
    (named_error("LocalEntryNotFoundError"), True, "download"),
    (named_error("ConnectionError"), True, "download"),
    (ModuleNotFoundError("No module named 'onnxruntime'", name="onnxruntime"), True, "onnxruntime"),
    (ImportError("requires the following packages: onnxruntime"), True, "requirements.txt"),
    (MemoryError(), True, "memory"),
    (ValueError("boom"), True, "ValueError"),
])
def test_load_errors_get_a_clear_detail(exc, token_set, expected):
    assert expected in describe_load_error(exc, token_set=token_set)


def test_load_error_detail_never_contains_exception_text():
    exc = chained(OSError(f"401 for token {SECRET}"), named_error("GatedRepoError", message=f"token={SECRET}"))
    for e in (exc, ValueError(SECRET), named_error("HfHubHTTPError", message=SECRET)):
        assert SECRET not in describe_load_error(e, token_set=True)
