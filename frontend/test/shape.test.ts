import { describe, expect, it } from "vitest";
import { bandLayout, heardColumns, heroLayout, LETTERS, teeth, ticks } from "../src/stroke/shape";

const cue = (start: number, end: number, words: number) => ({ start, end, text: Array(words).fill("w").join(" ") });

describe("speech along the stroke", () => {
  it("is flat where nobody speaks and highest where speech is fastest", () => {
    const t = teeth([cue(0, 10, 10), cue(10, 20, 40), cue(30, 40, 20)], 40, 4);
    expect(t[2]).toBe(0);
    expect(Math.max(...t)).toBe(t[1]);
    expect(t[3]).toBeGreaterThan(t[0]);
  });
  it("stays flat for a silent video", () => {
    expect([...teeth([], 300, 5)]).toEqual([0, 0, 0, 0, 0]);
  });
  it("counts a short pause as heard, and a long gap as not heard yet", () => {
    const cues = [cue(0, 10, 5), cue(20, 30, 5), cue(80, 90, 5)];
    expect([...heardColumns(cues, 100, 10)]).toEqual([1, 1, 1, 0, 0, 0, 0, 0, 1, 0]);
  });
});

describe("layout", () => {
  it("fills the width exactly, on any screen", () => {
    for (const width of [320, 375, 768, 1290]) {
      const { pitch, columns, letters } = bandLayout(width);
      expect((columns + letters * LETTERS) * pitch).toBeCloseTo(width);
    }
  });
  it("grows the word to the full width when stretched", () => {
    const at = (stretch: number) => heroLayout(1200, stretch, false).columns;
    expect(at(0)).toBeLessThan(at(0.5));
    expect(at(0.5)).toBeLessThan(at(1));
  });
  it("ends exactly at the edge of the page when stretched all the way", () => {
    for (const width of [320, 390, 768, 1257, 1288]) {
      for (const rtl of [false, true]) {
        const { pitch, columns, offset } = heroLayout(width, 1, rtl);
        expect(offset).toBeCloseTo(0);
        expect((LETTERS + columns) * pitch).toBeCloseTo(width);
      }
    }
  });
  it("starts from the right in Arabic", () => {
    expect(heroLayout(1200, 0, false).offset).toBe(0);
    expect(heroLayout(1200, 0, true).offset).toBeGreaterThan(0);
  });
  it("labels round times with room to read them", () => {
    expect(ticks(755, 1000)).toEqual([120, 240, 360, 480, 600]);
    expect(ticks(4520, 340)).toEqual([1800, 3600]);
    expect(ticks(19, 1000)).toEqual([]);
  });
});
