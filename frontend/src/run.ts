/** One video being processed: everything the server has told us so far. */

import { useCallback, useEffect, useReducer, useRef } from "react";
import * as api from "./api";
import type { Ask, Attempt, Cue, Failure, Lang, Passage, Result, Summary, TranscriptMeta, Translation, Video } from "./api";

export interface Progress {
  step: string;
  done: number | null;
  note: string;
}

export interface RunState {
  phase: "idle" | "running" | "done" | "failed";
  ask: Ask | null;
  video: Video | null;
  attempts: Attempt[];
  /** Latest word from each stage. Translation and summary can run side by side. */
  progress: Record<string, Progress>;
  /** Text as it is recognised, before the final passages exist. */
  heard: Cue[];
  transcript: TranscriptMeta | null;
  passages: Passage[];
  translation: Translation | null;
  summary: Summary | null;
  result: Result | null;
  failure: Failure | null;
}

export const IDLE: RunState = {
  phase: "idle",
  ask: null,
  video: null,
  attempts: [],
  progress: {},
  heard: [],
  transcript: null,
  passages: [],
  translation: null,
  summary: null,
  result: null,
  failure: null,
};

export type Event =
  | { event: "begin"; data: Ask }
  | { event: "reset"; data: null }
  | { event: "video"; data: Video }
  | { event: "attempt"; data: Attempt }
  | { event: "progress"; data: Progress }
  | { event: "partial"; data: { cues: Cue[] } }
  | { event: "transcript"; data: TranscriptMeta & { passages: Passage[] } }
  | { event: "lines"; data: { lines: Record<string, string> } }
  | { event: "translation"; data: Translation }
  | { event: "summary"; data: Summary }
  | { event: "result"; data: Result }
  | { event: "failed"; data: Failure };

export const SERVER_EVENTS = [
  "video",
  "attempt",
  "progress",
  "partial",
  "transcript",
  "lines",
  "translation",
  "summary",
  "result",
  "failed",
] as const;

export function reduce(s: RunState, e: Event): RunState {
  switch (e.event) {
    case "begin":
      return { ...IDLE, phase: "running", ask: e.data };
    case "reset":
      return IDLE;
    case "video":
      return { ...s, video: e.data };
    case "attempt": {
      // "running" is replaced by the outcome of the same route.
      const i = s.attempts.findIndex((a) => a.route === e.data.route);
      const attempts = i < 0 ? [...s.attempts, e.data] : s.attempts.with(i, e.data);
      // A route that failed halfway leaves nothing behind.
      return { ...s, attempts, heard: e.data.status === "running" ? [] : s.heard };
    }
    case "progress":
      return { ...s, progress: { ...s.progress, [e.data.step]: e.data } };
    case "partial":
      return { ...s, heard: [...s.heard, ...e.data.cues].sort((a, b) => a.start - b.start) };
    case "transcript": {
      const { passages, ...transcript } = e.data;
      return { ...s, transcript, passages, heard: [] };
    }
    case "lines":
      return {
        ...s,
        passages: s.passages.map((p) => (p.i in e.data.lines ? { ...p, translation: e.data.lines[p.i] } : p)),
      };
    case "translation":
      return { ...s, translation: e.data };
    case "summary":
      return { ...s, summary: e.data };
    case "result": {
      const r = e.data;
      return {
        ...s,
        phase: "done",
        video: r.video,
        attempts: r.run.attempts,
        progress: {},
        heard: [],
        transcript: r.transcript,
        passages: r.passages,
        translation: r.translation,
        summary: r.summary,
        result: r,
      };
    }
    case "failed":
      return e.data.code === "CANCELLED" ? IDLE : { ...s, phase: "failed", failure: e.data };
  }
}

export function useRun() {
  const [state, dispatch] = useReducer(reduce, IDLE);
  const stream = useRef<EventSource | null>(null);
  const turn = useRef(0);
  /** Runs started here that may still be going, with the video each is about. Changing the
   * language starts a second run for the same video, and Stop has to end both. */
  const going = useRef(new Map<string, string>());
  const video = useRef("");

  const close = useCallback(() => {
    stream.current?.close();
    stream.current = null;
  }, []);
  useEffect(() => close, [close]);

  /** Shows a run as it happens. One that began before we came is first told from its start. */
  const watch = useCallback(
    (job: string) => {
      const es = new EventSource(`/api/jobs/${job}/events`);
      stream.current = es;
      for (const name of SERVER_EVENTS) {
        es.addEventListener(name, (m) => {
          dispatch({ event: name, data: JSON.parse((m as MessageEvent).data) } as Event);
          if (name !== "result" && name !== "failed") return;
          going.current.delete(job);
          close();
        });
      }
      // The browser reconnects by itself and the server replays what was missed. If the
      // job is gone (the server restarted), say so instead of retrying forever.
      es.onerror = () => {
        if (es.readyState !== EventSource.CLOSED) return;
        close();
        api.system().then(
          () => dispatch({ event: "failed", data: LOST }),
          (e) => dispatch({ event: "failed", data: (e as api.Refused).failure }),
        );
      };
    },
    [close],
  );

  const begin = useCallback(
    async (ask: Ask) => {
      close();
      const mine = ++turn.current;
      const id = api.videoId(ask.url) ?? ask.url;
      video.current = id;
      dispatch({ event: "begin", data: ask });
      try {
        const started = await api.start(ask);
        if (started.status !== "done") going.current.set(started.id, id);
        if (mine !== turn.current) return;
        if (started.status === "done") dispatch({ event: "result", data: started.result });
        else watch(started.id);
      } catch (e) {
        if (mine === turn.current) {
          dispatch({ event: "failed", data: e instanceof api.Refused ? e.failure : LOST });
        }
      }
    },
    [close, watch],
  );

  /** Opens a video that was asked for before: a run still going is joined, a finished one is
   * shown. For any other video it does nothing. */
  const show = useCallback(
    async (id: string, lang: Lang) => {
      const mine = ++turn.current;
      const now = await api.busy(id, lang).catch(() => null);
      if (mine !== turn.current) return;
      if (now?.id) {
        video.current = id;
        going.current.set(now.id, id);
        dispatch({ event: "begin", data: now.ask });
        watch(now.id);
        return;
      }
      const found = await api.result(id, lang).catch(() => null);
      if (!found || mine !== turn.current) return;
      dispatch({ event: "begin", data: { url: id, lang } });
      dispatch({ event: "result", data: found });
    },
    [watch],
  );

  /** Back to the start page. The run goes on without us, and can be joined again. */
  const leave = useCallback(() => {
    turn.current++;
    close();
    dispatch({ event: "reset", data: null });
  }, [close]);

  /** Ends all work on this video. */
  const stop = useCallback(() => {
    for (const [job, about] of going.current) {
      if (about !== video.current) continue;
      going.current.delete(job);
      void api.cancel(job).catch(() => {});
    }
    leave();
  }, [leave]);

  return { state, begin, show, leave, stop };
}

const LOST: Failure = {
  code: "LOST",
  detail: "",
  title: { en: "The connection to this run was lost", ar: "انقطع الاتصال بهذه المعالجة" },
  help: {
    en: "The server restarted while it was working. Start the video again, and it goes on from the last part it finished.",
    ar: "أُعيد تشغيل الخادم أثناء العمل. ابدأ الفيديو من جديد، وستُستأنف المعالجة من آخر جزء اكتمل.",
  },
};
