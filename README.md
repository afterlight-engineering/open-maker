<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/banner-night.webp">
    <img src="docs/brand/banner-day.webp" width="100%" alt="Open Maker by Afterlight Engineering. A desk lamp shines on seven designs that came out of it: a marble run, a cactus, a palace, a house on a rock, a clock tower, a brush holder and a stepwell">
  </picture>
</p>

<h1 align="center">If you can describe it, you can make it</h1>

<p align="center">Free AI text-to-CAD for 3D printing, on your own Mac, Windows or Linux computer. An alternative to Claude's 3D Builds.<br><b>Beta</b></p>

Tell [Open Maker](https://open-maker.app/) what you want, and the AI you already use designs it in 3D. Change whatever you like, take it apart, see it on your desk, and 3D print it.

It's open source, and it runs on your own computer with Claude Code, Codex, Cursor, OpenCode or your own Anthropic API key. Or [start free in your browser](https://open-maker.app/), on your phone too.

<p align="center">
  <a href="https://open-maker.app/"><b>See it on our website</b></a> ·
  <a href="#from-a-sentence-to-four-print-beds">Watch the films</a> ·
  <a href="https://github.com/afterlight-engineering/open-maker/discussions">Discussions</a> ·
  <a href="https://discord.gg/VsUXsETWeS">Discord</a> ·
  <a href="https://x.com/openmakerapp">X</a> ·
  <a href="https://www.youtube.com/@openmakerapp">YouTube</a> ·
  <a href="https://afterlight.engineering">Afterlight Engineering</a>
</p>

## Get Open Maker

**In your browser,** go to [open-maker.app](https://open-maker.app/). There's nothing to install, and an AI is already there. It works on your phone too.

**Use the same credits anywhere.** In the app or after starting Open Maker with `npx`, choose *Get started*. If you skip this step, choose *Sign in for credits* at the bottom of the sidebar when you’re ready. Choose *Continue with Google* or enter the eight-digit code from your email. Open Maker comes first in the list and is selected when you sign in. You can switch providers beside the chat box. Choose *Buy credits* in the sidebar to [see subscriptions and credit packs](https://open-maker.app/pricing). On Linux, install `libsecret-tools` if you use `npx` and want your desktop keyring to remember your sign-in. Free credits work with GPT and Kimi. Paid credits also work with Claude. You can still use your own AI without signing in to Open Maker.

**On your own computer,** paste this into the Terminal, or on Windows into the Command Prompt:

```sh
npx open-maker
```

On a Mac and on Linux it installs Open Maker and opens it in your browser, and your Mac doesn't stop you. On Windows it installs the app and opens that. When we tried it on Windows 11, the blue warning didn't come up. The same line starts it again later.

You need [Node](https://nodejs.org) for it. No Node? On a Mac, [use this line](docs/install.md#in-the-terminal), and on Linux [this one](docs/install.md#on-linux). On Windows, download the app below.

**Or let your AI do it.** Paste this into Claude Code, Codex, Cursor or whatever agent you use:

```
Install Open Maker from https://github.com/afterlight-engineering/open-maker and open it for me
```

<sub>Are you the agent? The steps are in [AGENTS.md](AGENTS.md).</sub>

**Or download the app.** It's the same Open Maker, in a window of its own.

> [!WARNING]
> **Windows will stop the app the first time.** It doesn't have Microsoft's signature yet, so Windows doesn't know us. When it says *Windows protected your PC*, press **More info**, then **Run anyway**. You only have to do it once. Don't want to see that at all? `npx open-maker` from above worked without it when we tried it.
>
> On a Mac the app opens at once. Apple has checked it.

<p align="center">
  <a href="https://github.com/afterlight-engineering/open-maker/releases/latest/download/Open-Maker.dmg"><img src="docs/brand/download-for-mac.svg" height="46" alt="Download for Mac"></a>
  <a href="https://github.com/afterlight-engineering/open-maker/releases/latest/download/Open-Maker.exe"><img src="docs/brand/download-for-windows.svg" height="46" alt="Download for Windows"></a>
  <a href="https://github.com/afterlight-engineering/open-maker/releases/latest/download/Open-Maker.deb"><img src="docs/brand/download-for-linux.svg" height="46" alt="Download for Linux"></a>
  <br><sub><a href="https://github.com/afterlight-engineering/open-maker/releases/latest">Every version, with its source code</a></sub>
</p>

The one for Linux is made for Ubuntu 22.04 and newer. Open the file, or type `sudo apt install ./Open-Maker.deb` in the folder where it lies.

It's a beta, so some things can still go wrong. [Tell us](https://github.com/afterlight-engineering/open-maker/issues/new/choose) when they do. New versions come by themselves.

## From a sentence to four print beds

We designed a hand-cranked aeroplane engine in Open Maker. We fit 51 parts on three print beds. The propeller needed a bed of its own.

<table>
<tr>
<td width="50%"><a href="https://youtu.be/e0XFKZECCYk"><img src="docs/made/film.webp" width="100%" alt="Watch Part I on YouTube. The engine comes together as we type."><br><b>Part I · Design the engine</b></a></td>
<td width="50%"><a href="https://youtu.be/bsLAVhb0KQQ"><img src="docs/made/ai-slicer.jpg" width="100%" alt="Watch Part II on YouTube. The engine comes apart for printing on four beds."><br><b>Part II · Slice all 52 parts</b> (37 seconds)</a></td>
</tr>
</table>

**AI Slicer** runs OrcaSlicer or Bambu Studio on your computer. Choose **Slice all** to prepare every bed in one click, then inspect the layers in Open Maker. Sign in to let Open Maker check your settings before slicing and review the G-code summary afterwards, or choose **Slice without AI**. [Set up your printer and slicer](docs/local-slicing.md).

## Why we made it

Claude's 3D Builds is really good. But it only works inside Claude, on their servers, and you need a paid plan for it.

We wanted one that runs on our own computers, works with the AI you already use, like Claude Code or Codex, and that anyone can open up and change. So we built it.

## What it does

Your AI writes each design as a parametric CAD model. So the sizes that matter stay sliders, and you get real files for your 3D printer or your CAD program: STL, 3MF and STEP.

<table>
<tr><td width="50%" valign="top"><img src="docs/made/see-say.webp" alt="A message is typed into the box of Open Maker, and the AI draws an aeroplane engine"><br><b>Say it</b><br>Type what you want, like you'd explain it to a friend. You can add a photo, a sketch, a PDF or a 3D file too. If your AI needs to know something, like how wide it should be, it just asks you. And it can look things up on the web: say "a lamp for a light I can buy", and it finds a real one and uses its sizes.</td><td width="50%" valign="top"><img src="docs/made/see-change.webp" alt="In the chat somebody asks for a white engine with dark moving parts, and it changes part by part"><br><b>Change it</b><br>Don't like something? Just say so. You can also click on the exact spot you mean, or pull a slider to make it bigger or thinner. Every version is kept, so you can always go back.</td></tr>
<tr><td width="50%" valign="top"><img src="docs/made/see-apart.webp" alt="Two sliders: one turns the engine, the other pulls it apart"><br><b>Take it apart</b><br>Want to know how it works inside? Pull a slider and all the parts come apart. Turn the crank and watch everything move. Press <i>Put it together</i> to see every step, or <i>Push it</i> to see if it tips over.</td><td width="50%" valign="top"><img src="docs/made/see-life.webp" alt="A green mechanical dragon on a desk breathes fire"><br><b>Bring it to life</b><br>See your design standing on a desk, at its real size, and moving. Ask for snow, or let your dragon breathe fire. Then save it as a video and show your friends.</td></tr>
<tr><td width="50%" valign="top"><img src="docs/made/see-print.webp" alt="The check says: Nothing speaks against it"><br><b>Print it</b><br>Open Maker looks for what often goes wrong in a print, like parts that hang in the air, and tells you. Then download the file for your printer. Don't have one? Press a button, we'll email you a price and print it for you.</td><td width="50%" valign="top"><img src="docs/made/see-projects.webp" alt="Folders and designs as pictures, like in a file manager"><br><b>My projects</b><br>Everything you make stays on your own computer, in normal folders. Drag things around, sort them into projects, and if you delete something by mistake, just undo it.</td></tr>
<tr><td width="50%" valign="top"><img src="docs/made/see-plugins.webp" alt="A list of plugins, each with its picture: text-to-cad, MCP for Blender, Autodesk Fusion MCP, Sculta, SolidCraft, FreeCAD MCP"><br><b>Plugins</b><br>Plugins teach your AI things it doesn't know yet, like the exact sizes of screws and bearings, or connect it to a program you have. Blender, Autodesk Fusion, FreeCAD, SolidWorks, Rhino, OpenSCAD, OrcaSlicer, KiCad, MuJoCo and more are on the list. Open Maker tells you when one could help, or you pick one and press Add.</td><td width="50%" valign="top"><img src="docs/made/see-community.webp" alt="Our designs on coloured cards: a stepwell organiser, a phone stand, a toothbrush holder"><br><b>Community, coming soon</b><br>Soon you'll be able to share what you made, and take someone else's design and make it your own. Until then, you can start from one of ours.</td></tr>
</table>

Some things that came out of it:

<table>
<tr><td width="33%" align="center"><img src="docs/made/engine.webp" alt="A grey aeroplane engine with nine cylinders and a propeller"><br>Nine-cylinder engine</td><td width="33%" align="center"><img src="docs/made/dragon.webp" alt="A green mechanical dragon with open wings and gears in its base"><br>Dragon with a crank</td><td width="33%" align="center"><img src="docs/made/robot.webp" alt="A pale green desk lamp with two arms and a round foot"><br>Robot arm desk lamp</td></tr>
<tr><td width="33%" align="center"><img src="docs/made/palace.webp" alt="A pink palace with a dome and carved windows, lit from inside"><br>Palace lantern</td><td width="33%" align="center"><img src="docs/made/clock.webp" alt="A white clock tower with gears on its walls, open at the top"><br>Clock tower pen holder</td><td width="33%" align="center"><img src="docs/made/stepwell.webp" alt="An orange box with steps going down inside, like a stepwell"><br>Stepwell organiser</td></tr>
</table>

## Open Maker and Claude's 3D Builds

3D Builds can still do some things we can't. We're working through all of them, and then we keep going.

| | Claude's 3D Builds | Open Maker |
| --- | --- | --- |
| Describe it and get it in 3D | ✅ | ✅ |
| Start from a photo or a sketch | ✅ | ✅ |
| Change it by talking, or by pointing at a spot | ✅ | ✅ |
| Set exact sizes, go back to any version | ✅ | ✅ |
| Many parts that fit together and move | ✅ | ✅ |
| Pull it apart, cut it open | ✅ | ✅ |
| STL, 3MF and STEP files | ✅ | ✅ |
| See it in a real place, like your desk | ✅ | ✅ |
| Steps for putting it together, with a shopping list | ✅ | ✅ |
| Push it and see if it falls over | ✅ | ✅ |
| Stress test | ✅ | Working on it |
| Open a CAD file and change it | ✅ | Working on it |
| Things to cut from wood or cardboard | ✅ | Working on it |
| Use it on your phone | ✅ | ✅, at [open-maker.app](https://open-maker.app/) |
| Share it with a link | ✅ | Later |
| Which AI | Claude | Open Maker AI, Claude Code, Codex, Cursor, OpenCode, or your own Anthropic API key |
| Runs on your own computer | No | ✅, on Mac, Windows and Linux |
| Open source: read it, change it, pass it on | No | ✅ |
| Price | Paid Claude plan | Free with your own AI, or start with free credits |

## Where we're going

We want Open Maker to be good enough for real engineering, and still as easy as typing a sentence. This is what we're building:

| | What you'll be able to do | When |
| --- | --- | --- |
| **Your own printer** | Pick yours from a list, and every design fits it | Next |
| **Any scene** | See your design anywhere you describe, even on Mars, and save it as a film | Next |
| **Several colours in one piece** | Letters or stripes in a colour of their own, for printers that change the filament by themselves | Next |
| **Real parts** | Screws, bearings, motors and boards in their true sizes, or load your own | Then |
| **Test pieces** | Print a small piece first, say how it fits, and the design gets corrected | Then |
| **Strength** | Say what it has to carry and in which material, and see where it would bend or break | Then |
| **Big assemblies** | Hundreds of parts with joints you can move, and a warning where two of them hit | Then |
| **Technical drawings** | A proper drawing with sizes and tolerances, for any workshop | Then |
| **Milling, laser and sheet metal** | Design it for the machine you have, and get the right file | Then |
| **Blender** | Your AI makes pictures and films of your design with the Blender on your computer | Then |
| **Community** | Share your designs, and make somebody else's your own | Then |
| **Electronics and code** | The motors, the sensors, the wiring, and the program that runs on it | Later |
| **Whole machines** | "A little lamp that wakes up when I walk in", or a robot arm: body, motors, wiring and code as one design | Later |

Is something missing? [Tell us](https://github.com/afterlight-engineering/open-maker/discussions), or build it with us.

## Is it safe?

Every design is a small program that your AI writes. We run that program in a locked box on your computer, so it can't get at your files. The boxes for Windows and Linux are new. [How that works](SECURITY.md)

Your designs are yours and stay in a folder on your computer. If you use Open Maker in the browser, they're in your account there.

## Help us build it

If you make something with it, please show us in [Discussions](https://github.com/afterlight-engineering/open-maker/discussions) or on [Discord](https://discord.gg/VsUXsETWeS). We'd love to see it. If something breaks, [tell us](https://github.com/afterlight-engineering/open-maker/issues/new/choose) and we'll fix it.

If you want to build with us, [start here](CONTRIBUTING.md). A new starter design or a plugin is an afternoon of work.

Everywhere we meet, on GitHub, on Discord and elsewhere, [we treat each other kindly](CODE_OF_CONDUCT.md).

## Who we are

We're [Afterlight Engineering](https://afterlight.engineering), four founders in Bengaluru, India. We make personalised products. Our AI designs them and we 3D print them ourselves.

We think everyone should be able to say what they want and get it made. Open Maker is our way of giving that to everybody.

[open-maker.app](https://open-maker.app) · [afterlight.engineering](https://afterlight.engineering) · [Discord](https://discord.gg/VsUXsETWeS) · [X](https://x.com/openmakerapp) · [YouTube](https://www.youtube.com/@openmakerapp) · [hello@afterlight.engineering](mailto:hello@afterlight.engineering)

## Licence

Everything you design is yours. Sell it, print it, do what you want with it.

Open Maker is open source, under the [GNU Affero General Public License, version 3](LICENSE) (AGPL-3.0). Use it at home and at work, read it, change it, pass it on and even sell it. If you pass it on, or let others use a changed version over a network, they must be able to get its source code under the same licence. You may use all earlier versions under this licence, too.

[Two permissions come on top](PERMISSIONS.md), and the first says that your designs are yours. [Our name and our logo](TRADEMARKS.md) aren't part of the licence. Does your company need other terms? [Talk to us](https://afterlight.engineering/contact).

<sub>Copyright 2026 Opus Aether Private Limited, trading as Afterlight Engineering, and the people who contributed to Open Maker. It comes without any warranty.</sub>

<sub>Anthropic didn't make Open Maker and has nothing to do with it. We compared the two on 25 December 2026. [Questions](docs/questions.md) · [What it can't do yet](docs/limits.md) · [What we build on](THIRD_PARTY.md)</sub>
