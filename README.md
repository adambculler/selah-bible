# Selah 1.0

Selah is an offline Scripture reader for Omarchy, built with GTK 4 and libadwaita. Open directly to your last passage, compare translations or follow a Biblical Thread across books. Each of the 1,189 chapters has a distinct animated illustration, selected from AI-generated artwork and rendered as a grid of characters.

**Full is the default Arch installation.** It includes ten translations: Berean Standard Bible, Bible in Basic English, World English Bible Classic, King James Version, ASV, DBY, GNV, MSB, WBS and YLT. Maps, cross-references, word study and reference material are included for offline use from the first launch.

For a smaller download, **Core** includes the first four translations and all chapter illustrations, but omits the study databases and six translation packs. Choose Full for PLOT, HARP and the complete Study Rack. See [Sources and attribution](RESOURCES.md) for coverage and restrictions.

## Install

**Arch Linux & Omarchy:** [Set up the signed update channel](INSTALL.md) once. Selah then updates with your normal system updates. This is an independent repository, not the AUR.

**Portable:** [Download Full](https://github.com/adambculler/selah-bible/releases/download/v1.0/full.tar.xz). The source checkout alone does not include all study resources.

## Start reading

On Arch Linux, the runtime packages are `python`, `python-gobject`, `gtk4`, `libadwaita`, `python-cairo`, `sqlite` (with FTS5) and `noto-fonts`. Install fonts for additional scripts as needed.

Open **Selah Bible** from your launcher or run `selah-bible`. For a terminal lookup without opening a window, try `selah-bible --lookup John 3:16`. For portable use, extract `full.tar.xz` and run `./selah` inside the extracted `selah` directory. In a checkout with the databases present, run `python3 cli.py`.

## Keyboard guide

- Press `/` to search or jump to a passage, `G` for Contents and `?` for shortcuts. Use `H`/`L` for chapters, `J`/`K` for verses and Space to page forward.
- Press `1` **TEXT** to read, `2` **PLOT** for the atlas, `3` **HARP** for cross-references or `4` **SKY** for chapter stars. Escape returns to the text.
- Press `S` for the Study Rack: `W` Words, `L` Links, `M` Atlas, `R` Reference, `N` Notes. `B` bookmarks a verse. Try `:diff` in search for the Translation Prism.
- Use `F` for focus, `F11` for full screen and `O` for the ambient Promise view. Choose Omarchy to follow live theme changes, or adjust typography, page turns and motion independently.

See the [reading guide](GUIDE.md) for examples and additional controls.

## Data privacy

Reading and search work offline. Your personal library, including notes and bookmarks, is separate from the app. Notes are **not encrypted**. Close Selah before backing up `$XDG_DATA_HOME/selah/` (normally `~/.local/share/selah/`). Markdown exports go to `~/Documents/Selah/`. Keep personal files out of build and distribution folders.

## Sources, attribution and rebuild

Use a separate build workspace. Check inputs against `sources.json` and [the resource record](RESOURCES.md). The commands below rebuild individual data sets, not the illustrations. Raw materials and private artwork masters are not included in the bundles.

- eBible.org VPL archives: https://ebible.org/Scriptures/engbsb_vpl.zip (Berean Standard Bible), https://ebible.org/Scriptures/engBBE_vpl.zip (Bible in Basic English), https://ebible.org/Scriptures/eng-web_vpl.zip (World English Bible Classic), https://ebible.org/Scriptures/eng-kjv_vpl.zip (King James Version). Preserve their about files in each zip. The current index selects the common 66 books only. Save archives under data/ and run `python3 engine.py`. Verse lines do not include full print layout or notes. Verse numbering can differ between editions.
- Stephen Smith, OpenBible.info, https://www.openbible.info/labs/cross-references/ CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ . Extract cross_references.txt from https://a.openbible.info/data/cross-references.zip into studies/. Links are ordered by votes. Expand a cross-chapter or cross-book range in Related passages to preview its sections, then open a chapter. Missing endpoints are flagged rather than borrowed from another edition.
- Westminster Leningrad Codex (WLC) via Scrollmapper and [Robert Adam Boyd’s 2022 Textus Receptus](https://ebible.org/grctr/INT01.htm) (TR). Lookup follows verse numbers, not word alignment. Where a phrase crosses a verse boundary, check the neighboring verse. See RESOURCES.md for edition notes and rebuild limitations.
- BSB poetry and section titles: https://ebible.org/Scriptures/engbsb_usfm.zip . Run `python3 typeset.py /path/to/engbsb_usfm.zip`. `data/layout.db` is optional. Only apply verse breaks after exact whitespace-normalized matching. No red-letter inference.
- Optional red letters: https://ebible.org/Scriptures/eng-web_usfm.zip (SHA-256 dfae528874483d02110abf8e3e78a1a9ae395870ba529f461bbdd9bb74374414) and https://ebible.org/Scriptures/eng-kjv_usfm.zip (2d88d0a00a0af0862457416c15656f617cfa64fe4c52b68cd8c4127302385508). Build with `python3 typeset.py speech eng-web_usfm.zip eng-kjv_usfm.zip`. Only use explicit wj markers with matching verse characters; unmatched material remains in ordinary ink. These are editorial markings of each source, not independent claims of authorship.
- Review each source's terms, territorial limits and attribution before redistribution. For the study editions and adaptations, see [Sources and attribution](RESOURCES.md).

## Build and verify

From a populated checkout, `python3 stage.py /path/to/new-output` produces `source.tar.xz`, `core.tar.xz` and `full.tar.xz`. Use a fresh destination. The source archive omits the data sets. Core needs `art.db`, `scripture.db`, `layout.db` and `speech.db` under `data/`; full also needs the study files and translation packs listed in `stage.EXTRAS`. Each bundle includes a SHA-256 manifest.

To build the Arch package, run `makepkg` in `packaging/`. For a local build, save the matching `full.tar.xz` there as `selah-bible-1.0.tar.xz` first. The package checks the archive digest and requires the study data and all six translation packs. It does not fall back to Core.

Maintainers with the separate QA harness can run `python3 ../selah-private/qa/offscreen.py python3 -m unittest discover` from the checkout. Keep tests isolated from your regular desktop and library.

## License

Selah’s original software is available under the [MIT License](LICENSE). Bible texts, study resources, artwork and third-party materials are not covered by that license. See [Sources and attribution](RESOURCES.md) for the separate terms and credits.
