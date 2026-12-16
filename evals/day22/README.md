# Day 22 study corpus

## Space-Based Astronomy: An Educator Guide with Activities

- Local source file: `corpus/space-based-astronomy.pdf`
- Publisher: National Aeronautics and Space Administration (NASA)
- NASA Technical Reports Server record: <https://ntrs.nasa.gov/citations/20010048009>
- Report number: NASA/EG-2001-01-122-HQ
- Audience stated in the PDF: Grades 5–8
- Rights notice: the PDF's third page states that the publication is in the public domain,
  is not protected by copyright, and may be duplicated without permission. The NASA record
  also identifies it as a U.S. government work with public use permitted.

Retain this source and rights information when redistributing the PDF. Before including
material credited to third parties, check those credits separately. Do not use NASA names,
insignia, or branding in a way that suggests NASA endorses this project.

NASA's current AI usage guidance says AI-generated outputs must not attribute information
directly to NASA or imply NASA endorsement. Keep user-facing citations tied to the study guide
and page, and review this requirement before any public deployment.

This is the Day 22 evaluation corpus, not training data. The planned evaluation asks English,
Hindi, and Hinglish questions against this English-language source; that tests cross-language
retrieval and generation, not Hindi-source parsing.

## Initial parser check

The current `pypdf` parser reads 106 pages and returns about 191,500 characters, but 3 pages
are empty and 8 have fewer than 100 characters. Visual inspection of a body page showed a
two-column layout. `pypdf` kept the columns in order but lost spaces in several places; an OCR
trial restored spaces but interleaved the columns. Most low-text pages are covers or graphics.
The existing pipeline has no OCR fallback. Do not treat a successful ingestion job alone as
proof that all useful content was captured; inspect retrieved chunks and citations against the
PDF pages.

The PDF includes a two-part color worksheet table, but its cells are blank. It can test table
structure extraction, not questions about table values. Add a populated table source if the
Day 22 evaluation requires value lookup from a table-heavy document.

## Ingestion and retrieval checkpoint

The guide was uploaded to a dedicated Day 22 test tenant and ingested successfully: 106 pages,
190,677 cleaned characters, and 145 chunks. This confirms the current pipeline accepts the file;
it does not establish answer quality. A direct search for the page 13 astrophysics definition
returned that page as its top result. A color activity query returned relevant instructions on
pages 81–83. A broad telescope question also returned a top result from an unrelated activity,
so the golden set should use precise questions and measure retrieval quality instead of treating
one successful hit as validation.

The indexed text still has spacing artifacts on page 13 (for example, `moons,Sun` and
`Earth.Although`). Page citations are present in chunk metadata. Review every expected answer
against the original page before scoring generated answers. The blank color worksheet on printed
page 85 has headers but no values, so it cannot support value-lookup questions.

## Populated table source

- Study artifact: `corpus/planetary-fact-sheet-study-table.pdf`
- Generator: `build_planetary_table.py`
- Content: 20 metric rows for Mercury, Venus, Earth, the Moon, Mars, Jupiter, Saturn, Uranus,
  Neptune, and Pluto. Page 1 contains Mercury through Mars; page 2 contains Jupiter through Pluto.
- Data reference: [NASA/NSSDCA Planetary Fact Sheet - Metric](https://nssdc.gsfc.nasa.gov/planetary/factsheet/index.html),
  last updated 13 November 2026; [fact sheet notes](https://nssdc.gsfc.nasa.gov/planetary/factsheet/planetfact_notes.html)
  explain the units, Moon-specific distance values, negative rotation periods, and unknown gas-giant
  surface pressures.
- This is a project-generated transcription of factual values, not a NASA publication. It carries
  no NASA branding and does not imply NASA affiliation or endorsement.

The generated PDF parses as two pages with 3,533 extracted characters and was ingested into the
Day 22 tenant in four chunks. An authenticated English question returned Jupiter's diameter as
142,984 km with a page 2 citation. Hindi and Hinglish versions returned the same value and page
with no invalid citations. A course-name prefix in the retrieval query displaced the relevant
table chunk, so course context now stays in the model message and is excluded from search. A
follow-up question about the Moon's asterisk note cited both table pages and correctly reported
that the Moon distance and orbit values are Earth-relative.

## Golden set draft

`golden.jsonl` has 35 unique cases: 30 answerable questions across table lookups, table notes,
astronomy concepts, and guide activities; plus 5 unanswerable questions. The cases cover English,
Hindi, and Hinglish. Expected values and page references were checked against the PDFs. The original
30-case target was set after the first baseline and before prompt tuning. Five guide questions were
added later, with a final target of >=32/35 correctness, >=95% answerable faithfulness, >=28/30
relevant pages at hit@5, zero invalid citations, and exact localized refusals for all five
unanswerables.

The final retrieval/no-retrieval comparison is in `evaluation-report.json`: 35/35 retrieval
correctness, 7/35 baseline correctness, 30/30 answerable faithfulness, 30/30 relevant-page hit@5,
36 citations with zero invalid, and 5/5 exact refusals. The five slowest answers were reviewed and
all passed correctness and faithfulness judging. Mean answer-model cost was about $0.685 per 1,000
retrieval questions and p95 latency was 28.6 s. Judge costs are excluded; see the report for
per-setup results and slowest-answer details.

## API milestone

The Day 22 entry point is `POST /api/v1/study/ask`, implemented in separate study API, schema,
prompt, and orchestration-service modules. It imports `/ask`'s tenant-filtered retrieval,
context-budgeting, conversation streaming, and citation helpers; `/ask` behavior remains
unchanged. Its `course` and `response_language` (`english`, `hindi`, `hinglish`) fields are
study-specific. A course can be supplied per request, and explicit course and preference facts
were verified in cross-session memory checks. OpenAPI showed the route and schema. Live English,
Hindi, and Hinglish answers returned correct values with citations; the expanded golden evaluation
passed all 35 correctness cases, all 30 answerable faithfulness checks, and exact localized
refusal checks.
