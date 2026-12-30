import { type KeyboardEvent, type PointerEvent, useEffect, useMemo, useRef, useState } from "react";
import type { Cue, KeyPoint } from "../api";
import { clock, useWords } from "../words";
import { type Colours, Painter, type Scene } from "./painter";
import { bandLayout, DOT_ROW, heardColumns, heightOf, heroLayout, LEFT, teeth, ticks } from "./shape";

const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)");

function colours(el: Element): Colours {
  const css = getComputedStyle(el);
  const get = (name: string) => css.getPropertyValue(name).trim();
  return {
    milk: get("--milk"),
    soft: get("--soft"),
    dim: get("--dim"),
    butter: get("--butter"),
  };
}

function useWidth(ref: React.RefObject<HTMLElement | null>) {
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = ref.current!;
    const seen = new ResizeObserver(([e]) => setWidth(Math.round(e.contentRect.width)));
    seen.observe(el);
    return () => seen.disconnect();
  }, [ref]);
  return width;
}

function usePainter(scene: Scene | null, width: number, theme: string) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const painter = useRef<Painter | null>(null);
  useEffect(() => {
    const p = new Painter(canvas.current!, REDUCED.matches);
    painter.current = p;
    return () => p.stop();
  }, []);
  // biome-ignore lint: the theme changes the colours read from the stylesheet
  useEffect(() => {
    if (scene && width) painter.current?.show(scene, width, colours(canvas.current!));
  }, [scene, width, theme]);
  return { canvas, painter };
}

export interface StrokeProps {
  mode: "word" | "timeline";
  theme: string;
  /** Word mode: how far it is stretched, 0 to 1. */
  stretch: number;
  duration: number;
  cues: Cue[];
  /** All the text is in, so a flat stroke means silence rather than "not heard yet". */
  complete: boolean;
  /** Share of the current step that is done, when there is no text to show yet. */
  progress: number | null;
  waiting: boolean;
  cut: boolean;
  points: KeyPoint[];
  chosen: KeyPoint | null;
  /** Position of the video, or null if it hasn't been played. */
  time: number | null;
  hits: number[];
  textAt: (time: number) => string;
  onSeek: (time: number) => void;
  onPoint: (point: KeyPoint) => void;
}

export function Stroke(props: StrokeProps) {
  const { mode, theme, stretch, duration, cues, complete, progress, waiting, cut, points } = props;
  const { chosen, time, hits, textAt, onSeek, onPoint } = props;
  const { ui, w } = useWords();
  const box = useRef<HTMLDivElement>(null);
  const width = useWidth(box);
  const [hover, setHover] = useState<number | null>(null);

  const layout = useMemo(
    () => (mode === "word" ? heroLayout(width, stretch, ui === "ar") : bandLayout(width)),
    [mode, width, stretch, ui],
  );
  const columns = mode === "word" ? Math.ceil(width / layout.pitch) : layout.columns;

  const speech = useMemo(() => {
    const known = mode === "timeline" && duration > 0;
    return {
      teeth: known ? teeth(cues, duration, columns) : new Float32Array(columns),
      heard: known && !complete ? heardColumns(cues, duration, columns) : null,
    };
  }, [mode, cues, duration, columns, complete]);

  const columnOf = (t: number) => Math.min(columns - 1, Math.floor((t / duration) * columns));
  const played = time === null || !duration ? null : columnOf(time);

  const scene = useMemo<Scene | null>(() => {
    if (!width) return null;
    const light = new Float32Array(columns).fill(1);
    if (mode === "timeline" && !complete) {
      const upTo = (progress ?? 0) * columns;
      for (let i = 0; i < columns; i++) light[i] = speech.heard?.[i] || i < upTo ? 1 : 0;
    }
    if (cut) light.fill(0.4);
    if (played !== null) for (let i = played + 1; i < columns; i++) light[i] = 0.5;
    const lit: Scene["lit"] =
      chosen && duration ? [columnOf(chosen.start), columnOf(chosen.start) + 1] : null;
    return { layout, teeth: speech.teeth, light, lit, waiting, cut, quiet: mode === "timeline" };
  }, [width, columns, layout, speech, mode, complete, progress, waiting, cut, played, chosen, duration]);

  const { canvas, painter } = usePainter(scene, width, theme);

  const start = LEFT.width * layout.letters * layout.pitch;
  const length = layout.columns * layout.pitch;
  const live = mode === "timeline" && duration > 0 && !cut;
  const timeAt = (x: number) => Math.min(1, Math.max(0, (x - start) / length)) * duration;
  const xOf = (t: number) => start + (t / duration) * length;
  const local = (e: PointerEvent) => e.clientX - box.current!.getBoundingClientRect().left;

  const move = (e: PointerEvent) => {
    const x = local(e);
    painter.current?.hover(x);
    setHover(live && x >= start && x <= start + length ? timeAt(x) : null);
  };
  const leave = () => {
    painter.current?.hover(null);
    setHover(null);
  };
  const keys = (e: KeyboardEvent) => {
    const at = time ?? 0;
    const to = {
      ArrowRight: at + 5,
      ArrowLeft: at - 5,
      PageDown: at + 60,
      PageUp: at - 60,
      Home: 0,
      End: duration - 1,
    }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    onSeek(Math.min(duration, Math.max(0, to)));
  };

  const near = hover === null ? null : points.find((p) => Math.abs(xOf(p.start) - xOf(hover)) < 9);
  const said = hover === null ? "" : (near?.title ?? textAt(hover));

  return (
    <div className="stroke" data-mode={mode} dir="ltr">
      <div
        ref={box}
        className="stroke-box"
        onPointerMove={move}
        onPointerLeave={leave}
        onClick={live ? (e) => onSeek(timeAt(local(e as unknown as PointerEvent))) : undefined}
      >
        <canvas ref={canvas} aria-hidden style={{ height: heightOf(layout.pitch) }} />
        {live && (
          <>
            <div
              className="stroke-slider"
              role="slider"
              tabIndex={0}
              aria-label={w.timeline}
              aria-valuemin={0}
              aria-valuemax={Math.round(duration)}
              aria-valuenow={Math.round(time ?? 0)}
              aria-valuetext={clock(time ?? 0)}
              onKeyDown={keys}
              style={{ left: start, width: length }}
            />
            {time !== null && <i className="playhead" style={{ transform: `translateX(${xOf(time)}px)` }} />}
            {hits.map((t) => (
              <i key={t} className="hit" style={{ left: xOf(t) }} />
            ))}
            {points.map((p, i) => (
              <button
                key={`${p.start}-${i}`}
                type="button"
                className="nuqta"
                aria-label={w.keyPoint(clock(p.start), p.title)}
                aria-pressed={p === chosen}
                style={{
                  left: xOf(p.start),
                  top: (DOT_ROW + 0.5) * layout.pitch,
                  animationDelay: `${i * 70}ms`,
                }}
                onClick={(e) => {
                  e.stopPropagation();
                  onPoint(p);
                }}
              />
            ))}
            {hover !== null && (
              <Tip x={xOf(hover)} width={width} time={clock(near?.start ?? hover)} text={said} point={!!near} />
            )}
          </>
        )}
      </div>
      {live && (
        <div className="ticks" aria-hidden>
          <span style={{ left: start }}>0:00</span>
          {ticks(duration, length).map((t) => (
            <span key={t} style={{ left: xOf(t) }}>
              {clock(t)}
            </span>
          ))}
          <span style={{ left: start + length }}>{clock(duration)}</span>
        </div>
      )}
    </div>
  );
}

function Tip({ x, width, time, text, point }: { x: number; width: number; time: string; text: string; point: boolean }) {
  const half = 160;
  const centre = Math.min(Math.max(x, half + 4), width - half - 4);
  return (
    <div className="tip" data-point={point || undefined} style={{ left: centre, width: half * 2 }}>
      <time>{time}</time>
      {text && <span dir="auto">{text}</span>}
    </div>
  );
}
