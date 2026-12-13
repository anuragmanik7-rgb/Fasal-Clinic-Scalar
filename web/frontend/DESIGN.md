# Fasal Clinic web UI: design plan

## Subject, audience, job
A crop doctor for Indian smallholder farmers. They use phones outdoors and read in one of 11 languages, several scripts.
The page has one job: photograph a sick leaf (or describe it) and get the disease, a safe treatment, the weather and
the mandi price in your own language. You can listen to it and keep a PDF.

## Concept: the farm diorama (approved by the client over the earlier bench)
An isometric model of an Indian farm on a board, built like an architect's model. The five agents are five places on
the farm, and a kisan drone carries the request around them on a clockwise loop:
1. Orchestrator: the irrigation junction by the farmer's hut. A sluice gate lifts to route water into the field
   (photo route) or past it (text only).
2. Vision: the paddy field. The drone hovers over the sick plant and scans it.
3. Knowledge: the weather mast, the KVK records office and the mandi stall (weather, ICAR records, prices).
4. Compliance: the checkpost on the farm road. The boom barrier lifts for safe advice and stays down, with a red lamp,
   when a banned pesticide is found.
5. Output: the village square. The loudspeaker horns announce, and the advice slip is pinned on the noticeboard.

The figure is the progress bar. It is the only bold, moving thing on the page. The slip on the noticeboard becomes the
result card below it.

## Colour: the palette is made of crops
| Token     | Light   | Dark    | Use |
|-----------|---------|---------|-----|
| paper     | #ECEFE6 | #0F1530 | page ground: pale rice-paper, cool green-grey, not cream |
| card      | #F7F8F3 | #161D3D | instrument plate, slip |
| ink       | #1E2A5A | #E4E8F6 | neel (indigo): text and figure line work |
| ink-soft  | #56608C | #A9B1D6 | secondary text |
| rule      | #C9CFBF | #2A3360 | hairlines, field borders |
| haldi     | #D99A00 | #F2B71F | turmeric: the single accent (primary action, the lit part, progress) |
| dhaan     | #2E6B3F | #6CC08A | paddy green: healthy / safe |
| laterite  | #B23A28 | #EE7B63 | red soil: banned pesticide, errors only |

## Type
Anek by Ek Type, an Indian foundry. It is one variable family with a width axis, designed for parity across Latin,
Devanagari, Bangla, Gurmukhi, Gujarati, Kannada, Odia, Tamil and Telugu, so every language gets the same voice.
- Display: wdth 75, wght 700, condensed like hand-painted shop-shutter lettering. 64/60 desktop, 44/42 phone.
- Headings: wdth 87.5, wght 600, 28 and 21.
- Body: wdth 100, wght 400, 17/1.6 (Indic matras need the extra lead). Labels 15/1.4 wght 500.
- Numbers: wght 600 with tabular figures.

## Layout
Desktop: 12-column grid, 1200 max.
```
[wordmark]                         [language ▾]  [phone 1800-180-1551]
[headline, 5 cols ]  [Fig 1: the bench, 7 cols, card with corner labels]
[photo well        ]  [legend: the 5 stations with live state          ]
[what do you see   ]
[chips             ]
[state][district][📍]
[offline]  [Get advice]
──────────────── the slip (result) ──────────────────────────────────
[diagnosis, confidence, health] [what to do 1..n, weather, mandi, listen, pdf] [follow-up]
──────────────────────────────────────────────────────────────────────
[this season]                      [talk to a person: helplines, KVK]
```
Phone: one column. Form first, then the bench, which follows the carriage by panning its viewBox.
A sticky "Get advice" bar sits at the bottom. Text is left-aligned everywhere.

## Principles
1. The machine is the explanation and the progress indicator. Everything else stays quiet, flat and typographic.
2. Farmer-first legibility: body 17px, 48px targets, native-script language names, an icon always paired with a word.
3. Printed-matter vernacular for results: the slip has a perforated edge and ruled rows. Compliance is a rubber-stamp
   seal, the one stamp-like treatment on the page.
4. One accent. Haldi marks the next action and the moving part. Laterite appears only when something is wrong.

## Review against the generic defaults
- I avoided cream + terracotta and black + acid green. The crop palette (neel, haldi, dhaan, laterite) comes from the
  subject.
- I avoided Inter/Playfair (the tool's suggestion). Anek is chosen for multi-script parity, which this brief needs.
- No uppercase eyebrows, no numbered 01/02 markers (the form is not a strict sequence), no gradient washes,
  no identical card grid. The treatment steps are numbered because they are a sequence.
- Text left, visual right is a common split. It stays because the form must come first for the farmer's job, but the
  figure is a working instrument rather than a picture, and on phones it becomes the live progress view.
