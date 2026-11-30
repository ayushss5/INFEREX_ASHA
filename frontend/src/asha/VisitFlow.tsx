import { useEffect, useReducer, useRef, useState } from "react";
import { AlertCircleIcon, CheckCircleIcon, EditIcon, RefreshIcon, XIcon } from "../components/Icons";
import { Button, ConfirmDialog, StatusPill } from "../components/ui";
import { NetworkError, ServerError, prepareSpeech, sendTurn, transcribe } from "../lib/api";
import { trackElementLevel } from "../lib/audio/level";
import type { MicProblem, MicStatus } from "../lib/audio/mic";
import { MicUnavailable, type Recording, startRecording } from "../lib/audio/recorder";
import { TARGET_RATE, encodeWav, isUsable } from "../lib/audio/wav";
import { type ConvState, type Phase, type TurnRequest, initialState, reduce } from "../lib/conversation";
import { clearDraft, saveDraft } from "../lib/lang";
import type { AppMode } from "../lib/mode";
import { outbox } from "../lib/outbox";
import { syncSoon } from "../lib/sync";
import { ENTRY_FIELDS, type Capabilities, type Scenario, type ScenarioStep, type Visit } from "../lib/types";
import { playUrl, speech } from "../shared/audio";
import { uiCopy } from "../shared/copy";
import { useI18n } from "../shared/i18n";
import { BoloButton } from "./BoloButton";
import { BrowserSpeech, browserRecognitionFor } from "./BrowserSpeech";
import { ClipPicker } from "./ClipPicker";
import { FallbackPicker } from "./FallbackPicker";
import { Register } from "./Register";
import type { ServiceChecks } from "./ServiceStatus";
import { SpeechControl } from "./SpeechControl";
import { useLocalVoice } from "../lib/audio/browserVoice";
import { TypeInstead } from "./TypeInstead";
import { PromptProcessingPlaceholder, TranscribingPanel, UnderstandingSkeleton } from "./VoiceProcessing";

const SOURCE_TAG: Record<string, string> = { scripted: "scripted_tag", typed: "typed_tag", live: "spoken_tag" };
// problems no retry in this window can fix: the mic button is hidden and typing offered
const MIC_BLOCKED: MicProblem[] = ["insecure", "unsupported", "policy"];

const STAGES = [
  { id: "record", copyKey: "stage_record" },
  { id: "understand", copyKey: "stage_understand" },
  { id: "clarify", copyKey: "stage_clarify" },
  { id: "review", copyKey: "stage_review" },
  { id: "confirm", copyKey: "stage_confirm" },
] as const;

function currentStageIndex(phase: Phase, hasVisit: boolean, micState: string): number {
  if (phase === "saved" || phase === "saving") return 4;
  if (phase === "readback") return 3;
  if (phase === "asking" || phase === "picker") return 2;
  if (phase === "processing" || micState === "processing") return hasVisit ? 2 : 1;
  return 0;
}

function summarizeReadbackCounts(visit: Visit) {
  let confirmed = 0;
  let needsAttention = 0;
  const check = (status: string) => {
    if (status === "confirmed") confirmed++;
    else if (status === "needs_check") needsAttention++;
  };
  check(visit.village.status);
  check(visit.households_visited.status);
  if (visit.illness_reported) check(visit.illness_reported.status);
  for (const e of visit.entries) {
    for (const f of ENTRY_FIELDS) {
      const fld = e[f];
      if (!fld) continue;
      if (fld.status === "confirmed") confirmed++;
      else if (fld.status === "needs_check") needsAttention++;
    }
  }
  return { confirmed, needsAttention };
}

export function VisitFlow({
  caps,
  scenario,
  workerId,
  draft,
  mode = "live",
  startSignal = 0,
  onSaved,
  onFellBack,
  onSpeechUnavailable,
  onMicStatus,
  onServiceCheck,
  onPhaseChange,
  onExitHome,
}: {
  caps: Capabilities;
  scenario: Scenario | null;
  workerId: string;
  draft: ConvState | null;
  mode?: AppMode;
  startSignal?: number;
  onSaved: (v: Visit) => void;
  onFellBack?: (fellBack: boolean) => void;
  onSpeechUnavailable?: () => void;
  onMicStatus?: (status: MicStatus) => void;
  onServiceCheck?: (service: keyof ServiceChecks, result: "passed" | "failed") => void;
  onPhaseChange?: (phase: Phase) => void;
  onExitHome?: () => void;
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
  const [heard, setHeard] = useState<{ text: string; original: string; review: string[]; browser?: boolean } | null>(null);
  const [confirmExit, setConfirmExit] = useState(false);
  const [cloudConsent, setCloudConsent] = useState(false);
  const [lastCloudExtraction, setLastCloudExtraction] = useState<"gemma" | "rules" | null>(null);
  const [browserListening, setBrowserListening] = useState(false);
  const deviceVoice = useLocalVoice(pack.code);
  const cloud = demo ? undefined : caps.extraction.cloud;
  const recording = useRef<Recording | null>(null);
  const mounted = useRef(false);
  const openingPlayback = useRef(false);
  const lastStartSignal = useRef(startSignal);
  const restoredNext = useRef(draft?.next);
  // Concurrency & staleness guards: prevent duplicate submissions and discard superseded responses
  const inFlightTurn = useRef(false);
  const inFlightTranscribe = useRef(false);
  const turnSeq = useRef(0);
  const transcribeSeq = useRef(0);
  const [preparedSpeech, setPreparedSpeech] = useState<{ text: string; url: string | null } | null>(null);

  useEffect(() => {
    if (startSignal > lastStartSignal.current) {
      lastStartSignal.current = startSignal;
      if (stateRef.current.phase === "idle" || stateRef.current.phase === "saved") {
        setCloudConsent(false);
        setLastCloudExtraction(null);
        openingPlayback.current = true;
        speech.unlock();
        dispatch({ type: "START" });
      }
    }
  }, [startSignal]);

  const asr = caps.services?.asr ?? { ok: caps.stt.live, languages: caps.stt.languages ?? [] };
  const asrForLang = Boolean(asr.ok) && (asr.languages ?? []).includes(pack.code);
  const ttsForLang = caps.tts.live && (caps.tts.languages ?? []).includes(pack.code);
  const opening = state.phase === "listening" && !state.visit && !demo;
  const openingText = t(asrForLang ? "press_to_speak" : "visit_intro_typed");
  const restored = !demo && state.next && state.next === restoredNext.current;
  const speechText = opening ? openingText : restored ? state.next?.text : undefined;

  useEffect(() => saveDraft(state), [state]);
  useEffect(() => onPhaseChange?.(state.phase), [state.phase, onPhaseChange]);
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
    if (!mounted.current || inFlightTurn.current) return;
    inFlightTurn.current = true;
    const seq = ++turnSeq.current;
    transcribeSeq.current++; // any pending ASR result is now superseded
    openingPlayback.current = false;
    speech.stop();
    setBrowserListening(false);
    setNotice(null);
    setHeard(null);
    const s = stateRef.current;
    dispatch({ type: "UTTERANCE_SENT", request: req });
    try {
      const reply = await sendTurn(pack.code, workerId, req, s.visit, s.expecting, demo, Boolean(cloud && cloudConsent));
      if (!mounted.current || seq !== turnSeq.current) return;
      dispatch({ type: "SERVER_REPLY", reply });
      if (cloud && reply.provider.extraction.startsWith("cloud-gemma:")) setLastCloudExtraction("gemma");
      else if (cloud && cloudConsent && reply.provider.fell_back) setLastCloudExtraction("rules");
      const inference = reply.inference;
      if (!demo && inference?.engine === "gemma" && inference.inference_completed && inference.schema_validation === "ok") {
        onServiceCheck?.("gemma", "passed");
      } else if (!demo && reply.provider.fell_back) {
        onServiceCheck?.("gemma", "failed");
      }
      if (reply.next.kind === "ready_to_save") {
        setCloudConsent(false);
        speech.clear();
      }
      else if (reply.next.audio_url) void speech.play(reply.next.audio_url);
      else if (!demo && ttsForLang && reply.next.text) onServiceCheck?.("tts", "failed");
    } catch (e) {
      if (!mounted.current || seq !== turnSeq.current) return;
      // only an empty utterance is the worker's to repeat; anything else is ours, so offer a retry
      const isEmpty = e instanceof ServerError && e.status === 422 && e.message === "empty transcript";
      const isTimeout = e instanceof NetworkError && e.isTimeout;
      const isUnavailable = e instanceof ServerError && e.status === 503;
      const kind = e instanceof NetworkError ? "network" : isEmpty ? "input" : "server";
      const message = isEmpty
        ? t("too_short")
        : isTimeout
          ? uiCopy(pack.code, "error_timeout")
          : isUnavailable
            ? uiCopy(pack.code, "error_service_unavailable")
            : t("network_retry");
      dispatch({ type: "FAILED", error: { kind, message } });
    } finally {
      if (seq === turnSeq.current) inFlightTurn.current = false;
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
    if (inFlightTurn.current) return;
    let stop = () => {};
    await playUrl(step.audio_url, (el) => { stop = trackElementLevel(el, setLevel); });
    stop();
    void send({ kind, clip_id: step.id, source: "scripted" });
  }

  async function finishRecording() {
    const rec = recording.current;
    if (!rec || inFlightTranscribe.current) return;
    recording.current = null;
    inFlightTranscribe.current = true;
    const seq = ++transcribeSeq.current;
    setMic("processing");
    try {
      const samples = await rec.stop();
      if (!mounted.current || seq !== transcribeSeq.current) return;
      const usable = isUsable(samples, TARGET_RATE);
      if (!usable.ok) {
        setMic("idle");
        setNotice(usable.reason === "too_quiet" ? t("recording_silent") : t("too_short"));
        return;
      }
      const result = await transcribe(pack.code, encodeWav(samples));
      const text = result.transcript.trim();
      if (!mounted.current || seq !== transcribeSeq.current) return;
      setMic("idle");
      if (!text) { setNotice(t("too_short")); return; }
      onServiceCheck?.("asr", "passed");
      setHeard({ text, original: text, review: result.review ?? [] });
    } catch (e) {
      if (!mounted.current || seq !== transcribeSeq.current) return;
      setMic("idle");
      if (e instanceof MicUnavailable) {
        setNotice(t("recording_unusable"));
      } else if (e instanceof NetworkError) {
        setNotice(e.isTimeout ? uiCopy(pack.code, "error_timeout") : t("network_retry"));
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
    } finally {
      if (seq === transcribeSeq.current) inFlightTranscribe.current = false;
    }
  }

  async function startMic() {
    if (inFlightTurn.current || inFlightTranscribe.current) return;
    transcribeSeq.current++; // discard any stale previous recording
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

  const resetAndInvalidate = () => {
    setCloudConsent(false);
    setLastCloudExtraction(null);
    turnSeq.current++;
    transcribeSeq.current++;
    inFlightTurn.current = false;
    inFlightTranscribe.current = false;
    void recording.current?.stop();
    recording.current = null;
    setMic("idle");
    setHeard(null);
    setNotice(null);
    speech.clear();
  };

  const handleExit = () => {
    if (state.visit && state.phase !== "saved") {
      setConfirmExit(true);
      return;
    }
    resetAndInvalidate();
    clearDraft();
    dispatch({ type: "RESET" });
    onExitHome?.();
  };

  const confirmDiscard = () => {
    setConfirmExit(false);
    resetAndInvalidate();
    clearDraft();
    dispatch({ type: "RESET" });
    onExitHome?.();
  };

  const showMic = !demo && asrForLang && !sttDown && !(micProblem && MIC_BLOCKED.includes(micProblem));
  const prompt =
    mic === "starting" ? t("mic_starting")
    : mic === "listening" ? t("listening")
    : mic === "processing" ? t("processing")
    : notice ? notice
    : state.phase === "listening" ? (demo ? uiCopy(pack.code, "demo_visit_intro") : openingText)
    : state.phase === "processing" ? t("processing")
    : state.phase === "saved" ? t("saved")
    : state.phase === "error" ? state.error?.message ?? t("network_retry")
    : state.next?.text ?? "";

  if (state.phase === "idle") {
    return (
      <section className="visit-flow is-idle hero-record editorial-surface">
        <div className="hero-record-copy">
          <h2>{t("start_visit")}</h2>
          <p>{demo ? uiCopy(pack.code, "demo_visit_intro") : showMic ? uiCopy(pack.code, "home_hero_subtitle") : t("visit_intro_typed")}</p>
        </div>
        <BoloButton
          size="hero"
          state="idle"
          level={level}
          label={showMic ? uiCopy(pack.code, "start_speaking") : t("start_visit")}
          testId="start-visit"
          onPress={() => {
            openingPlayback.current = true;
            speech.unlock();
            dispatch({ type: "START" });
          }}
        />
      </section>
    );
  }

  const browserFallback = !demo && (!asrForLang || sttDown || micProblem === "unsupported" || micProblem === "failed")
    && Boolean(browserRecognitionFor(pack.code));
  const inputNote = demo || browserFallback ? null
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
  const localPlayback = deviceVoice && !demo && !browserListening && !confirmExit && mic === "idle" && !notice && !busy
      && (opening || questionPhase) && (!ttsForLang || speechFailed) && !speaking
    ? { voice: deviceVoice, text: prompt, report: (result: "passed" | "failed") => onServiceCheck?.("browserTts", result) }
    : undefined;

  const stageIdx = currentStageIndex(state.phase, Boolean(state.visit), mic);
  const readbackCounts = state.phase === "readback" && state.visit ? summarizeReadbackCounts(state.visit) : null;
  const processingMode: "transcribing" | "understanding" | "preparing" | "saving" | null =
    mic === "processing" ? "transcribing"
      : state.phase === "saving" ? "saving"
        : state.phase === "processing" ? (state.visit ? "preparing" : "understanding")
          : null;

  return (
    <section className={`visit-flow phase-${state.phase}`} data-phase={state.phase}>
      {/* Active Visit Top Bar */}
      <div className="vf-topbar">
        <div className="vf-topbar-title">
          <span className="vf-live-dot" aria-hidden="true" />
          <span>{uiCopy(pack.code, "active_visit")}</span>
        </div>
        <button type="button" className="btn btn-ghost btn-sm vf-exit" onClick={handleExit} data-testid="exit-visit">
          <XIcon size={16} />
          <span>{uiCopy(pack.code, "cancel_visit")}</span>
        </button>
      </div>

      {/* Semantic Workflow Stage Indicator */}
      <ol className="vf-stages" aria-label="Visit progress">
        {STAGES.map((st, idx) => {
          const status = idx < stageIdx ? "done" : idx === stageIdx ? "current" : "upcoming";
          return (
            <li key={st.id} className={`vf-stage is-${status}`} aria-current={status === "current" ? "step" : undefined}>
              <span className="vf-stage-dot" aria-hidden="true" />
              <span className="vf-stage-label">{uiCopy(pack.code, st.copyKey)}</span>
            </li>
          );
        })}
      </ol>

      {/* Main Prompt, Processing Placeholder, or Dedicated Read-Back Verification Surface */}
      {state.phase === "saved" ? null : processingMode ? (
        <div className="prompt-card is-busy editorial-surface">
          <PromptProcessingPlaceholder lang={pack.code} mode={processingMode} />
        </div>
      ) : state.phase === "readback" ? (
        <div className="prompt-card is-readback editorial-surface">
          <div className="readback-banner">
            <span className="readback-eyebrow">{uiCopy(pack.code, "readback_heading")}</span>
            {readbackCounts && (
              <div className="readback-counts">
                <StatusPill tone="sage">
                  <CheckCircleIcon size={13} />
                  <span>{uiCopy(pack.code, "readback_confirmed")}: {readbackCounts.confirmed}</span>
                </StatusPill>
                {readbackCounts.needsAttention > 0 && (
                  <StatusPill tone="marigold">
                    <AlertCircleIcon size={13} />
                    <span>{uiCopy(pack.code, "readback_check")}: {readbackCounts.needsAttention}</span>
                  </StatusPill>
                )}
              </div>
            )}
          </div>
          <p className="prompt" aria-live="polite" data-testid="prompt">{prompt}</p>
          <p className="readback-note">{uiCopy(pack.code, "readback_note")}</p>
          <SpeechControl url={speaking} failed={speechFailed} local={localPlayback} />
        </div>
      ) : (
        <div className={`prompt-card editorial-surface${notice || state.phase === "error" ? " is-alert" : ""}${busy ? " is-busy" : ""}`}>
          <p className="prompt" aria-live="polite" data-testid="prompt">{prompt}</p>
          <SpeechControl url={speaking} failed={speechFailed} local={localPlayback} />
        </div>
      )}

      {/* Saved Confirmation State */}
      {state.phase === "saved" && (
        <div className="saved editorial-surface" data-testid="saved">
          <p className="saved-eyebrow" aria-live="polite" data-testid="prompt">{prompt}</p>
          <div className="saved-stamp" role="img" aria-label={t("visit_saved_title")}>
            {t("visit_saved_title")}
          </div>
          {state.visit && (() => {
            const visibleEntries = state.visit.entries.filter((entry) => entry.type !== "sick_referral");
            const hasSummary = Boolean(state.visit.village.value)
              || state.visit.households_visited.value != null
              || visibleEntries.length > 0;
            if (!hasSummary) return null;
            return (
              <div className="saved-summary">
                {state.visit.village.value && (
                  <StatusPill tone="sage">{String(state.visit.village.value)}</StatusPill>
                )}
                {state.visit.households_visited.value != null && (
                  <StatusPill tone="neutral">
                    {t("field.households_visited")}: {String(state.visit.households_visited.value)}
                  </StatusPill>
                )}
                {visibleEntries.map((entry) => (
                  <StatusPill key={entry.id} tone="neutral">{t(`entry.${entry.type}`)}</StatusPill>
                ))}
              </div>
            );
          })()}
          <div className="saved-actions">
            <Button
              type="button"
              variant="primary"
              size="lg"
              className="another"
              onClick={() => { setLastCloudExtraction(null); speech.clear(); dispatch({ type: "RESET" }); }}
            >
              {t("another_visit")}
            </Button>
            {onExitHome && (
              <Button
                type="button"
                variant="secondary"
                size="lg"
                onClick={() => { speech.clear(); dispatch({ type: "RESET" }); onExitHome(); }}
              >
                {uiCopy(pack.code, "back_to_home")}
              </Button>
            )}
          </div>
        </div>
      )}

      {/* Network / Server Retry */}
      {state.phase === "error" && state.lastRequest && state.error?.kind !== "input" && (
        <Button
          type="button"
          variant="primary"
          className="retry"
          onClick={() => { dispatch({ type: "RETRY" }); void send(state.lastRequest!); }}
        >
          <RefreshIcon size={16} />
          <span>{t("retry")}</span>
        </Button>
      )}

      {/* Fallback Picker */}
      {state.phase === "picker" && state.next && (
        <FallbackPicker
          key={state.next.path ?? state.next.text}
          next={state.next}
          onValue={(v) => send({ kind: "turn", picker_value: v, source: "picker" })}
          onPatientName={(name) => send({ kind: "turn", patient_name: name, source: "picker" })}
          onDontKnow={() => send({ kind: "turn", dont_know: true, source: "picker" })}
          onYesNo={(label) => send({ kind: "turn", transcript: label, source: "picker" })}
        />
      )}

      {/* Voice / Transcribing Skeleton / Transcript Review / Demo Clips / Typed Reply Area */}
      {cloud && state.phase !== "saved" && (
        <div className="input-note cloud-extraction" data-testid="cloud-extraction">
          <p role="status">{uiCopy(pack.code, `cloud_${cloud}`)} {lastCloudExtraction && uiCopy(pack.code, `cloud_last_${lastCloudExtraction}`)}</p>
          {state.phase !== "saving" && (
            <label>
              <input type="checkbox" checked={cloudConsent} disabled={busy}
                onChange={(event) => setCloudConsent(event.currentTarget.checked)} />
              {" "}{uiCopy(pack.code, "cloud_consent")}
            </label>
          )}
        </div>
      )}
      {!["saved", "saving", "picker"].includes(state.phase) && (
        <div className="reply-area">
          {mic === "processing" ? (
            <TranscribingPanel lang={pack.code} />
          ) : heard ? (
            <form
              className="heard editorial-surface"
              data-testid="heard"
              onSubmit={(e) => {
                e.preventDefault();
                const text = heard.text.trim();
                if (text) void send({ kind, transcript: text, source: text === heard.original ? "live" : "typed" });
              }}
            >
              <div className="heard-head">
                <p className="heard-title">{t("heard_title")}</p>
                <span className="heard-edit-badge">
                  <EditIcon size={14} />
                  <span>{heard.text !== heard.original ? t("typed_tag")
                    : heard.browser ? uiCopy(pack.code, "browser_speech_transcript") : t("spoken_tag")}</span>
                </span>
              </div>
              <textarea
                lang={pack.code}
                dir={pack.dir}
                rows={3}
                value={heard.text}
                data-testid="heard-text"
                onChange={(e) => setHeard({ ...heard, text: e.target.value })}
                disabled={busy}
              />
              <p className="heard-hint">{t("heard_hint")}</p>
              {heard.review.length > 0 && (
                <p className="heard-hint" role="status">{t("heard_review", "Check this wording before sending")} {heard.review.map((part) => `“${part}”`).join(", ")}</p>
              )}
              <div className="heard-actions">
                <Button type="submit" variant="primary" disabled={busy || !heard.text.trim()} data-testid="heard-send">
                  {t("send")}
                </Button>
                <Button type="button" variant="secondary" disabled={busy}
                  onClick={() => heard.browser ? setHeard(null) : void startMic()} data-testid="record-again">
                  {t("record_again")}
                </Button>
              </div>
            </form>
          ) : (
            <>
              {showMic && (
                <BoloButton
                  state={busy || mic === "starting" ? "processing" : mic}
                  level={level}
                  testId="mic"
                  label={mic === "listening" ? t("stop") : t("speak")}
                  onPress={() => void toggleMic()}
                />
              )}
              {micProblem && (
                <p className="mic-problem" role="alert" data-testid="mic-problem" data-problem={micProblem}>
                  <AlertCircleIcon size={16} />
                  <span>{t(`mic_${micProblem}`)}</span>
                </p>
              )}
              {inputNote && !notice && (
                <p className="input-note" data-testid="input-note">
                  <span>{inputNote}</span>
                </p>
              )}
              {browserFallback && !busy && !confirmExit && mic === "idle" && (
                <BrowserSpeech
                  lang={pack.code}
                  onBegin={() => {
                    openingPlayback.current = false;
                    speech.stop();
                    setNotice(null);
                    setBrowserListening(true);
                  }}
                  onFailure={() => { setBrowserListening(false); onServiceCheck?.("browserAsr", "failed"); }}
                  onTranscript={(text) => {
                    setBrowserListening(false);
                    onServiceCheck?.("browserAsr", "passed");
                    setHeard({ text, original: text, review: [], browser: true });
                  }}
                />
              )}
              {!demo && !showMic && !browserFallback && !busy && (
                <p className="input-note">{uiCopy(pack.code, "browser_speech_dictation")}</p>
              )}
              {demo && <ClipPicker clips={clips} disabled={busy} onPick={pickClip} />}
            </>
          )}
          {!heard && (
            <TypeInstead
              compact={showMic}
              disabled={busy || mic !== "idle"}
              onSend={(text) => send({ kind, transcript: text, source: "typed" })}
            />
          )}
        </div>
      )}

      {/* Structured Digital Register (or Understanding skeleton on initial extraction) */}
      {state.visit ? (
        <Register visit={state.visit} activePath={state.next?.path} />
      ) : processingMode === "understanding" ? (
        <UnderstandingSkeleton lang={pack.code} registerTitle={t("today_register")} />
      ) : null}

      {/* Conversation Transcript */}
      {state.lines.length > 0 && (
        <details className="transcript editorial-surface" open={state.phase !== "saved"}>
          <summary>{t("transcript_title")} ({state.lines.length})</summary>
          <ol>
            {state.lines.map((line, i) => (
              <li key={i} className={`line line-${line.who}`}>
                <span>{line.text}</span>
                {line.source && (
                  <span className="line-source">{t(SOURCE_TAG[line.source] ?? line.source, line.source)}</span>
                )}
              </li>
            ))}
          </ol>
        </details>
      )}

      <ConfirmDialog
        open={confirmExit}
        title={uiCopy(pack.code, "cancel_title")}
        message={uiCopy(pack.code, "cancel_body")}
        confirmLabel={uiCopy(pack.code, "cancel_confirm")}
        cancelLabel={uiCopy(pack.code, "cancel_keep")}
        onConfirm={confirmDiscard}
        onCancel={() => setConfirmExit(false)}
      />
    </section>
  );
}
