import { useState } from "react";
import type { KeyPoint, Lang, Summary } from "./api";
import { Icon } from "./icons";
import { clock, direction, modelName, useWords } from "./words";

function asText(s: Summary, title: string): string {
  const points = s.points.map((p) => `${clock(p.start)}  ${p.title}${p.detail ? `\n${p.detail}` : ""}`);
  return [title, s.paragraph, ...points].join("\n\n");
}

export function Gist({
  summary,
  title,
  lang,
  spoken,
  chosen,
  onChoose,
  writer,
  onWrite,
}: {
  summary: Summary;
  title: string;
  lang: Lang;
  spoken: string;
  chosen: KeyPoint | null;
  onChoose: (p: KeyPoint) => void;
  /** A language model that could replace a summary made without one. */
  writer: string | null;
  onWrite: () => void;
}) {
  const { w, ui } = useWords();
  const [copied, setCopied] = useState(false);
  // Without a model, a point is the quote: it only needs repeating next to its translation.
  const quoted = summary.mode === "written" || !spoken.startsWith(lang);
  const copy = async () => {
    await navigator.clipboard.writeText(asText(summary, title));
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1600);
  };
  return (
    <section className="gist" aria-labelledby="gist">
      <header>
        <h2 id="gist">{w.gist}</h2>
        <button type="button" className="quiet" onClick={copy}>
          <Icon name={copied ? "check" : "copy"} />
          {copied ? w.copied : w.copy}
        </button>
      </header>
      <div dir={direction(lang)} lang={lang}>
        <p className="gist-text">{summary.paragraph}</p>
        <ol className="points">
          {summary.points.map((p) => (
            <li key={`${p.start}-${p.title}`}>
              <button type="button" aria-pressed={p === chosen} onClick={() => onChoose(p)}>
                <time dir="ltr">{clock(p.start)}</time>
                <span className="point-title">{p.title}</span>
                {p.detail && <span className="point-detail">{p.detail}</span>}
                {quoted && p.quote && (
                  <q dir={direction(spoken)} lang={spoken}>
                    {p.quote}
                  </q>
                )}
              </button>
            </li>
          ))}
        </ol>
      </div>
      <footer>
        {summary.unverified_numbers.length > 0 && (
          <p className="notice">{w.numbers(summary.unverified_numbers.join(ui === "ar" ? "، " : ", "))}</p>
        )}
        {summary.failed?.map((f) => <p key={f.engine}>{w.modelFailed(f.label, f.code)}</p>)}
        {summary.mode === "written" ? (
          <p>{w.written(modelName(summary.engine))}</p>
        ) : (
          <p>
            {w.extractive} {!writer && !summary.failed?.length && w.addKey}
          </p>
        )}
        {writer && summary.mode === "extractive" && (
          <button type="button" className="quiet" onClick={onWrite}>
            {w.writeWith(writer)}
          </button>
        )}
        {summary.dropped > 0 && <p>{w.dropped(summary.dropped)}</p>}
      </footer>
    </section>
  );
}
