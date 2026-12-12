# LP07 — source figures and safe demonstrations

Prepared: 12 December 2026. Status: planned, not implemented.
Shared delivery rules: [Round 03](README.md).

## Intended behavior

Embed a useful figure beside the lesson passage it explains, with a precise source
reference, readable caption, text alternative and optional annotations. Add simple
interactive demonstrations using app-owned components. Reuse an existing source
figure where suitable instead of generating an unnecessary replacement.

First-release demonstration families: relationship map, annotated raster image,
data chart and a bounded one-variable arithmetic model. Keep existing static
visuals compatible. Arbitrary model-authored HTML, JavaScript, SVG scripts and
executable notebook content are outside scope.

## Implementation slices

1. **Figure identity.** Extend visual specifications with original source ID/page,
   normalized crop rectangle, PDF/content fingerprint, lesson-section index and
   render version. An annotation is a bounded label/arrow/region object, never raw
   SVG or HTML. Use original page numbering, not the crop's display position.
2. **Private rendering.** Render retained PDFs through the existing PDF image path.
   Validate crop bounds against that page and cap bytes, dimensions and render work.
   Store derived assets by content fingerprint and serve them only after current
   source/course/test access checks. An inaccessible or changed source invalidates
   its crop, even when a cached image still exists on disk.
3. **Candidate selection.** Use cited pages for the current unlocked section. A
   configured vision route may propose a crop/annotation using that page image;
   display neither an invented figure nor a claim to have interpreted an unseen image.
   Without a suitable route, offer a full-page snapshot/manual crop selector with
   an explicitly limited description. Image-only PDFs remain outside text/OCR import.
4. **Validation.** Validate schema, coordinates, source provenance and section fit.
   Independently check caption/annotation claims against supplied evidence. Geometry
   and quote matches do not establish factual truth; unresolved interpretation stays
   flagged and the original source remains available. Keep the prior saved visual
   if replacement fails.
5. **Demonstration contracts.** Define typed controls and output schemas for the
   existing chart/arithmetic evaluator. Enforce finite domains, bounded samples,
   units and invalid-input states in application code. Model output selects values
   and relationships inside those contracts; it never becomes a script or imports
   a library. Interactions do not change course/test records or call a model on drag.
6. **Presentation/lifecycle.** Reuse inline placement and expanded inspection, with
   keyboard controls, reset, exact-value tables and accessible annotation text.
   Label source crop versus generated explanation. Preserve captions/citations,
   focus/scroll and ordinary PDF reference navigation. Version assets in archives;
   validate imported media and remove unreferenced assets safely on course purge.

## Learner flow

Open a lesson, inspect its embedded figure, enlarge it, toggle annotation labels
or change a demonstration control, then return to the same reading position.
Choose **Open original page** to inspect context. Generating/replacing a visual
is explicit and uses ordinary model budgets; viewing a saved one is model-free.

## Acceptance and regression checks

- Crop a figure near each page edge and verify source/page/rectangle identity,
  legible labels and exact export/restore. Reject oversized or malformed assets.
- Source replacement, Trash and active tests cannot be bypassed through crop URLs,
  thumbnails, asset hashes, cached responses or expanded views. Clear visible assets
  when test isolation begins; do not rely only on hiding their parent.
- Malicious formulas, annotations, markup, nonfinite values and unsupported controls
  never execute code or load arbitrary network resources.
- Failed generation retains prior visuals. Duplicated jobs reuse stable assets and
  a moved/revised lesson does not silently attach a visual to unrelated text.
- Manually check keyboard/touch, narrow panes, dark theme, zoom, source navigation,
  tables and text alternatives for each supported visual family.

## Rollout and success signal

Deliver crop/annotation and typed demonstration slices in Section C after LP06's
vision route contracts. The manual crop/static path can precede vision automation.
Review whether a figure explains the passage and remains readable; counts of images
and model approval alone are not quality or learning metrics.

Starting points: [visual specifications/evaluator](../../backend/learning/visuals.py),
[source/image endpoints](../../backend/api/study.py),
[inline rendering](../../backend/static/library.js), [inspection](../../backend/static/reading.js).
