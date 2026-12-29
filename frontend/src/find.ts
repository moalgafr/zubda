/** Finding words in Arabic and English text the way a reader would, not byte for byte. */

/** Vowel marks and the stretching character may sit between any two letters. */
const MARKS = "[\\u0610-\\u061A\\u064B-\\u065F\\u0670\\u0640]*";
/** Letters that writers use interchangeably. */
const ALIKE = ["اأإآٱ", "هة", "يىئ", "وؤ"];

const letter = (ch: string) => {
  const group = ALIKE.find((g) => g.includes(ch));
  return (group ? `[${group}]` : ch.replace(/[\\^$.*+?()[\]{}|/]/g, "\\$&")) + MARKS;
};
const bare = (s: string) => s.normalize("NFC").replace(new RegExp(MARKS, "g"), "");

/** Matches what was typed into the search field, or null if it is too short to be useful. */
export function searched(query: string): RegExp | null {
  const words = bare(query).trim().split(/\s+/);
  if (words.join("").length < 2) return null;
  return new RegExp(words.map((x) => [...x].map(letter).join("")).join("\\s+"), "giu");
}

/** Matches a quotation, whatever punctuation the transcript has between its words. */
export function quoted(quote: string): RegExp | null {
  const words = bare(quote).match(/[\p{L}\p{N}']+/gu);
  if (!words) return null;
  return new RegExp(words.map((x) => [...x].map(letter).join("")).join("[^\\p{L}\\p{N}]+"), "iu");
}

/** Cuts text at its matches: [plain, match, plain, match, ... plain]. */
export function split(text: string, pattern: RegExp | null): string[] {
  if (!pattern) return [text];
  const all = pattern.global ? pattern : new RegExp(pattern.source, `${pattern.flags}g`);
  const out: string[] = [];
  let end = 0;
  for (const m of text.matchAll(all)) {
    if (!m[0]) break;
    out.push(text.slice(end, m.index), m[0]);
    end = m.index + m[0].length;
  }
  out.push(text.slice(end));
  return out;
}
