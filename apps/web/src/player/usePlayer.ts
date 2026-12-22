// The audio element drives everything (spec 15.3): the player reads its time and never leads it.
import { useEffect, useState } from "react";

export const SPEEDS = [0.75, 1, 1.25, 1.5] as const;

/** The media element is outside React, so it is changed directly. */
function apply(element: HTMLMediaElement | null, change: Partial<HTMLMediaElement>) {
  if (element) Object.assign(element, change);
}

export function usePlayer(src: string, durationS: number, onEnded: () => void = () => {}) {
  // A callback ref kept in state, so render never reads a ref.
  const [audio, setAudio] = useState<HTMLAudioElement | null>(null);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);
  const [seekVersion, setSeekVersion] = useState(0);

  // Smoother than timeupdate (about 4 Hz), so word highlights follow speech.
  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    const tick = () => {
      setTime(audio?.currentTime ?? 0);
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, audio]);

  const seek = (t: number) => {
    const next = Math.min(Math.max(t, 0), durationS);
    apply(audio, { currentTime: next }); // audio first, then what follows it
    setTime(next);
    setSeekVersion((version) => version + 1);
  };
  const play = () =>
    audio?.play().then(
      () => setPlaying(true),
      () => setFailed(true),
    );
  const pause = () => {
    audio?.pause();
    setPlaying(false);
  };

  return {
    seekVersion,
    time,
    playing,
    failed,
    play,
    pause,
    toggle: () => (playing ? pause() : void play()),
    seek,
    skip: (delta: number) => seek(time + delta),
    setRate: (rate: number) => {
      apply(audio, { playbackRate: rate });
    },
    changeVolume: (delta: number) => {
      if (audio) apply(audio, { volume: Math.min(1, Math.max(0, audio.volume + delta)) });
    },
    retry: () => {
      setFailed(false);
      audio?.load();
    },
    audio: {
      ref: setAudio,
      src,
      preload: "metadata",
      onPause: () => setPlaying(false),
      onEnded: () => {
        setPlaying(false);
        onEnded();
      },
      onTimeUpdate: () => setTime(audio?.currentTime ?? 0),
      onError: () => setFailed(true),
    },
  };
}

export type Player = ReturnType<typeof usePlayer>;
