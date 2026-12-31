import { memo, useDeferredValue, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import { exportUrl, type KeyPoint, type Lang, type Passage, type Result, type TranscriptMeta, type Translation } from "./api";
import { quoted, searched, split } from "./find";
import { Icon } from "./icons";
import { clock, direction, useWords } from "./words";

type View = "both" | "original" | "translation";

const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Brings a line to the middle of the window. Long jumps are cut, not scrolled through. */
function bring(el: Element) {
  const far = Math.abs(el.getBoundingClientRect().top - window.innerHeight / 2) > window.innerHeight * 1.5;
  el.scrollIntoView({ block: "center", behavior: far || still() ? "instant" : "smooth" });
  // Lines out of view have only an estimated height; correct the landing once they are drawn.
  if (far) requestAnimationFrame(() => el.scrollIntoView({ block: "center", behavior: "instant" }));
}

/** Whether the transcript is what is being read, rather than the summary above it. */
const reading = (list: Element | null) => !!list && list.getBoundingClientRect().top < window.innerHeight / 2;

/** The passage being spoken at a moment. */
export function passageAt(passages: Passage[], time: number): number {
  let a = 0;
  let b = passages.length - 1;
  while (a < b) {
    const m = (a + b + 1) >> 1;
    if (passages[m].start <= time + 0.05) a = m;
    else b = m - 1;
  }
  return a;
}

export interface TranscriptControls {
  show: (passage: number) => void;
}

export interface TranscriptProps {
  passages: Passage[];
  meta: TranscriptMeta;
  translation: Translation | null;
  lang: Lang;
  result: Result | null;
  time: number | null;
  chosen: KeyPoint | null;
  query: string;
  onQuery: (q: string) => void;
  onHits: (times: number[]) => void;
  onSeek: (time: number) => void;
  onListen: () => void;
  controls: React.Ref<TranscriptControls>;
}

export function Transcript(props: TranscriptProps) {
  const { passages, meta, translation, lang, result, time, chosen, query, onQuery, onHits, onSeek, onListen } = props;
  const { w } = useWords();
  const list = useRef<HTMLOListElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const [view, setView] = useState<View>("both");
  const [follow, setFollow] = useState(true);

  const translated = translation?.status !== "not_needed" && passages.some((p) => p.translation);
  const shown = translated ? view : "original";
  const pattern = useMemo(() => searched(query), [query]);
  // Finding is quick. Redrawing a thousand lines isn't, so the highlights may lag behind typing.
  const drawn = useDeferredValue(pattern);

  const hits = useMemo(() => {
    if (!pattern) return [];
    const has = (s: string | null) => !!s && s.search(pattern) >= 0;
    return passages.filter((p) => has(p.text) || has(p.translation));
  }, [passages, pattern]);
  useEffect(() => onHits(hits.map((p) => p.start)), [hits, onHits]);

  const line = (i: number) => list.current?.children[i];
  const now = time === null ? -1 : passageAt(passages, time);
  const played = now >= 0;

  const show = (i: number) => {
    const el = line(i);
    if (el) bring(el);
  };
  useImperativeHandle(props.controls, () => ({ show }));
  // The page moves only for someone who is down here: the summary is not pulled out of sight.
  useEffect(() => {
    if (chosen && reading(list.current)) show(chosen.passage);
  }, [chosen]);
  useEffect(() => {
    if (follow && played && reading(list.current)) show(now);
  }, [now, played, follow]);
  // Scrolling by hand means "let me read", so stop pulling the page back.
  useEffect(() => {
    if (!played) return;
    const mine = () => setFollow(false);
    const opts = { passive: true };
    const el = list.current;
    el?.addEventListener("wheel", mine, opts);
    el?.addEventListener("touchmove", mine, opts);
    return () => {
      el?.removeEventListener("wheel", mine);
      el?.removeEventListener("touchmove", mine);
    };
  }, [played]);

  const [step, setStep] = useState(-1);
  // biome-ignore lint: a new search starts from its first match
  useEffect(() => setStep(-1), [pattern]);
  const next = (by: number) => {
    if (!hits.length) return;
    const to = (step + by + hits.length) % hits.length;
    setStep(to);
    setFollow(false);
    show(hits[to].i);
  };

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key !== "/" || (e.target as Element).closest("input, textarea")) return;
      e.preventDefault();
      field.current?.focus();
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);

  const flags = meta.flags.filter((x) => x in w.flags);
  const sides = useMemo<Sides>(
    () => ({
      original: { lang: meta.lang, dir: direction(meta.lang) },
      translation: { lang, dir: direction(lang) },
    }),
    [meta.lang, lang],
  );
  // Side by side, Arabic stands on the right and English on the left, whichever was spoken.
  const flip = shown === "both" && sides.original.dir === "rtl" && sides.translation.dir !== "rtl";
  // A single column keeps its times on one side, also beside a line that stayed untranslated.
  const rtl = shown !== "both" && sides[shown].dir === "rtl";
  return (
    <section className="transcript" aria-labelledby="transcript">
      <header className="toolbar">
        <h2 id="transcript">{w.transcript}</h2>
        {translated && (
          <Choice
            name="view"
            value={view}
            options={(["both", "original", "translation"] as const).map((v) => [v, w.view[v]])}
            onChange={setView}
          />
        )}
        {result && <Download result={result} translated={translated} />}
      </header>
      <div className="toolbar">
        <label className="search">
          <Icon name="search" />
          <input
            ref={field}
            type="search"
            value={query}
            placeholder={w.search}
            aria-label={w.search}
            dir="auto"
            onChange={(e) => onQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") next(e.shiftKey ? -1 : 1);
              if (e.key === "Escape") onQuery("");
            }}
          />
          {pattern && <output>{w.matches(hits.length)}</output>}
        </label>
        <label className="tick">
          <input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} />
          {w.follow}
        </label>
      </div>

      {flags.map((flag) => (
        <p key={flag} className="notice">
          {w.flags[flag]}{" "}
          {flag === "arabic_auto" && result && (
            <button type="button" className="quiet" onClick={onListen}>
              {w.listenInstead}
            </button>
          )}
        </p>
      ))}
      {translation?.status === "unavailable" && (
        <p className="notice">
          {w.translationFailed} <span dir="ltr">{translation.detail}</span>
        </p>
      )}
      {translation?.status === "partial" && <p className="notice">{w.translationPartial}</p>}

      <ol
        ref={list}
        className="lines"
        data-view={shown}
        data-flip={flip || undefined}
        data-rtl={rtl || undefined}
        dir="ltr"
      >
        {passages.map((p) => (
          <Line
            key={p.i}
            passage={p}
            view={shown}
            finished={!!translation}
            sides={sides}
            now={p.i === now}
            chosen={chosen?.passage === p.i ? chosen : null}
            pattern={drawn}
            here={step >= 0 && hits[step]?.i === p.i}
            onSeek={onSeek}
          />
        ))}
      </ol>
    </section>
  );
}

interface Side {
  lang: string;
  dir: string;
}
type Sides = Record<"original" | "translation", Side>;

interface LineProps {
  passage: Passage;
  view: View;
  /** The translator is done: a line it could not translate stays as it was said. */
  finished: boolean;
  sides: Sides;
  now: boolean;
  chosen: KeyPoint | null;
  pattern: RegExp | null;
  here: boolean;
  onSeek: (t: number) => void;
}

/** Memoized: the clock moves four times a second and there can be a thousand lines. */
const Line = memo(function Line({
  passage: p,
  view,
  finished,
  sides,
  now,
  chosen,
  pattern,
  here,
  onSeek,
}: LineProps) {
  const mark = chosen ? quoted(chosen.quote) : null;
  const untranslated = finished && !p.translation;
  return (
    <li data-now={now || undefined} data-chosen={!!chosen || undefined} data-here={here || undefined}>
      <button type="button" className="at" onClick={() => onSeek(p.start)}>
        <time>{clock(p.start)}</time>
      </button>
      {(view !== "translation" || untranslated) && (
        <p className="original" lang={sides.original.lang} dir={sides.original.dir}>
          <Marked text={p.text} pattern={mark ?? pattern} quote={!!mark} />
        </p>
      )}
      {view !== "original" && !untranslated && (
        <p className="translated" lang={sides.translation.lang} dir={sides.translation.dir}>
          {p.translation ? <Marked text={p.translation} pattern={pattern} quote={false} /> : <span className="blank" />}
        </p>
      )}
    </li>
  );
});

function Marked({ text, pattern, quote }: { text: string; pattern: RegExp | null; quote: boolean }) {
  return split(text, pattern).map((part, i) =>
    // Odd parts are the matches, and their position never changes for a given text.
    i % 2 ? (
      <mark key={i} data-quote={quote || undefined}>
        {part}
      </mark>
    ) : (
      part
    ),
  );
}

function Download({ result, translated }: { result: Result; translated: boolean }) {
  const { w, f } = useWords();
  const menu = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const close = (e: Event) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !menu.current?.contains(e.target as Node)) {
        menu.current?.removeAttribute("open");
      }
    };
    window.addEventListener("pointerdown", close);
    window.addEventListener("keydown", close);
    return () => {
      window.removeEventListener("pointerdown", close);
      window.removeEventListener("keydown", close);
    };
  }, []);
  const texts = [{ name: f.language(result.transcript.lang), t: false }];
  if (translated) texts.push({ name: f.language(result.lang), t: true });
  return (
    <details ref={menu} className="menu">
      <summary className="quiet">
        <Icon name="download" />
        {w.download}
      </summary>
      <div>
        {texts.map(({ name, t }) => (
          <section key={name}>
            <h3>{name}</h3>
            {(["srt", "vtt", "txt"] as const).map((x) => (
              <a key={x} href={exportUrl(result, x, t)} download>
                {w.formats[x]}
              </a>
            ))}
          </section>
        ))}
        <section>
          {(["md", "json"] as const).map((x) => (
            <a key={x} href={exportUrl(result, x, translated)} download>
              {w.formats[x]}
            </a>
          ))}
        </section>
      </div>
    </details>
  );
}

/** A row of options of which one is always chosen. */
export function Choice<T extends string>({
  name,
  label,
  value,
  options,
  onChange,
}: {
  name: string;
  label?: string;
  value: T;
  options: [T, string][];
  onChange: (v: T) => void;
}) {
  return (
    <fieldset className="choice">
      {label && <legend>{label}</legend>}
      {options.map(([v, text]) => (
        <label key={v}>
          <input type="radio" name={name} value={v} checked={v === value} onChange={() => onChange(v)} />
          <span lang={v === "ar" || v === "en" ? v : undefined}>{text}</span>
        </label>
      ))}
    </fieldset>
  );
}
