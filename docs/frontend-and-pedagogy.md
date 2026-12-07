# Learning workspace and question load

## Workspace

The top-bar gear opens model connection and appearance settings. The left sidebar
lists saved courses, with PDF course creation underneath. The reading panel and
teacher panel can be expanded/collapsed independently. They scroll independently
on desktop and stack on narrower screens. The outline remains accessible inside
the material panel while reading a lesson and talking to the teacher.

Theme (light, dark, device), accent (sage, indigo, terracotta), reading size, serif
or sans reading type, workspace balance, and portrait visibility are stored in
browser local storage. Panel expansion preferences are stored separately. These
preferences contain no API credentials or conversation text.

During a test, the library, material, teacher, past results, source viewer, and
settings controls are hidden or disabled. Server-side checks also reject lesson,
course-content, conversation, source, and history access while any test is active.
Only one test can be active in the local workspace. Refreshing resumes its issued
question snapshot without fetching study material. Leaving a test unlocks study
without awarding mastery; submitting grades it and restores the study workspace.
This is a personal study boundary, not a proctored anti-cheating system: local
files, other browser tabs, and outside resources are beyond its control.

## Natural teaching

Prompts request natural prose rather than labels such as “Socratic question:”.
Those labels are also removed from generated teaching and displayed legacy replies.
Citation quotations and learner messages are preserved verbatim. Teachers should
ask one useful question at a time, explain and give worked examples when needed,
and credit explanation, application, and reasoning demonstrated together in one
answer. There is no required separate question for each criterion.

## Question density and course organization

Retrieval with feedback and deep explanatory questions remain useful principles.
The [IES practice guide](https://ies.ed.gov/ncee/wwc/PracticeGuide/1) supports quizzing,
spacing, worked examples mixed with problem solving, and deep questions. The
[Retrieval Practice FAQ](https://www.retrievalpractice.org/faq) discusses low-stakes
retrieval, feedback, and varied question types. These sources do not establish
Coeus's numerical question-per-word formula. The following counts are provisional
product defaults that should be evaluated with real learners.

| Teaching words in a lesson | Questions in its check |
| --- | --- |
| Up to 500 | 2 |
| 501–750 | 3 |
| 751–1,000 | 4 |
| More than 1,000 | 5 |

Only the learner-facing explanation sections count; source excerpts and citations
are excluded. The calculation is a simple Unicode word-token heuristic, not a
measure of conceptual difficulty or a reliable word count for every writing system.
Complex mathematics, programming, and diagram-heavy subjects will need additional
calibration. Word count alone cannot establish an ideal assessment length.

New plans group closely related definitions and examples into coherent lessons,
usually aiming for 400–900 words of teaching and a worked example when supported
by the material. A unit usually groups 2–5 related lessons; a chapter groups units.
Short source material can have one unit and one chapter. A lesson retains a clear
objective and prerequisite gate; a definition or sentence should not become an
independent gate by itself. Existing course structure and progress are preserved.

Unit reviews select up to two questions per lesson, chapter/course reviews select
one per lesson, and due recall selects up to two. Reviews continue to represent
every lesson in scope, instead of multiplying its entire bank at every hierarchy
level. Old five-question banks are retained and sampled. Selection prioritizes
known mistakes, and questions not revisited do not erase pending remediation.

The 80% exact-set threshold is unchanged. With two, three, or four questions, whole
question scoring requires all answers to be correct; with five, four suffice.
Broader reviews remain diagnostic and do not provide psychometric proof of mastery.

## Validation and practical limits

Python integration tests cover content-based counts, legacy-bank preservation,
retained misconceptions, natural tone, active-test API access restrictions,
cancel/submit behavior, and resume after restart. Node tests cover the actual
frontend initialization, model selection, independent panel controls, appearance
persistence, settings availability, and restoring an active test without loading
the teacher or lesson. These use a simulated DOM, not computed browser layout.

Browser inspection could not be completed: the browser connector was unavailable,
and native Firefox control stopped because Windows browser URL-policy enforcement
is unsupported. No visual browser verification is claimed. Live AI behavior still
needs evaluation with configured credentials and representative learning material.

## Pixel-art asset provenance

- Asset: `backend/static/assets/mentors.png`.
- Mode: built-in image generation; transparent background, no input reference image.
- Intended use: the small paired philosopher portraits in the top bar.
- The generated artifact was inspected and copied into the project. Its transparency
  is retained. The app displays it at a small size using pixelated image rendering.

Final generation prompt:

> Use case: stylized-concept. Asset type: small pixel-art pair of mentor portraits for a learning app top bar. Create ONE transparent sprite illustration showing two separate busts side by side: Socrates-like elderly ancient Greek philosopher, bald crown, short curled white hair and full white beard, warm inquisitive expression, simple cream tunic; and Hypatia-like ancient Alexandrian woman philosopher, dark wavy hair swept back, poised thoughtful expression, cream and muted teal draped tunic. Equal prominence and same scale. Authentic crisp hand-placed square pixel art, like carefully crafted 32x32 character portraits scaled with nearest-neighbor pixels, limited warm ivory, terracotta, umber, sage and deep teal palette. Clearly stepped outlines, small readable faces, no anti-aliased painterly texture. The two busts separated by a little transparent space. Tight bounds around the two portraits, transparent background, no frame, no lettering, no icons, no watermark. Intended to display as a small 96x48 pixel decoration in a sleek scholarly app header.
