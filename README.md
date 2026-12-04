# Earth Explorers - Grade 4

One master website for the Biosphere, Hydrosphere, Geosphere and Atmosphere unit. Designed for GitHub Pages, using the four-section structure of the Grade 5 Space Explorer readers.

## Student experience

- Choose a sphere from the home page.
- Choose **Step 1 · Explore** for the original text or **Step 2 · Go further** for fuller explanations and reasoning questions on the same topic. Switch back at any time. Both steps keep the same illustrations and home-language support.
- Follow Discover, Explore, Connect and Your mission.
- Keep the English visible and reveal Japanese, Korean, Simplified Chinese or German after each paragraph.
- Listen to an English paragraph, a narrated translation, or a whole section. Included narration covers English, Japanese, Korean and Chinese. German is available for reading without narration. Pause, resume, stop, change the reading speed, or choose an optional device voice for a narrated language.
- Use the illustrated vocabulary, questions and sentence frames.
- Step 2 is for reading without narration. Step 1 retains the included audio.
- Open Reading settings for speed, text size, translation display, printing and voice choices. Pause and Stop appear in the compact toolbar during playback.
- Open **Download illustrated PDF** near the top of any main reader. English editions use **two pages for Step 1** and **three pages for Step 2**. Bilingual editions use **three pages**, with Japanese, Korean, Simplified Chinese or German alongside English. Every edition includes two scene illustrations and a connection diagram from the site. Downloads are ready-made PDFs with fixed page counts; no print settings are needed.

All illustrations and narration are stored with the site. No sign-in, translation service, application server, API key, paid speech service or build framework is required. Included synthetic narration uses Samantha (English), Kyoko (Japanese), Yuna (Korean) and Tingting (Chinese). Whole-paragraph clips keep the flow of each passage. Device/browser speech is an optional alternative and a fallback if a clip cannot load.

## Publish on GitHub Pages

In this repository, open **Settings > Pages**. Choose **Deploy from a branch**, select **main** and **/(root)**, then **Save**.

The project URL is:

https://lenguajelabs-design.github.io/Grade-4-The-Earth-Spheres/

The URL becomes available after GitHub finishes its Pages deployment. All paths are relative so they also work under the repository's project URL. The `.nojekyll` file keeps the static files unchanged.

## Edit or rebuild

The complete English and translated content lives in `content/`, one JSON file per sphere. German uses the `de` key and the `de-DE` locale. Shared behavior and appearance live in `app.js` and `styles.css`.

The four files in `content/step2/` supply the longer passages, reasoning questions and sentence frames in all five languages. The normal build generates each `*-step-2.html` reader alongside Step 1. Step 2 uses more connected explanations and cause-and-effect language, informed by the Grade 5 Space Explorer readers; it has not been independently assigned a WIDA or Lexile level. The earthquakes-and-volcanoes extension remains a separate reading support.

The rendered HTML is committed, so GitHub Pages needs no build command. To regenerate it after editing JSON:

```sh
python3 tools/apply_book_layout.py
python3 tools/check_site.py
```

Use `apply_book_layout.py` as the build entry point to preserve the Grade 5-style four-section layout. It also updates the home page and credits. The generator uses Python's standard library only. It does not require the original PDFs or anything outside this repository.

### Classroom PDF downloads

The 40 illustrated PDFs linked from the readers cover both steps of all four main readers. They retain every reading paragraph, callout, diagram key, vocabulary item, question and sentence frame. Each includes two original scene illustrations and a connection diagram, with English and translated captions. Diagram keys stay on the same page as their diagram. Bilingual passages are aligned side by side, including translations that are collapsed on screen. The original text-only PDFs remain at their previous URLs for existing links; the download panel now offers illustrated editions. The separate earthquakes-and-volcanoes extension keeps its existing illustrated print option.

After changing content JSON, regenerate the PDFs as well as the HTML:

```sh
python3 -m pip install -r tools/pdf-requirements.txt
python3 tools/build_pdfs.py --unicode-font /path/to/a/CJK-capable-font.ttf
python3 tools/apply_book_layout.py
python3 tools/check_site.py
python3 tools/check_pdfs.py
```

Use a TrueType font licensed for PDF embedding with complete Japanese, Korean and Simplified Chinese coverage. The committed editions were built with Arial Unicode on macOS; its normal path `/Library/Fonts/Arial Unicode.ttf` is the default. Other systems can pass a suitable local font with `--unicode-font` or `EARTH_PDF_UNICODE_FONT`. Fonts are subset and embedded in the CJK PDFs. Latin text uses standard PDF Helvetica. PDF generation is optional for serving the site, but required after content or selected illustration changes. `check_site.py` checks text and image hashes in the manifest to reject stale PDFs and broken download links without extra dependencies; `check_pdfs.py` verifies page counts, three embedded visuals per edition and complete bilingual text.

For local preview:

```sh
python3 -m http.server 8764
```

Narration is already included. After changing spoken content, regenerate clips on macOS with these four voices installed using `python3 tools/build_narration.py`, then rebuild the HTML. This optional step uses macOS speech and audio services. Other platforms can serve and edit the website without regenerating audio. The narration manifest maps the exact text to each clip.

## Content and images

The classroom reader illustrations are identified as illustrations. These are not documentary photographs. Read `credits.html` for science sources and language/audio notes. Selected Japanese science terms have readings in parentheses. Translations have not had an independent native-speaker review.

Reading preferences are stored only in the browser. No student answers or personal information are collected by this site. Hosting and device speech services have their own policies.

## Geosphere extension

`earthquakes-volcanoes.html` adds a reading-only extension designed to support Grade 4 learners working around WIDA 2–3. It includes nine short passages with Japanese, Korean, Simplified Chinese and German translations, a volcano cross-section, earthquake sequencing, vocabulary, questions and sentence frames. No audio files are added. Edit `content/earthquakes-volcanoes.json` and rebuild with the normal entry point. `tools/build_geosphere_extension.py` generates the extension; `extension.js` handles language and reading preferences. The Geosphere reader links to it from its cover and volcano topic.
