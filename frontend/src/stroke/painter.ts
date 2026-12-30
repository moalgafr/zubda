/** Draws the dotted word on a canvas and eases it from one shape to the next. */

import { BASE, heightOf, LEFT, type Layout, LETTERS, NUQTA, RIGHT, SHORTEST } from "./shape";

export interface Scene {
  layout: Layout;
  /** Dots standing on each column of the stroke. */
  teeth: Float32Array;
  /** 0 to 1 for each column: not reached yet, or known. */
  light: Float32Array;
  /** Columns drawn in butter because a key point is selected. */
  lit: [number, number] | null;
  /** Nothing is known yet: a slow swell runs along the stroke. */
  waiting: boolean;
  /** The video can't be processed: the stroke is cut in the middle. */
  cut: boolean;
  /** The letters are the logo in one mode and only a frame in the other. */
  quiet: boolean;
}

export interface Colours {
  milk: string;
  soft: string;
  dim: string;
  butter: string;
}

/** Dots within this distance of the pointer grow, in dots. */
const REACH = 4;
const LEVELS = 5;

const approach = (from: number, to: number, share: number) =>
  Math.abs(to - from) < 0.004 ? to : from + (to - from) * share;

export class Painter {
  private readonly g: CanvasRenderingContext2D;
  private now: Layout | null = null;
  private teeth = new Float32Array(0);
  private light = new Float32Array(0);
  private cut = 0;
  private scene: Scene | null = null;
  private colours: Colours | null = null;
  private pointer: number | null = null;
  private width = 0;
  private frame = 0;
  private last = 0;
  private revealed = 0;

  constructor(
    private readonly canvas: HTMLCanvasElement,
    private readonly still: boolean,
  ) {
    this.g = canvas.getContext("2d")!;
  }

  show(scene: Scene, width: number, colours: Colours) {
    const n = scene.teeth.length;
    if (this.teeth.length !== n) {
      this.teeth = new Float32Array(n);
      this.light = new Float32Array(n);
    }
    // Text that arrives all at once rises as one sweep from the first word to the last.
    if (!this.teeth.some((t) => t > 0.5) && scene.teeth.some((t) => t > 0.5)) {
      this.revealed = performance.now();
    }
    const first = !this.scene;
    if (width !== this.width) this.now = null;
    this.scene = scene;
    this.width = width;
    this.colours = colours;
    if (first) {
      // Draw at once instead of waiting for a frame. The word starts short and stretches out.
      this.light.set(scene.light);
      const { layout } = scene;
      const shrink = this.still || scene.quiet ? 0 : (layout.columns - SHORTEST) * layout.pitch;
      this.now = {
        ...layout,
        columns: layout.columns - shrink / layout.pitch,
        offset: layout.offset && layout.offset + shrink,
      };
      this.draw(performance.now());
    }
    this.wake();
  }

  hover(x: number | null) {
    if (x === this.pointer) return;
    this.pointer = x;
    this.wake();
  }

  stop() {
    cancelAnimationFrame(this.frame);
    this.frame = 0;
  }

  private wake() {
    if (this.frame) return;
    this.last = performance.now();
    this.frame = requestAnimationFrame(this.tick);
  }

  private readonly tick = (t: number) => {
    this.frame = 0;
    if (!this.scene || !this.width) return;
    // The computer may be busy recognising speech, so waiting runs at half the frame rate.
    if (this.scene.waiting && !this.still && t - this.last < 30) {
      this.frame = requestAnimationFrame(this.tick);
      return;
    }
    // A frame can be stamped slightly earlier than the moment that asked for it.
    const moving = this.advance(Math.min(Math.max(t - this.last, 0), 60), t);
    this.last = t;
    this.draw(t);
    if (moving) this.frame = requestAnimationFrame(this.tick);
  };

  private advance(dt: number, t: number): boolean {
    const { layout, teeth, light, cut, waiting } = this.scene!;
    const ease = (ms: number) => (this.still ? 1 : 1 - Math.exp(-dt / ms));
    let moving = waiting && !this.still;

    const from = this.now ?? layout;
    const share = ease(150);
    const now: Layout = {
      pitch: approach(from.pitch, layout.pitch, share),
      offset: approach(from.offset, layout.offset, share),
      letters: approach(from.letters, layout.letters, share),
      columns: approach(from.columns, layout.columns, share),
    };
    moving ||= (Object.keys(now) as (keyof Layout)[]).some((k) => now[k] !== layout[k]);
    this.now = now;

    const c = approach(this.cut, cut ? 1 : 0, ease(160));
    moving ||= c !== (cut ? 1 : 0);
    this.cut = c;

    const rise = ease(110);
    const swept = this.still ? Infinity : ((t - this.revealed) / 700) * teeth.length;
    const near = this.pointer === null ? null : this.columnAt(this.pointer);
    for (let i = 0; i < teeth.length; i++) {
      let goal = i > swept ? 0 : teeth[i];
      if (waiting && !this.still) {
        goal = Math.max(goal, 1.7 * Math.max(0, Math.sin((i / teeth.length) * 9 - t / 420)) ** 6);
      }
      if (this.scene!.layout.letters === 1 && !this.scene!.quiet && near !== null) {
        // The bare word answers the pointer the way it will answer speech.
        goal = Math.max(goal, 4.2 * Math.exp(-(((i - near) / 2.4) ** 2)));
      }
      const v = approach(this.teeth[i], goal, rise);
      const l = approach(this.light[i], light[i], rise);
      if (v !== goal || l !== light[i] || i > swept) moving = true;
      this.teeth[i] = v;
      this.light[i] = l;
    }
    return moving;
  }

  private columnAt(x: number): number {
    const { offset, pitch, letters } = this.now!;
    return (x - offset) / pitch - LEFT.width * letters - 0.5;
  }

  private draw(t: number) {
    const { pitch, offset, letters, columns } = this.now!;
    // On its way from one shape to the next the word would outgrow the page and lose its end.
    const p = Math.min(pitch, (this.width - offset) / (LETTERS * letters + columns));
    const { lit, quiet } = this.scene!;
    const colours = this.colours!;
    const g = this.g;
    const dpr = window.devicePixelRatio || 1;
    const height = heightOf(p);
    const w = Math.round(this.width * dpr);
    const h = Math.round(height * dpr);
    if (this.canvas.width !== w || this.canvas.height !== h) {
      this.canvas.width = w;
      this.canvas.height = h;
      this.canvas.style.height = `${height}px`;
    }
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, this.width, height);

    const at = (c: number) => offset + (c + 0.5) * p;
    const row = (r: number) => (r + 0.5) * p;
    const near = this.pointer === null ? null : this.pointer;
    const swell = (x: number) => {
      if (near === null) return 1;
      const d = Math.abs(x - near) / p;
      return d < REACH ? 1 + 0.22 * (1 - d / REACH) ** 2 : 1;
    };

    // One path per brightness keeps this to a handful of fills, however many dots there are.
    const shades = Array.from({ length: LEVELS + 1 }, () => new Path2D());
    const butter = new Path2D();
    const dot = (path: Path2D, x: number, y: number, size = 1) => {
      const s = 0.52 * p * size;
      path.moveTo(x, y - s);
      path.lineTo(x + s, y);
      path.lineTo(x, y + s);
      path.lineTo(x - s, y);
      path.closePath();
    };

    // The stroke, and what stands on it.
    const start = LEFT.width * letters;
    const middle = columns / 2;
    for (let i = 0; i < this.teeth.length && i < columns; i++) {
      const gap = Math.max(0, 1 - Math.abs(i + 0.5 - middle) / 3.5) * this.cut;
      if (gap > 0.35) continue;
      const x = at(start + i);
      const size = swell(x);
      const path =
        lit && i >= lit[0] && i <= lit[1] ? butter : shades[Math.round(this.light[i] * LEVELS)];
      dot(path, x, row(BASE), size);
      dot(path, x, row(BASE + 1), size);
      const tall = this.teeth[i];
      for (let k = 0; k < tall; k++) {
        const part = Math.min(1, tall - k);
        if (part > 0.15) dot(path, x, row(BASE - 1 - k), size * part);
      }
    }

    // The letters at both ends slide out of view on narrow screens.
    const word = quiet ? new Path2D() : shades[LEVELS];
    const nuqta = new Path2D();
    const breathe = this.scene!.waiting && !this.still ? 1 + 0.08 * Math.sin(t / 300) : 1;
    for (const [part, x0] of [
      [LEFT, start - LEFT.width],
      [RIGHT, start + columns],
    ] as const) {
      for (const [c, r] of part.dots) dot(word, at(x0 + c), row(r), swell(at(x0 + c)));
      for (const [c, r] of part.nuqtas) dot(nuqta, at(x0 + c), row(r), NUQTA * 1.35 * breathe);
    }

    const mix = [colours.dim, colours.dim, colours.soft, colours.soft, colours.milk, colours.milk];
    shades.forEach((path, i) => {
      g.fillStyle = mix[i];
      g.fill(path);
    });
    if (quiet) {
      g.fillStyle = colours.soft;
      g.fill(word);
    }
    g.fillStyle = colours.butter;
    g.fill(butter);
    g.fill(nuqta);
  }
}
