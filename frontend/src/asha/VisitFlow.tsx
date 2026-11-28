import { useEffect, useReducer, useRef, useState } from "react";
import { NetworkError, ServerError, prepareSpeech, sendTurn, transcribe } from "../lib/api";
import { trackElementLevel } from "../lib/audio/level";
import type { MicProblem, MicStatus } from "../lib/audio/mic";
import { MicUnavailable, type Recording, startRecording } from "../lib/audio/recorder";
import { TARGET_RATE, encodeWav, isUsable } from "../lib/audio/wav";
import { type ConvState, type TurnRequest, initialState, reduce } from "../lib/conversation";
import { clearDraft, saveDraft } from "../lib/lang";
import type { AppMode } from "../lib/mode";
import { outbox } from "../lib/outbox";
import { syncSoon } from "../lib/sync";
import type { Capabilities, Scenario, ScenarioStep, Visit } from "../lib/types";
import { playUrl, speech } from "../shared/audio";
import { useI18n } from "../shared/i18n";
import { BoloButton } from "./BoloButton";
import { ClipPicker } from "./ClipPicker";
import { FallbackPicker } from "./FallbackPicker";
import { Register } from "./Register";
import type { ServiceChecks } from "./ServiceStatus";
import { SpeechControl } from "./SpeechControl";
import { TypeInstead } from "./TypeInstead";

const SOURCE_TAG: Record<string, string> = { scripted: "scripted_tag", typed: "typed_tag", live: "spoken_tag" };
// problems no retry in this window can fix: the mic button is hidden and typing offered
const MIC_BLOCKED: MicProblem[] = ["insecure", "unsupported", "policy"];

export function VisitFlow({ caps, scenario, workerId, draft, mode = "live", onSaved, onFellBack, onSpeechUnavailable, onMicStatus,
  onServiceCheck }: {
  caps: Capabilities; scenario: Scenario | null; workerId: string; draft: ConvState | null; mode?: AppMode;
  onSaved: (v: Visit) => void;
  onFellBack?: (fellBack: boolean) => void;
  onSpeechUnavailable?: () => void; // the speech service failed: the app re-checks capabilities until it is back
  onMicStatus?: (status: MicStatus) => void;
  onServiceCheck?: (service: keyof ServiceChecks, result: "passed" | "failed") => void;
}) {
  const { t, pack } = useI18n();
  const demo = mode === "demo";
  const [state, dispatch] = useReducer(reduce, draft ?? initialState(pack.code));
  const stateRef = useRef(state);
  stateRef.current = state;
  const [level, setLevel] = useState(0);
  const [mic, setMic] = useState<"idle" | "starting" | "listening" | "processing">("idle");
  const [micProblem, setMicProblem] = useState<MicProblem | null>(null);
  const [sttDown, setSttDown] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [heard, setHeard] = useState<{ text: string; original: string } | null>(null);
  const recording = useRef<Recording | null>(null);
  const mounted = useRef(false);
  const openingPlayback = useRef(false);
  const restoredNext = useRef(draft?.next);
  const [preparedSpeech, setPreparedSpeech] = useState<{ text: string; url: string | null } | null>(null);

  const asr = caps.services?.asr ?? { ok: caps.stt.live, languages: caps.stt.languages ?? [] };
  const asrForLang = Boolean(asr.ok) && (asr.languages ?? []).includes(pack.code);
  const ttsForLang = caps.tts.live && (caps.tts.languages ?? []).includes(pack.code);
  const opening = state.phase === "listening" && !state.visit && !demo;
  const openingText = t(asrForLang ? "press_to_speak" : "visit_intro_typed");
  const restored = !demo && state.next && state.next === restoredNext.current;
  const speechText = opening ? openingText : restored ? state.next?.text : undefined;

  useEffect(() => saveDraft(state), [state]);
  // after a speech-service failure the mic stays off until fresh capabilities (re-checked by the app) say it is back
  useEffect(() => { if (asrForLang) setSttDown(false); }, [caps]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => onFellBack?.(Boolean(state.fellBack)), [state.fellBack]); // eslint-disable-line react-hooks/exhaustive-deps
  // leaving the screen releases the microphone and silences any question still being spoken
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; void recording.current?.stop(); recording.current = null; speech.stop(); };
  }, []);
  useEffect(() => {
    if (demo || !onServiceCheck) return;
    return speech.subscribe((status) => {
      if (status === "playing") onServiceCheck("tts", "passed");
      if (status === "failed") onServiceCheck("tts", "failed");
    });
  }, [demo, onServiceCheck]);
  useEffect(() => {
    if (!speechText || !ttsForLang) return;
    let current = true;
    const receive = (audio_url: string | null) => {
      if (!current) return;
      setPreparedSpeech({ text: speechText, url: audio_url });
      if (!audio_url) onServiceCheck?.("tts", "failed");
      else if (opening && openingPlayback.current) {
        openingPlayback.current = false;
        void speech.play(audio_url);
      }
    };
    void prepareSpeech(pack.code, speechText).then(({ audio_url }) => receive(audio_url)).catch(() => receive(null));
    return () => { current = false; };
  }, [opening, onServiceCheck, pack.code, speechText, ttsForLang]);

  async function send(req: TurnRequest) {
    if (!mounted.current) return;
    openingPlayback.current = false;
    speech.stop();
    setNotice(null);
    setHeard(null);
    const s = stateRef.current;
    dispatch({ type: "UTTERANCE_SENT", request: req });
    try {
      const reply = await sendTurn(pack.code, workerId, req, s.visit, s.expecting, demo);
      if (!mounted.current) return;
      dispatch({ type: "SERVER_REPLY", reply });
      const inference = reply.inference;
      if (!demo && inference?.engine === "gemma" && inference.inference_completed && inference.schema_validation === "ok") {
        onServiceCheck?.("gemma", "passed");
      } else if (!demo && reply.provider.fell_back) {
        onServiceCheck?.("gemma", "failed");
      }
      if (reply.next.kind === "ready_to_save") speech.clear();
      else if (reply.next.audio_url) void speech.play(reply.next.audio_url);
      else if (!demo && ttsForLang && reply.next.text) onServiceCheck?.("tts", "failed");
    } catch (e) {
      if (!mounted.current) return;
      // only an empty utterance is the worker's to repeat; anything else is ours, so offer a retry
      const kind = e instanceof NetworkError ? "network"
        : e instanceof ServerError && e.status === 422 && e.message === "empty transcript" ? "input" : "server";
      dispatch({ type: "FAILED", error: { kind, message: kind === "input" ? t("too_short") : t("network_retry") } });
    }
  }

  useEffect(() => {
    if (state.phase !== "saving" || !state.visit) return;
    const visit = state.visit; // confirmed_at was stamped once by the reducer
    // write locally first, then sync: a dropped connection never loses a confirmed visit
    outbox.put(visit, "PENDING_SYNC")
      .then(async () => {
        await syncSoon();
        const item = await outbox.get(visit.id);
        if (!mounted.current) return;
        if (item?.state === "SYNC_FAILED") {
          dispatch({ type: "FAILED", error: { kind: "server", message: `${t("sync_failed")}: ${item.error ?? ""}` } });
          return;
        }
        dispatch({ type: "SAVED", visit });
        clearDraft();
        onSaved(visit);
        speech.clear();
      })
      .catch(() => { if (mounted.current) dispatch({ type: "FAILED", error: { kind: "network", message: t("network_retry") } }); });
  }, [state.phase]); // eslint-disable-line react-hooks/exhaustive-deps

  const busy = state.phase === "processing" || state.phase === "saving";
  const kind: TurnRequest["kind"] = state.visit ? "turn" : "start";
  const replyKey = !state.visit ? "start" : state.next?.kind ?? "start";
  const clips = demo ? (scenario?.replies[replyKey] ?? [])
    .map((id) => scenario!.steps.find((s) => s.id === id))
    .filter((s): s is ScenarioStep => Boolean(s)) : [];

  async function pickClip(step: ScenarioStep) {
    let stop = () => {};
    await playUrl(step.audio_url, (el) => { stop = trackElementLevel(el, setLevel); });
    stop();
    void send({ kind, clip_id: step.id, source: "scripted" });
  }

  async function finishRecording() {
    const rec = recording.current;
    if (!rec) return;
    recording.current = null;
    setMic("processing");
    const samples = await rec.stop();
    if (!mounted.current) return;
    const usable = isUsable(samples, TARGET_RATE);
    if (!usable.ok) { setMic("idle"); setNotice(usable.reason === "too_quiet" ? t("recording_silent") : t("too_short")); return; }
    try {
      const text = (await transcribe(pack.code, encodeWav(samples))).trim();
      if (!mounted.current) return;
      setMic("idle");
      if (!text) { setNotice(t("too_short")); return; }
      onServiceCheck?.("asr", "passed");
      setHeard({ text, original: text });          // shown to her first: she can correct it before it is used
    } catch (e) {
      if (!mounted.current) return;
      setMic("idle");
      if (e instanceof NetworkError) {
        setNotice(t("network_retry"));                                   // no connection to our server
      } else if (e instanceof ServerError && e.status === 413) {
        setNotice(t("recording_too_long"));
      } else if (e instanceof ServerError && e.status === 422 && /does not support/.test(e.message)) {
        onServiceCheck?.("asr", "failed");
        setSttDown(true);
        setNotice(t("stt_no_language"));
        onSpeechUnavailable?.();
      } else if (e instanceof ServerError && (e.status === 422 || e.status === 400)) {
        setNotice(t("recording_unusable"));                              // this recording: record again
      } else if (e instanceof ServerError && e.status === 502) {
        onServiceCheck?.("asr", "failed");
        setNotice(t("stt_failed"));                                      // failed on this recording; the service is up
      } else {                                                           // the speech service is down (503)
        onServiceCheck?.("asr", "failed");
        setSttDown(true);
        setNotice(t("stt_unavailable"));
        onSpeechUnavailable?.();
      }
    }
  }

  async function startMic() {
    openingPlayback.current = false;
    speech.stop();
    setNotice(null);
    setHeard(null);
    setMicProblem(null);
    setMic("starting");
    try {
      const started = await startRecording(setLevel, () => void finishRecording());
      if (!mounted.current) {
        await started.stop();
        return;
      }
      recording.current = started;
      onMicStatus?.({ ok: true, problem: null, permission: "granted" });
      setMic("listening");
    } catch (e) {
      if (!mounted.current) return;
      setMic("idle");
      const problem: MicProblem = e instanceof MicUnavailable ? e.reason : "failed";
      setMicProblem(problem);
      onMicStatus?.({ ok: false, problem, permission: problem === "denied" ? "denied" : "unknown" });
    }
  }

  const toggleMic = () => (recording.current ? finishRecording() : startMic());

  const prompt =
    mic === "starting" ? t("mic_starting")
    : mic === "listening" ? t("listening")
    : mic === "processing" ? t("processing")
    : notice ? notice
    : state.phase === "listening" ? (demo ? t("press_to_speak") : openingText)
    : state.phase === "processing" ? t("processing")
    : state.phase === "saved" ? t("saved")
    : state.phase === "error" ? state.error?.message ?? t("network_retry")
    : state.next?.text ?? "";

  if (state.phase === "idle") {
    return (
      <section className="visit-flow is-idle">
        <BoloButton state="idle" level={level} label={t("start_visit")} testId="start-visit"
          onPress={() => { openingPlayback.current = true; speech.unlock(); dispatch({ type: "START" }); }} />
      </section>
    );
  }

  const showMic = !demo && asrForLang && !sttDown && !(micProblem && MIC_BLOCKED.includes(micProblem));
  const inputNote = demo ? null
    : !asrForLang && asr.ok && !(pack.code === "en" && caps.services?.asr.english) ? t("stt_no_language")
    : !asrForLang || sttDown ? t("stt_unavailable")
    : null;
  const questionPhase = state.phase === "asking" || state.phase === "readback" || state.phase === "picker";
  const speaking = mic !== "idle" || notice || busy ? null
    : speechText ? (preparedSpeech?.text === speechText ? preparedSpeech.url : null)
    : questionPhase ? state.next?.audio_url : null;
  const speechFailed = !demo && ttsForLang && mic === "idle" && !notice && !busy && (
    speechText ? preparedSpeech?.text === speechText && preparedSpeech.url === null
      : questionPhase && Boolean(state.next?.text) && !state.next?.audio_url
  );

  return (
    <section className={`visit-flow phase-${state.phase}`} data-phase={state.phase}>
      <div className="prompt-row">
        <p className="prompt" aria-live="polite" data-testid="prompt">{prompt}</p>
        <SpeechControl url={speaking} failed={speechFailed} />
      </div>
      {state.phase === "saved" && (
        <div className="saved" data-testid="saved">
          <div className="saved-stamp" role="img" aria-label={t("visit_saved_title")}>{t("visit_saved_title")}</div>
          <button className="another" onClick={() => { speech.clear(); dispatch({ type: "RESET" }); }}>{t("another_visit")}</button>
        </div>
      )}

      {state.phase === "error" && state.lastRequest && state.error?.kind !== "input" && (
        <button className="retry" onClick={() => { dispatch({ type: "RETRY" }); void send(state.lastRequest!); }}>{t("retry")}</button>
      )}

      {state.phase === "picker" && state.next && (
        <FallbackPicker next={state.next}
          onValue={(v) => send({ kind: "turn", picker_value: v, source: "picker" })}
          onPatientName={(name) => send({ kind: "turn", patient_name: name, source: "picker" })}
          onDontKnow={() => send({ kind: "turn", dont_know: true, source: "picker" })}
          onYesNo={(label) => send({ kind: "turn", transcript: label, source: "picker" })} />
      )}

      {!["saved", "saving", "picker"].includes(state.phase) && (
        <div className="reply-area">
          {heard ? (
            <form className="heard" data-testid="heard" onSubmit={(e) => {
              e.preventDefault();
              const text = heard.text.trim();
              if (text) void send({ kind, transcript: text, source: text === heard.original ? "live" : "typed" });
            }}>
              <p className="heard-title">{t("heard_title")}</p>
              <textarea lang={pack.code} dir={pack.dir} rows={3} value={heard.text} data-testid="heard-text"
                onChange={(e) => setHeard({ ...heard, text: e.target.value })} disabled={busy} />
              <p className="heard-hint">{t("heard_hint")}</p>
              <div className="heard-actions">
                <button type="submit" disabled={busy || !heard.text.trim()} data-testid="heard-send">{t("send")}</button>
                <button type="button" disabled={busy} onClick={() => void startMic()} data-testid="record-again">{t("record_again")}</button>
              </div>
            </form>
          ) : (
            <>
              {showMic && (
                <BoloButton state={busy || mic === "starting" ? "processing" : mic} level={level} testId="mic"
                  label={mic === "listening" ? t("stop") : t("speak")} onPress={() => void toggleMic()} />
              )}
              {micProblem && (
                <p className="mic-problem" role="alert" data-testid="mic-problem" data-problem={micProblem}>
                  {t(`mic_${micProblem}`)}
                </p>
              )}
              {inputNote && !notice && <p className="input-note" data-testid="input-note">{inputNote}</p>}
              {demo && <ClipPicker clips={clips} disabled={busy} onPick={pickClip} />}
            </>
          )}
          {!heard && <TypeInstead disabled={busy || mic !== "idle"} onSend={(text) => send({ kind, transcript: text, source: "typed" })} />}
        </div>
      )}

      {state.visit && <Register visit={state.visit} activePath={state.next?.path} />}

      {state.lines.length > 0 && (
        <details className="transcript" open={state.phase !== "saved"}>
          <summary>{t("transcript_title")}</summary>
          <ol>
            {state.lines.map((line, i) => (
              <li key={i} className={`line line-${line.who}`}>
                <span>{line.text}</span>
                {line.source && <span className="line-source">{t(SOURCE_TAG[line.source] ?? line.source, line.source)}</span>}
              </li>
            ))}
          </ol>
        </details>
      )}
    </section>
  );
}
