/**
 * Text-to-speech utilities for the AI chat panel.
 *
 * Ported from scitex-cloud's speech.ts.
 * Decoupled from Django API URLs — uses TtsAdapter callback instead.
 */

import { speakOnDevice } from "../../utils/device-speech";

/** Explicit host adapter for a text-to-speech backend. */
export interface TtsAdapter {
  speak(text: string): Promise<HTMLAudioElement | null>;
}

/** Clean markdown/code from text before speaking. */
export function cleanForSpeech(text: string): string {
  return text
    .replace(/```[\s\S]*?```/g, " code block. ")
    .replace(/`[^`]+`/g, "")
    .replace(/\*\*?([^*]+)\*\*?/g, "$1")
    .replace(/#+\s*/g, "")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/https?:\/\/\S+/g, " link ")
    .replace(/\s+/g, " ")
    .trim();
}

/**
 * Speak text using the supplied adapter or an on-device browser voice.
 */
export async function speakText(
  text: string,
  ttsAdapter?: TtsAdapter,
): Promise<HTMLAudioElement | null> {
  const clean = cleanForSpeech(text);
  if (!clean) return null;

  if (ttsAdapter) {
    try {
      return await ttsAdapter.speak(clean);
    } catch {
      // Fall through to on-device speech.
    }
  }

  speakOnDevice(clean, true);
  return null;
}
