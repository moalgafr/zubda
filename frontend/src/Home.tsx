import { type FormEvent, useId, useState } from "react";
import type { Lang, Past, System } from "./api";
import { videoId } from "./api";
import { forecast } from "./forecast";
import { Routes } from "./Routes";
import { Choice } from "./Transcript";
import { clock, useWords } from "./words";

const EXAMPLES = [
  { key: "arabic", id: "r_Yrf3KmgdU", time: 196 },
  { key: "english", id: "arj7oStGLkU", time: 844 },
  { key: "long", id: "jGwO_UgTS7I", time: 4520 },
  { key: "rain", id: "vw8WxcIoixY", time: 300 },
  { key: "private", id: "yZIXLfi8CZQ", time: 0 },
] as const;

const LANG_NAMES: Record<Lang, string> = { en: "English", ar: "العربية" };
const LANGS = Object.entries(LANG_NAMES) as [Lang, string][];

export function LinkForm({
  value,
  lang,
  small = false,
  onValue,
  onLang,
  onSubmit,
}: {
  value: string;
  lang: Lang;
  small?: boolean;
  onValue: (v: string) => void;
  onLang: (l: Lang) => void;
  onSubmit: (url: string) => void;
}) {
  const { w } = useWords();
  const [wrong, setWrong] = useState(false);
  const id = useId();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    // Obvious slips are caught here; the server has the last word on everything else.
    if (videoId(value)) onSubmit(value.trim());
    else setWrong(true);
  };
  return (
    <form className="link-form" data-small={small || undefined} onSubmit={submit} noValidate>
      <input
        className="link"
        type="url"
        inputMode="url"
        name="url"
        dir={value ? "ltr" : undefined}
        value={value}
        placeholder={w.linkHint}
        aria-label={w.link}
        aria-invalid={wrong || undefined}
        aria-describedby={wrong ? id : undefined}
        autoComplete="off"
        spellCheck={false}
        // biome-ignore lint: pasting a link is the only thing to do on this page
        autoFocus={!small && window.matchMedia("(pointer: fine)").matches}
        onChange={(e) => {
          setWrong(false);
          onValue(e.target.value);
        }}
        onFocus={(e) => e.target.select()}
      />
      <Choice name={small ? "lang-small" : "lang"} label={w.summaryIn} value={lang} options={LANGS} onChange={onLang} />
      <button type="submit" className="go">
        <span>{w.go}</span>
      </button>
      {wrong && (
        <p id={id} className="wrong" role="alert">
          {w.notALink}
        </p>
      )}
    </form>
  );
}

export function Home({
  link,
  lang,
  off,
  system,
  past,
  now,
  onLink,
  onLang,
  onSwitch,
  onResume,
  onStart,
}: {
  link: string;
  lang: Lang;
  off: ReadonlySet<string>;
  system: System | null;
  past: Past[];
  now: number;
  onLink: (v: string) => void;
  onLang: (l: Lang) => void;
  onSwitch: (id: string) => void;
  onResume: (id: string) => void;
  onStart: (url: string, lang?: Lang) => void;
}) {
  const { w } = useWords();
  const stops = system ? forecast(system.routes, off, now) : [];
  return (
    <main className="home">
      <h1>{w.tagline}</h1>
      <LinkForm value={link} lang={lang} onValue={onLink} onLang={onLang} onSubmit={onStart} />

      <div className="tries">
        <section>
          <h2>{w.tryOne}</h2>
          <ul>
            {EXAMPLES.map((x) => (
              <li key={x.id}>
                <button type="button" onClick={() => onStart(x.id)}>
                  <span>{w.examples[x.key]}</span>
                  {x.time > 0 && <time dir="ltr">{clock(x.time)}</time>}
                </button>
              </li>
            ))}
          </ul>
        </section>
        {past.length > 0 && (
          <section>
            <h2>{w.recent}</h2>
            <ul>
              {past.slice(0, 5).map((p) => (
                <li key={p.id + p.lang}>
                  <button type="button" onClick={() => onStart(p.id, p.lang)}>
                    <span dir="auto">{p.title}</span>
                    <small lang={p.lang}>{LANG_NAMES[p.lang]}</small>
                    <time dir="ltr">{clock(p.duration)}</time>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>

      {system && (
        <section className="home-routes">
          <h2>{w.routesTitle}</h2>
          <p>{w.routesIntro}</p>
          <Routes routes={system.routes} stops={stops} onSwitch={onSwitch} onResume={onResume} />
          {!stops.some((s) => s.doing === "next") && <p className="notice">{w.noRoute}</p>}
        </section>
      )}
    </main>
  );
}
