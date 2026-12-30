# Printers

The local API lists 132 printers from 17 manufacturers at `GET /api/printers`. Use `POST /api/printer` with a listed `name` or a custom `size` in millimetres (width, depth, height). Include a `design` ID to override the default for one design. Send `none: true` to clear that choice. The catalogue describes build volumes for design checks. It cannot tell you which profiles a slicer supports.

The list says whether each printer uses filament or resin. The Elegoo Saturn 4 Ultra 12K is the first resin printer on the list. A printer given only by its size counts as filament.

## What changes with it

- **Will it print?** measures your design against your printer. If it's too large, it says by how many millimetres and in which direction, and whether it helps to turn it. For a design in several parts it looks at each part, and at how many beds they need.
- **Your AI** hears with every message how large your printer prints, and also which one it is when it looks whether a design will print. The name goes along only if the printer is on our list. It hears nothing else about it.
- **The 3MF** of a design in several parts lays them out on a bed of this size. It doesn't say which printer it is for: you choose that in your slicer, as before.

As long as you haven't chosen one, everything goes by 256 × 256 × 256 mm.

*Order a print* has nothing to do with it. We print on our own printers, whatever you have.

## From your slicer

Only `POST /api/printer/slicers` asks which printer Bambu Studio or OrcaSlicer on this computer is set to. It never looks there by itself. It takes out the name of that printer and how large it prints, although codes and numbers of your printers can stand in the same file. Nothing else is shown or kept. Only a name from the catalogue can reach the AI. Nothing else from these files leaves your computer. Other slicers can't be read yet.

The newest OrcaSlicer packs its sizes away, so there the size comes from our list. If the slicer says that a printer prints less wide, deep or high than its maker does, the slicer counts.

When a printer profile inherits its size, Open Maker looks in the same account and then in the slicer's system profiles. If several accounts have a profile with the same name, Open Maker leaves it out of the suggestions. You can still choose the printer from the list or enter its dimensions.

## Where the list is from

[`printers.json`](../open_maker/printers/printers.json) holds names, sizes and whether each printer uses filament or resin, with the maker’s page for each build volume. They are from 24 and 25 December 2026. The list was made for Open Maker, and no file of a slicer is in it, nor a part of one.

- **85 printers** were read on that page itself.
- **47 printers** are marked `quoted`: a search engine quoted the page to us, and we didn't open it. Some makers' websites refuse programs, among them Bambu Lab's.
- **The P1S, P1P, X1 Carbon and X1E** stand there with a height of 250 mm. Bambu Lab says 256, but Bambu Studio stops at 250 until you change that there.
- **The H2D and H2C** have two nozzles, and neither reaches all of the bed. So they stand there with what one nozzle reaches: 325 × 320 × 325 mm for the H2D, where Bambu Lab says 350 mm wide for both together, and 325 × 320 × 320 mm for the H2C, where it says 330 mm. The X2D's main nozzle reaches all of its bed.
- **Where a maker and a slicer disagree,** the maker's page counts, or the smaller number if it gives two.

Printers with a round bed are missing.

## Add one, or mend one

Put a line into `printers.json`, with the page of its maker behind `from`, and run `uv run pytest tests/test_printers.py`. Copy nothing out of a slicer: those files have licences of their own.
