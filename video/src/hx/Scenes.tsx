// The Human Experiment scene library: every picture is drawn in code from the script's data, so nothing on screen is
// stock or archive footage. Diagrams of experiments carry an "Illustration" tag (set by the pipeline).
import React from "react";
import { AbsoluteFill, interpolate } from "remotion";
import { C, F, Shot, accentParts, clamp, ease, fade, rise, useV } from "./theme";

export type SceneProps = { shot: Shot; t: number; dur: number };

const Txt: React.FC<{ s: string; color?: string; accent?: string }> = ({ s, color = C.white, accent = C.teal }) => (
  <>{accentParts(s).map((p, i) => <span key={i} style={{ color: p.accent ? accent : color }}>{p.text}</span>)}</>
);

const Kicker: React.FC<{ text: string; t: number; color?: string; delay?: number }> = ({ text, t, color = C.teal, delay = 0 }) => {
  const { v } = useV();
  return (
    <div style={{ fontFamily: F.ui, fontWeight: 700, fontSize: v ? 34 : 28, letterSpacing: "0.18em", color,
      textTransform: "uppercase", opacity: fade(t, delay), transform: `translateY(${rise(t, delay)}px)` }}>{text}</div>
  );
};

// ------------------------------------------------------------------ the line test (Asch's card, drawn from data)

export const Lines: React.FC<SceneProps> = ({ shot, t }) => {
  const { v, width, height } = useV();
  const std: number = shot.standard ?? 3;
  const opts: number[] = shot.options ?? [3.75, 4.25, 3];
  const labels: string[] = shot.labels ?? ["1", "2", "3"];
  const correct: number = shot.correct ?? opts.findIndex((o) => o === std);
  const group: number | undefined = shot.group;            // index the majority picks
  const groupAt: number = shot.groupAt ?? 1.2;
  const truthAt: number | undefined = shot.truthAt;        // when the correct line lights up
  const unit = v ? 92 : 100;                                // px per inch
  const H = (x: number) => x * unit;
  const baseY = v ? height * 0.52 : height * 0.70;
  const draw = (k: number) => interpolate(t, [0.15 + k * 0.12, 0.75 + k * 0.12], [0, 1], { ...clamp, easing: ease });
  const gx = v ? 240 : width * 0.30;
  const cx0 = v ? 500 : width * 0.52;
  const gap = v ? 190 : 230;
  const lineW = v ? 16 : 14;
  const groupOn = group !== undefined ? fade(t, groupAt, 0.35) : 0;
  const truthOn = truthAt !== undefined ? fade(t, truthAt, 0.4) : 0;
  const cardW = v ? 980 : 1380, cardH = v ? 760 : 720;
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: (width - cardW) / 2, top: baseY - cardH + (v ? 170 : 130), width: cardW, height: cardH,
        borderRadius: 28, background: "rgba(24,33,46,0.92)", border: `1px solid ${C.line}`, opacity: fade(t, 0, 0.3) }} />
      {/* standard */}
      <div style={{ position: "absolute", left: gx - lineW / 2, top: baseY - H(std) * draw(0), width: lineW,
        height: H(std) * draw(0), borderRadius: 6, background: C.white }} />
      <div style={{ position: "absolute", left: gx - 120, width: 240, top: baseY + 26, textAlign: "center", fontFamily: F.ui,
        fontWeight: 700, fontSize: v ? 30 : 24, letterSpacing: "0.16em", color: C.dim, opacity: fade(t, 0.5) }}>STANDARD</div>
      <div style={{ position: "absolute", left: (gx + cx0) / 2 - 1, top: baseY - H(4.6), width: 2, height: H(4.6) + 40,
        background: C.line, opacity: fade(t, 0.2) }} />
      {opts.map((o, k) => {
        const x = cx0 + k * gap;
        const isGroup = group === k;
        const isTruth = k === correct;
        const col = isGroup && groupOn > 0 ? C.violet : isTruth && truthOn > 0 ? C.teal : C.white;
        const glow = isGroup ? groupOn : isTruth ? truthOn : 0;
        return (
          <React.Fragment key={k}>
            <div style={{ position: "absolute", left: x - lineW / 2, top: baseY - H(o) * draw(k + 1), width: lineW,
              height: H(o) * draw(k + 1), borderRadius: 6, background: col,
              boxShadow: glow ? `0 0 ${36 * glow}px ${col}` : undefined }} />
            <div style={{ position: "absolute", left: x - 60, width: 120, top: baseY + 18, textAlign: "center",
              fontFamily: F.head, fontWeight: 700, fontSize: v ? 64 : 52, color: col, opacity: fade(t, 0.6 + k * 0.1) }}>{labels[k]}</div>
          </React.Fragment>
        );
      })}
      {group !== undefined ? (
        <div style={{ position: "absolute", left: 0, right: 0, top: baseY + (v ? 140 : 110), textAlign: "center",
          fontFamily: F.ui, fontWeight: 700, fontSize: v ? 44 : 34, color: C.violet, opacity: groupOn,
          transform: `translateY(${(1 - groupOn) * 16}px)` }}><Txt s={shot.groupText ?? `The group says ${labels[group]}`} color={C.violet} accent={C.white} /></div>
      ) : null}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ the room: answers go round the table

const Person: React.FC<{ x: number; y: number; s: number; color: string; o: number; ring?: number }> = ({ x, y, s, color, o, ring = 0 }) => (
  <div style={{ position: "absolute", left: x - s / 2, top: y, width: s, height: s * 2.1, opacity: o }}>
    <div style={{ position: "absolute", left: s * 0.22, top: 0, width: s * 0.56, height: s * 0.56, borderRadius: "50%", background: color,
      boxShadow: ring ? `0 0 0 ${6 * ring}px rgba(53,208,186,0.25), 0 0 ${40 * ring}px rgba(53,208,186,0.55)` : undefined }} />
    <div style={{ position: "absolute", left: 0, top: s * 0.64, width: s, height: s * 1.3, borderRadius: `${s * 0.5}px ${s * 0.5}px ${s * 0.16}px ${s * 0.16}px`, background: color }} />
  </div>
);

export const Room: React.FC<SceneProps> = ({ shot, t }) => {
  const { v, width, height } = useV();
  const n: number = shot.n ?? 8;
  const subject: number = shot.subject ?? n - 2;
  const answer: string = shot.answer ?? "1";
  const step: number = shot.step ?? 0.32;
  const delay: number = shot.delay ?? 0.5;
  const upto: number = shot.upto ?? n;                    // how many answer (the subject included or not)
  const subjectSays: string | undefined = shot.subjectSays;
  const highlight = shot.highlight !== false;
  const s = v ? Math.min(104, (width - 120) / n * 0.78) : Math.min(150, (width - 400) / n * 0.7);
  const span = v ? width - 140 : Math.min(width - 300, n * s * 1.45);
  const x0 = (width - span) / 2 + span / n / 2;
  const y = v ? height * 0.40 : height * 0.42;
  const table = { left: (width - span) / 2 - 30, width: span + 60, top: y + s * 1.55 };
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", ...table, height: v ? 26 : 22, borderRadius: 14, background: C.panel,
        border: `1px solid ${C.line}`, opacity: fade(t, 0, 0.4) }} />
      {Array.from({ length: n }).map((_, i) => {
        const x = x0 + i * (span / n);
        const isSub = i === subject;
        const sayAt = delay + i * step;
        const said = i < upto && t >= sayAt;
        const pop = said ? interpolate(t, [sayAt, sayAt + 0.22], [0.6, 1], { ...clamp, easing: ease }) : 0;
        const text = isSub ? (subjectSays ?? "?") : answer;
        const col = isSub && highlight ? C.teal : C.faint;
        const bubbleCol = isSub ? (subjectSays && subjectSays !== answer ? C.teal : subjectSays ? C.violet : C.teal) : C.violet;
        return (
          <React.Fragment key={i}>
            <Person x={x} y={y} s={s} color={col} o={fade(t, 0.05 * i, 0.4)} ring={isSub && highlight ? fade(t, 0.6) : 0} />
            {said && (!isSub || shot.subjectSays !== undefined || shot.showQuestion) ? (
              <div style={{ position: "absolute", left: x - s * 0.45, width: s * 0.9, top: y - s * 1.05, height: s * 0.82,
                borderRadius: s * 0.24, background: isSub && !subjectSays ? "transparent" : bubbleCol,
                border: isSub && !subjectSays ? `3px dashed ${C.teal}` : undefined,
                display: "flex", alignItems: "center", justifyContent: "center", transform: `scale(${pop})`,
                fontFamily: F.head, fontWeight: 700, fontSize: s * 0.5, color: isSub && !subjectSays ? C.teal : C.bg }}>{text}</div>
            ) : null}
          </React.Fragment>
        );
      })}
      {shot.caption ? (
        <div style={{ position: "absolute", left: 60, right: 60, top: table.top + (v ? 90 : 70), textAlign: "center",
          fontFamily: F.ui, fontWeight: 500, fontSize: v ? 40 : 34, color: C.dim, opacity: fade(t, 0.4) }}><Txt s={shot.caption} color={C.dim} /></div>
      ) : null}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ grid: out of every 100 people

export const Grid: React.FC<SceneProps> = ({ shot, t }) => {
  const { v, width, height } = useV();
  const groups: { n: number; color: string; label: string }[] = shot.groups;
  const cols = 10;
  const cell = v ? 62 : 54;
  const gridW = cols * cell;
  const left = v ? (width - gridW) / 2 : width * 0.16;
  const top = v ? 290 : (height - gridW) / 2 + 10;
  const colorOf = (name: string) => ({ teal: C.teal, violet: C.violet, dim: "#5B6B82" } as Record<string, string>)[name] ?? name;
  const cells: string[] = [];
  groups.forEach((g) => { for (let i = 0; i < g.n; i++) cells.push(colorOf(g.color)); });
  const per = (shot.spread ?? 1.6) / cells.length;
  return (
    <AbsoluteFill>
      {cells.map((c, i) => {
        const r = Math.floor(i / cols), k = i % cols;
        const o = fade(t, 0.2 + i * per, 0.25);
        return <div key={i} style={{ position: "absolute", left: left + k * cell + cell * 0.12, top: top + r * cell + cell * 0.12,
          width: cell * 0.76, height: cell * 0.76, borderRadius: "50%", background: c, opacity: o, transform: `scale(${0.6 + 0.4 * o})` }} />;
      })}
      <div style={{ position: "absolute", left: v ? 80 : left + gridW + 90, right: v ? 80 : 120, top: v ? top + gridW + 60 : top + 10,
        display: "flex", flexDirection: "column", gap: v ? 26 : 34 }}>
        {groups.map((g, i) => {
          const d = (shot.delays ?? [])[i] ?? 0.6 + i * 0.5;
          return (
            <div key={i} style={{ display: "flex", alignItems: "baseline", gap: 22, opacity: fade(t, d), transform: `translateY(${rise(t, d)}px)` }}>
              <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? 72 : 76, color: colorOf(g.color), minWidth: v ? 150 : 170 }}>{g.n}</div>
              <div style={{ fontFamily: F.ui, fontWeight: 500, fontSize: v ? 38 : 36, color: C.white, lineHeight: 1.25 }}><Txt s={g.label} /></div>
            </div>
          );
        })}
        {shot.note ? <div style={{ fontFamily: F.ui, fontWeight: 500, fontSize: v ? 30 : 26, color: C.dim, opacity: fade(t, 2) }}>{shot.note}</div> : null}
      </div>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ bars

export const Bars: React.FC<SceneProps> = ({ shot, t }) => {
  const { v, width, height } = useV();
  const items: { label: string; value: number; color?: string; text?: string }[] = shot.items;
  const max: number = shot.max ?? Math.max(...items.map((i) => i.value));
  const left = v ? 80 : width * 0.14;
  const barMax = v ? width - 380 : width * 0.62;
  const top = v ? height * 0.24 : height * 0.24;
  const rowH = v ? 230 : Math.min(190, (height * 0.62) / items.length);
  return (
    <AbsoluteFill>
      {shot.title ? <div style={{ position: "absolute", left, right: 80, top: top - (v ? 120 : 110), fontFamily: F.head, fontWeight: 700,
        fontSize: v ? 54 : 50, color: C.white, opacity: fade(t, 0) }}><Txt s={shot.title} /></div> : null}
      {items.map((it, i) => {
        const d = 0.3 + i * (shot.stagger ?? 0.45);
        const p = interpolate(t, [d, d + 0.9], [0, 1], { ...clamp, easing: ease });
        const col = it.color === "violet" ? C.violet : it.color === "dim" ? "#5B6B82" : C.teal;
        const w = Math.max(10, (it.value / max) * barMax * p);
        const y = top + i * rowH;
        const shown = (it.value * p).toFixed(it.value % 1 ? 1 : 0);
        return (
          <React.Fragment key={i}>
            <div style={{ position: "absolute", left, top: y, fontFamily: F.ui, fontWeight: 500, fontSize: v ? 36 : 40, color: C.dim,
              opacity: fade(t, d - 0.2) }}>{it.label}</div>
            <div style={{ position: "absolute", left, top: y + (v ? 58 : 50), width: w, height: v ? 70 : 62, borderRadius: 12, background: col }} />
            <div style={{ position: "absolute", left: left + w + 24, top: y + (v ? 52 : 46), fontFamily: F.head, fontWeight: 700,
              fontSize: v ? 64 : 58, color: C.white, opacity: fade(t, d) }}>{it.text ?? `${shown}%`}</div>
          </React.Fragment>
        );
      })}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ one big number

export const Stat: React.FC<SceneProps> = ({ shot, t }) => {
  const { v } = useV();
  const value: number = shot.value;
  const dec: number = shot.decimals ?? (value % 1 ? 1 : 0);
  const p = interpolate(t, [0.2, 1.4], [0, 1], { ...clamp, easing: ease });
  const col = shot.color === "violet" ? C.violet : C.teal;
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", padding: v ? "0 80px" : "0 200px" }}>
      <div style={{ marginTop: v ? -260 : -40, textAlign: "center" }}>
        {shot.kicker ? <Kicker text={shot.kicker} t={t} color={C.dim} /> : null}
        <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? 250 : 230, color: col, lineHeight: 1.05,
          letterSpacing: "-0.03em" }}>{shot.prefix ?? ""}{(value * p).toFixed(dec)}{shot.suffix ?? "%"}</div>
        <div style={{ fontFamily: F.ui, fontWeight: 500, fontSize: v ? 46 : 44, color: C.white, lineHeight: 1.3, marginTop: 18,
          opacity: fade(t, 0.7), transform: `translateY(${rise(t, 0.7)}px)` }}><Txt s={shot.line} /></div>
        {shot.sub ? <div style={{ fontFamily: F.ui, fontWeight: 500, fontSize: v ? 34 : 30, color: C.dim, marginTop: 22,
          opacity: fade(t, 1.3) }}><Txt s={shot.sub} color={C.dim} /></div> : null}
      </div>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ study card

export const Paper: React.FC<SceneProps> = ({ shot, t }) => {
  const { v } = useV();
  const rows: string[] = shot.rows ?? [];
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", padding: v ? "0 60px" : "0 260px" }}>
      <div style={{ marginTop: v ? -240 : 0, width: "100%", background: C.panel, border: `1px solid ${C.line}`, borderRadius: 26,
        padding: v ? "54px 56px" : "56px 72px", opacity: fade(t, 0, 0.4), transform: `translateY(${rise(t, 0, 0.6, 40)}px)`,
        borderLeft: `10px solid ${shot.color === "violet" ? C.violet : C.teal}` }}>
        <Kicker text={shot.tag ?? "Study"} t={t} delay={0.2} />
        <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? 62 : 64, color: C.white, marginTop: 18, lineHeight: 1.12 }}>
          {shot.authors} <span style={{ color: C.dim }}>({shot.year})</span></div>
        <div style={{ fontFamily: F.ui, fontWeight: 500, fontSize: v ? 34 : 32, color: C.dim, marginTop: 16, lineHeight: 1.35,
          opacity: fade(t, 0.5) }}>{shot.title}{shot.journal ? <span style={{ fontStyle: "italic" }}> · {shot.journal}</span> : null}</div>
        <div style={{ marginTop: 34, display: "flex", flexDirection: "column", gap: 16 }}>
          {rows.map((r, i) => (
            <div key={i} style={{ display: "flex", gap: 18, alignItems: "baseline", opacity: fade(t, (shot.delays ?? [])[i] ?? 0.9 + i * 0.35),
              transform: `translateX(${(1 - fade(t, (shot.delays ?? [])[i] ?? 0.9 + i * 0.35)) * -20}px)` }}>
              <div style={{ width: 14, height: 14, borderRadius: 4, background: C.teal, flexShrink: 0, transform: "translateY(-4px)" }} />
              <div style={{ fontFamily: F.ui, fontWeight: 500, fontSize: v ? 40 : 38, color: C.white, lineHeight: 1.3 }}><Txt s={r} /></div>
            </div>
          ))}
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ said versus did

export const Split: React.FC<SceneProps> = ({ shot, t }) => {
  const { v } = useV();
  const sides = [shot.left, shot.right];
  return (
    <AbsoluteFill style={{ flexDirection: v ? "column" : "row", alignItems: "center", justifyContent: v ? "flex-start" : "center", gap: v ? 40 : 60,
      padding: v ? "330px 70px 0" : "0 170px" }}>
      {sides.map((s: any, i: number) => {
        const d = i === 0 ? 0.1 : shot.rightAt ?? 1.2;
        const col = i === 0 ? C.dim : C.violet;
        return (
          <div key={i} style={{ flex: v ? undefined : 1, width: "100%", background: C.panel, border: `1px solid ${C.line}`, borderRadius: 24,
            padding: v ? "44px 48px" : "56px 60px", opacity: fade(t, d), transform: `translateY(${rise(t, d)}px)`,
            borderTop: `8px solid ${col}` }}>
            <div style={{ fontFamily: F.ui, fontWeight: 700, fontSize: v ? 34 : 30, letterSpacing: "0.14em", color: col,
              textTransform: "uppercase" }}>{s.head}</div>
            <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? 110 : 120, color: C.white, marginTop: 10, lineHeight: 1.05 }}>{s.value}</div>
            {s.note ? <div style={{ fontFamily: F.ui, fontWeight: 500, fontSize: v ? 34 : 32, color: C.dim, marginTop: 14, lineHeight: 1.3 }}><Txt s={s.note} color={C.dim} /></div> : null}
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ two motives (or any two ideas)

const Icon: React.FC<{ kind: string; color: string; size: number }> = ({ kind, color, size }) => {
  if (kind === "people") {
    return (
      <div style={{ position: "relative", width: size * 1.6, height: size }}>
        {[0, 1, 2].map((i) => (
          <div key={i} style={{ position: "absolute", left: i * size * 0.5, top: i === 1 ? 0 : size * 0.12, width: size * 0.6 }}>
            <div style={{ width: size * 0.34, height: size * 0.34, borderRadius: "50%", background: color, margin: "0 auto", opacity: i === 1 ? 1 : 0.6 }} />
            <div style={{ width: size * 0.6, height: size * 0.5, borderRadius: `${size * 0.3}px ${size * 0.3}px 8px 8px`, background: color,
              marginTop: size * 0.05, opacity: i === 1 ? 1 : 0.6 }} />
          </div>
        ))}
      </div>
    );
  }
  // target: the wish to be right
  return (
    <div style={{ width: size, height: size, borderRadius: "50%", border: `${size * 0.09}px solid ${color}`, display: "flex",
      alignItems: "center", justifyContent: "center" }}>
      <div style={{ width: size * 0.5, height: size * 0.5, borderRadius: "50%", border: `${size * 0.09}px solid ${color}`, display: "flex",
        alignItems: "center", justifyContent: "center" }}>
        <div style={{ width: size * 0.14, height: size * 0.14, borderRadius: "50%", background: color }} />
      </div>
    </div>
  );
};

export const Duo: React.FC<SceneProps> = ({ shot, t }) => {
  const { v } = useV();
  const items: { head: string; body: string; icon: string; color?: string; at?: number }[] = shot.items;
  return (
    <AbsoluteFill style={{ flexDirection: v ? "column" : "row", alignItems: "stretch", justifyContent: "center", gap: v ? 36 : 56,
      padding: v ? "330px 70px 560px" : "220px 170px" }}>
      {items.map((it, i) => {
        const d = it.at ?? 0.2 + i * 0.9;
        const col = it.color === "violet" ? C.violet : C.teal;
        return (
          <div key={i} style={{ flex: 1, background: C.panel, border: `1px solid ${C.line}`, borderRadius: 24,
            padding: v ? "40px 46px" : "54px 56px", opacity: fade(t, d), transform: `translateY(${rise(t, d)}px)`,
            display: "flex", flexDirection: "column", gap: 22 }}>
            <Icon kind={it.icon} color={col} size={v ? 96 : 110} />
            <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? 64 : 80, color: C.white, lineHeight: 1.08 }}>{it.head}</div>
            <div style={{ fontFamily: F.ui, fontWeight: 500, fontSize: v ? 36 : 42, color: C.dim, lineHeight: 1.35 }}><Txt s={it.body} color={C.dim} accent={col} /></div>
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ what you heard versus what the paper says

export const Myth: React.FC<SceneProps> = ({ shot, t }) => {
  const { v } = useV();
  const d2 = shot.paperAt ?? 1.4;
  const strike = interpolate(t, [d2 - 0.5, d2], [0, 1], { ...clamp, easing: ease });
  return (
    <AbsoluteFill style={{ justifyContent: "center", padding: v ? "0 70px 380px" : "0 220px" }}>
      <Kicker text={shot.mythHead ?? "The retelling"} t={t} color={C.dim} />
      <div style={{ position: "relative", fontFamily: F.head, fontWeight: 500, fontSize: v ? 58 : 76, color: C.dim, marginTop: 16,
        lineHeight: 1.2, opacity: fade(t, 0.1) * (1 - 0.45 * strike) }}>
        “{shot.myth}”
        <div style={{ position: "absolute", left: 0, top: "50%", height: 5, width: `${strike * 100}%`, background: C.violet, borderRadius: 3 }} />
      </div>
      <div style={{ marginTop: v ? 70 : 60, opacity: fade(t, d2), transform: `translateY(${rise(t, d2)}px)` }}>
        <Kicker text={shot.paperHead ?? "The paper"} t={t} delay={d2} />
        <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? 64 : 86, color: C.white, marginTop: 16, lineHeight: 1.18 }}><Txt s={shot.paper} /></div>
      </div>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ timeline

export const Timeline: React.FC<SceneProps> = ({ shot, t }) => {
  const { v, width, height } = useV();
  const items: { year: string; text: string }[] = shot.items;
  const p = interpolate(t, [0.1, 1.2], [0, 1], { ...clamp, easing: ease });
  if (v) {
    const x = 170, top = height * 0.2, span = height * 0.36;
    return (
      <AbsoluteFill>
        <div style={{ position: "absolute", left: x, top, width: 6, height: span * p, background: C.line, borderRadius: 3 }} />
        {items.map((it, i) => {
          const y = top + (span * i) / Math.max(1, items.length - 1);
          const d = (shot.delays ?? [])[i] ?? 0.3 + i * 0.55;
          return (
            <div key={i} style={{ position: "absolute", left: x - 17, top: y - 17, display: "flex", alignItems: "center", gap: 36, opacity: fade(t, d) }}>
              <div style={{ width: 40, height: 40, borderRadius: "50%", background: i === items.length - 1 ? C.violet : C.teal }} />
              <div>
                <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: 76, color: C.white }}>{it.year}</div>
                <div style={{ fontFamily: F.ui, fontWeight: 500, fontSize: 38, color: C.dim, maxWidth: 680 }}>{it.text}</div>
              </div>
            </div>
          );
        })}
      </AbsoluteFill>
    );
  }
  const left = 220, right = width - 220, y = height * 0.47;
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left, top: y, height: 6, width: (right - left) * p, background: C.line, borderRadius: 3 }} />
      {items.map((it, i) => {
        const x = left + ((right - left) * i) / Math.max(1, items.length - 1);
        const d = (shot.delays ?? [])[i] ?? 0.3 + i * 0.55;
        return (
          <div key={i} style={{ position: "absolute", left: x - 200, width: 400, top: y - 17, textAlign: "center", opacity: fade(t, d),
            transform: `translateY(${rise(t, d)}px)` }}>
            <div style={{ width: 40, height: 40, borderRadius: "50%", background: i === items.length - 1 ? C.violet : C.teal, margin: "0 auto" }} />
            <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: 84, color: C.white, marginTop: 22 }}>{it.year}</div>
            <div style={{ fontFamily: F.ui, fontWeight: 500, fontSize: 34, color: C.dim, lineHeight: 1.3 }}>{it.text}</div>
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ type cards

export const Words: React.FC<SceneProps> = ({ shot, t }) => {
  const { v } = useV();
  const lines: string[] = Array.isArray(shot.text) ? shot.text : [shot.text];
  return (
    <AbsoluteFill style={{ justifyContent: "center", padding: v ? "0 80px 200px" : "0 200px" }}>
      {lines.map((l, i) => {
        const d = (shot.delays ?? [])[i] ?? i * 0.9;
        return (
          <div key={i} style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? (shot.size ?? 92) : (shot.size ?? 112), lineHeight: 1.1,
            color: C.white, letterSpacing: "-0.01em", marginTop: i ? 26 : 0, opacity: fade(t, d), transform: `translateY(${rise(t, d)}px)` }}>
            <Txt s={l} accent={shot.color === "violet" ? C.violet : C.teal} />
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

export const Question: React.FC<SceneProps> = ({ shot, t }) => {
  const { v } = useV();
  return (
    <AbsoluteFill style={{ justifyContent: "center", padding: v ? "0 80px 200px" : "0 220px" }}>
      <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? 220 : 200, color: C.violet, lineHeight: 0.8, opacity: fade(t, 0) }}>?</div>
      <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? 84 : 80, color: C.white, lineHeight: 1.12, marginTop: 30,
        opacity: fade(t, 0.25), transform: `translateY(${rise(t, 0.25)}px)` }}><Txt s={shot.text} accent={C.violet} /></div>
    </AbsoluteFill>
  );
};

export const Title: React.FC<SceneProps> = ({ shot, t }) => {
  const { v } = useV();
  const p = interpolate(t, [0.2, 0.9], [0, 1], { ...clamp, easing: ease });
  return (
    <AbsoluteFill style={{ justifyContent: "center", padding: v ? "0 80px" : "0 220px" }}>
      <Kicker text={shot.kicker ?? ""} t={t} />
      <div style={{ width: 160 * p, height: 6, background: C.teal, borderRadius: 3, marginTop: 26 }} />
      <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? 104 : 112, color: C.white, lineHeight: 1.05, marginTop: 30,
        opacity: fade(t, 0.3), transform: `translateY(${rise(t, 0.3)}px)` }}><Txt s={shot.title ?? ""} /></div>
    </AbsoluteFill>
  );
};

export const End: React.FC<SceneProps> = ({ shot, t }) => {
  const { v } = useV();
  return (
    <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", padding: v ? "0 80px" : "0 220px" }}>
      <div style={{ fontFamily: F.ui, fontWeight: 700, fontSize: 30, letterSpacing: "0.3em", color: C.teal, opacity: fade(t, 0.2) }}>THE HUMAN EXPERIMENT</div>
      <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? 76 : 72, color: C.white, textAlign: "center", marginTop: 26,
        lineHeight: 1.15, opacity: fade(t, 0.5) }}><Txt s={shot.text ?? "Every claim in this video is sourced in the description."} /></div>
      {shot.sub ? <div style={{ fontFamily: F.ui, fontWeight: 500, fontSize: 32, color: C.dim, marginTop: 26, opacity: fade(t, 0.9) }}>{shot.sub}</div> : null}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ pair: two (fictional) people side by side

type Side = { name: string; says?: string; cues?: string[]; color?: string; conf?: number; actual?: number; stamp?: string };

export const Pair: React.FC<SceneProps> = ({ shot, t }) => {
  const { v, width, height } = useV();
  const sides: Side[] = [shot.left, shot.right];
  const pick: number | undefined = shot.pick;
  const pickAt: number = shot.pickAt ?? 1.5;
  const stampAt: number = shot.stampAt ?? 2.5;
  const barsAt: number = shot.barsAt ?? 1.2;
  const colW = v ? (width - 140) / 2 : Math.min(640, width * 0.32);
  const gap = v ? 40 : 120;
  const left0 = (width - (2 * colW + gap)) / 2;
  const top = v ? 330 : height * 0.14;
  const s = v ? 230 : 170;
  return (
    <AbsoluteFill>
      {sides.map((sd, i) => {
        const x = left0 + i * (colW + gap);
        const col = sd.color === "violet" ? C.violet : sd.color === "dim" ? "#5B6B82" : C.teal;
        const chosen = pick === i ? fade(t, pickAt, 0.4) : 0;
        const d = (sd as any).at ?? 0.15 + i * 0.35;
        return (
          <div key={i} style={{ position: "absolute", left: x, top, width: colW, opacity: fade(t, d) }}>
            <div style={{ position: "relative", height: s * 2.3, display: "flex", justifyContent: "center" }}>
              <div style={{ position: "absolute", left: colW / 2 - s * 0.95, top: s * 0.05, width: s * 1.9, height: s * 1.9,
                borderRadius: "50%", border: `5px solid ${col}`, opacity: chosen, transform: `scale(${0.9 + 0.1 * chosen})` }} />
              <Person x={colW / 2} y={s * 0.3} s={s * 0.8} color={col} o={1} />
            </div>
            <div style={{ textAlign: "center", fontFamily: F.head, fontWeight: 700, fontSize: v ? 54 : 46, color: C.white, marginTop: 6 }}>{sd.name}</div>
            {sd.says ? (
              <div style={{ margin: "18px auto 0", maxWidth: colW, background: C.panel, border: `2px solid ${col}`, borderRadius: 20,
                padding: v ? "16px 20px" : "16px 24px", textAlign: "center", fontFamily: F.ui, fontWeight: 700, fontSize: v ? 40 : 36,
                color: C.white, opacity: fade(t, d + 0.4), transform: `translateY(${rise(t, d + 0.4)}px)` }}>“{sd.says}”</div>
            ) : null}
            {(sd.cues ?? []).map((c, k) => (
              <div key={k} style={{ margin: "12px auto 0", width: "fit-content", padding: "8px 18px", borderRadius: 999, border: `1px solid ${C.line}`,
                background: "rgba(24,33,46,0.9)", fontFamily: F.ui, fontWeight: 500, fontSize: v ? 38 : 30, color: C.dim,
                opacity: fade(t, d + 0.5 + k * 0.3) }}><Txt s={c} color={C.dim} accent={col} /></div>
            ))}
            {sd.conf !== undefined ? (
              <div style={{ marginTop: 22, opacity: fade(t, barsAt + i * 0.2) }}>
                {[["Confidence", sd.conf, col], ["Actual score", sd.actual ?? 0, "#5B6B82"]].map(([lab, val, c], k) => (
                  <div key={k} style={{ marginTop: 10 }}>
                    <div style={{ fontFamily: F.ui, fontWeight: 500, fontSize: v ? 28 : 26, color: C.dim }}>{lab as string}</div>
                    <div style={{ height: 22, borderRadius: 8, background: C.panel, marginTop: 6 }}>
                      <div style={{ height: 22, borderRadius: 8, background: c as string,
                        width: `${(val as number) * interpolate(t, [barsAt + k * 0.6, barsAt + k * 0.6 + 0.8], [0, 1], { ...clamp, easing: ease })}%` }} />
                    </div>
                  </div>
                ))}
              </div>
            ) : null}
            {sd.stamp ? (
              <div style={{ position: "absolute", left: 0, right: 0, top: s * 0.9, display: "flex", justifyContent: "center",
                opacity: fade(t, stampAt, 0.25), transform: `rotate(-8deg) scale(${1.25 - 0.25 * fade(t, stampAt, 0.25)})` }}>
                <div style={{ padding: "10px 22px", border: `5px solid ${sd.stamp.startsWith("-") ? C.violet : C.teal}`, borderRadius: 12,
                  fontFamily: F.head, fontWeight: 700, fontSize: v ? 40 : 40, color: sd.stamp.startsWith("-") ? C.violet : C.teal,
                  background: "rgba(11,18,32,0.85)", letterSpacing: "0.06em", textTransform: "uppercase" }}>{sd.stamp.replace(/^[-+]/, "")}</div>
              </div>
            ) : null}
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ pose: an open or closed posture, drawn with lines

// A jointed figure in a 200x300 box. Each pose is a set of joints; the figure morphs between two poses.
type J = Record<string, [number, number]>;
const BASE: J = { head: [100, 50], neck: [100, 80], hip: [100, 170], shL: [84, 90], shR: [116, 90], elL: [78, 130], elR: [122, 130],
  haL: [76, 168], haR: [124, 168], knL: [92, 222], knR: [108, 222], ftL: [90, 272], ftR: [110, 272] };
const POSES: Record<string, Partial<J>> = {
  neutral: {},
  // the classic "power pose": hands on hips, elbows out, feet apart, chin up
  hips: { head: [100, 46], shL: [80, 90], shR: [120, 90], elL: [40, 128], elR: [160, 128], haL: [80, 172], haR: [120, 172], knL: [76, 222], knR: [124, 222],
    ftL: [62, 272], ftR: [138, 272] },
  open: { elL: [62, 62], elR: [138, 62], haL: [46, 26], haR: [154, 26], knL: [80, 222], knR: [120, 222], ftL: [66, 272], ftR: [134, 272] },
  // the "low-power" pose: hunched, arms crossed, legs together
  closed: { head: [100, 64], neck: [100, 92], shL: [86, 100], shR: [114, 100], elL: [72, 132], elR: [128, 132], haL: [124, 116],
    haR: [76, 116], knL: [97, 222], knR: [103, 222], ftL: [96, 272], ftR: [104, 272] },
  slump: { head: [100, 66], neck: [100, 94], shL: [88, 102], shR: [112, 102], elL: [86, 140], elR: [114, 140], haL: [96, 168],
    haR: [104, 168], knL: [96, 222], knR: [104, 222], ftL: [94, 272], ftR: [106, 272] },
};
const joints = (name: string): J => ({ ...BASE, ...(POSES[name] ?? {}) }) as J;

export const Figure: React.FC<{ pose: string; from?: string; p: number; color: string; size: number }> = ({ pose, from = "neutral", p, color, size }) => {
  const a = joints(from), b = joints(pose);
  const P = (k: string): [number, number] => [a[k][0] + (b[k][0] - a[k][0]) * p, a[k][1] + (b[k][1] - a[k][1]) * p];
  const line = (...ks: string[]) => ks.map((k) => P(k).join(",")).join(" ");
  const st = { stroke: color, strokeWidth: 13, strokeLinecap: "round" as const, strokeLinejoin: "round" as const, fill: "none" };
  const [hx, hy] = P("head");
  return (
    <svg width={size} height={size * 1.5} viewBox="0 0 200 300">
      <circle cx={hx} cy={hy} r={24} fill={color} />
      <polyline points={line("neck", "hip")} {...st} strokeWidth={17} />
      <polyline points={line("shL", "shR")} {...st} strokeWidth={15} />
      <polyline points={line("shL", "elL", "haL")} {...st} />
      <polyline points={line("shR", "elR", "haR")} {...st} />
      <polyline points={line("hip", "knL", "ftL")} {...st} />
      <polyline points={line("hip", "knR", "ftR")} {...st} />
    </svg>
  );
};

export const Pose: React.FC<SceneProps> = ({ shot, t }) => {
  const { v } = useV();
  const poses: { pose: string; from?: string; label: string; color?: string; at?: number }[] = shot.poses;
  const size = v ? (poses.length > 1 ? 380 : 520) : (poses.length > 1 ? 360 : 440);
  return (
    <AbsoluteFill style={{ flexDirection: "row", alignItems: "center", justifyContent: "center", gap: v ? 40 : 160,
      paddingBottom: v ? 380 : 40 }}>
      {poses.map((ps, i) => {
        const d = ps.at ?? 0.3 + i * (shot.stagger ?? 0.8);
        const p = interpolate(t, [d, d + 0.9], [0, 1], { ...clamp, easing: ease });
        const col = ps.color === "violet" ? C.violet : ps.color === "dim" ? "#5B6B82" : C.teal;
        return (
          <div key={i} style={{ textAlign: "center", opacity: ps.from ? fade(t, 0) : fade(t, d - 0.3) }}>
            <Figure pose={ps.pose} from={ps.from} p={p} color={col} size={size} />
            <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? 44 : 44, color: C.white, marginTop: 10 }}><Txt s={ps.label} /></div>
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ verdict: an original claim against the replication

export const Verdict: React.FC<SceneProps> = ({ shot, t }) => {
  const { v } = useV();
  const rows: { text: string; result: string; ok?: boolean; at?: number }[] = shot.rows;
  return (
    <AbsoluteFill style={{ justifyContent: "center", padding: v ? "0 60px 420px" : "0 240px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", opacity: fade(t, 0) }}>
        <div style={{ fontFamily: F.ui, fontWeight: 700, fontSize: v ? 30 : 28, letterSpacing: "0.16em", color: C.dim, textTransform: "uppercase" }}>{shot.left ?? "Claimed"}</div>
        <div style={{ fontFamily: F.ui, fontWeight: 700, fontSize: v ? 30 : 28, letterSpacing: "0.16em", color: C.dim, textTransform: "uppercase" }}>{shot.right ?? "Replication"}</div>
      </div>
      {rows.map((r, i) => {
        const d = 0.3 + i * 0.4;
        const ra = r.at ?? 1.6 + i * 0.6;
        const col = r.ok ? C.teal : C.violet;
        return (
          <div key={i} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: v ? 26 : 22,
            padding: v ? "22px 26px" : "22px 30px", borderRadius: 18, background: C.panel, border: `1px solid ${C.line}`,
            opacity: fade(t, d), transform: `translateX(${(1 - fade(t, d)) * -24}px)` }}>
            <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? 44 : 50, color: C.white }}><Txt s={r.text} /></div>
            <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? 34 : 40, color: col, padding: "6px 16px",
              border: `3px solid ${col}`, borderRadius: 10, opacity: fade(t, ra, 0.25),
              transform: `scale(${1.2 - 0.2 * fade(t, ra, 0.25)})` }}>{r.result}</div>
          </div>
        );
      })}
      {shot.note ? <div style={{ fontFamily: F.ui, fontWeight: 500, fontSize: v ? 32 : 30, color: C.dim, marginTop: 26, opacity: fade(t, shot.noteAt ?? 3) }}><Txt s={shot.note} color={C.dim} /></div> : null}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ gauges: a measurement before and after (e.g. hormones)

export const Gauge: React.FC<SceneProps> = ({ shot, t }) => {
  const { v } = useV();
  const gauges: { label: string; before: number; after: number }[] = shot.gauges;
  const moveAt: number = shot.moveAt ?? 1.2;
  const r = v ? 190 : 250;
  return (
    <AbsoluteFill style={{ flexDirection: v ? "column" : "row", alignItems: "center", justifyContent: "center", gap: v ? 60 : 140,
      paddingBottom: v ? 360 : 30 }}>
      {gauges.map((g, i) => {
        const d = 0.2 + i * 0.3;
        const p = interpolate(t, [moveAt, moveAt + 1.4], [0, 1], { ...clamp, easing: ease });
        const val = g.before + (g.after - g.before) * p;
        const ang = -120 + 240 * val;  // 0..1 -> -120..120 degrees
        const stampOn = shot.stamp ? fade(t, shot.stampAt ?? moveAt + 1.8, 0.25) : 0;
        return (
          <div key={i} style={{ textAlign: "center", opacity: fade(t, d), position: "relative" }}>
            <svg width={r * 2} height={r * 1.55} viewBox="-110 -110 220 170">
              <path d="M -95 55 A 110 110 0 1 1 95 55" fill="none" stroke={C.line} strokeWidth={14} strokeLinecap="round" transform="scale(0.9)" />
              {Array.from({ length: 9 }).map((_, k) => {
                const a = (-120 + 30 * k - 90) * Math.PI / 180;
                return <line key={k} x1={Math.cos(a) * 78} y1={Math.sin(a) * 78} x2={Math.cos(a) * 88} y2={Math.sin(a) * 88} stroke={C.dim} strokeWidth={3} />;
              })}
              <line x1={0} y1={0} x2={0} y2={-80} stroke={i % 2 ? C.violet : C.teal} strokeWidth={7} strokeLinecap="round" transform={`rotate(${ang})`} />
              <circle r={12} fill={C.white} />
            </svg>
            <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? 52 : 50, color: C.white, marginTop: -6 }}><Txt s={g.label} /></div>
            {shot.stamp ? (
              <div style={{ position: "absolute", left: 0, right: 0, top: r * 0.55, display: "flex", justifyContent: "center",
                opacity: stampOn, transform: `rotate(-8deg) scale(${1.25 - 0.25 * stampOn})` }}>
                <div style={{ padding: "8px 20px", border: `5px solid ${C.violet}`, borderRadius: 12, fontFamily: F.head, fontWeight: 700,
                  fontSize: v ? 44 : 40, color: C.violet, background: "rgba(11,18,32,0.88)", textTransform: "uppercase", letterSpacing: "0.06em" }}>{shot.stamp}</div>
              </div>
            ) : null}
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ meeting: who talks, who answers first, who gets status

export const Meeting: React.FC<SceneProps> = ({ shot, t }) => {
  const { v, width, height } = useV();
  const n: number = shot.n ?? 4;
  const names: string[] = shot.names ?? [];
  const star: number | undefined = shot.star;
  const starAt: number = shot.starAt ?? 99;
  const beats: { who: number; at: number; kind: string; text?: string; len?: number }[] = shot.beats ?? [];
  const s = v ? Math.min(170, (width - 160) / n * 0.75) : 190;
  const span = v ? width - 120 : Math.min(width - 360, n * s * 1.7);
  const x0 = (width - span) / 2 + span / n / 2;
  const y = v ? height * 0.36 : height * 0.40;
  const glow = star !== undefined ? fade(t, starAt, 0.5) : 0;
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: (width - span) / 2 - 20, width: span + 40, top: y + s * 1.95, height: 24, borderRadius: 12,
        background: C.panel, border: `1px solid ${C.line}` }} />
      {Array.from({ length: n }).map((_, i) => {
        const x = x0 + i * (span / n);
        const isStar = star === i;
        const dim = star !== undefined && !isStar ? 1 - 0.45 * glow : 1;
        const col = isStar && glow > 0 ? C.teal : i === shot.focus ? C.teal : "#5B6B82";
        const mine = beats.filter((b) => b.who === i && t >= b.at && t < b.at + (b.len ?? 1.6));
        return (
          <React.Fragment key={i}>
            <div style={{ opacity: dim }}><Person x={x} y={y} s={s} color={col} o={1} ring={isStar ? glow : 0} /></div>
            {names[i] ? <div style={{ position: "absolute", left: x - 140, width: 280, top: y + s * 2.1 + 24, textAlign: "center",
              fontFamily: F.ui, fontWeight: 700, fontSize: v ? 32 : 30, color: C.dim, opacity: dim }}>{names[i]}</div> : null}
            {mine.map((b, k) => {
              const o = Math.min(fade(t, b.at, 0.2), interpolate(t, [b.at + (b.len ?? 1.6) - 0.25, b.at + (b.len ?? 1.6)], [1, 0], clamp));
              const sc = 0.7 + 0.3 * fade(t, b.at, 0.2);
              const label = b.kind === "first" ? "1st" : b.kind === "talk" ? "" : (b.text ?? "");
              return (
                <div key={k} style={{ position: "absolute", left: x - s, width: s * 2, top: y - s * 0.95, display: "flex", justifyContent: "center",
                  opacity: o, transform: `scale(${sc})` }}>
                  <div style={{ minWidth: s * 0.9, padding: "10px 18px", borderRadius: 18, background: b.kind === "claim" ? C.violet : C.panel,
                    border: `2px solid ${b.kind === "claim" ? C.violet : C.teal}`, fontFamily: F.head, fontWeight: 700, fontSize: v ? 34 : 34,
                    color: b.kind === "claim" ? C.bg : C.white, textAlign: "center", display: "flex", gap: 8, justifyContent: "center", alignItems: "center" }}>
                    {b.kind === "talk" ? [0, 1, 2].map((w) => (
                      <div key={w} style={{ width: 10, borderRadius: 5, background: C.teal,
                        height: 14 + 18 * Math.abs(Math.sin((t - b.at) * 9 + w * 1.3)) }} />
                    )) : label}
                  </div>
                </div>
              );
            })}
            {isStar ? (
              <div style={{ position: "absolute", left: x - 60, width: 120, top: y - s * 1.75, textAlign: "center", fontSize: s * 0.6,
                color: C.teal, opacity: glow, transform: `translateY(${(1 - glow) * 20}px)`, fontFamily: F.head, fontWeight: 700 }}>
                <svg width={s * 0.7} height={s * 0.7} viewBox="0 0 24 24"><path fill={C.teal} d="M12 2l2.9 6.9 7.1.6-5.4 4.7 1.7 7-6.3-3.9-6.3 3.9 1.7-7L2 9.5l7.1-.6z" /></svg>
              </div>
            ) : null}
          </React.Fragment>
        );
      })}
      {shot.caption ? <div style={{ position: "absolute", left: 60, right: 60, top: y + s * 2.1 + (v ? 100 : 90), textAlign: "center",
        fontFamily: F.ui, fontWeight: 500, fontSize: v ? 40 : 36, color: C.dim, opacity: fade(t, shot.captionAt ?? 0.4) }}><Txt s={shot.caption} color={C.dim} /></div> : null}
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ scoreboard: claimed confidence, then the real score

export const Scoreboard: React.FC<SceneProps> = ({ shot, t }) => {
  const { v } = useV();
  const rows: { name: string; conf: number; actual: number; color?: string; stamp?: string }[] = shot.rows;
  const revealAt: number = shot.revealAt ?? 2.0;
  return (
    <AbsoluteFill style={{ justifyContent: "center", padding: v ? "0 60px 380px" : "0 260px" }}>
      <div style={{ display: "flex", gap: 30, marginBottom: 20, fontFamily: F.ui, fontWeight: 700, fontSize: v ? 28 : 26, letterSpacing: "0.12em",
        textTransform: "uppercase", opacity: fade(t, 0) }}>
        <span style={{ color: C.violet }}>■ How good they said they were</span>
        <span style={{ color: C.teal, opacity: fade(t, revealAt) }}>■ Real score</span>
      </div>
      {rows.map((r, i) => {
        const d = 0.2 + i * 0.3;
        const pc = interpolate(t, [d, d + 0.8], [0, 1], { ...clamp, easing: ease });
        const pa = interpolate(t, [revealAt + i * 0.25, revealAt + i * 0.25 + 0.9], [0, 1], { ...clamp, easing: ease });
        const st = r.stamp ? fade(t, (shot.stampAt ?? revealAt + 1.4) + i * 0.3, 0.25) : 0;
        return (
          <div key={i} style={{ position: "relative", marginTop: v ? 30 : 26, opacity: fade(t, d) }}>
            <div style={{ fontFamily: F.head, fontWeight: 700, fontSize: v ? 44 : 44, color: C.white }}>{r.name}</div>
            <div style={{ height: 30, marginTop: 8, borderRadius: 10, background: C.panel }}>
              <div style={{ height: 30, width: `${r.conf * pc}%`, borderRadius: 10, background: C.violet }} /></div>
            <div style={{ height: 30, marginTop: 8, borderRadius: 10, background: C.panel }}>
              <div style={{ height: 30, width: `${r.actual * pa}%`, borderRadius: 10, background: C.teal }} /></div>
            {r.stamp ? <div style={{ position: "absolute", right: 0, top: -6, opacity: st, transform: `rotate(-6deg) scale(${1.2 - 0.2 * st})`,
              padding: "6px 16px", border: `4px solid ${r.stamp.startsWith("-") ? C.violet : C.teal}`, borderRadius: 10, fontFamily: F.head, fontWeight: 700,
              fontSize: v ? 34 : 32, color: r.stamp.startsWith("-") ? C.violet : C.teal, background: "rgba(11,18,32,0.88)", textTransform: "uppercase" }}>
              {r.stamp.replace(/^[-+]/, "")}</div> : null}
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

export const SCENES: Record<string, React.FC<SceneProps>> = {
  lines: Lines, room: Room, grid: Grid, bars: Bars, stat: Stat, paper: Paper, split: Split, duo: Duo, myth: Myth,
  timeline: Timeline, words: Words, question: Question, title: Title, end: End, pair: Pair, pose: Pose, verdict: Verdict, gauge: Gauge, meeting: Meeting, scoreboard: Scoreboard,
};
export const TEXT_CARDS = new Set(["words", "question", "title", "end", "myth", "paper", "split", "duo", "stat"]);
