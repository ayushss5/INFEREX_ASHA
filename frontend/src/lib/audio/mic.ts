// What stands between the worker and a working microphone, in terms she can act on.
export type MicProblem =
  | "insecure"     // not https / localhost: browsers refuse the microphone
  | "unsupported"  // this browser cannot capture or process audio
  | "policy"       // this window (e.g. an editor's built-in browser, an iframe) is not allowed to use the microphone
  | "denied"       // the worker or the system refused permission
  | "no_device"    // no microphone connected
  | "busy"         // another app holds the microphone, or the device failed to start
  | "failed";      // anything else

type PolicyDoc = { allowsFeature?: (feature: string) => boolean };

/** False if the page's permissions policy forbids the microphone (getUserMedia would fail without asking). */
export function micAllowedByPolicy(): boolean {
  if (typeof document === "undefined") return true;
  const d = document as unknown as { permissionsPolicy?: PolicyDoc; featurePolicy?: PolicyDoc };
  const policy = d.permissionsPolicy ?? d.featurePolicy;
  try {
    return policy?.allowsFeature ? policy.allowsFeature("microphone") : true;
  } catch {
    return true;
  }
}

/** Problems that are known before asking for the microphone (no permission prompt is shown). */
export function micPrecheck(): MicProblem | null {
  if (typeof window !== "undefined" && window.isSecureContext === false) return "insecure";
  if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) return "unsupported";
  if (typeof AudioContext === "undefined"
      || (typeof AudioWorkletNode === "undefined" && typeof MediaRecorder === "undefined")) return "unsupported";
  if (!micAllowedByPolicy()) return "policy";
  return null;
}

export function classifyMicError(e: unknown): MicProblem {
  const name = e instanceof DOMException || e instanceof Error ? e.name : "";
  switch (name) {
    case "NotAllowedError":
    case "PermissionDeniedError":
    case "SecurityError":
      return micAllowedByPolicy() ? "denied" : "policy";
    case "NotFoundError":
    case "DevicesNotFoundError":
    case "OverconstrainedError":
      return "no_device";
    case "NotReadableError":
    case "TrackStartError":
    case "AbortError":
      return "busy";
    case "NotSupportedError":
      return "unsupported";
    default:
      return "failed";
  }
}

export interface MicStatus { ok: boolean; problem: MicProblem | null; permission: PermissionState | "unknown" }

/** The microphone's state without prompting: for the service panel. */
export async function probeMic(): Promise<MicStatus> {
  const pre = micPrecheck();
  if (pre) return { ok: false, problem: pre, permission: "unknown" };
  let permission: MicStatus["permission"] = "unknown";
  try {
    permission = (await navigator.permissions.query({ name: "microphone" as PermissionName })).state;
  } catch { /* Firefox and older Safari cannot query the microphone permission */ }
  if (permission === "denied") return { ok: false, problem: "denied", permission };
  try {
    const inputs = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "audioinput");
    if (inputs.length === 0 && permission === "granted") return { ok: false, problem: "no_device", permission };
  } catch { /* enumeration can be refused before permission; asking will tell */ }
  return { ok: true, problem: null, permission };
}
