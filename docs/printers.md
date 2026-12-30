# Printers

Open Maker knows 133 printers of 17 makers. You choose yours under *Settings*, *My workshop*, or right in *Will it print?*. If a design is for another printer than all the others, switch on *Only for this design* there. A copy of that design goes by the printer of all others again. Yours isn't on the list? Then give its three sizes: how wide, how deep and how high it prints.

The list says whether each printer uses filament or resin. Choose the Elegoo Saturn 4 Ultra by screen resolution (12K or 16K). Each uses a different build volume and layer image size. A printer given only by its size counts as filament.

## What changes with it

- **Will it print?** measures your design against your printer. If it's too large, it says by how many millimetres and in which direction, and whether it helps to turn it. For a design in several parts it looks at each part, and at how many beds they need.
- **Your AI** hears with every message how large your printer prints, and also which one it is when it looks whether a design will print. The name goes along only if the printer is on our list. For automatic settings, [the slicer shares a few more details](your-data.md).
- **In the picture** you see the edge of its bed, as large as it really is. If something stands out over it, the edge shines through the design. A design in several parts doesn't have it, because its parts are printed side by side and not the way they stand there.
- **The 3MF** of a design in several parts lays them out on a bed of this size. It doesn't say which printer it is for: you choose that in your slicer, as before.

As long as you haven't chosen one, everything goes by 256 × 256 × 256 mm.

*Order a print* has nothing to do with it. We print on our own printers, whatever you have.

## From your slicer

Press *From my slicer*, and Open Maker looks which printer Bambu Studio or OrcaSlicer on this computer is set to. It never looks there by itself. It takes out the name of that printer and how large it prints, although codes and numbers of your printers can stand in the same file. Nothing else is shown or kept. If you take that printer, its name and its size go to your AI. Reading the printer alone sends no other settings. [Automatic slicing](your-data.md) can also share nozzle, material and process information with the AI you choose. Other slicers can't be read yet.

The newest OrcaSlicer packs its sizes away, so there the size comes from our list. If the slicer says that a printer prints less wide, deep or high than its maker does, the slicer counts.

## Where the list is from

[`printers.json`](../open_maker/printers/printers.json) holds names, sizes and whether each printer uses filament or resin, with the maker’s page for each build volume. The original list is from 24 and 25 December 2026. The Saturn 4 Ultra 16K was checked on 29 December 2026. The list was made for Open Maker, and no file of a slicer is in it, nor a part of one.

- **86 printers** were read on that page itself.
- **47 printers** are marked `quoted`: a search engine quoted the page to us, and we didn't open it. Some makers' websites refuse programs, among them Bambu Lab's.
- **The P1S, P1P, X1 Carbon and X1E** stand there with a height of 250 mm. Bambu Lab says 256, but Bambu Studio stops at 250 until you change that there.
- **The H2D and H2C** have two nozzles, and neither reaches all of the bed. So they stand there with what one nozzle reaches: 325 × 320 × 325 mm for the H2D, where Bambu Lab says 350 mm wide for both together, and 325 × 320 × 320 mm for the H2C, where it says 330 mm. The X2D's main nozzle reaches all of its bed.
- **Where a maker and a slicer disagree,** the maker's page counts, or the smaller number if it gives two.

Printers with a round bed are missing.

## Add one, or mend one

Put a line into `printers.json`, with the page of its maker behind `from`, and run `uv run pytest tests/test_printers.py`. Copy nothing out of a slicer: those files have licences of their own.
