/**
 * زبدة, drawn in dots.
 *
 * Arabic stretches a word by lengthening the stroke between two letters, the kashida. Here
 * that stroke is the video's timeline: speech rises from it like the teeth of letters, and
 * key points hang below it like the dots (nuqta) that tell letters apart.
 */

import type { Cue } from "../api";

export const ROWS = 13.2;
/** First of the two rows that form the stroke. */
export const BASE = 8;
export const MAX_TEETH = 6;
export const NUQTA = 1.4;
/** Row on which the nuqta of ب sits, and every key point with it. */
export const DOT_ROW = 11.6;

const rows = (...lines: string[]) =>
  lines.flatMap((line, r) => [...line].flatMap((ch, c) => (ch === "#" ? [[c, r + 4] as const] : [])));

/** ـدة : what the stroke leads to, at its left end. */
export const LEFT = {
  width: 14,
  dots: rows(
    "..##....#####.",
    ".####...######",
    "##..##......##",
    "##..##......##",
    "######..######",
    ".####...######",
  ),
  nuqtas: [
    [1, 1.7],
    [4, 1.7],
  ] as const,
};

/** زبـ : where the stroke comes from, at its right end. */
export const RIGHT = {
  width: 11,
  dots: rows(
    "..##.....##",
    "..##.....##",
    "..##.....##",
    "..##.....##",
    "####.....##",
    "####.....##",
    ".........##",
    "......####.",
    "......###..",
  ),
  nuqtas: [
    [2.5, DOT_ROW],
    [9.5, 1.7],
  ] as const,
};

export const LETTERS = LEFT.width + RIGHT.width;
/** The least the word can be stretched, in dots. */
export const SHORTEST = 18;

export interface Layout {
  /** Distance between dots, in pixels. */
  pitch: number;
  /** Where the word begins. */
  offset: number;
  /** 1 with the letters at both ends, 0 on narrow screens where the timeline needs the room. */
  letters: number;
  /** Length of the stroke, in dots. */
  columns: number;
}

export function heroLayout(width: number, stretch: number, rtl: boolean): Layout {
  // A whole number of dots across, so that the stretched word ends exactly at the edge.
  const across = Math.max(LETTERS + SHORTEST, Math.ceil(width / 18));
  const pitch = width / across;
  const columns = Math.round(SHORTEST + (across - LETTERS - SHORTEST) * stretch);
  return { pitch, letters: 1, columns, offset: rtl ? width - (LETTERS + columns) * pitch : 0 };
}

export function bandLayout(width: number): Layout {
  const letters = width >= 720 ? 1 : 0;
  const pitch = width >= 720 ? 8 : 5;
  const across = Math.round(width / pitch);
  return { pitch: width / across, letters, columns: across - letters * LETTERS, offset: 0 };
}

export const heightOf = (pitch: number) => ROWS * pitch;

/**
 * How high speech rises above each column of the stroke. More words per second stand taller;
 * the curve favours the differences between passages over the exact rate.
 */
export function teeth(cues: Cue[], duration: number, columns: number): Float32Array {
  const out = new Float32Array(columns);
  if (!duration || !columns) return out;
  const step = duration / columns;
  for (const cue of cues) {
    const words = cue.text.split(/\s+/).filter(Boolean).length;
    const length = Math.max(cue.end - cue.start, 0.2);
    const last = Math.min(columns - 1, Math.floor((cue.start + length - 1e-6) / step));
    for (let c = Math.max(0, Math.floor(cue.start / step)); c <= last; c++) {
      const shared = Math.min(cue.start + length, (c + 1) * step) - Math.max(cue.start, c * step);
      out[c] += (words * shared) / length / step;
    }
  }
  const spoken = [...out].filter((r) => r > 0).sort((a, b) => a - b);
  // The fastest passages set the scale, but a video of slow speech should still look slow.
  const top = Math.max(spoken[Math.floor(spoken.length * 0.95)] ?? 0, 1.5);
  return out.map((r) => MAX_TEETH * Math.min(1, r / top) ** 1.6);
}

/** Which columns have been listened to. Short pauses between cues count as heard. */
export function heardColumns(cues: Cue[], duration: number, columns: number): Uint8Array {
  const out = new Uint8Array(columns);
  let end = Number.NEGATIVE_INFINITY;
  for (const cue of cues) {
    const from = cue.start - end < 30 ? end : cue.start;
    const a = Math.max(0, Math.floor((from / duration) * columns));
    out.fill(1, a, Math.ceil((cue.end / duration) * columns));
    end = Math.max(end, cue.end);
  }
  return out;
}

/** Round times to label along the stroke, far enough apart to read. */
export function ticks(duration: number, width: number): number[] {
  const steps = [15, 30, 60, 120, 300, 600, 900, 1800, 3600];
  const step = steps.find((s) => (s / duration) * width >= 96) ?? 7200;
  const out: number[] = [];
  for (let t = step; t < duration - step * 0.35; t += step) out.push(t);
  return out;
}
