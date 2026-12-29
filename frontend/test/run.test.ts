import { describe, expect, it } from "vitest";
import type { Attempt, Passage, Result } from "../src/api";
import { type Event, IDLE, reduce } from "../src/run";

const play = (...events: Event[]) => events.reduce(reduce, IDLE);
const attempt = (route: string, status: Attempt["status"]): Event => ({
  event: "attempt",
  data: { route, label: route, status, code: "", detail: "", ms: 0 },
});
const begin: Event = { event: "begin", data: { url: "x", lang: "ar" } };
const cue = (start: number, text: string) => ({ start, end: start + 1, text });
const passage = (i: number): Passage => ({ i, start: i, end: i + 1, text: `line ${i}`, translation: null });

describe("following a run", () => {
  it("replaces a running attempt with its outcome", () => {
    const s = play(begin, attempt("a", "running"), attempt("a", "failed"), attempt("b", "running"));
    expect(s.attempts.map((a) => [a.route, a.status])).toEqual([
      ["a", "failed"],
      ["b", "running"],
    ]);
  });
  it("orders recognised text by time, whichever part finished first", () => {
    const s = play(
      begin,
      attempt("a", "running"),
      { event: "partial", data: { cues: [cue(9, "later")] } },
      { event: "partial", data: { cues: [cue(1, "sooner")] } },
    );
    expect(s.heard.map((c) => c.text)).toEqual(["sooner", "later"]);
  });
  it("drops what a failed route had heard when the next one starts", () => {
    const s = play(begin, { event: "partial", data: { cues: [cue(1, "half")] } }, attempt("b", "running"));
    expect(s.heard).toEqual([]);
  });
  it("fills in translations as they arrive", () => {
    const meta = { lang: "en", origin: "captions", route: "a", detail: "", auto: false, flags: [], timing: "cue" } as const;
    const s = play(
      begin,
      { event: "transcript", data: { ...meta, flags: [], passages: [passage(0), passage(1)] } },
      { event: "lines", data: { lines: { 1: "سطر" } } },
    );
    expect(s.passages.map((p) => p.translation)).toEqual([null, "سطر"]);
  });
  it("shows a failure, but treats stopping as starting over", () => {
    const words = { en: "", ar: "" };
    const failed = (code: string): Event => ({ event: "failed", data: { code, detail: "", title: words, help: words } });
    expect(play(begin, failed("VIDEO_PRIVATE")).phase).toBe("failed");
    expect(play(begin, failed("CANCELLED"))).toBe(IDLE);
  });
  it("ends with exactly what the server saved", () => {
    const result = {
      video: { id: "v", title: "", channel: "", duration: 9, spoken: "en" },
      transcript: { lang: "en" },
      passages: [passage(0)],
      run: { attempts: [] },
    } as unknown as Result;
    const s = play(begin, { event: "partial", data: { cues: [cue(1, "x")] } }, { event: "result", data: result });
    expect([s.phase, s.heard, s.passages, s.result]).toEqual(["done", [], result.passages, result]);
  });
});
