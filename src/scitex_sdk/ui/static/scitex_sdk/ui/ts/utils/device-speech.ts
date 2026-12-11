/** Play speech with a voice that the browser identifies as on-device. */
export function speakOnDevice(text: string, replace = false): void {
  if (!text.trim() || typeof window.speechSynthesis === "undefined") return;

  const synthesis = window.speechSynthesis;
  const language = document.documentElement.lang.toLowerCase().split("-")[0];
  const voices = synthesis.getVoices().filter((voice) => voice.localService === true);
  const voice = voices.find((candidate) => candidate.lang.toLowerCase().split("-")[0] === language)
    ?? voices[0];
  if (!voice) return;

  const utterance = new SpeechSynthesisUtterance(text);
  utterance.voice = voice;
  utterance.lang = voice.lang;
  if (replace) synthesis.cancel();
  synthesis.speak(utterance);
}
