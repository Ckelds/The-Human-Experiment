import { Easing, interpolate, useVideoConfig } from "remotion";

// Channel palette (owner's art direction): night navy, panel, teal (the participant, the truth), violet (the group,
// influence), off-white text.
export const C = {
  bg: "#0B1220",
  panel: "#18212E",
  line: "#2A3545",
  teal: "#35D0BA",
  violet: "#8875FF",
  white: "#F5F7FA",
  dim: "#8A96A8",
  faint: "#3A4658",
};
export const F = { head: "Grotesk, Inter, sans-serif", ui: "Inter, sans-serif" };

export type Shot = {
  type: string;
  start?: number;
  end?: number;
  source?: string;   // on-screen source chip, e.g. "Asch (1956) · p. 10"
  label?: string;    // "Illustration" etc.
  [k: string]: any;
};
export type Scene = { start: number; end: number; chapter: number; silent: boolean; shots: Shot[] };
export type Word = { text: string; start: number; end: number; key?: boolean };
export type Caption = { start: number; end: number; words: Word[] };

export const ease = Easing.bezier(0.33, 0, 0.2, 1);
export const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
export const fade = (t: number, delay = 0, len = 0.5) => interpolate(t, [delay, delay + len], [0, 1], { ...clamp, easing: ease });
export const rise = (t: number, delay = 0, len = 0.6, px = 26) => (1 - fade(t, delay, len)) * px;

export const useV = () => {
  const { width, height } = useVideoConfig();
  return { v: width < height, width, height };
};

// "*word*" marks an accent word in card text
export const accentParts = (s: string) => s.split(/(\*[^*]+\*)/g).filter(Boolean).map((p) => ({
  text: p.replace(/\*/g, ""), accent: p.startsWith("*"),
}));
