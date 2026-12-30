/** The server's data, and the calls the page makes. */

export type Lang = "en" | "ar";
export type Both = Record<Lang, string>;
export type Origin = "captions" | "third_party_api" | "speech_recognition";

export interface Video {
  id: string;
  title: string;
  channel: string;
  duration: number;
  spoken: string | null;
}

export interface Cue {
  start: number;
  end: number;
  text: string;
}

export interface Passage extends Cue {
  i: number;
  translation: string | null;
}

export interface TranscriptMeta {
  lang: string;
  origin: Origin;
  route: string;
  detail: string;
  auto: boolean;
  flags: string[];
  timing: "cue" | "word" | "segment";
}

export interface Translation {
  status: "done" | "not_needed" | "unavailable" | "partial";
  engine: string;
  detail: string;
}

export interface KeyPoint {
  start: number;
  passage: number;
  title: string;
  detail: string;
  quote: string;
  evidence: "exact" | "close" | "extract";
}

export interface Summary {
  paragraph: string;
  points: KeyPoint[];
  mode: "written" | "extractive";
  engine: string;
  dropped: number;
  unverified_numbers: string[];
  failed?: { engine: string; label: string; code: string }[];
}

export interface Attempt {
  route: string;
  label: string;
  status: "running" | "ok" | "failed" | "skipped" | "held";
  code: string;
  detail: string;
  ms: number;
}

export interface Timings {
  probe_ms: number;
  transcript_ms: number;
  translation_ms: number;
  summary_ms: number;
  total_ms: number;
  translation_from_ms: number;
  summary_from_ms: number;
}

export interface CostItem {
  step: "transcript" | "translation" | "summary";
  provider: string;
  usage: string;
  usd: number;
}

export interface Run {
  attempts: Attempt[];
  timings: Timings;
  costs: CostItem[];
  cost_usd: number;
  estimate_usd: number;
  transcript_cached: boolean;
}

export interface Result {
  video: Video;
  lang: Lang;
  transcript: TranscriptMeta & { cues: Cue[] };
  passages: Passage[];
  translation: Translation;
  summary: Summary;
  run: Run;
  simulated: boolean;
  cached: boolean;
  served_ms: number;
}

export interface Failure {
  code: string;
  detail: string;
  title: Both;
  help: Both;
}

export interface RouteInfo {
  id: string;
  label: string;
  origin: Origin;
  reads_captions: boolean;
  needs_key: string | null;
  unavailable: string | null;
  paused_until: number | null;
}

export interface System {
  version: string;
  routes: RouteInfo[];
  routes_ar: RouteInfo[];
  engines: { id: string; label: string; summary_model: string; unavailable: string | null }[];
  local_models: Record<string, boolean>;
}

export interface Past {
  id: string;
  title: string;
  channel: string;
  duration: number;
  spoken: string;
  lang: Lang;
  origin: Origin;
}

export interface Ask {
  url: string;
  lang: Lang;
  disabled?: string[];
  from_audio?: boolean;
  fresh?: boolean;
  /** Translate and summarise again, from the saved transcript. */
  rewrite?: boolean;
}

export type Started = { status: "done"; result: Result } | { status: "running"; id: string };
/** The run that is busy with a video, and what it was asked to do. */
export type Busy = { id: string; ask: Ask } | { id: null };

/** Something went wrong before a run began. Carries the server's explanation if it gave one. */
export class Refused extends Error {
  constructor(readonly failure: Failure) {
    super(failure.code);
  }
}

const OFFLINE: Failure = {
  code: "OFFLINE",
  detail: "",
  title: { en: "Zubda's server isn't answering", ar: "خادم زبدة لا يستجيب" },
  help: {
    en: "Check that it is still running in the terminal, then try again.",
    ar: "تأكد من أنه ما زال يعمل في الطرفية، ثم أعد المحاولة.",
  },
};

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(path, init);
  } catch {
    throw new Refused(OFFLINE);
  }
  const body = await r.json().catch(() => null);
  if (!r.ok) throw new Refused(body?.error ?? { ...OFFLINE, detail: `HTTP ${r.status}` });
  return body as T;
}

export const start = (ask: Ask) =>
  call<Started>("/api/jobs", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(ask),
  });

export const busy = (id: string, lang: Lang) => call<Busy>(`/api/jobs?video=${id}&lang=${lang}`);
export const cancel = (job: string) => call(`/api/jobs/${job}`, { method: "DELETE" });
export const system = () => call<System>("/api/system");
export const result = (id: string, lang: Lang) => call<Result>(`/api/results/${id}?lang=${lang}`);
export const history = () => call<Past[]>("/api/history");
export const resume = (route: string) => call(`/api/routes/${route}/resume`, { method: "POST" });

export function exportUrl(r: Result, format: string, translated: boolean): string {
  const q = new URLSearchParams({ lang: r.lang, format, text: translated ? "translation" : "original" });
  if (r.simulated) q.set("simulated", "true");
  return `/api/results/${r.video.id}/export?${q}`;
}

/** The eleven characters that name a video, from any shape of YouTube link. */
export function videoId(text: string): string | null {
  const t = text.trim();
  if (/^[\w-]{11}$/.test(t)) return t;
  let url: URL;
  try {
    url = new URL(/^https?:\/\//i.test(t) ? t : `https://${t}`);
  } catch {
    return null;
  }
  const host = url.hostname.replace(/^(www|m|music)\./, "");
  const parts = url.pathname.split("/").filter(Boolean);
  const id =
    host === "youtu.be"
      ? parts[0]
      : host === "youtube.com" || host === "youtube-nocookie.com"
        ? (url.searchParams.get("v") ?? (/^(shorts|live|embed|v)$/.test(parts[0] ?? "") ? parts[1] : ""))
        : "";
  return id && /^[\w-]{11}$/.test(id) ? id : null;
}
