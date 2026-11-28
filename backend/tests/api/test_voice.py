import logging

from app.lang.packs import load_pack
from app.schemas import Visit


def start(client, **body):
    return client.post("/api/visit/start", json={"lang": "hi", "worker_id": "demo-asha-1", **body})


def turn(client, visit, expecting, **body):
    return client.post("/api/visit/turn", json={"lang": "hi", "visit": visit, "expecting": expecting, **body})


def expect_for(nxt, prev=None):
    if nxt["kind"] in ("ask",):
        return {"kind": "answer", "path": nxt["path"], "attempt": 0}
    if nxt["kind"] == "readback":   # the client sends the read-back token back with the yes
        return {"kind": "confirm", "attempt": 0, "readback": nxt["readback_token"]}
    if nxt["kind"] == "ask_correction":
        return {"kind": "correction"}
    if nxt["kind"] == "repeat":
        return {**prev, "attempt": prev.get("attempt", 0) + 1}
    return prev


def test_capabilities_default_demo(client):
    caps = client.get("/api/capabilities").json()
    assert caps["mode"] == "demo"
    assert caps["external_audio"] is False
    assert caps["stt"] == {"provider": "scripted", "live": False, "languages": []}
    assert caps["extraction"] == {"provider": "rules", "live": False}
    langs = {lang["code"]: lang["status"] for lang in caps["languages"]}
    assert langs["hi"] == "available" and langs["ta"] == "planned"


def test_full_scripted_hindi_flow(client):
    r = start(client, demo=True, clip_id="visit_main").json()
    assert r["source"] == "scripted"
    assert r["next"]["kind"] == "ask" and r["next"]["path"].endswith("age_years")
    exp = expect_for(r["next"])
    r = turn(client, r["visit"], exp, demo=True, clip_id="answer_age").json()
    assert r["intent"] == "answer" and r["next"]["kind"] == "readback"
    r = turn(client, r["visit"], expect_for(r["next"]), demo=True, clip_id="correct_households").json()
    assert r["intent"] == "correct"
    assert r["visit"]["households_visited"]["value"] == 13
    assert r["next"]["kind"] == "readback" and "13" in r["next"]["text"]
    r = turn(client, r["visit"], expect_for(r["next"]), demo=True, clip_id="confirm_yes").json()
    assert r["next"]["kind"] == "ready_to_save"
    v = Visit(**r["visit"])
    assert v.transcript[-1] == "हाँ, सही है।"
    assert [h.new for h in v.history] == [7, 13]


def test_typed_path_equivalent(client):
    # audio-independent test path: typed transcripts drive the same flow
    r = start(client, transcript="आज रामपुर में बारह घर गई। रमेश जी के बेटे को तीन दिन से बुखार है, पी एच सी भेजा।").json()
    assert r["source"] == "typed"
    assert r["next"]["kind"] == "ask"


def test_picker_value_sets_field(client):
    r = start(client, demo=True, clip_id="visit_main").json()
    path = r["next"]["path"]
    r = turn(client, r["visit"], {"kind": "answer", "path": path, "attempt": 2}, picker_value=9).json()
    assert r["visit"]["entries"][0]["age_years"]["value"] == 9
    assert r["visit"]["entries"][0]["age_years"]["source"] == "picker"
    assert r["next"]["kind"] == "readback"


def test_picker_dont_know(client):
    r = start(client, demo=True, clip_id="visit_main").json()
    path = r["next"]["path"]
    r = turn(client, r["visit"], {"kind": "answer", "path": path, "attempt": 2}, picker_value=None, dont_know=True).json()
    assert r["next"]["kind"] == "readback" and "उम्र पता नहीं" in r["next"]["text"]


def test_empty_transcript_rejected(client):
    assert start(client, transcript="  ").status_code == 422
    assert start(client).status_code == 422


def test_unknown_clip_and_language(client):
    assert start(client, demo=True, clip_id="nope").status_code == 422
    assert client.post("/api/visit/start", json={"lang": "ta", "worker_id": "w", "transcript": "x"}).status_code == 422


def test_live_failure_falls_back_to_rules(client):
    class Boom:
        name, live = "fake-llm", True

        async def extract(self, *a):
            raise RuntimeError("down")

        async def interpret(self, *a):
            raise RuntimeError("down")

    client.app.state.providers.extraction_live = Boom()
    r = start(client, transcript=load_pack("hi").scenario.step("visit_main").transcript).json()
    assert r["provider"] == {"extraction": "rules", "fell_back": True}
    assert r["next"]["kind"] == "ask"


def test_no_voice_means_no_audio_link_and_unknown_keys_are_404(client):
    r = start(client, demo=True, clip_id="visit_main").json()
    assert r["next"]["audio_url"] is None          # no prerecorded clip and no live voice: never a dead link
    assert client.get("/api/speak/hi/0123456789abcdef").status_code == 404


def test_scenario_endpoint(client):
    sc = client.get("/api/demo/hi/scenario").json()
    assert sc["steps"][0]["id"] == "visit_main"
    assert "audio_url" in sc["steps"][0]
    assert sc["replies"]["readback"]


def test_language_endpoint(client):
    lang = client.get("/api/languages/hi").json()
    assert lang["ui"]["app_name"] == "बोलो आशा" and lang["dir"] == "ltr"


def test_transcribe_without_live_stt_is_503(client):
    r = client.post("/api/transcribe", data={"lang": "hi"}, files={"audio": ("a.wav", b"RIFF0000WAVE", "audio/wav")})
    assert r.status_code == 503


def test_no_transcript_in_logs(client, caplog):
    caplog.set_level(logging.DEBUG)
    start(client, demo=True, clip_id="visit_main")
    assert "रमेश" not in caplog.text and "रामपुर" not in caplog.text


def test_malformed_expecting_is_rejected_not_500(client):
    r = start(client, demo=True, clip_id="visit_main").json()
    bad = client.post("/api/visit/turn", json={"lang": "hi", "visit": r["visit"], "expecting": {"kind": "answer"}, "picker_value": 7})
    assert bad.status_code == 422
    bad = client.post("/api/visit/turn", json={"lang": "hi", "visit": r["visit"], "expecting": {"kind": "nonsense"}, "transcript": "हाँ"})
    assert bad.status_code == 422
