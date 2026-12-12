import { afterEach, expect, it, vi } from "vitest";
import { speakText } from "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/shell/chat/_speech";
import { createDefaultOscHandlers } from "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/shell/terminal/_OscHandler";
import type { TerminalInstance } from "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/shell/terminal/types";

class Utterance {
  voice?: SpeechSynthesisVoice;
  lang?: string;
  constructor(readonly text: string) {}
}

const english = { lang: "en-US", localService: true };
const japanese = { lang: "ja-JP", localService: true };
const remoteJapanese = { lang: "ja-JP", localService: false };

function mockSpeech(voices: object[]) {
  const speak = vi.fn();
  const cancel = vi.fn();
  vi.stubGlobal("SpeechSynthesisUtterance", Utterance);
  vi.stubGlobal("speechSynthesis", { getVoices: () => voices, speak, cancel });
  return { speak, cancel };
}

function terminalSpeech() {
  createDefaultOscHandlers({} as TerminalInstance)[0].handler(btoa("Example"));
}

afterEach(() => {
  vi.unstubAllGlobals();
  document.documentElement.removeAttribute("lang");
});

it("keeps chat and terminal silent if the browser exposes only remote voices", async () => {
  const { speak } = mockSpeech([remoteJapanese]);
  await speakText("Example");
  terminalSpeech();
  expect(speak).not.toHaveBeenCalled();
});

it("chooses the matching local voice for chat and terminal", async () => {
  document.documentElement.lang = "ja";
  const { speak, cancel } = mockSpeech([remoteJapanese, english, japanese]);
  await speakText("**Example**");
  terminalSpeech();
  expect(speak).toHaveBeenCalledTimes(2);
  for (const [utterance] of speak.mock.calls) {
    expect(utterance).toMatchObject({ text: "Example", voice: japanese, lang: "ja-JP" });
  }
  expect(cancel).toHaveBeenCalledOnce();
});

it("keeps an explicit host adapter and uses local voice when it fails", async () => {
  const { speak } = mockSpeech([remoteJapanese, english]);
  const adapter = { speak: vi.fn().mockResolvedValueOnce(null).mockRejectedValueOnce(new Error()) };

  await speakText("**Example**", adapter);
  expect(adapter.speak).toHaveBeenCalledWith("Example");
  expect(speak).not.toHaveBeenCalled();
  await speakText("Example", adapter);
  expect(speak).toHaveBeenCalledWith(expect.objectContaining({ voice: english }));
});
