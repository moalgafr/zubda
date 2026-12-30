import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import * as api from "./api";
import type { Ask, Cue, KeyPoint, Lang, Past, RouteInfo, System } from "./api";
import { progress } from "./forecast";
import { Home, LinkForm } from "./Home";
import { Icon } from "./icons";
import { Player, type PlayerControls } from "./Player";
import { Facts, Workings } from "./Receipt";
import { Routes } from "./Routes";
import { type RunState, useRun } from "./run";
import { Stroke } from "./stroke/Stroke";
import { SummaryPanel } from "./Summary";
import { passageAt, Transcript, type TranscriptControls } from "./Transcript";
import { clock, Ui, useWords } from "./words";
import { Working } from "./Working";

const root = document.documentElement;

function useSaved<T extends string>(key: string, first: T) {
  const [value, setValue] = useState<T>(() => (localStorage.getItem(key) as T | null) ?? first);
  const save = useCallback(
    (v: T) => {
      setValue(v);
      localStorage.setItem(key, v);
    },
    [key],
  );
  return [value, save] as const;
}

/** What the server can do right now. Asked again after each run, since a route may be resting. */
function useServer(phase: RunState["phase"]) {
  const [system, setSystem] = useState<System | null>(null);
  const [past, setPast] = useState<Past[]>([]);
  const [now, setNow] = useState(() => Date.now() / 1000);
  const load = useCallback(() => {
    api.system().then(setSystem, () => {});
    api.history().then(setPast, () => {});
    setNow(Date.now() / 1000);
  }, []);
  // biome-ignore lint: `phase` is what makes the answer out of date
  useEffect(load, [phase]);
  useEffect(() => {
    const id = window.setInterval(load, 30_000);
    return () => window.clearInterval(id);
  }, [load]);
  return { system, past, now, reload: load };
}

/** /?v=VIDEO&lang=ar opens a video that was processed before, so it can be bookmarked and shared. */
function fromAddress(): { id: string; lang: Lang | null } | null {
  const q = new URLSearchParams(window.location.search);
  const id = videoIdOf(q.get("v") ?? "");
  const lang = q.get("lang");
  return id ? { id, lang: lang === "ar" || lang === "en" ? lang : null } : null;
}
const videoIdOf = (s: string) => api.videoId(s);

export function App() {
  const [ui, setUi] = useSaved<Lang>("zubda.ui", root.lang === "ar" ? "ar" : "en");
  const [theme, setTheme] = useSaved<"night" | "day">("zubda.theme", root.dataset.theme === "day" ? "day" : "night");
  // Before the drawings inside the page read their colours and direction.
  useLayoutEffect(() => {
    root.lang = ui;
    root.dir = ui === "ar" ? "rtl" : "ltr";
    root.dataset.theme = theme;
  }, [ui, theme]);
  return (
    <Ui value={ui}>
      <Page theme={theme} onTheme={() => setTheme(theme === "night" ? "day" : "night")} onUi={() => setUi(ui === "ar" ? "en" : "ar")} />
    </Ui>
  );
}

function Page({ theme, onTheme, onUi }: { theme: string; onTheme: () => void; onUi: () => void }) {
  const { w, ui } = useWords();
  const { state: run, begin, show, leave, stop } = useRun();
  const server = useServer(run.phase);
  const [link, setLink] = useState("");
  const [lang, setLang] = useSaved<Lang>("zubda.lang", ui);
  const [off, setOff] = useState<ReadonlySet<string>>(new Set());
  const [time, setTime] = useState<number | null>(null);
  const [chosen, setChosen] = useState<KeyPoint | null>(null);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<number[]>([]);
  const player = useRef<PlayerControls>(null);
  const transcript = useRef<TranscriptControls>(null);

  const fresh = useCallback(() => {
    setTime(null);
    setChosen(null);
    setQuery("");
    setHits([]);
  }, []);

  const start = useCallback(
    (ask: Ask) => {
      fresh();
      const id = videoIdOf(ask.url);
      if (id) {
        setLink(`https://www.youtube.com/watch?v=${id}`);
        const q = new URLSearchParams({ v: id, lang: ask.lang });
        if (window.location.search !== `?${q}`) window.history.pushState(null, "", `?${q}`);
      }
      window.scrollTo({ top: 0 });
      void begin(ask);
    },
    [begin, fresh],
  );
  const submit = (url: string, to: Lang = lang) => {
    setLang(to);
    start({ url, lang: to, disabled: [...off] });
  };
  const home = useCallback(() => {
    fresh();
    stop();
    setLink("");
    if (window.location.search) window.history.pushState(null, "", window.location.pathname);
  }, [fresh, stop]);

  // A link to a video that is finished, or still being worked on, opens it. For any other
  // video it only fills in the form, so that following a link never starts work by itself.
  useEffect(() => {
    const open = () => {
      const wanted = fromAddress();
      fresh();
      leave();
      if (!wanted) return;
      setLink(`https://www.youtube.com/watch?v=${wanted.id}`);
      if (wanted.lang) setLang(wanted.lang);
      show(wanted.id, wanted.lang ?? lang);
    };
    open();
    window.addEventListener("popstate", open);
    return () => window.removeEventListener("popstate", open);
    // biome-ignore lint: reads the address once, then on every Back and Forward
  }, []);

  // Paste a link anywhere on the start page.
  useEffect(() => {
    if (run.phase !== "idle") return;
    const paste = (e: ClipboardEvent) => {
      if ((e.target as Element).closest?.("input")) return;
      const text = e.clipboardData?.getData("text") ?? "";
      if (videoIdOf(text)) setLink(text.trim());
    };
    window.addEventListener("paste", paste);
    return () => window.removeEventListener("paste", paste);
  }, [run.phase]);

  const title = run.video?.title;
  useEffect(() => {
    document.title = title ? `${title} | Zubda` : "Zubda";
  }, [title]);

  const changeLang = (to: Lang) => {
    setLang(to);
    // Only the routes switched off carry over: a transcript made afresh is saved and reused.
    if (run.ask && run.phase !== "idle") start({ url: run.ask.url, lang: to, disabled: run.ask.disabled });
  };
  const seek = useCallback((t: number) => {
    setTime(t);
    player.current?.seek(t);
  }, []);
  const choose = useCallback(
    (p: KeyPoint) => {
      setChosen(p);
      seek(p.start);
    },
    [seek],
  );

  const idle = run.phase === "idle";
  const duration = run.video?.duration ?? 0;
  const cues = useMemo<Cue[]>(
    () => run.result?.transcript.cues ?? (run.passages.length ? run.passages : run.heard),
    [run.result, run.passages, run.heard],
  );
  const textAt = useCallback(
    (t: number) => {
      const p = run.passages[passageAt(run.passages, t)];
      if (p) return t <= p.end + 1 && t >= p.start - 1 ? (p.translation ?? p.text) : "";
      return run.heard.find((c) => c.start <= t && c.end >= t)?.text ?? "";
    },
    [run.passages, run.heard],
  );
  const step = run.progress.transcript;
  const hasModel = !!server.system?.engines.some((e) => !e.unavailable);
  const stops = server.system ? routesFor(server.system, run) : [];

  return (
    <>
      <header className="top" data-idle={idle || undefined}>
        <button type="button" className="brand" onClick={home} aria-label={w.home}>
          {ui === "ar" ? "زبدة" : "Zubda"}
        </button>
        {!idle && (
          <LinkForm small value={link} lang={lang} onValue={setLink} onLang={changeLang} onSubmit={(u) => submit(u)} />
        )}
        <div className="top-end">
          <button type="button" className="quiet" onClick={onUi} title={w.pageLanguage}>
            <Icon name="globe" />
            <span lang={ui === "ar" ? "en" : "ar"}>{w.otherUi}</span>
          </button>
          <button type="button" className="quiet" onClick={onTheme} aria-label={theme === "night" ? w.toDay : w.toNight}>
            <Icon name={theme === "night" ? "sun" : "moon"} />
          </button>
        </div>
      </header>

      <Stroke
        mode={idle ? "word" : "timeline"}
        theme={theme}
        stretch={videoIdOf(link) ? 1 : 0.42}
        duration={duration}
        cues={cues}
        complete={run.phase !== "running" || !!run.transcript}
        progress={step?.done ?? null}
        waiting={run.phase === "running" && !run.transcript && step?.done == null}
        cut={run.phase === "failed" && run.failure?.code !== "NO_SPEECH"}
        points={run.summary?.points ?? []}
        chosen={chosen}
        time={time}
        hits={hits}
        textAt={textAt}
        onSeek={seek}
        onPoint={choose}
      />

      {idle ? (
        <Home
          link={link}
          lang={lang}
          off={off}
          system={server.system}
          past={server.past}
          now={server.now}
          onLink={setLink}
          onLang={setLang}
          onSwitch={(id) =>
            setOff((was) => {
              const next = new Set(was);
              if (!next.delete(id)) next.add(id);
              return next;
            })
          }
          onResume={(id) => void api.resume(id).then(server.reload)}
          onStart={submit}
        />
      ) : run.phase === "failed" ? (
        <Failure run={run} routes={stops} onAgain={() => run.ask && start(run.ask)} onHome={home} />
      ) : (
        <main className="work">
          <div className="side">
            {run.video ? (
              <>
                <Player key={run.video.id} video={run.video} time={time} onTime={setTime} controls={player} />
                <h1 dir="auto">{run.video.title}</h1>
                <p className="byline">
                  <bdi>{run.video.channel}</bdi>
                  <time dir="ltr">{clock(run.video.duration)}</time>
                </p>
              </>
            ) : (
              <div className="player" data-phase="blank" />
            )}
            {run.result && <Facts result={run.result} />}
          </div>
          <div className="body">
            {run.summary && (
              <SummaryPanel
                summary={run.summary}
                title={run.video?.title ?? ""}
                lang={run.ask?.lang ?? lang}
                spoken={run.transcript?.lang ?? "en"}
                chosen={chosen}
                onChoose={choose}
                onRead={(p) => transcript.current?.show(p.passage)}
                canWrite={hasModel && !!run.result && !run.result.simulated}
                onWrite={() => run.ask && start({ url: run.ask.url, lang: run.ask.lang, rewrite: true })}
              />
            )}
            {run.result ? (
              <Workings result={run.result} routes={stops} />
            ) : (
              <Working run={run} routes={stops} onStop={home} />
            )}
            {run.transcript && (
              <Transcript
                passages={run.passages}
                meta={run.transcript}
                translation={run.translation}
                lang={run.ask?.lang ?? lang}
                result={run.result}
                time={time}
                chosen={chosen}
                query={query}
                onQuery={setQuery}
                onHits={setHits}
                onSeek={seek}
                onListen={() => run.ask && start({ ...run.ask, from_audio: true })}
                controls={transcript}
              />
            )}
          </div>
        </main>
      )}
    </>
  );
}

function routesFor(system: System, run: RunState): RouteInfo[] {
  const spoken = run.video?.spoken ?? "";
  return spoken.startsWith("ar") ? system.routes_ar : system.routes;
}

function Failure({
  run,
  routes,
  onAgain,
  onHome,
}: {
  run: RunState;
  routes: RouteInfo[];
  onAgain: () => void;
  onHome: () => void;
}) {
  const { w, ui } = useWords();
  const f = run.failure!;
  return (
    <main className="failure">
      <h1>{f.title[ui]}</h1>
      <p>{f.help[ui]}</p>
      <div className="actions">
        <button type="button" className="go" onClick={onHome}>
          <span>{w.another}</span>
        </button>
        <button type="button" className="quiet" onClick={onAgain}>
          {w.again}
        </button>
      </div>
      {run.attempts.length > 0 && (
        <section>
          <h2>{w.tried}</h2>
          <Routes routes={routes} stops={progress(routes, run.attempts, false)} />
        </section>
      )}
    </main>
  );
}
