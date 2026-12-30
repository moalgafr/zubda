import { type ReactNode, useEffect, useRef, useState } from "react";
import type { RouteInfo } from "./api";
import { type Doing, onPath, reached, type Stop } from "./forecast";
import { Icon, type IconName } from "./icons";
import { useWords } from "./words";

const MARK: Partial<Record<Doing, IconName>> = {
  ok: "check",
  held: "pause",
  failed: "cross",
  nokey: "key",
  resting: "pause",
};

/** How far the path rises over a stop it doesn't use, and how low that stop hangs. */
const LIFT = 17;

/**
 * The fallback chain as a string of beads. A bead on the string is a route the video passes
 * through; one that is off, locked or resting hangs below while the string runs over it.
 */
export function Routes({
  routes,
  stops,
  onSwitch,
  onResume,
}: {
  routes: RouteInfo[];
  stops: Stop[];
  /** Given on the start page, where each bead is a switch. */
  onSwitch?: (id: string) => void;
  onResume?: (id: string) => void;
}) {
  const { w, ui } = useWords();
  // The start page shows every route there is. For one video, those that lack a key only get
  // in the way of what happened.
  const shown = onSwitch ? stops : stops.filter((s) => s.doing !== "nokey");
  const locked = stops.filter((s) => !shown.includes(s));
  // Routes that read captions always come first, whatever the order after them.
  const reading = shown.filter((s) => routes.find((r) => r.id === s.id)?.reads_captions).length;
  return (
    <div>
      {/* The string is as tall as this box, so nothing else may stand in it. */}
      <div className="routes" style={{ "--n": shown.length } as React.CSSProperties}>
        <div className="route-groups" aria-hidden>
          <span style={{ gridColumn: `span ${reading}` }}>{w.readGroup}</span>
          <span style={{ gridColumn: `span ${shown.length - reading}` }}>{w.listenGroup}</span>
        </div>
        <Thread stops={shown} />
        <ol className="route-list">
          {shown.map((s) => (
            <li key={s.id} data-doing={s.doing} data-on={onPath(s.doing) || undefined}>
              <Bead stop={s} onSwitch={onSwitch} />
              <Status stop={s} />
              {s.doing === "resting" && onResume && (
                <button type="button" className="quiet" onClick={() => onResume(s.id)}>
                  {w.tryNow}
                </button>
              )}
            </li>
          ))}
        </ol>
      </div>
      {locked.length > 0 && (
        <p className="route-locked">
          {w.needKey}{" "}
          {locked.map((s, i) => (
            <span key={s.id}>
              {i > 0 && (ui === "ar" ? "، " : ", ")}
              <bdi>{w.routes[s.id] ?? s.id}</bdi>
            </span>
          ))}
        </p>
      )}
    </div>
  );
}

function Bead({ stop, onSwitch }: { stop: Stop; onSwitch?: (id: string) => void }) {
  const { w } = useWords();
  const name = w.routes[stop.id] ?? stop.id;
  const mark = MARK[stop.doing];
  const body: ReactNode = (
    <>
      <span className="bead">{mark && <Icon name={mark} />}</span>
      <span className="route-name">{name}</span>
    </>
  );
  if (!onSwitch || stop.doing === "nokey") return <div className="route-face">{body}</div>;
  return (
    <button
      type="button"
      role="switch"
      aria-checked={stop.doing !== "off"}
      aria-label={w.useRoute(name)}
      className="route-face"
      onClick={() => onSwitch(stop.id)}
    >
      {body}
    </button>
  );
}

function Status({ stop }: { stop: Stop }) {
  const { w, f } = useWords();
  const { doing, code, detail, ms, minutes } = stop;
  let text: string;
  if (doing === "failed" || doing === "skipped") text = w.why[code] ?? code;
  else if (doing === "ok" && code) text = w.why[code] ?? code;
  else if (doing === "resting") text = w.state.resting(minutes);
  else text = w.state[doing];
  return (
    <span className="route-state" title={detail || undefined}>
      {text}
      {ms > 0 && <small>{f.span(ms)}</small>}
    </span>
  );
}

/** The string itself. Its height over each stop eases towards 0 (through) or 1 (over). */
function Thread({ stops }: { stops: Stop[] }) {
  const svg = useRef<SVGSVGElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const rtl = useWords().ui === "ar";
  const lifts = useRef<number[]>([]);
  const [, redraw] = useState(0);
  const goal = stops.map((s) => (onPath(s.doing) ? 0 : 1));
  const key = goal.join("");

  useEffect(() => {
    const el = svg.current!;
    const seen = new ResizeObserver(([e]) => {
      const { width, height } = e.contentRect;
      setSize({ width, height });
    });
    seen.observe(el);
    return () => seen.disconnect();
  }, []);

  // biome-ignore lint: `key` stands for `goal`
  useEffect(() => {
    if (lifts.current.length !== goal.length) lifts.current = [...goal];
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;
    const step = () => {
      let moving = false;
      lifts.current = lifts.current.map((v, i) => {
        const d = goal[i] - v;
        if (still || Math.abs(d) < 0.01) return goal[i];
        moving = true;
        return v + d * 0.2;
      });
      redraw((n) => n + 1);
      if (moving) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [key]);

  const { width, height } = size;
  const down = height > width;
  const long = down ? height : width;
  const n = stops.length;
  const base = LIFT + 12;
  const spot = (i: number): [number, number] => {
    const along = ((i + 0.5) / n) * long;
    const over = (lifts.current[i] ?? goal[i]) * LIFT;
    // Over a stop means above it across the page, and towards the text's edge down the page.
    if (down) return [rtl ? width - base + over : base - over, along];
    return [rtl ? width - along : along, base - over];
  };
  const path = (from: number, to: number) => {
    if (!long) return "";
    let d = "";
    for (let i = from; i <= to; i++) {
      const [x, y] = spot(i);
      if (i === from) {
        d = `M${x} ${y}`;
        continue;
      }
      const [px, py] = spot(i - 1);
      d += down
        ? `C${px} ${(py + y) / 2} ${x} ${(py + y) / 2} ${x} ${y}`
        : `C${(px + x) / 2} ${py} ${(px + x) / 2} ${y} ${x} ${y}`;
    }
    return d;
  };
  const end = reached(stops);
  const [x0, y0] = long ? spot(0) : [0, 0];
  const lead = down ? `M${x0} 0V${y0}` : `M${rtl ? width : 0} ${y0}H${x0}`;
  return (
    <svg ref={svg} className="route-string" aria-hidden>
      <path className="string-later" d={path(Math.max(end, 0), n - 1)} />
      {long > 0 && end >= 0 && <path className="string-now" d={lead + path(0, end)} />}
    </svg>
  );
}
