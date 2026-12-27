# Selah · Reading guide

**Start here.** The opening dissolves straight into your last passage. Press **O** or type `:promise` in search for the living landscape with rotating Scripture. Press a key to return to your place.

**1 TEXT · 2 PLOT · 3 HARP · 4 SKY.** Escape returns to the text. In PLOT, scroll to zoom, drag to move, or open a guided story trail. Search `/` for a place or journey. In HARP, hover a strand to preview a related passage. In SKY, select a star to read its chapter.

**V** switches between Reader Flow and verse rows. **X** opens the word lens: hover or click an underlined word, then W for deeper study. Matching uses Berean glosses, not an independent original-language alignment of every translation. Click a book in the word chart to see occurrences. **F** hides the controls for reading.

**/ or Ctrl+K** searches across passages, phrases, Strong’s numbers (`G25`), places, dictionary entries and notes. Use the arrow keys and Enter. Try `:diff` to compare wording, `:practice` to recall a verse by its initials, or `:card` to choose a look and shape for a private verse image. Nothing is posted.

**Promise**, **Promise · Night**, **Dawn**, **Moonrise** and **Plain** all open across the whole window, pause, then fade into Scripture. Plain shows just the Selah name on your reading background. Use ┐ at the top right → Opening & motion to preview or replay a scene. Select Off to skip the opening without changing page turns. Press a key or scroll to skip. Use ← and → (or H and L) to go to the previous or next chapter. Choose Fade or Instant for less movement. Contents opens from the left. Click the page to dismiss a panel without changing your verse.

Select a verse and choose **Quick note** to write, or **Study** to explore original words, places, commentary, translations and related Scripture.

**Follow a journey (full edition).** Open Genesis 37:14, select the verse, then choose Study → Atlas. Select Next → to read where Joseph finds his brothers. Alt+Left takes you back. Select any map point or use the place buttons below the map, especially where nearby sites overlap. Jericho · OT and Jericho · NT refer to different proposed sites. Hollow marks indicate disputed locations. Dashed lines connect stops in the story, not known roads.

Launch from Omarchy or run `./selah` inside a standalone staged folder. Arch dependencies: python, python-gobject, python-cairo, gtk4, libadwaita, sqlite, noto-fonts. No service, network access or account needed. Desktop template expects a `selah` executable on PATH and org.selah.Reader icon in your icon theme. The local development launcher is separate.

On first launch, start reading immediately or select Choose translation. Press T at any time to return to the guide. Compare without names lets you read three anonymous samples. Pick one to reveal the names, then choose a named edition to switch. Escape closes the guide without switching.

Press / and type `Jn 3:16–18` to read a range. Enter a phrase instead to search; quotes require an exact phrase. Alt+Left retraces passages. Choose the translation initials or press T for reading preferences and blind comparison. Library → Parallel reading links rows by verse number, not necessarily meaning. Missing verses are not borrowed. Library → Reading plans saves progress only when you choose to mark a chapter read. Add #tags to reflections and search them from My library. Press F for focus, Esc to return. Settings lets you turn off motion, change fonts, reveal source headings and replay the opening.

Select a verse or press S. Use + Verse to extend selection, then copy with citation or color the range. Notes and bookmarks apply to the first verse. Word study uses the Berean table, not a reconstruction of your selected edition. Full, the default Arch package, includes linked geographic points and lexical resources. Standard storage is XDG data under selah. Back it up while closed. No cloud synchronization or encryption is provided.

## Navigation and study

Use G or Ctrl+P for the book grid; type `rom 8` and Enter. ↓/↑ or J/K move one verse at a time, continuing across chapters and books. Space/Shift+Space page, +/− resize Scripture. S toggles the Study Rack. Inside it, W, L, M, R and N switch between Words, Links, Atlas, Reference and Notes. From Scripture use W, C, M, D or N instead; L turns the page. The number keys 1–4 switch full-window modes when you aren’t typing. With the Study Rack focused, Ctrl+1 through Ctrl+5 switch its tabs. Backspace or Alt+Left goes back; ? lists keys. On a wide window, drag the divider. On a tile, Esc closes the drawer. Select text directly to copy a phrase. Choose Reading comfort → Reader Flow for grouped paragraphs; prose grouping is editorial, not original manuscript divisions. Parallel uses rows. Omarchy follows desktop colors; Promise · Night keeps the dark opening.

Use Library → My Bible Map to mark a chapter. No mark is inferred just from a visit. Whole-chapter reading plan checks also mark chapters. Undoing a plan step does not erase a chapter mark; toggle it in My Bible Map. Use Library for thematic readings or practice across a collection. Select a verse for Practice or Export Card. Cards contain only text and citation. Clipboard history may be retained by your desktop; Selah never sends the card. `:map` is Atlas, `:constellation` opens SKY.

With the Arch package installed: `selah-bible "John 3:16"` opens a verse, `selah-bible --lookup "Romans 8:28"` prints text, and `selah-bible --json -e KJV "John 3:16-18"` prints structured data. Lookups default to BSB, do not use your notes and do not open a window.

## Word study

Choose a verse → Study → Words → a source word. The transliteration follows the form printed in the Berean table. The pronunciation guide refers to the dictionary headword, which may differ from the form in the verse. Greek guides use Strong’s traditional English spelling aids, not a reconstruction of ancient speech. Missing pronunciations or Strong’s numbers are left unresolved. Related occurrences come from the Berean tables, not necessarily your current translation.

## Related passages

In Study → Notes, expand Compare translations to see how other editions render the selected verse. Verse numbers do not always match across editions. For a longer study, Parallel keeps two translations together as you read. Under Links, expand a link that crosses a chapter or book boundary and choose the section to open. Alt+Left returns to the source passage. A missing endpoint is labeled instead of silently shortening the range.

## Quick commands and motion

Press / or Ctrl+K, then type `:` to see available commands. Try `:study`, `:parallel`, `:translations`, `:library`, `:focus`, `:theme`, `:books` or `:back` when there’s a passage to return to. Select a result or press Enter when only one choice remains. Esc closes Find without changing your place.

If a turn repeatedly misses frames, the reader switches to instant page changes for this session. Your saved preference returns next time you open Selah.

## Development and issues

Use a clean profile and never include personal notes. For text corrections, supply the exact source edition, reference and evidence. Keep differences between editions visible. Contributors should add a reproducible failing test, preserve offline operation, check visual and keyboard behavior and document provenance. Report security issues privately.

### Issue templates

**Reader or accessibility issue**
- Build, operating system, display size and scaling:
- Translation, reference, motion and text settings:
- Keyboard or pointer steps from a clean profile:
- Expected result / observed result / repeat frequency:
- Optional evidence: app-only static image, no personal data:

**Text or study resource correction**
- Edition, reference and resource name:
- Source URL, version or matching sources.json digest:
- What Selah shows / what the source shows:
- Numbering, edition differences or uncertain interpretation to consider:
- Regression test that would distinguish the two:

## Collections

Select a verse → Collections. Enter a new collection name or add the verse to an existing one. Browse saved passages from My library → Collections. Each collection keeps your original translation. Removing a verse from a collection keeps its bookmark. Removing the bookmark removes it from every collection, but keeps any notes and highlights. Empty collections disappear. Collection names are included in Markdown exports and local backups.

## Red letters

In Settings → Scripture layout, turn on Red letters to see the primary WEB or KJV edition’s own markings. This is a reading aid, not an independent judgment about who is speaking. It changes the ink, never the wording or copied citation. The other translations stay in ordinary ink.

## Full reference pack

Choose a verse → Dictionary & commentary. Search Easton by headword, expand the book introduction, or follow a timeline, family line or measure through passages in your edition. These are curated reading paths, not dated reconstructions. Matthew Henry is historical commentary, not Scripture. The CCEL abridgment has no separate introduction for 2 Kings. When the printed heading explicitly includes a second verse or range, Selah follows it even if the first range alone was indexed. Otherwise missing notes are labeled as chapter context. A KJV phrase match shows a short, unaltered excerpt only when five consecutive words (ignoring punctuation and case) distinguish the verse from others in the chapter and only one sentence matches. It is a reading aid, not a verse-specific attribution. Expand the full chapter context to read surrounding commentary. Use Alt+Left to retrace a passage or return to search matches.

## Optional translation files

Press T → All translations → Manage translations. Choose Add a local file and select a supported HelloAO simple JSON file. You can keep reading while Selah checks it. Select a different translation and turn off parallel reading before removing a translation in use. Confirm removal only if you want to delete that local copy; annotations remain linked to their original edition.

Alternatively, with the starter bundle closed, run `python3 -B packs.py add /path/to/complete.simple.json` in its folder. The filename does not determine the translation. Only exact verified HelloAO files listed in RESOURCES and pinned by SHA-256 in packs.py are accepted. An updated source needs a fresh review. No network request is made. Reopen Selah and choose T → All translations. To remove a separately installed copy while closed, use `python3 -B packs.py remove YLT` with its edition code. This leaves notes intact. Bundled editions cannot be removed this way; choose the starter bundle for a smaller base. Local copies live separately in the XDG data folder under selah/packs.

## Rebuild from a release

Unpack the source separately. Copy the matching Full bundle’s data, studies and packs directories beside stage.py. See README.md for headless checks and staging instructions, and RESOURCES.md for the limits of individual data importers. Keep personal settings outside the build folder.

## Edition notes

Selah is a reading aid, not a critical edition. See LICENSE for the MIT software license and RESOURCES.md for third-party credits.
