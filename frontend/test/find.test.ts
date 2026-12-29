import { describe, expect, it } from "vitest";
import { quoted, searched, split } from "../src/find";

const matches = (query: string, text: string) => split(text, searched(query)).filter((_, i) => i % 2);

describe("searching a transcript", () => {
  it("ignores case, and finds every match", () => {
    expect(matches("monkey", "A Monkey met a monkey.")).toEqual(["Monkey", "monkey"]);
  });
  it("treats the letters Arabic writers swap as equal", () => {
    expect(matches("انا", "قال أنا هنا")).toEqual(["أنا"]);
    expect(matches("مدرسه", "في المدرسة")).toEqual(["مدرسة"]);
  });
  it("looks through vowel marks, typed or written", () => {
    expect(matches("كتب", "كَتَبَ الدرس")).toEqual(["كَتَبَ"]);
    expect(matches("كَتَبَ", "كتب الدرس")).toEqual(["كتب"]);
  });
  it("takes punctuation literally", () => {
    expect(matches("a.b", "a.b axb")).toEqual(["a.b"]);
  });
  it("waits for a second letter", () => {
    expect(searched(" a ")).toBeNull();
  });
});

describe("finding a quotation", () => {
  it("allows for punctuation the quote left out", () => {
    expect(split("Well, it works -- really!", quoted("it works really"))).toEqual(["Well, ", "it works -- really", "!"]);
  });
  it("gives up on a quote without words", () => {
    expect(quoted("...")).toBeNull();
  });
});
