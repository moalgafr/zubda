import { useState } from "react";
import type { KeyPoint, Lang, Summary } from "./api";
import { Icon } from "./icons";
import { clock, direction, useWords } from "./words";

function asText(s: Summary, title: string): string {
  const points = s.points.map((p) => `${clock(p.start)}  ${p.title}${p.detail ? `\n${p.detail}` : ""}`);
  return [title, s.paragraph, ...points].join("\n\n");
}

export function SummaryPanel({
  summary,
  title,
  lang,
  spoken,
  chosen,
  onChoose,
  onRead,
  canWrite,
  onWrite,
}: {
  summary: Summary;
  title: string;
  lang: Lang;
  spoken: string;
  chosen: KeyPoint | null;
  onChoose: (p: KeyPoint) => void;
  /** Goes to where a point was said, in the transcript. */
  onRead: (p: KeyPoint) => void;
  /** Whether a language model could replace a summary made without one. */
  canWrite: boolean;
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
    <section className="summary" aria-labelledby="summary">
      <header>
        <h2 id="summary">{w.summary}</h2>
        <button type="button" className="quiet" onClick={copy}>
          <Icon name={copied ? "check" : "copy"} />
          {copied ? w.copied : w.copy}
        </button>
      </header>
      <div dir={direction(lang)} lang={lang}>
        <p className="summary-text">{summary.paragraph}</p>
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
              {p === chosen && (
                <div className="point-more">
                  <button type="button" className="quiet" dir={direction(ui)} lang={ui} onClick={() => onRead(p)}>
                    {w.inTranscript}
                    <Icon name="down" />
                  </button>
                </div>
              )}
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
          <p>{w.written}</p>
        ) : (
          <p>
            {w.extractive} {!canWrite && !summary.failed?.length && w.addKey}
          </p>
        )}
        {canWrite && summary.mode === "extractive" && (
          <button type="button" className="quiet" onClick={onWrite}>
            {w.writeWithAi}
          </button>
        )}
        {summary.dropped > 0 && <p>{w.dropped(summary.dropped)}</p>}
      </footer>
    </section>
  );
}
