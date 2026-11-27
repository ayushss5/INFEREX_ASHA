import { useEffect, useReducer, useRef } from "react";
import { NetworkError, ServerError, putVisit, sendTurn } from "../lib/api";
import { type ConvState, type TurnRequest, initialState, reduce } from "../lib/conversation";
import { clearDraft, saveDraft } from "../lib/lang";
import type { Capabilities, Scenario, ScenarioStep, Visit } from "../lib/types";
import { playUrl } from "../shared/audio";
import { useI18n } from "../shared/i18n";
import { ClipPicker } from "./ClipPicker";
import { FallbackPicker } from "./FallbackPicker";
import { Register } from "./Register";
import { TypeInstead } from "./TypeInstead";

export function VisitFlow({ caps, scenario, workerId, draft, onSaved }: {
  caps: Capabilities; scenario: Scenario | null; workerId: string; draft: ConvState | null; onSaved: (v: Visit) => void;
}) {
  const { t, pack } = useI18n();
  const [state, dispatch] = useReducer(reduce, draft ?? initialState(pack.code));
  const stateRef = useRef(state);
  stateRef.current = state;

  useEffect(() => saveDraft(state), [state]);

  async function send(req: TurnRequest) {
    const s = stateRef.current;
    dispatch({ type: "UTTERANCE_SENT", request: req });
    try {
      const reply = await sendTurn(pack.code, workerId, req, s.visit, s.expecting);
      dispatch({ type: "SERVER_REPLY", reply });
      void playUrl(reply.next.audio_url);
    } catch (e) {
      const kind = e instanceof NetworkError ? "network" : e instanceof ServerError && e.status === 422 ? "input" : "server";
      dispatch({ type: "FAILED", error: { kind, message: kind === "input" ? t("too_short") : t("network_retry") } });
    }
  }

  useEffect(() => {
    if (state.phase !== "saving" || !state.visit) return;
    const visit = { ...state.visit, confirmed_at: state.visit.confirmed_at ?? new Date().toISOString() };
    putVisit(visit)
      .then((r) => { dispatch({ type: "SAVED", visit: r.visit }); clearDraft(); onSaved(r.visit); void playUrl(null); })
      .catch(() => dispatch({ type: "FAILED", error: { kind: "network", message: t("network_retry") } }));
  }, [state.phase]); // eslint-disable-line react-hooks/exhaustive-deps

  const busy = state.phase === "processing" || state.phase === "saving";
  const kind: TurnRequest["kind"] = state.visit ? "turn" : "start";
  const replyKey = !state.visit ? "start" : state.next?.kind ?? "start";
  const clips = (scenario?.replies[replyKey] ?? [])
    .map((id) => scenario!.steps.find((s) => s.id === id))
    .filter((s): s is ScenarioStep => Boolean(s));

  async function pickClip(step: ScenarioStep) {
    await playUrl(step.audio_url);
    void send({ kind, clip_id: step.id, source: "scripted" });
  }

  const prompt =
    state.phase === "idle" ? t("press_to_speak")
    : state.phase === "listening" ? t("press_to_speak")
    : state.phase === "processing" ? t("processing")
    : state.phase === "saved" ? t("saved")
    : state.phase === "error" ? state.error?.message ?? t("network_retry")
    : state.next?.text ?? "";

  if (state.phase === "idle") {
    return (
      <section className="visit-flow is-idle">
        <p className="prompt" aria-live="polite">{prompt}</p>
        <button className="bolo-start" onClick={() => dispatch({ type: "START" })} data-testid="start-visit">
          <span className="bolo-start-label">{t("start_visit")}</span>
        </button>
      </section>
    );
  }

  return (
    <section className={`visit-flow phase-${state.phase}`} data-phase={state.phase}>
      <p className="prompt" aria-live="polite" data-testid="prompt">{prompt}</p>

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
          {!caps.stt.live && <ClipPicker clips={clips} disabled={busy} onPick={pickClip} />}
          <TypeInstead disabled={busy} onSend={(text) => send({ kind, transcript: text, source: "typed" })} />
        </div>
      )}

      {state.visit && <Register visit={state.visit} activePath={state.next?.path} />}

      {state.lines.length > 0 && (
        <details className="transcript" open>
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

      {state.phase === "saved" && (
        <div className="saved" data-testid="saved">
          <div className="saved-stamp" role="img" aria-label={t("visit_saved_title")}>{t("visit_saved_title")}</div>
          <button className="another" onClick={() => dispatch({ type: "RESET" })}>{t("another_visit")}</button>
        </div>
      )}
    </section>
  );
}
