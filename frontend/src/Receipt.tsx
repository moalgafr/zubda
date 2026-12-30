import { useState } from "react";
import type { Result, RouteInfo } from "./api";
import { progress } from "./forecast";
import { Icon } from "./icons";
import { Routes } from "./Routes";
import { modelName, useWords } from "./words";

/** Where the text came from, how long it took and what it cost. */
export function Facts({ result }: { result: Result }) {
  const { w, f } = useWords();
  const { transcript: t, run } = result;
  const by = t.route === "local" ? w.here : w.by(w.routes[t.route] ?? t.route);
  const how = t.origin !== "captions" ? by : t.auto ? w.byMachine : w.byPeople;
  return (
    <dl className="facts">
      <div>
        <dt>{w.textFrom}</dt>
        <dd title={t.detail}>
          {w.origin[t.origin]} <small>{how}</small>
        </dd>
      </div>
      <Translator engine={result.translation.engine} />
      <div>
        <dt>{w.took}</dt>
        <dd>
          {f.span(result.cached ? result.served_ms : run.timings.total_ms)}{" "}
          {result.cached ? (
            <small>{w.cached(f.span(run.timings.total_ms))}</small>
          ) : (
            run.transcript_cached && <small>{w.reusedText}</small>
          )}
        </dd>
      </div>
      <div>
        <dt>{w.cost}</dt>
        <dd>{f.usd(result.cached ? 0 : run.cost_usd)}</dd>
      </div>
    </dl>
  );
}

/** The same in full: every route that was tried, the time of each step, the price of each call. */
export function Workings({ result, routes }: { result: Result; routes: RouteInfo[] }) {
  const { w } = useWords();
  return (
    <section className="workings">
      {result.simulated && <p className="notice">{w.simulated}</p>}
      <details>
        <summary>
          <h2>{w.howItRan}</h2>
          <small>{w.howHint}</small>
          <Icon name="down" />
        </summary>
        <div>
          <Routes routes={routes} stops={progress(routes, result.run.attempts, false)} />
          <Times result={result} />
          <Costs result={result} />
        </div>
      </details>
    </section>
  );
}

/** The server names engines like "human captions + OPUS-MT (on this device)". */
function Translator({ engine }: { engine: string }) {
  const { w } = useWords();
  if (!engine) return null;
  const names = engine.split(" + ").map((x) => (x === "human captions" ? w.origin.captions : modelName(x.replace(/ \(.*/, ""))));
  const how = engine === "human captions" ? w.byPeople : /^[^+]*\(on this device\)$/.test(engine) && w.here;
  return (
    <div>
      <dt>{w.view.translation}</dt>
      <dd>
        {names.join(" + ")} {how && <small>{how}</small>}
      </dd>
    </div>
  );
}

/** One row per step, its bar placed where it really ran: with a hosted model two overlap. */
function Times({ result }: { result: Result }) {
  const { w, f } = useWords();
  const t = result.run.timings;
  const total = Math.max(t.total_ms, 1);
  const ran = [
    { step: "probe", from: 0, ms: t.probe_ms },
    { step: "transcript", from: t.probe_ms, ms: t.transcript_ms },
    { step: "translation", from: t.translation_from_ms, ms: t.translation_ms },
    { step: "summary", from: t.summary_from_ms, ms: t.summary_ms },
  ];
  const rows = ran.filter((r) => r.ms > 0).sort((a, b) => a.from - b.from);
  return (
    <div>
      <h3>{w.timeTitle}</h3>
      <table className="times">
        <tbody>
          {rows.map((r) => (
            <tr key={r.step}>
              <th scope="row">{w.steps[r.step]}</th>
              <td className="lane" aria-hidden>
                <i
                  style={{
                    insetInlineStart: `${(r.from / total) * 100}%`,
                    width: `max(3px, ${(r.ms / total) * 100}%)`,
                  }}
                />
              </td>
              <td className="amount">{f.span(r.ms)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row">{w.total}</th>
            <td />
            <td className="amount">{f.span(t.total_ms)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

const VOLUMES = [50, 100, 200, 500, 1000, 2000, 5000];

function Costs({ result }: { result: Result }) {
  const { w, f } = useWords();
  const { costs, cost_usd: spent, estimate_usd: hosted } = result.run;
  const [volume, setVolume] = useState(VOLUMES.indexOf(500));
  const paid = costs.filter((c) => c.usd > 0);
  const each = spent > 0 ? spent : hosted;
  return (
    <div>
      <h3>{w.costTitle}</h3>
      {paid.length === 0 ? (
        <p>{w.free}</p>
      ) : (
        <table className="costs">
          <tbody>
            {costs.map((c) => (
              <tr key={c.step + c.provider}>
                <th scope="row">{w.steps[c.step]}</th>
                <td dir="ltr">{c.provider}</td>
                <td dir="ltr">{c.usage}</td>
                <td className="amount">{f.usd(c.usd)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">{w.total}</th>
              <td />
              <td />
              <td className="amount">{f.usd(spent)}</td>
            </tr>
          </tfoot>
        </table>
      )}
      {hosted > 0 && <p>{w.hosted(f.usd(hosted))}</p>}
      {each > 0 && (
        <label className="volume">
          <span>{w.perDay}</span>
          <input
            type="range"
            min={0}
            max={VOLUMES.length - 1}
            value={volume}
            aria-valuetext={f.number(VOLUMES[volume])}
            onChange={(e) => setVolume(Number(e.target.value))}
          />
          <output>
            <b>{f.number(VOLUMES[volume])}</b> {w.perMonth(f.usd(each * VOLUMES[volume] * 30))}
          </output>
        </label>
      )}
    </div>
  );
}
