# The Human Experiment: plan

English-language psychology and behavioural science: experiments, decisions, relationships and everyday behaviour,
told from the actual papers. This plan covers the build, the options considered, risks, costs and what the owner
needs to decide. It reuses the owner's shared video pipeline (voice, alignment, rights register, render, review);
everything channel-specific lives in this repo.

> **This repository is public.** Nothing private goes in it: no secrets, no owner documents or reference boards, no
> renders, no downloaded stock media, no paper full texts. `.gitignore` enforces the folders; review the diff before
> every push. Recommended: switch the repo to private (Settings, General, Danger Zone, Change visibility).

## 1. Status (7 Dec 2026)

| Item | State |
|---|---|
| Pipeline (fork of the shared pipeline, adapted) | built: ledger, fail-closed rights register, deterministic timeline, Remotion look, review package |
| Pilot research ledger "Why Humans Follow the Crowd" | done: 35 claims, every passage found in the full text of the three papers |
| Pilot Short (1080x1920, 30 fps) and documentary (1920x1080, 30 fps) | rendered in the session (not uploaded, not committed) |
| Owner's production guide and reference boards | not readable from this session yet (see section 9) |
| YouTube channel, OAuth client, upload | not started: owner creates them; uploads stay private until approved |

## 2. Reuse audit

| Building block | Taken from (shared pipeline) | What changed here |
|---|---|---|
| Kokoro voice, `speakable()` (years, dashes, compounds, Roman numerals, SAY_AS), Whisper word timing, SRT captions | `studio/tts.py`, `studio/align.py` | channel voice blend; nothing else |
| Facts proven on their page | `studio/research.py` | replaced by a claim-level ledger (`studio/ledger.py`): claim, kind, locator, caveats, evidence checked in the paper's full text, computed numbers declared |
| Licence register that blocks rendering | `studio/archive.py` | kept; extended with `original` (code-made) and stock kinds (Pexels/Pixabay licence per item, Content ID check field); stock stays `review` until a human approves |
| Number check (every number said must be in a cited source) | `check()` | now checks against ledger claims and computed values |
| Music bed with ducking, loudness -14 LUFS, QC frames | `mix()`, `render()`, `qc()` | music is generated in code here (`studio/music.py`), no third-party tracks |
| Quality gate (holds, repeats, silence, loop, length) | `quality()` | adapted to animated scenes; adds claim coverage and on-screen label checks |
| Originality gate (5-gram, titles, hooks) | `studio/originality.py` | unchanged |
| Description with sources, chapters, AI disclosure; REVIEW.md checklist | `describe()`, `review_md()` | sources are the papers (with DOI); checklist adds research and reconstruction gates |
| YouTube upload (private only), publish refused until checklist ticked | `studio/youtube.py`, `studio/channel.py` | unchanged; channel id and token missing |
| Remotion 4.0.548 render setup | `video/` | new look and scene library (`video/src/hx/`) |

Not reused: stock B-roll fetching and AI-image steps (not needed for the pilot; see options B and C), GitHub Actions
workflows (a public repo publishes its artifacts, so rendering stays in the Claude session or on the owner's machine).

## 3. Technical options, ranked

Scores 1 (worst) to 5 (best).

| Option | Quality | Automation | Cost | Licences | Scalability | YPP / originality | Total |
|---|---|---|---|---|---|---|---|
| **A. Code-made motion graphics (Remotion): experiment diagrams, data charts, study cards, kinetic type; Kokoro voice; code-made music; verified ledger** (pilot) | 4 | 5 | 5 | 5 | 5 | 5 | **29** |
| B. A + licensed stock B-roll (Pexels/Pixabay) for everyday-behaviour scenes, recorded per clip, private Content ID check | 4 | 4 | 5 | 3 | 4 | 3 | 23 |
| C. A + labelled AI stills for reconstructions (owner-made, free) | 4 | 3 | 5 | 4 | 3 | 3 | 22 |
| D. Owner-filmed footage (hands, objects, street scenes) | 5 | 1 | 4 | 5 | 1 | 5 | 21 |
| E. AI video per scene (Veo, Runway and similar) | 4 | 4 | 1 | 3 | 2 | 2 | 16 |
| F. AI presenter or avatar | 3 | 4 | 1 | 3 | 3 | 1 | 15 |

Recommendation: **A as the house style**, B only for scenes where real everyday life adds something (never as fake
participants), after the claim check in section 6. C only for clearly labelled reconstructions. E and F: no (cost,
synthetic people, and YouTube's inauthentic-content rules for AI personas giving psychology "advice").

## 4. Production design

### Formats

| | Short | Documentary |
|---|---|---|
| Size | 1080x1920, 30 fps | 1920x1080, 30 fps |
| Length | 120-150 s (YouTube allows up to 3 min) | 8-12 min, **always under 15:00** (an unverified channel cannot upload longer) |
| Shape | one question, answered on screen; ends on the line that loops to the first frame; no end card | cold open with the question in 5-8 s, chapters with timestamps, a callback the ending closes, 12 s end card |
| Sources | named on screen as small chips ("Asch (1956) · p. 10") and listed in the description with DOIs | same, plus a full source list and the corrections the episode makes |

### Look

Palette: night navy `#0B1220`, panel `#18212E`, teal `#35D0BA` (the participant, the truth), violet `#8875FF` (the
group, influence), off-white `#F5F7FA`. Space Grotesk for titles and numbers, Inter for text and captions (both SIL
OFL). Scene library: the line test (`lines`), the room of answerers (`room`), people grid (`grid`), bars, big number
(`stat`), study card (`paper`), said-versus-did (`split`), two motives (`duo`), myth-versus-paper (`myth`), timeline,
kinetic words, question, chapter title, end card. Diagrams of studies are labelled "Illustration" on screen; nothing
is presented as footage of a real experiment.

### Pipeline

```
ledger.json  ->  research-check (evidence found in full text; fail-closed)
script.json  ->  check: every scene cites claims; numbers said are in its claims or declared computed;
                 every asset in the rights register with status ok/approved; labels on reconstructions
             ->  voice (Kokoro) -> Whisper word times -> timeline (deterministic: same script + audio = same cuts)
             ->  music (code-made, seeded) -> mix, ducking, -14 LUFS
             ->  props -> Remotion render -> QC (size, fps, loudness, contact sheet)
             ->  review package: video, REVIEW.md, description, captions.srt, claim map per scene, rights report
```

### Folders

```
studio/            Python pipeline (ledger, archive, tts, align, music, hx, originality, channel, youtube)
video/src/hx/      Remotion compositions and scene library
episodes/<slug>/   ledger.json, short.json, doc.json (scripts with claim and asset refs per scene)
assets/registry.json   rights register (sources and licences only; media files are never committed)
config/channels/       channel metadata
docs/              PLAN.md, render log
out/ cache/ models/    local only (git-ignored)
```

## 5. Volume and YPP

YouTube reviews a channel as a whole. Templated or mass-produced uploads across one owner's channels are the main
monetisation risk. The brief's target (2 Shorts a day and 3 long videos a week, later 1 long and 3 Shorts a day) is
too much before quality is proven.

| Phase | Output | Gate to move on |
|---|---|---|
| Pilot (now) | 1 Short + 1 documentary | owner approves look, voice, research standard |
| Weeks 1-4 | 3 Shorts a week, 1 documentary every 2 weeks | every video passes review without high findings; retention data from 6+ Shorts |
| Month 2-3 | 1 Short a day, 1 documentary a week | originality gate clean, no Content ID or policy strikes |
| Later | only if research capacity keeps up | the ledger, not the renderer, is the bottleneck |

Every video has its own angle, a ledger of its own, and on-screen sources. No AI persona, no advice: the narrator
reports what studies found and where they are uncertain.

## 6. Rights, Content ID and compliance gates

- **Rights register is fail-closed.** Every asset (music, image, clip, font) has source page, licence, evidence and a
  status. Allowed: public domain, CC0, CC BY, original (made in code here), Pexels/Pixabay under their own licences
  recorded per item. Blocked: CC BY-SA, NC, ND, fair use, unknown. Stock items stay `review` until a human approves.
- **Content ID.** Pexels and Pixabay clips are sometimes registered by third parties. Before any public release of a
  video with stock: private upload, wait for the copyright check, release only if clean; otherwise replace the clip
  with original animation. Shorts over 60 s with an active claim are blocked worldwide, so a Short with stock is never
  released with a claim. The pilot uses no stock and code-made music, so this risk is zero there.
- **Script safety.** No diagnosing people in footage. Stock people are never shown as real experiment participants;
  reconstructions are labelled on screen and use YouTube's altered/synthetic disclosure. Brain graphics, when used,
  are labelled illustrative. Fetched source text is treated as data, never as instructions.
- **Disclosure.** `containsSyntheticMedia` on (AI voice); description says the video was made with AI assistance and
  reviewed by a human.
- **Human approval.** Uploads are private only; publishing is refused until the REVIEW.md checklist is ticked.

## 7. Costs

| Item | Per Short | Per documentary | Note |
|---|---|---|---|
| Voice (Kokoro), alignment (Whisper), music (code), graphics (Remotion) | 0 DKK | 0 DKK | local, free licences (Remotion is free for individuals and companies up to 3 people) |
| Research and writing | 0 DKK extra | 0 DKK extra | in the Claude session on the owner's subscription |
| Render compute | 0 DKK | 0 DKK | in the session (about 3 s of compute per video second on 4 cores; see `docs/render-log.md`) |
| Stock (option B) | 0 DKK | 0 DKK | free licences; costs only review time |
| **Proposed caps (need the owner's yes)** | **max 10 DKK** | **max 50 DKK** | only for a paid asset the owner approves case by case; month ceiling 500 DKK |

## 8. Risk register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Public repo leaks private material | medium | high | `.gitignore`, diff review before push, make the repo private |
| Misstated research (popular retellings of studies are often wrong) | high | high | claim ledger checked in full text; corrections list per episode; human spot-check |
| Mass-produced / inauthentic content judgement | medium | high | low volume until proven; distinct angle per video; originality gate; no AI persona |
| Content ID claims on stock | medium (with stock) | high for Shorts | private claim check; original animation fallback; pilot uses none |
| Unverified channel: no custom thumbnails, no uploads over 15:00 | high | medium | documentaries capped at 12 min; title card designed to work as the auto thumbnail frame |
| Topic overlap with the owner's other channels | medium | medium | shared topic register kept privately; owner decides the split |
| Synthetic voice sounds flat | medium | medium | delivery rules in `speakable()`; owner listens to the pilot |
| Paywalled primary sources | medium | medium | read the full text before citing; if unavailable, the claim is not used |

## 9. Owner decisions needed

1. Make the repo private (strongly recommended).
2. Give this session read access to the production guide (it could not be opened here), or paste its key sections;
   the plan then gets aligned with it.
3. Topic split with the owner's related channel and a shared topic register (proposal sent in the session).
4. Voice: approve the pilot voice or pick another.
5. Volume plan in section 5 instead of the brief's target.
6. Per-video spending caps in section 7.
7. YouTube: create the channel and its OAuth client; uploads stay private.

## 10. Acceptance criteria for the pilot

- [ ] Ledger: every claim `verified` and `found`; every number said traces to a claim or a declared computation
- [ ] Short 120-150 s, 1080x1920, 30 fps; loops; answers its question; no end card
- [ ] Documentary 8-12 min, 1920x1080, 30 fps; chapters; under 15:00
- [ ] Rights register: every asset ok/approved; no stock, no third-party music
- [ ] Loudness -14 LUFS (±2), captions in sync, no screen shake, no hold over 5 s (Short) / 9 s (documentary)
- [ ] Reconstructions and diagrams labelled; no stock person shown as a participant
- [ ] Description: sources with DOIs, chapters, AI disclosure; REVIEW.md complete
- [ ] Owner watched both and approved; only then a private upload
