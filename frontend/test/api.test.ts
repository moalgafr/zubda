import { describe, expect, it } from "vitest";
import { videoId } from "../src/api";

const ID = "Dgj9fQYbCZY";

describe("reading a YouTube link", () => {
  it.each([
    ID,
    `https://www.youtube.com/watch?v=${ID}&t=42s`,
    `https://youtu.be/${ID}?si=abc`,
    `youtube.com/shorts/${ID}`,
    `https://m.youtube.com/live/${ID}`,
    `  https://www.youtube.com/watch?list=PL123&v=${ID}  `,
  ])("finds the video in %s", (link) => {
    expect(videoId(link)).toBe(ID);
  });
  it.each(["", "hello", "https://vimeo.com/1234", "https://youtube.com/playlist?list=PL1", `https://evil.com/watch?v=${ID}`])(
    "refuses %s",
    (link) => {
      expect(videoId(link)).toBeNull();
    },
  );
});
