# Band-Deck - User Guide

## Application Overview

Band-Deck is a web application that lets you quickly build musician-friendly slides with lyrics and chord notations. The application uses pluggable chord/lyric scrapers and pulls lyrics and chords from any number of public chord/lyric sites on the internet. It turns the raw chart into a typed `SongYAML`, then renders it as a Marp markdown deck and an HTML slide preview. You edit the YAML live in the browser, save the slide as one or more formats (YAML, Marp markdown, HTML, optional PDF), redownload any saved format later, and combine saved slides into a single HTML deck for projection during services, concerts, rehearsals, or lessons.

## Features

- **Simple Search Interface**: Enter a song title and optionally an artist or a new key to find your desired song. This is the first and main action on the page.
- **Optional Goal Assistant**: The collapsed **Plan with a goal** panel at the bottom lets you describe a deck in words. It is separate from the main search flow. The page header shows **AI: on** or **AI: off**. Select that badge to open the panel and read what AI can do on this server.
- **Live HTML Preview**: Render the Marp-backed HTML deck in an embedded iframe so chords, sections, and overflow look right before you commit. Slides use a warm paper background with soft colour washes and a subtle sound-ring motif. Click the preview, then use arrows / Space to move and F for fullscreen; Esc leaves fullscreen.
- **Form-Based Editing**: Edit title, target key, capo, BPM, time signature, display options, and lyrics/chords in the **Edit song details** panel. Add a section with **Add new section**, rename a section in its **Section name** box (press Enter or click away), and remove a section with **Delete section**. Renaming a section also updates the arrangement, repeat counts, and practice notes that use its name. Leave an empty line inside a section's lyrics and chords to split that section into more slides. In the **Edit arrangement** panel, reorder sections, add or remove them with the row buttons, and add practice note boxes below the **Add section** box. Choose the slide for each note; notes show under that slide. The preview updates shortly after you stop typing. Put chords in square brackets before the syllable that changes, for example `[G]Amazing grace`. Wrap scripture text in double curly brackets to style it, for example `[G]Amazing {{grace}}`. Scripture text appears in violet italics; the brackets are hidden in the slides.
- **Checks & Validation**: Errors, warnings, slide-overflow warnings, and licensing notices appear in one **Checks** panel. Errors block saving and downloading; warnings and overflow notes are for review.
- **Multi-format Save & Download**: Download the current deck as HTML, Marp markdown, YAML source, PDF, or PowerPoint (PPTX; both need Marp CLI). Save slides to keep YAML, Marp, and rendered HTML copies.
- **Slide Library**: Saved slides appear as cards, newest first, with preview, format choice, download, and delete (with confirmation). **Preview** opens the saved slide in a dialog with the same slide navigation controls as the live preview.
- **Batch Compilation**: Select saved slides with the checkboxes and click **Compile N slides into one deck** to download one HTML deck with a clickable index page. Slides are combined in the order shown (newest first).
- **Cleanup**: One-click removal of orphan / scratch files under `data/saved_slides/` via the **Clean up temporary files** action (handy when the renderer leaves stray outputs behind)
- **Optional Donation Appeal**: If a donation link is set (the default is https://ko-fi.com/jonting), a **Help keep Band-Deck online** card appears before the copyright notice and a small **Support** link appears in the header. After a successful download or save, a small reminder appears with the same link. It does not block the page and can be dismissed. The card explains what running costs cover. Donations are optional. No features are locked. All payments happen on an external donation page.
- **Error Handling**: Clear feedback in inline notices and toast messages when a song cannot be found, the Marp CLI is missing, validation fails, or the slide-storage layer refuses an I/O operation

## How to Use

1. **Access the Application**: Run the Flask app locally per the docs (see [README → Installation](../README.md)) and open **http://localhost:5000** in your browser.

2. **Find a Song**:
   - Enter the song title in the "Song title" field
   - Optionally enter an artist or a key
   - Enter an artist for best results with CityAlight, Sovereign Grace Music, Emu Music, Hillsong, Chris Tomlin, Phil Wickham, and other artists. Common names such as `City Alight` and `Sovereign Grace` are accepted
   - For older hymns, enter the hymn title. You can leave the artist empty or use a hymnbook label such as `Traditional`, `Mission Praise`, or `Believer's Hymnbook`. For example, `Psalm 23` with `Mission Praise` finds the Stuart Townend chart on Worship Together
   - `&` and `and` search the same, so `The Battle & The Blessing` and `The Battle and the Blessing` give the same result
   - Click **Generate slides**

3. **Preview & Edit**:
   - Once found, the song appears in the live preview pane. Use the Previous / Next buttons, or click the preview and use the keys: `→` / `Space` / `PageDown` for next, `←` / `PageUp` for previous, `F` for fullscreen, and `Esc` to leave fullscreen
   - Switch the slide style between `musician` (chords above lyrics, metadata, navigation strip, and practice notes) or `audience` (centered lyrics with a starting font size guessed to fit the longest lyric line, with copyright and license number) in **Edit song details**. Use **Font Size** to change the audience text size
   - Edit metadata, target key, BPM, time signature, copyright, license number, and lyrics directly in **Edit song details**; the preview re-renders after a 500 ms debounce
   - To add a section, select **Add new section** under Lyrics and Chords, then type its name and lyrics. To rename a section, change its **Section name** box and press Enter or click away. To remove a section, select **Delete section** and confirm. The last section cannot be deleted
   - To style scripture text, wrap it in double curly brackets, for example `For [G]{{God}} so loved`. Keep each opening `{{` and closing `}}` on the same line. Chords in square brackets still align above the same syllables
   - To split a section into multiple slides, leave an empty line between lines in its lyrics and chords box. The section appears as `Section (1 of 2)`, `Section (2 of 2)`, and so on
   - To add a practice note for one slide, open **Edit arrangement** and select **Add note** under **Practice Notes**. Pick the slide in the **Slide** list, and type the note. Split slides and repeated section slides each appear in the list. Select **Remove** to delete the note box
   - Use Enter to add a new line or row. Use Ctrl+Enter (Cmd+Enter on Mac) to refresh the preview at once
   - Use **Edit arrangement** to reorder sections (drag or arrow buttons). Select **+** on a row to duplicate that row right after it, or use the **Add section** box to append a section at the end. Select **-** to remove only that row. The **Practice Notes** section sits below the **Add section** box
   - Review the **Checks** panel. Fix errors before you download or save; warnings and overflow notes are optional to review

4. **Save the Slide**:
   - Click **Save slide** to persist the current edits as YAML/Marp/HTML files under `data/saved_slides/`
   - The saved card shows the title, artist, key, and save date
   - If a donation link is set, a small optional donation reminder appears after the save. It does not block the page

5. **Download a Specific Format**:
   - From the action bar choose a format and click **Download**. HTML, Marp markdown, YAML source, PDF, and PowerPoint (PPTX) are available; PDF and PPTX need Marp CLI
   - From a saved slide card click **Preview** to view the saved deck in a dialog, or choose a format and click **Download** to get the stored file
   - If a donation link is set, a small optional donation reminder appears after the download. It does not block the page

6. **Batch Compile Multiple Songs**:
   - Tick the checkboxes for the slides you want in the **Saved slides** panel
   - Click **Compile N slides into one deck** — the app posts the selected ids to `/api/compile` and downloads a single `Compiled_Slide_Deck.html` with a clickable index page and one anchor per slide
   - Slides are combined in the order shown in the list (newest first)

7. **Optional Goal Assistant**:
   - Check the **AI: on** or **AI: off** badge in the page header to see whether AI is available. If AI is off or fails, the app still makes the deck with built-in steps
   - Open **Plan with a goal** at the bottom of the page, describe the deck you want, and click **Run goal**. The app lists each step, its source, and any review items
   - In the goal text, give the song name. You can also give the author/artist and the target key. Select a deck type: **musician** (chords above lyrics, metadata, navigation strip, and practice notes) or **audience** (centered lyrics with a starting font size guessed to fit the longest lyric line, with copyright and license number). You can also list output formats: **yaml**, **marp**, or **html**. For example: *Make an audience deck for Amazing Grace by John Newton in G*

8. **Start a New Search**:
   - Type a new song title into the **Song title** field and click **Generate slides** to search for another song

## Data Sources

Band-Deck is built around pluggable chord/lyric scrapers — lyrics and chords are pulled from public sites on the internet, one site at a time. The current build searches these sources in `src/utils/search.py`:

- **Worship Together** and **WorshipCommons** for the existing mainstream catalog. These keep their existing priority for explicit mainstream artists. For generic or empty artists, Worship Together also uses its site search when the direct song URL does not exist.
- **Ultimate Guitar** public chord charts for CityAlight, Sovereign Grace Music, Emu Music, and as a fallback for other artists. Results use an exact title and artist match.
- **WorshipChordBook** for public-domain hymns such as `Amazing Grace`, `Be Thou My Vision`, and hymns from `Mission Praise` or `Believer's Hymnbook`. Hymn queries try this source first.
- **Hymnal.net** for public hymn chord charts when WorshipChordBook has no match, such as `Abba, Father! We Approach Thee` and `A Mind at Perfect Peace with God`.
- **WorshipCommons** and **Worship Together** next for hymn chord charts when the hymn sources have no match, such as `Holy, Holy, Holy` and `Psalm 23` with `Mission Praise`.
- **Lyrics Hymn** as the last lyrics-only hymn fallback when no chord chart is found, such as `A Rock That Stands For Ever` from `Believer's Hymnbook`.
- **CityAlight** and **Emu Music** official pages for lyrics-only slides when a song has no public chord chart.
- **Sovereign Grace Music** official chart pages as the last fallback for Sovereign Grace Music songs. It uses the official ChordPro or chart PDF (Guitar Chart, Lead Sheet, or Piano/Score) and keeps the chart key and CCLI number when present.

All sources are converted into the same sectioned lyrics/chords text used by the app, so the editor, transposition, validation, and slide rendering work the same way. A song is only accepted when its title matches; if an artist is given, the source must also match the artist (generic hymnbook labels do not restrict the writer).

## Legal Considerations

This tool is intended for **personal study, educational, and live-performance use only**. All content is retrieved from public sources and should be consumed in compliance with applicable copyright laws.

By using this application you acknowledge that:

- Generated slides may be subject to copyright. You are responsible for ensuring appropriate licensing (e.g. **CCLI**, **ASCAP / BMI / SESAC**, etc.) before projection or distribution.
- Acceptable use includes (but is not limited to) worship services, concerts, rehearsals, and lessons.
- Rate limiting is currently disabled; avoid bulk scraping and follow source-site terms.
- This project ships with template/sample songs only — please verify each song's licensing status for your jurisdiction and use case.
- The maintainers do not endorse redistribution of copyrighted lyrics or chord charts outside the bounds of fair use.

## Printing & Projection

The downloaded artefacts can be opened directly in any modern browser (HTML), re-rendered through the Marp CLI (Marp markdown), or re-imported into `/api/preview` (YAML). From there you can:

1. **Project from the browser**: open the downloaded `.html` deck — Marp's `<script>` disables arrow-key scrolling on the page so it cycles slides cleanly. Use `F` for fullscreen and `→` / `Space` / `PageDown` / `←` / `PageUp` to navigate
2. **Print to paper**: open the HTML in your browser and print to PDF (`Ctrl/Cmd-P` → "Save as PDF") or send directly to a printer — use **landscape** orientation and **Fit to page** for best results
3. **Re-render on another machine**: take the `.marp.md` file and run `marp --html <file>.marp.md -o <file>.html` with any Marp CLI 3.x install
4. **Project directly from the application** during services, concerts, rehearsals, or lessons — `http://localhost:5000` keeps the live preview in sync with your edits

## Troubleshooting

- **Song Not Found**: Try checking the spelling or searching with just the song name without the artist
- **Download Issues**: Ensure your browser allows downloads from the application
- **Display Problems**: If the preview appears incorrect, try a different song or open an issue on the project repository

## Technical Information

- The application is built using Flask (Python) on the backend and vanilla HTML / CSS / JavaScript on the frontend — no build step, no framework
- The `SongYAML → Marp markdown → HTML` pipeline lives in `src/utils/marp_generator.py` and `src/utils/html_renderer.py`; the Marp CLI must be installed for HTML rendering (the app reports `status: degraded` on `/api/health` if it isn't, and falls back to a static HTML placeholder so the slide stays loadable)
- Saved slides live under `data/saved_slides/` as `<uuid>.yaml` + `<uuid>.marp.md` + `<uuid>.html` + `<uuid>.json` artefacts (PDF where emitted); `clear_temp_files()` removes everything that isn't in that set
- Rate limiting is currently **disabled** at the application layer (see the Development Notes in `README.md` for production deployment guidance and recommended external throttles)

---

Thank you for using Band-Deck!
