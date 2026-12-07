import React from "react";
import { AbsoluteFill, Sequence, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { Audio } from "@remotion/media";
import { C, Caption, F, Scene, Shot, clamp, ease } from "./theme";
import { SCENES, TEXT_CARDS } from "./Scenes";

export type HXProps = {
  fps: number;
  durationInFrames: number;
  audio: string;
  title: string;
  scenes: Scene[];
  captions: Caption[];
  chapters: { title: string; start: number }[];
};

const XF = 0.4; // crossfade between shots, seconds
type Placed = { shot: Shot; start: number; end: number; key: string };

const place = (scenes: Scene[]): Placed[] => {
  const out: Placed[] = [];
  scenes.forEach((sc, i) => {
    const n = sc.shots.length;
    sc.shots.forEach((shot, k) => {
      const len = (sc.end - sc.start) / n;
      out.push({ shot, start: shot.start ?? sc.start + k * len, end: shot.end ?? sc.start + (k + 1) * len, key: `${i}-${k}` });
    });
  });
  if (out.length) out[0].start = 0; // no empty first frame
  return out;
};

// A slow drifting dot field: the room the experiments happen in. It moves by itself, never the whole frame.
const Backdrop: React.FC = () => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const t = frame / fps;
  const gap = 64;
  const dx = (t * 6) % gap, dy = (t * 3) % gap;
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      <AbsoluteFill style={{ backgroundImage: `radial-gradient(circle, rgba(138,150,168,0.16) 1.6px, transparent 2px)`,
        backgroundSize: `${gap}px ${gap}px`, backgroundPosition: `${dx}px ${dy}px` }} />
      <AbsoluteFill style={{ background: `radial-gradient(ellipse at 50% ${width < height ? 38 : 45}%, rgba(53,208,186,0.07) 0%, rgba(11,18,32,0) 55%), radial-gradient(ellipse at 50% 50%, rgba(11,18,32,0) 45%, rgba(5,9,16,0.85) 100%)` }} />
    </AbsoluteFill>
  );
};

const Chip: React.FC<{ text: string; t: number; dur: number; kind: "source" | "label" }> = ({ text, t, dur, kind }) => {
  const { width, height } = useVideoConfig();
  const v = width < height;
  const o = Math.min(interpolate(t, [0.4, 0.8], [0, 1], clamp), interpolate(t, [dur - 0.5, dur - 0.1], [1, 0], clamp));
  const pos: React.CSSProperties = kind === "label"
    ? { top: v ? 250 : 56, left: v ? 70 : 72 }
    : v ? { bottom: 300, left: 70, right: 70 } : { top: 56, right: 72 };
  return (
    <div style={{ position: "absolute", ...pos, opacity: o, display: "flex", justifyContent: kind === "source" && v ? "center" : undefined }}>
      <div style={{ display: "flex", alignItems: "center", gap: 12, padding: v ? "12px 22px" : "10px 20px", borderRadius: 999,
        background: "rgba(24,33,46,0.88)", border: `1px solid ${kind === "label" ? C.violet : C.line}` }}>
        <div style={{ width: 10, height: 10, borderRadius: "50%", background: kind === "label" ? C.violet : C.teal }} />
        <div style={{ fontFamily: F.ui, fontWeight: 500, fontSize: v ? 30 : 26, color: kind === "label" ? C.white : C.dim,
          letterSpacing: "0.02em" }}>{text}</div>
      </div>
    </div>
  );
};

const ShotView: React.FC<{ p: Placed; fps: number }> = ({ p, fps }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  // a Short loops: its first frame must already show the finished first card (the last frame leads into it)
  const off = width < height && p.start === 0 ? 3 : 0;
  const t = frame / fps + off;
  const dur = p.end - p.start + XF + off;
  const V = SCENES[p.shot.type];
  // a dip through the backdrop: the old shot is gone before the new one comes up, so two cards never overlap
  const oin = p.start === 0 ? 1 : interpolate(t, [XF * 0.45, XF], [0, 1], { ...clamp, easing: ease });
  const oout = interpolate(t, [dur - XF, dur - XF * 0.55], [1, 0], clamp);
  const o = Math.min(oin, oout);
  const z = p.start === 0 ? 1 : interpolate(t, [0, XF + 0.3], [1.015, 1], { ...clamp, easing: ease });
  return (
    <AbsoluteFill style={{ opacity: o }}>
      <AbsoluteFill style={{ transform: `scale(${z})` }}>{V ? <V shot={p.shot} t={t} dur={dur} /> : null}</AbsoluteFill>
      {p.shot.label ? <Chip text={p.shot.label} t={t} dur={dur} kind="label" /> : null}
      {p.shot.source ? <Chip text={p.shot.source} t={t} dur={dur} kind="source" /> : null}
    </AbsoluteFill>
  );
};

const Captions: React.FC<{ captions: Caption[]; hide: (t: number) => boolean }> = ({ captions, hide }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const v = width < height;
  const t = frame / fps;
  const cap = captions.find((c) => t >= c.start - 0.05 && t < c.end + 0.2);
  if (!cap || hide(t)) return null;
  const o = interpolate(t, [cap.start - 0.05, cap.start + 0.08], [0, 1], clamp);
  return (
    <div style={{ position: "absolute", left: 0, right: 0, bottom: v ? 420 : 70, display: "flex", justifyContent: "center", opacity: o,
      padding: v ? "0 70px" : "0 240px" }}>
      <div style={{ textAlign: "center", fontFamily: F.ui, fontWeight: 700, fontSize: v ? 64 : 46, lineHeight: 1.22,
        backgroundColor: "rgba(11,18,32,0.78)", borderRadius: 16, padding: v ? "10px 24px" : "8px 22px", color: C.white }}>
        {cap.words.map((w, i) => {
          const said = t >= w.start - 0.03;
          return (
            <span key={i} style={{ color: w.key ? C.teal : C.white, opacity: said ? 1 : 0.45 }}>
              {w.text}{i < cap.words.length - 1 ? " " : ""}
            </span>
          );
        })}
      </div>
    </div>
  );
};

// documentaries: the chapter name, small, in the corner for a few seconds after each chapter card
const ChapterTag: React.FC<{ chapters: { title: string; start: number }[] }> = ({ chapters }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  if (width < height) return null;
  const t = frame / fps;
  const cur = [...chapters].reverse().find((c) => t >= c.start);
  if (!cur || cur.start === 0) return null;
  const since = t - cur.start;
  const o = interpolate(since, [4.5, 5.2, 11, 11.8], [0, 1, 1, 0], clamp);
  return (
    <div style={{ position: "absolute", left: 72, bottom: 40, opacity: o * 0.85, fontFamily: F.ui, fontWeight: 700, fontSize: 22,
      letterSpacing: "0.16em", color: C.dim, textTransform: "uppercase" }}>{cur.title}</div>
  );
};

export const HX: React.FC<HXProps> = (props) => {
  const { fps } = useVideoConfig();
  const placed = place(props.scenes);
  const textCardAt = (t: number) => {
    const cur = placed.find((p) => t >= p.start && t < p.end);
    return !!cur && TEXT_CARDS.has(cur.shot.type) && cur.shot.captions !== true;
  };
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      <Backdrop />
      {placed.map((p) => {
        const from = Math.round(p.start * fps);
        const len = Math.max(1, Math.round((p.end - p.start + XF) * fps));
        return (
          <Sequence key={p.key} from={from} durationInFrames={len} premountFor={fps}>
            <ShotView p={p} fps={fps} />
          </Sequence>
        );
      })}
      <ChapterTag chapters={props.chapters} />
      <Captions captions={props.captions} hide={textCardAt} />
      {props.audio ? <Audio src={staticFile(props.audio)} /> : null}
    </AbsoluteFill>
  );
};
