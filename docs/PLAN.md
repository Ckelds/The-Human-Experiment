# The Human Experiment: plan

*Understand the mind. Understand humanity.* English-language psychology and behavioural science: experiments,
decisions, relationships and everyday behaviour, told from the papers themselves. One clear question per episode; a
relatable situation, the evidence, its limits and a useful takeaway. Curious, not sensational.

This plan follows the owner's production guide (13 pages; the guide itself stays private) and covers the build, the
options considered, risks, costs and the owner's open decisions. It reuses the owner's shared video pipeline (voice,
alignment, rights register, render, review); everything channel-specific lives in this repo.

> **This repository is public.** Nothing private goes in it: no secrets, no owner documents or reference boards, no
> budget figures, no renders, no downloaded stock media, no paper full texts. `.gitignore` enforces the folders;
> review the diff before every push. Recommended: switch the repo to private (Settings, General, Danger Zone,
> Change visibility).

## 1. Status (7 Dec 2026)

| Item | State |
|---|---|
| Pipeline (fork of the shared pipeline, adapted) | built: claim ledger, fail-closed rights register, deterministic timeline, scene manifest, Remotion look, combined review, review package |
| Pilot research ledger "Why Humans Follow the Crowd" | 47 claims; every evidence passage found in the full text of the three papers |
| Pilot 1 Short (1080x1920, 30 fps) and documentary (1920x1080, 30 fps) | rendered and approved by the owner; not uploaded, not committed |
| Pilot 2 "The Psychology of Quiet Confidence" | ledger of 30 claims from five sources; Short and documentary scripted with three new scene types (pair, pose, verdict) for a distinct treatment |
| YouTube channel, OAuth client | not started: the owner creates them; uploads stay private until approved |

## 2. Channel split and topic register (owner decision, binding)

- **The Human Experiment:** evidence-led behavioural science built on studies and experiments, with a research ledger.
- The owner's related history/philosophy channel: philosophy and historical example, no study claims.
- No topic runs on both channels within 6 months. The shared topic register is kept privately by the owner's studio
  session; this channel sends its topics there before starting one.
- Reserved here: conformity (this pilot), quiet confidence, why the brain chooses comfort (as evidence-led studies).

## 3. Reuse audit

| Building block | Taken from (shared pipeline) | What changed here |
|---|---|---|
| Kokoro voice, `speakable()`: years spoken natively, Voice & Delivery (tested compounds, dashes to commas, abbreviations, Roman numerals), shared SAY_AS list; Whisper word timing; SRT captions | `studio/tts.py`, `studio/align.py` | own voice (section 5); name check per scene |
| Facts proven on their page | research module | replaced by a claim-level ledger (`studio/ledger.py`) |
| Licence register that blocks rendering | `studio/archive.py` | kept; `original` (code-made) and stock kinds added; stock needs a human approval and a clean Content ID check |
| Number check | `check()` | now against ledger claims and declared computations, for narration and on-screen text |
| Foreign currency with its USD figure | `studio/money.py` | unchanged (FRED rates in code) |
| Music bed, ducking, -14 LUFS, QC frames | `mix()`, `render()`, `qc()` | music generated in code (`studio/music.py`), contact sheets |
| STORY quality gate | `quality()` | adapted to animated scenes (section 8) |
| Originality gate (5-gram, titles, hooks, structure) | `studio/originality.py` | unchanged |
| One combined post-render review | the long-form channel's `combined_review` | `studio/review.py`, on the rendered contact sheets plus Whisper transcript |
| Private upload, publish refused until the checklist is ticked | `studio/youtube.py`, `studio/channel.py` | upload also refuses without a review or with open high findings |
| Remotion 4.0.548 | `video/` | new scene library in the channel palette (`video/src/hx/`) |

Not reused yet: stock B-roll fetching (section 6), GitHub Actions workflows (a public repo publishes its artifacts,
so rendering stays in the Claude session or on the owner's machine).

## 4. Technical options, ranked

Scores 1 (worst) to 5 (best).

| Option | Quality | Automation | Cost | Licences | Scalability | YPP / originality | Total |
|---|---|---|---|---|---|---|---|
| **A. Code-made motion graphics (Remotion): experiment diagrams, data charts, study cards, kinetic type; Kokoro; code-made music; verified ledger** (pilot) | 4 | 5 | 5 | 5 | 5 | 5 | **29** |
| B. A + licensed real-people footage (Pexels/Pixabay) for everyday scenes, recorded per clip, private Content ID check | 5 | 4 | 5 | 3 | 4 | 3 | 24 |
| C. A + original synthetic fictional people for reconstructions, labelled | 4 | 3 | 3 | 4 | 3 | 3 | 20 |
| D. AI video per scene (Veo, Runway and similar) | 4 | 4 | 1 | 3 | 2 | 2 | 16 |
| E. AI presenter or avatar | 3 | 4 | 1 | 3 | 3 | 1 | 15 |

The guide plans a visual mix of roughly 40 % licensed real-people footage, 25 % synthetic fictional people, 20 %
original animation and 15 % diagrams and type, as a starting point. The pilot is 100 % original animation on purpose:
it proves the research, look and review chain first with zero rights risk. Recommendation: **A as the house style,
then B and C phased in** as below. D and E: no.

## 5. Voice

Kokoro blend `af_sarah:0.6 + bf_emma:0.4` at speed 0.95: not used by any of the owner's other channels; on the
Voice & Delivery test clip Whisper understood 96-100 % of words. One consistent, curious narrator. The owner listens
to the pilot and approves or picks another free voice.

## 6. Bringing in real-people footage (guide: about 40 %), with Content ID control

1. **Sources:** Pexels and Pixabay APIs first (key added by the owner as a secret, never in the repo); Wikimedia
   Commons, Smithsonian Open Access (CC0) and Library of Congress per item. Each clip is registered with source page,
   uploader, licence text and URL, download date, SHA-256 and `content_id: unchecked`; status `review`.
2. **Use rules:** ordinary scenes in neutral context only. Never imply that an identifiable person has a disorder,
   committed a crime or took part in a study. Sensitive situations use fictional generated characters, labelled.
3. **Rights gate:** a human approves each clip (`archive approve`); the check blocks anything else.
4. **Content ID gate:** the finished video goes up **private**; after YouTube's copyright check, each clip's
   `content_id` becomes `clear` or `claimed`. A claimed clip is replaced by original animation and the video
   re-rendered. A Short with stock is never released with an active claim (a claim on a Short over 1 minute blocks it
   worldwide). The check refuses publication until every stock item is `clear`.
5. **Phase-in:** pilot 2 adds stock to a few everyday scenes of one Short; the share grows only if claims stay at zero.

## 7. Formats and structure

| | Short | Documentary |
|---|---|---|
| Size | 1080x1920, 30 fps | 1920x1080, 30 fps |
| Length | 120-150 s (90-175 supported), about 230-320 words | 8-12 min, **always under 15:00** (an unverified channel cannot upload longer; no custom thumbnails) |
| Shape | question with stakes, relatable situation, the study, evidence and mechanism, nuance and everyday transfer, takeaway; loops to the first frame; no end card | hook, relatable scene, research, examples, mechanisms, application, conclusion; chapters; 12 s end card |
| Sources | small on-screen chips ("Asch (1956) · p. 10"); DOIs in the description | same, plus the corrections the episode makes |

Look: navy `#0B1220`, graphite `#18212E`, teal `#35D0BA`, violet `#8875FF`, off-white `#F5F7FA` (exact values);
Space Grotesk and Inter (SIL OFL); one readable caption block; key text out of the Shorts UI zones. Diagrams of
studies carry "Illustration · not footage of the study". Brain graphics, if ever used, are labelled illustrative.

## 8. Pipeline contract

```
topic (checked against the private topic register)
-> research ledger: claim, source (title, authors, year, DOI, retrieval date), evidence passages with locator,
   design and sample, strength (kind + confidence), limitations (caveats), verification status, output trace
   (scene ids in REVIEW.md claim map, timeline.json hashes)            -> research-check: passages found in full text
-> evidence-approved script (scenes cite claims; numbers traced)       -> check (fail-closed)
-> scene manifest (scenes.json: scene_id, start/end ms, narration, claim_ids, visual purpose, asset_ids,
   disclosure label, caption cues, music id, transition, rights status)
-> rights-cleared assets (registry)                                    -> narration, Whisper timing, name check
-> composition and render (deterministic from script + audio)          -> technical QA (size, fps, loudness, frames)
-> STORY gate + originality gate -> combined review (high findings fixed) -> editorial approval (owner)
-> private upload and claim review -> authorised release -> analytics
```

Ledger verification states map to the guide: `verified` = supported; `corrected` = disputed and rewritten;
`rejected` = removed; a claim without readable full text is held (not cited). A DOI alone is never validation.

## 9. Volume and YPP (owner's 3-month plan, to 7 March 2027)

- Pilot first: one Short and one documentary, approved by the owner.
- Then, during the test: **at most 1 Short a day and 1 documentary a week** (not the guide's 2 Shorts a day and
  3 documentaries a week).
- Scaling is decided on 7 March 2027 from measured results: viewed-versus-swiped, average percentage viewed, CTR,
  returning viewers and subscribers per 1,000 views.
- Every video has its own angle and ledger, on-screen sources, no AI persona and no advice: the narrator reports what
  studies found and where they are uncertain.

## 10. Costs

Marginal cost per Short and per documentary is 0 DKK with option A: Kokoro (Apache 2.0), Whisper, code-made music,
Remotion (free for individuals and companies up to 3 people), rendering in the session, research on the owner's
subscription. Stock under option B is free but costs review time. Per-video and monthly caps for any paid asset are
set by the owner privately; nothing is bought without the owner's yes. Actual cost per video is logged in
`docs/render-log.md` (compute time; DKK when anything is paid).

## 11. Risk register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Public repo leaks private material | medium | high | `.gitignore`, diff review before push, make the repo private |
| Misstated research | high | high | claim ledger checked in full text; corrections per episode; owner spot-check |
| Mass-produced / inauthentic judgement | medium | high | volume cap in section 9; own angle per video; originality gate; no persona |
| Content ID claims on stock | medium (with stock) | high for Shorts | section 6; pilot uses none |
| Unverified channel (no custom thumbnails, no uploads over 15:00) | high | medium | documentaries 8-12 min; strong first frame |
| Topic overlap with the owner's related channel | medium | medium | binding split, private topic register |
| Synthetic voice sounds flat | medium | medium | Voice & Delivery rules; owner listens |
| Paywalled primary sources | medium | medium | read the full text before citing, or hold the claim |

## 12. Owner decisions needed

1. Make the repo private (strongly recommended).
2. Approve the pilot voice (section 5), look and research standard.
3. Pexels/Pixabay keys as secrets when option B starts (section 6).
4. YouTube: create the channel and its OAuth client; uploads stay private.
5. Read access for this session to the private studio repo (topic register, shared rules), or keep relaying.

## 13. Studio rules against templated content (owner, December 2026)

| Rule | How this channel meets it |
|---|---|
| 1. Checks block, fail closed | `check` blocks rendering and upload; upload refuses without a combined review (`review.json`) or with an open high finding; a crashed review writes nothing and so counts as failed; every re-render deletes the old review, so a rewrite is reviewed again; holds, silence and length are blocking quality rules (Short holds are flags only until 14 Dec 2026, by the owner's rule) |
| 2. Originality on structure | `studio/originality.py` compares premise (angle), cold-open shape, chapter sequence, ending image, music seed and title shape with the last 10 videos of other episodes, plus 5-gram narration, title and hook checks; repeats block; the history (`history/originality.jsonl`) is committed and merged on every upload |
| 3. No template lines | scripts are written in the session from the ledger, with no example videos as style models; a cliché list in code blocks lines such as "this is the story of", "did not live to see", "and so can you"; second-person lesson cards, more than three questions in the cold open and chapters that all end on a question are blocked |
| 4. A sound of its own | registered voice `af_sarah:0.6+bf_emma:0.4`; original music generated in code with a different seed per video (a repeated seed blocks); no whoosh layer; loudness -14 LUFS checked in QC |
| 5. Pictures fit | everything is drawn in code from the script, so every named thing exists on screen by construction; any photo or clip added later must have a period date or "date unknown" and at least 1080 px on its short side, or `check` blocks it |
| 6. Shorts end on a payoff | code blocks a Short whose last two lines contain a teaser ("watch the full", "part two", "find out", "subscribe"...), and a closing loop question is allowed only after an answer line and at most 8 words |
| 7. Disclosure from the content | the description's AI line is built from what the video contains (AI voice, code animation, illustrations, fictional people, licensed media), never names a model or vendor, and "A person reviewed the video before it was published" is added only by `publish`, after every checklist box is ticked; every status write keeps `containsSyntheticMedia` set (the shared bug where scheduling dropped the AI disclosure is fixed here) |

## 14. Acceptance criteria for the pilot (guide + owner rules for every channel)

- [ ] Every material claim has evidence: ledger claims `verified` and `found`; numbers said or shown traced
- [ ] All external assets cleared (pilot: none; music original, fonts OFL)
- [ ] Reconstructions and diagrams identified on screen; no stock person shown as a participant
- [ ] Narration intelligible, captions in sync; correct aspect ratio, duration and 30 fps
- [ ] Short 120-150 s, loops, answers its question, no end card; documentary 8-12 min, chapters, under 15:00
- [ ] **Years** spoken like a native speaker (`speakable()`; captions keep digits)
- [ ] **Voice & Delivery**: writer block (CLAUDE.md) and `speakable()` rules; test clip; alignment check
- [ ] **Money**: any foreign amount has its USD figure computed in code (pilot: none spoken)
- [ ] **Names said right**: `pronounce` list, shared SAY_AS table, Whisper name check in REVIEW.md
- [ ] **STORY gate**: holds max 9 s long / 5 s Short (Short holds flag-only until 14 Dec), no same visual twice in
      a row, the hook asks the question, no dead air
- [ ] **No screen shake** (none in the scene library; transitions are dips, max 1.5 % scale settle)
- [ ] **One combined post-render review** (story, visuals, sound/metadata); every high finding fixed; listed in
      REVIEW.md
- [ ] **Originality and monetisation**: distinct angle, originality gate clean, no advice persona, own titles
- [ ] Distinct visual treatment; cost logged; no change to other channels' configurations
- [ ] Owner watched both and approved; only then a private upload
