import { describe, expect, it } from "vitest";
import { clock, direction, format, modelName, note } from "../src/words";

describe("wording", () => {
  it("writes positions like a video player", () => {
    expect([5, 755, 4520.9].map(clock)).toEqual(["0:05", "12:35", "1:15:20"]);
  });
  it("writes durations in the largest useful units", () => {
    const { span } = format("en");
    expect([9, 3_240, 59_949, 59_999, 339_200, 4_500_000].map(span)).toEqual([
      "9 ms",
      "3.2 s",
      "59.9 s",
      "1 min 0 s",
      "5 min 39 s",
      "1 h 15 min",
    ]);
  });
  it("keeps small sums apart", () => {
    const { usd } = format("ar");
    expect([0, 0.0004, 0.0567, 1.5, 860.6, 12_345].map(usd)).toEqual(["$0", "$0.0004", "$0.057", "$1.50", "$861", "$12,345"]);
  });
  it("translates the server's progress notes", () => {
    expect(note("Fetching the audio", "ar")).toBe("جلب الصوت");
    expect(note("about 3 min left", "ar")).toBe("بقي نحو 3 د");
    expect(note("Translated 4 of 9 passages", "ar")).toBe("4 من 9");
    expect(note("Fetching the audio", "en")).toBe("Fetching the audio");
  });
  it("leaves no English in an Arabic note", () => {
    const notes = [
      "Asking YouTube about the video",
      "Another run is getting the words of this video",
      "Waiting for another video to finish",
      "Finding where people speak",
      "Loading the speech model",
      "Loading Whisper",
      "Downloading the translation model once (485 MB)",
      "Identifying the language",
      "Continuing where it stopped",
      "Recognised 1 of 3 parts",
      "Listened to 2 of 5 parts",
      "Summarising part 2 of 4",
      "Translated 4 of 9 passages",
      "Choosing the most central sentences",
      "Adding points from the transcript itself",
      "Translating the summary",
    ];
    for (const text of notes) expect(note(text, "ar"), text).toMatch(/^[^A-Za-z]+$/);
    expect(note("Sending 3 parts to Groq Whisper", "ar")).toBe("إرسال 3 أجزاء إلى Groq Whisper");
    expect(note("Gemini is listening to the video", "ar")).toBe("يستمع Gemini إلى الفيديو");
  });
  it("shows nothing rather than a phrase it cannot translate", () => {
    expect(note("Something new", "ar")).toBe("");
  });
  it("names models the way their makers do", () => {
    const ids = ["claude-opus-5-6", "gemini-3.5-flash-lite", "Qwen3-4B-Instruct-2507", "OPUS-MT", "openai/gpt-oss-120b"];
    expect(ids.map(modelName)).toEqual([
      "Claude Opus 5.6",
      "Gemini 3.5 Flash Lite",
      "Qwen3 4B",
      "OPUS-MT",
      "openai/gpt-oss-120b",
    ]);
  });
  it("knows which languages run right to left", () => {
    expect(["ar", "ur", "en", "fr", "arz"].map(direction)).toEqual(["rtl", "rtl", "ltr", "ltr", "ltr"]);
  });
});
