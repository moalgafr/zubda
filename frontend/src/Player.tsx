import { useCallback, useEffect, useImperativeHandle, useRef, useState } from "react";
import type { Video } from "./api";
import { Icon } from "./icons";
import { clock, useWords } from "./words";

/** The part of YouTube's player API that we use. */
interface YTPlayer {
  seekTo(seconds: number, allowSeekAhead: boolean): void;
  playVideo(): void;
  getCurrentTime(): number;
  destroy(): void;
}
interface YTApi {
  Player: new (
    el: HTMLElement,
    options: {
      host: string;
      videoId: string;
      width: string;
      height: string;
      playerVars: Record<string, string | number>;
      events: {
        onReady: () => void;
        onStateChange: (e: { data: number }) => void;
        onError: (e: { data: number }) => void;
      };
    },
  ) => YTPlayer;
}
declare global {
  interface Window {
    YT?: YTApi;
    onYouTubeIframeAPIReady?: () => void;
  }
}

const PLAYING = 1;

/** YouTube plays only inside pages that have a web address, so one opened as a file links out. */
const EMBEDS = window.location.protocol !== "file:";

let loading: Promise<YTApi> | null = null;

/** Loaded on the first click, so opening a result contacts YouTube only for the thumbnail. */
function loadApi(): Promise<YTApi> {
  loading ??= new Promise<YTApi>((resolve, reject) => {
    window.onYouTubeIframeAPIReady = () => resolve(window.YT!);
    const script = document.createElement("script");
    script.src = "https://www.youtube.com/iframe_api";
    script.onerror = () => {
      loading = null;
      reject(new Error("player"));
    };
    document.head.append(script);
  });
  return loading;
}

export interface PlayerControls {
  seek: (time: number) => void;
}

export function Player({
  video,
  time,
  onTime,
  controls,
}: {
  video: Video;
  time: number | null;
  onTime: (time: number) => void;
  controls: React.Ref<PlayerControls>;
}) {
  const { w, ui } = useWords();
  const frame = useRef<HTMLDivElement>(null);
  const player = useRef<YTPlayer | null>(null);
  const ready = useRef(false);
  const wanted = useRef(0);
  const [phase, setPhase] = useState<"poster" | "open" | "refused">("poster");
  const poll = useRef(0);

  const follow = useCallback(
    (playing: boolean) => {
      window.clearInterval(poll.current);
      if (playing) {
        poll.current = window.setInterval(() => onTime(player.current?.getCurrentTime() ?? 0), 250);
      }
    },
    [onTime],
  );

  useEffect(
    () => () => {
      window.clearInterval(poll.current);
      player.current?.destroy();
      player.current = null;
    },
    [],
  );

  const open = useCallback(
    async (at: number) => {
      wanted.current = at;
      if (!EMBEDS) return;
      if (player.current) {
        if (ready.current) {
          player.current.seekTo(at, true);
          player.current.playVideo();
        }
        return;
      }
      setPhase("open");
      try {
        const yt = await loadApi();
        if (player.current || !frame.current) return;
        const slot = document.createElement("div");
        frame.current.replaceChildren(slot);
        player.current = new yt.Player(slot, {
          host: "https://www.youtube-nocookie.com",
          videoId: video.id,
          width: "100%",
          height: "100%",
          playerVars: { autoplay: 1, playsinline: 1, rel: 0, hl: ui, start: Math.floor(at) },
          events: {
            onReady: () => {
              ready.current = true;
              if (Math.abs(wanted.current - at) > 1) player.current?.seekTo(wanted.current, true);
              player.current?.playVideo();
            },
            onStateChange: (e) => follow(e.data === PLAYING),
            onError: () => {
              follow(false);
              setPhase("refused");
            },
          },
        });
      } catch {
        setPhase("refused");
      }
    },
    [video.id, ui, follow],
  );

  useImperativeHandle(controls, () => ({ seek: open }), [open]);

  const link = `https://www.youtube.com/watch?v=${video.id}&t=${Math.floor(time ?? 0)}s`;
  const onYouTube = w.onYouTube(time ? clock(time) : null);
  return (
    <div className="player" data-phase={phase}>
      {/* React never touches what is inside: YouTube's script replaces it with its own frame. */}
      <div ref={frame} className="player-frame" hidden={phase !== "open"} />
      {phase !== "open" && (
        <img
          src={`https://i.ytimg.com/vi/${video.id}/hqdefault.jpg`}
          alt=""
          loading="lazy"
          onError={(e) => {
            e.currentTarget.hidden = true; // offline: an empty frame beats a broken picture
          }}
        />
      )}
      {!EMBEDS && (
        <a className="player-play" href={link} target="_blank" rel="noreferrer">
          <Icon name="play" />
          <span className="player-note">{onYouTube}</span>
        </a>
      )}
      {EMBEDS && phase === "poster" && (
        <button type="button" className="player-play" aria-label={w.play} onClick={() => open(time ?? 0)}>
          <Icon name="play" />
        </button>
      )}
      {phase === "refused" && (
        <p className="player-note">
          {w.cannotEmbed}{" "}
          <a href={link} target="_blank" rel="noreferrer">
            {onYouTube}
          </a>
        </p>
      )}
    </div>
  );
}
