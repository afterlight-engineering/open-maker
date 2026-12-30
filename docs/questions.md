# Questions and answers

## Is Open Maker an open alternative to Claude's 3D Builds?

For some things, yes. 3D Builds is part of Claude and comes with its paid plans. It can estimate the stress on a design, and Open Maker can't do that yet. You can use both on your phone, Open Maker at [open-maker.app](https://open-maker.app/). Both show whether a design tips over when you push it, and how its parts go together. Both can design things with several parts, and both save STL, 3MF and STEP files.

Open Maker is free. It runs on your own computer, with the AI you choose. It works on Macs, on Linux and, as a beta, on Windows. It's open source, your designs are normal files in a folder on your computer, and you don't need an account with us.

Anthropic didn't make Open Maker and doesn't endorse it. Claude and 3D Builds belong to Anthropic. What we say here about 3D Builds comes from [its help page](https://support.claude.com/en/articles/19151300-get-started-with-claude-3d-builds), which we read on 23 December 2026.

## Is it open source?

Yes, under the [GNU Affero General Public License, version 3](../LICENSE), AGPL-3.0 for short. You can use it for free, also at work, read it, change it, share it and sell it. If you pass it on, the people who get it must be able to get its source code, under the same licence. The same goes if you change it and let others use your version over a network, for example on a website.

Versions 0.1.0 to 0.1.4 came out under [PolyForm Shield](https://polyformproject.org/licenses/shield/1.0.0), which didn't allow a product that competes with ours. You may now use those versions under the AGPL as well.

## Can I build a product or a service with it?

Yes, even one that competes with ours, as long as you keep to the AGPL and give it [a name and a logo of its own](../TRADEMARKS.md). If you don't want to publish the source code of your version, [talk to us](https://afterlight.engineering/contact) about other terms.

## Can I sell what I design?

Yes, as a file or as a finished thing, even if we sell something similar. Your designs are yours, and the AGPL doesn't change that. [We've put it in writing.](../PERMISSIONS.md)

## Is it only for 3D printing?

Right now, mostly. A 3D printer is the easiest way to turn a design into something real. If you know a workshop that mills or cuts, you can give them the STEP file. But 3D printing is only where we're starting. We want Open Maker to handle whole products, however complex, with electronics and motors. We want it to work for laser cutting, sheet metal, milling and moulding, and to have simulations that show whether something holds, moves and can be made. None of that works yet.

## How do I make a design larger or smaller?

Pull *Size*, the first slider under *Adjust*. It makes all of the design larger or smaller, from 50 to 200 %. You can also type a number, from 5 to 2000. What you download has that size, and *Will it print?* looks at it that way, so a lid that got too tight shows up there.

Everything grows along, also the hole for a screw or the place for your phone. If something has to keep its size, use the other sliders, or tell your AI what it has to fit.

## Why does it need a locked box?

Your AI writes a small program for every design. We don't want to run a program like that on your computer without a locked box around it. We've built one for the Mac, one for Windows and one for Linux. [SECURITY.md](../SECURITY.md) explains what the box stops and what it doesn't.

## What happens to my data?

What you type goes from your computer straight to the AI you chose. We don't see it, and we don't see your designs, unless you send us a file to print. [Here's when Open Maker goes online.](your-data.md)

## What does a print cost, and where do you ship?

That depends on the size and the plastic. Press *Order a print* and attach your file on [our website](https://afterlight.engineering/custom). One of us emails you a price and a date before you pay anything. We can print things up to 256 mm. [Here's where we ship to.](https://afterlight.engineering/shipping)
