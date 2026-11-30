import { useEffect, useState } from "react";

function findLocalVoice(lang: string): SpeechSynthesisVoice | undefined {
  if (typeof window === "undefined" || !window.speechSynthesis || !window.SpeechSynthesisUtterance) return;
  const voices = window.speechSynthesis.getVoices().filter((voice) =>
    voice.localService && voice.lang.toLowerCase().split(/[-_]/)[0] === lang);
  return voices.find((voice) => voice.lang.toLowerCase().replace("_", "-") === `${lang}-in`) ?? voices[0];
}

export function useLocalVoice(lang: string) {
  const [voice, setVoice] = useState(() => findLocalVoice(lang));
  useEffect(() => {
    const engine = window.speechSynthesis;
    if (!engine) return;
    const refresh = () => setVoice(findLocalVoice(lang));
    refresh();
    engine.addEventListener("voiceschanged", refresh);
    return () => engine.removeEventListener("voiceschanged", refresh);
  }, [lang]);
  return voice?.lang.toLowerCase().split(/[-_]/)[0] === lang ? voice : undefined;
}
