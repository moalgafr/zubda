/** What each transcript route is doing, or would do for the next video. */

import type { Attempt, RouteInfo } from "./api";

export type Doing =
  | "off"
  | "nokey"
  | "resting"
  | "ready"
  | "next"
  | "running"
  | "ok"
  | "held"
  | "failed"
  | "skipped"
  | "waiting"
  | "unused";

export interface Stop {
  id: string;
  doing: Doing;
  /** Why it was skipped or failed. */
  code: string;
  detail: string;
  ms: number;
  /** Minutes until a resting route is tried again. */
  minutes: number;
}

const blank = { code: "", detail: "", ms: 0, minutes: 0 };

/** The path the next video will take, given what is off, lacks a key or is resting. */
export function forecast(routes: RouteInfo[], off: ReadonlySet<string>, now: number): Stop[] {
  let found = false;
  return routes.map((r) => {
    const minutes = r.paused_until ? Math.ceil((r.paused_until - now) / 60) : 0;
    let doing: Doing = "ready";
    if (off.has(r.id)) doing = "off";
    else if (r.unavailable) doing = "nokey";
    else if (minutes > 0) doing = "resting";
    else if (!found) {
      doing = "next";
      found = true;
    }
    return { ...blank, id: r.id, doing, minutes };
  });
}

/** The path a video has taken so far, in the order it took it. Arabic has its own order. */
export function progress(routes: RouteInfo[], attempts: Attempt[], running: boolean): Stop[] {
  // Whatever else kept a route out, without its key it had no part in this.
  const locked = (a: Attempt) =>
    a.code === "NO_KEY" || (a.status === "skipped" && !!routes.find((r) => r.id === a.route)?.unavailable);
  const tried = attempts.map((a) => ({
    ...blank,
    id: a.route,
    doing: locked(a) ? ("nokey" as const) : a.status,
    code: a.code,
    detail: a.detail,
    ms: a.ms,
  }));
  const left = routes.filter((r) => !attempts.some((a) => a.route === r.id));
  const later = running ? "waiting" : "unused";
  return [...tried, ...left.map((r) => ({ ...blank, id: r.id, doing: r.unavailable ? "nokey" : later }) as const)];
}

/** The path runs through these; it arcs over all the others. */
export const onPath = (d: Doing) => !["off", "nokey", "resting", "skipped"].includes(d);

/** Where the path ends for now: the last stop that was reached. */
export function reached(stops: Stop[]): number {
  return stops.findLastIndex((s) => ["next", "running", "ok", "held", "failed", "skipped"].includes(s.doing));
}
