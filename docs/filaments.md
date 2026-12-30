# The colours of real filaments

[`open_maker/filaments/filaments.json`](../open_maker/filaments/filaments.json) holds what 92 makers sell: 6,956 colours in 784 lines, with the material, and the density and temperatures where the source has them. Ten of them are left out here: they are called grey or silver, and are blue or pink in the data. It is made from [SpoolmanDB](https://github.com/Donkie/SpoolmanDB) (MIT) at one fixed commit. Open Maker never fetches it by itself.

For newer colours, put a newer commit into [`tools/filaments.py`](../tools/filaments.py), run `python3 tools/filaments.py`, and look at what git says is different. A colour that is wrong at its source is best mended there, for everybody.

## Choosing colours by hand

Adjust offers the same design palette and custom colour picker with or without an installed slicer. A manual colour saves its name and hex value. It does not select a brand or material. Existing designs keep their saved appearance until edited.

[Prepare](local-slicing.md) uses the selected slicer’s filament profile to match that colour. The preview can change while preparing a print. Going back to Adjust shows the saved design again.

## Which one a new design gets

With each drawing the AI says what colour the thing has in the world, “lemon yellow, `#f2d43a`”, or what suits it when it has none. It never sees this list. [`match.py`](../open_maker/filaments/match.py) finds the filament that looks nearest, by CIEDE2000 and not by RGB:

1. Only plain PLA in one colour, unless the person named something else, or the thing has to bend like rubber.
2. Numakers, if its nearest lies no further off than 7.5. Then Bambu Lab, by the same limit. Then whoever is nearest. We laid forty things beside their filaments: up to 7.3 one would call it the same colour, and from 7.7 on not any more.
3. The colour follows the design when it becomes something else, like its name does. What the person chooses in Adjust, or says in their message, stays. That they said it, Open Maker checks in their own words.
4. Each part of a design can have its own, found the same way. It goes by the name of the part, and lies in `colours.json` beside `design.json`. A colour that somebody chooses in Adjust is for all parts, and takes their own away.

## How far it agrees with the makers

Compared on 24 December 2026, at commit `cda62b9`. ΔE is how far two colours lie apart: under 2 nobody sees it, over 10 it is another colour.

**Bambu Lab: 114 of 115 are the same**, in PLA Basic, Matte, Silk+, Translucent and Tough+, ABS and PETG HF. Compared with the [list in Bambu Studio](https://github.com/bambulab/BambuStudio/blob/master/resources/profiles/BBL/filament/filaments_color_codes.json), which Bambu Lab keeps itself. Its shop lets no program read its pages, so nothing was compared there.

| | Here | Bambu Lab | ΔE |
| --- | --- | --- | --- |
| PETG HF Red | `eb3a3a` | `bc0900` | 18 |

**Numakers: 26 of 39 are the same**, compared with its [page of colours](https://numakers.com/pages/color-summary-page) for PLA. Four of the others differ by less than 3. Ten more of its PLA+ and silk colours are not on that page, and there is no such page for its PETG, ABS and ASA.

| | Here | Numakers | ΔE |
| --- | --- | --- | --- |
| Silk Blue | `0066cc` | `8db4d2` | 53 |
| Silk Gold | `b17304` | `e5cf87` | 41 |
| Silk Copper | `82432e` | `b87333` | 28 |
| Silk Purple | `9c51b6` | `844c82` | 26 |
| Silk Red | `b83c34` | `bb1e10` | 19 |
| Magenta | `cc3366` | `bb3f76` | 14 |
| Beige Brown | `986e52` | `755c48` | 13 |
| Cool White | `eef3f8` | `ffffff` | 5 |
| Wood | `baa38a` | `bfa282` | 5 |

On its page Silk Red and Silk Purple have the values of the plain Nuclear Red and Mauve Purple, so they may not be measured. The values of SpoolmanDB stay as they are.

**The [Open Filament Database](https://openfilamentdatabase.org)** of SimplyPrint (MIT) was the second opinion. For Bambu Lab's PLA it agrees with one small difference (Nardo Gray). For Numakers it has rounder values than the maker, such as `ff0000` for Nuclear Red, so nothing was taken from it.
