import { useEffect, useReducer, useRef, useState } from "react";
import { NetworkError, ServerError, sendTurn, transcribe } from "../lib/api";
import { trackElementLevel } from "../lib/audio/level";
import { MicUnavailable, type Recording, startRecording } from "../lib/audio/recorder";
import { TARGET_RATE, encodeWav, isUsable } from "../lib/audio/wav";
import { type ConvState, type TurnRequest, initialState, reduce } from "../lib/conversation";
import { clearDraft, saveDraft } from "../lib/lang";
import { outbox } from "../lib/outbox";
import { syncSoon } from "../lib/sync";
import type { Capabilities, Scenario, ScenarioStep, Visit } from "../lib/types";
import { playUrl } from "../shared/audio";
import { useI18n } from "../shared/i18n";
import { BoloButton } from "./BoloButton";
import { ClipPicker } from "./ClipPicker";
import { FallbackPicker } from "./FallbackPicker";
import { Register } from "./Register";
import { TypeInstead } from "./TypeInstead";

export function VisitFlow({ caps, scenario, workerId, draft, onSaved, onFellBack }: {
  caps: Capabilities; scenario: Scenario | null; workerId: string; draft: ConvState | null; onSaved: (v: Visit) => void;
  onFellBack?: (fellBack: boolean) => void;
}) {
  const { t, pack } = useI18n();
  const [state, dispatch] = useReducer(reduce, draft ?? initialState(pack.code));
  const stateRef = useRef(state);
  stateRef.current = state;
  const [level, setLevel] = useState(0);
  const [mic, setMic] = useState<"idle" | "listening" | "processing">("idle");
  const [micError, setMicError] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const recording = useRef<Recording | null>(null);

  useEffect(() => saveDraft(state), [state]);
  useEffect(() => onFellBack?.(Boolean(state.fellBack)), [state.fellBack]); // eslint-disable-line react-hooks/exhaustive-deps

  async function send(req: TurnRequest) {
    setNotice(null);
    const s = stateRef.current;
    dispatch({ type: "UTTERANCE_SENT", request: req });
    try {
      const reply = await sendTurn(pack.code, workerId, req, s.visit, s.expecting);
      dispatch({ type: "SERVER_REPLY", reply });
      void playUrl(reply.next.audio_url);
    } catch (e) {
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
        if (item?.state === "SYNC_FAILED") {
          dispatch({ type: "FAILED", error: { kind: "server", message: `${t("sync_failed")}: ${item.error ?? ""}` } });
          return;
        }
        dispatch({ type: "SAVED", visit });
        clearDraft();
        onSaved(visit);
        void playUrl(null);
      })
      .catch(() => dispatch({ type: "FAILED", error: { kind: "network", message: t("network_retry") } }));
  }, [state.phase]); // eslint-disable-line react-hooks/exhaustive-deps

  const busy = state.phase === "processing" || state.phase === "saving";
  // live speech only where the speech service actually supports this language (e.g. not English for IndicConformer)
  const liveMic = caps.stt.live && (caps.stt.languages ?? []).includes(pack.code) && !micError;
  const kind: TurnRequest["kind"] = state.visit ? "turn" : "start";
  const replyKey = !state.visit ? "start" : state.next?.kind ?? "start";
  const clips = (scenario?.replies[replyKey] ?? [])
    .map((id) => scenario!.steps.find((s) => s.id === id))
    .filter((s): s is ScenarioStep => Boolean(s));

  async function pickClip(step: ScenarioStep) {
    let stop = () => {};
    await playUrl(step.audio_url, (el) => { stop = trackElementLevel(el, setLevel); });
    stop();
    void send({ kind, clip_id: step.id, source: "scripted" });
  }

  async function toggleMic() {
    if (mic === "listening" && recording.current) {
      setMic("processing");
      const samples = await recording.current.stop();
      recording.current = null;
      const usable = isUsable(samples, TARGET_RATE);
      if (!usable.ok) { setMic("idle"); setNotice(t("too_short")); return; }
      try {
        const text = await transcribe(pack.code, encodeWav(samples));
        setMic("idle");
        if (!text.trim()) { setNotice(t("too_short")); return; }
        void send({ kind, transcript: text, source: "live" });
      } catch {
        setMic("idle");
        setNotice(t("network_retry"));
      }
      return;
    }
    try {
      setNotice(null);
      recording.current = await startRecording(setLevel, () => void toggleMic());
      setMic("listening");
    } catch (e) {
      if (e instanceof MicUnavailable) { setMicError(true); setNotice(t("mic_unavailable")); }
    }
  }

  const prompt =
    notice ? notice
    : state.phase === "idle" ? t("press_to_speak")
    : state.phase === "listening" ? t("press_to_speak")
    : state.phase === "processing" ? t("processing")
    : state.phase === "saved" ? t("saved")
    : state.phase === "error" ? state.error?.message ?? t("network_retry")
    : state.next?.text ?? "";

  if (state.phase === "idle") {
    return (
      <section className="visit-flow is-idle">
        <p className="prompt" aria-live="polite">{prompt}</p>
        <BoloButton state="idle" level={level} label={t("start_visit")} testId="start-visit" onPress={() => dispatch({ type: "START" })} />
      </section>
    );
  }

  return (
    <section className={`visit-flow phase-${state.phase}`} data-phase={state.phase}>
      <p className="prompt" aria-live="polite" data-testid="prompt">{prompt}</p>
      {state.phase === "saved" && (
        <div className="saved" data-testid="saved">
          <div className="saved-stamp" role="img" aria-label={t("visit_saved_title")}>{t("visit_saved_title")}</div>
          <button className="another" onClick={() => dispatch({ type: "RESET" })}>{t("another_visit")}</button>
        </div>
      )}

      {state.phase === "error" && state.lastRequest && state.error?.kind !== "input" && (
        <button className="retry" onClick={() => { dispatch({ type: "RETRY" }); void send(state.lastRequest!); }}>{t("retry")}</button>
      )}

      {state.phase === "picker" && state.next && (
        <FallbackPicker next={state.next}
          onValue={(v) => send({ kind: "turn", picker_value: v, source: "picker" })}
          onDontKnow={() => send({ kind: "turn", dont_know: true, source: "picker" })}
          onYesNo={(label) => send({ kind: "turn", transcript: label, source: "picker" })} />
      )}

      {!["saved", "saving", "picker"].includes(state.phase) && (
        <div className="reply-area">
          {liveMic ? (
            <BoloButton state={busy ? "processing" : mic} level={level} testId="mic"
              label={mic === "listening" ? t("stop") : t("speak")} onPress={() => void toggleMic()} />
          ) : (
            <ClipPicker clips={clips} disabled={busy} onPick={pickClip} />
          )}
          <TypeInstead disabled={busy} onSend={(text) => send({ kind, transcript: text, source: "typed" })} />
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
                {line.source && <span className="line-source">{t(line.source === "scripted" ? "scripted_tag" : line.source === "typed" ? "typed_tag" : line.source, line.source)}</span>}
              </li>
            ))}
          </ol>
        </details>
      )}

    </section>
  );
}
