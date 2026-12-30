import { describe, expect, it } from "vitest";
import type { Attempt, RouteInfo } from "../src/api";
import { forecast, onPath, progress, reached } from "../src/forecast";

const route = (id: string, over: Partial<RouteInfo> = {}): RouteInfo => ({
  id,
  label: id,
  origin: "captions",
  reads_captions: true,
  needs_key: null,
  unavailable: null,
  paused_until: null,
  ...over,
});
const attempt = (id: string, status: Attempt["status"], code = ""): Attempt => ({
  route: id,
  label: id,
  status,
  code,
  detail: "",
  ms: 5,
});
const doing = (stops: { doing: string }[]) => stops.map((s) => s.doing);

describe("the path the next video will take", () => {
  const routes = [route("a", { paused_until: 1090 }), route("b", { unavailable: "no API key" }), route("c"), route("d")];

  it("passes over routes that are resting or lack a key", () => {
    const stops = forecast(routes, new Set(), 1000);
    expect(doing(stops)).toEqual(["resting", "nokey", "next", "ready"]);
    expect(stops[0].minutes).toBe(2);
  });
  it("moves on when a route is switched off", () => {
    expect(doing(forecast(routes, new Set(["c"]), 1000))).toEqual(["resting", "nokey", "off", "next"]);
  });
  it("uses a route again once its rest is over", () => {
    expect(doing(forecast(routes, new Set(), 1090))[0]).toBe("next");
  });
});

describe("the path a video has taken", () => {
  const routes = [route("a"), route("b"), route("c")];

  it("follows the order the server really used", () => {
    const stops = progress(routes, [attempt("b", "failed", "BLOCKED"), attempt("a", "running")], true);
    expect(stops.map((s) => s.id)).toEqual(["b", "a", "c"]);
    expect(doing(stops)).toEqual(["failed", "running", "waiting"]);
    expect(reached(stops)).toBe(1);
  });
  it("calls the rest not needed once it is over", () => {
    expect(doing(progress(routes, [attempt("a", "ok")], false))).toEqual(["ok", "unused", "unused"]);
  });
  it("tells routes that lack a key from those that were skipped", () => {
    const locked = [route("a"), route("b", { unavailable: "no API key" }), route("c", { unavailable: "no API key" })];
    const tried = [attempt("a", "skipped", "COOLING"), attempt("b", "skipped", "NO_KEY")];
    expect(doing(progress(locked, tried, true))).toEqual(["skipped", "nokey", "nokey"]);
    const silent = [attempt("a", "skipped", "NO_CAPTIONS"), attempt("b", "skipped", "NO_CAPTIONS")];
    expect(doing(progress(locked, silent, true))).toEqual(["skipped", "nokey", "nokey"]);
  });
  it("arcs over routes that were skipped", () => {
    expect(onPath("skipped")).toBe(false);
    expect(onPath("failed")).toBe(true);
  });
});
