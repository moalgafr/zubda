import type { RouteInfo } from "./api";
import { progress as progressOf } from "./forecast";
import { Icon } from "./icons";
import { Routes } from "./Routes";
import type { RunState } from "./run";
import { clock, direction, note, useWords } from "./words";

/** Without a model key the summary is made first, and with one it runs beside the translation. */
const STEPS = ["probe", "transcript", "summary", "translation"] as const;

/** Whether each step is still ahead, under way, or finished. */
export function stepStates(run: RunState): Record<string, "ahead" | "now" | "done"> {
  const probed = !!run.video;
  const read = !!run.transcript;
  return {
    probe: probed ? "done" : "now",
    transcript: read ? "done" : probed ? "now" : "ahead",
    translation: run.translation ? "done" : read && run.progress.translation ? "now" : "ahead",
    summary: run.summary ? "done" : read && run.progress.summary ? "now" : "ahead",
  };
}

/** Everything that is happening, while it happens. */
export function Working({ run, routes, onStop }: { run: RunState; routes: RouteInfo[]; onStop: () => void }) {
  const { w, ui } = useWords();
  const states = stepStates(run);
  const queue = run.progress.queue && !run.video ? run.progress.queue : null;
  const skipTranslation = run.translation?.status === "not_needed";
  return (
    <section className="working">
      <ol className="steps">
        {STEPS.filter((s) => s !== "translation" || !skipTranslation).map((step) => {
          const p = run.progress[step];
          const state = states[step];
          const text = state === "now" ? note(queue?.note ?? p?.note ?? "", ui) : "";
          return (
            <li key={step} data-state={state}>
              <span className="step-mark">{state === "done" && <Icon name="check" />}</span>
              <span className="step-name">{queue && step === "probe" ? w.steps.queue : w.steps[step]}</span>
              {state === "now" && (
                <>
                  <span className="step-bar" data-unknown={p?.done == null || undefined}>
                    <i style={{ transform: `scaleX(${p?.done ?? 0})` }} />
                  </span>
                  <span className="step-note">{text}</span>
                </>
              )}
            </li>
          );
        })}
      </ol>
      <button type="button" className="quiet" onClick={onStop}>
        {w.stop}
      </button>
      {run.video && !run.transcript && (
        <Routes routes={routes} stops={progressOf(routes, run.attempts, true)} />
      )}
      {run.heard.length > 0 && <Heard run={run} />}
    </section>
  );
}

/** The newest lines first: they are the ones worth watching. */
function Heard({ run }: { run: RunState }) {
  const { w } = useWords();
  const lines = run.heard.slice(-6).reverse();
  const spoken = run.video?.spoken ?? "";
  return (
    <div className="heard">
      <h2>{w.live}</h2>
      <ul aria-live="off">
        {lines.map((c) => (
          <li key={c.start} dir={spoken ? direction(spoken) : "auto"}>
            <time dir="ltr">{clock(c.start)}</time>
            <span>{c.text}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
