<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/banner-night.webp">
    <img src="docs/brand/banner-day.webp" width="100%" alt="Open Maker by Afterlight Engineering. A desk lamp shines on seven designs that came out of it: a marble run, a cactus, a palace, a house on a rock, a clock tower, a brush holder and a stepwell">
  </picture>
</p>

<h1 align="center">If you can describe it, you can make it</h1>

<p align="center">Free AI text-to-CAD for 3D printing, on your own Mac. An alternative to Claude's 3D Builds.</p>

Tell [Open Maker](https://afterlight.engineering/open-maker) what you want, and the AI you already use designs it in 3D. Change whatever you like, take it apart, see it on your desk, and 3D print it.

The code is open, and it runs on your own computer with Claude Code, Codex, Cursor or OpenCode.

<p align="center">
  <a href="https://github.com/afterlight-engineering/open-maker/releases/latest/download/Open-Maker.dmg"><img src="docs/brand/download-for-mac.svg" height="46" alt="Download for Mac"></a>
</p>

<p align="center"><sub>The first time, your Mac asks if you trust it. <a href="docs/install.md#as-an-app">Here's what to press</a>. Windows is coming soon.</sub></p>

<p align="center">
  <a href="https://afterlight.engineering/open-maker"><b>See it on our website</b></a> ·
  <a href="https://github.com/afterlight-engineering/open-maker/discussions">Discussions</a> ·
  <a href="https://x.com/openmakerapp">X</a> ·
  <a href="https://www.youtube.com/@openmakerapp">YouTube</a> ·
  <a href="https://afterlight.engineering">Afterlight Engineering</a>
</p>

Or paste this into Claude Code, Codex, Cursor or whatever agent you use:

```
Install Open Maker from https://github.com/afterlight-engineering/open-maker and open it for me
```

Or with Node: `npx open-maker`

<sub>Are you the agent? The steps are in [AGENTS.md](AGENTS.md).</sub>

https://github.com/user-attachments/assets/4ffc822f-c050-4b4e-bc19-16f86ff29ec0

## Why we made it

Claude's 3D Builds is really good. But it only works inside Claude, on their servers, and you need a paid plan for it.

We wanted one that runs on our own computers, works with the AI you already use, like Claude Code or Codex, and that anyone can open up and change. So we built it.

## What it does

Your AI writes each design as a parametric CAD model. So every size stays a slider, and you get real files for your 3D printer or your CAD program: STL, 3MF and STEP.

<table>
<tr><td width="50%" valign="top"><img src="docs/made/see-say.webp" alt="The start page asks: What should we make? A message is typed in, and five designs stand below it"><br><b>Say it</b><br>Use your own words, or start with a photo or a sketch. If your AI needs to know something, like a size, it asks you.</td><td width="50%" valign="top"><img src="docs/made/see-change.webp" alt="A stepwell organiser in 3D, with sliders for its sizes at the left and the chat at the right"><br><b>Change it</b><br>Tell your AI what's wrong, point at a spot, or pull a slider.</td></tr>
<tr><td width="50%" valign="top"><img src="docs/made/see-apart.webp" alt="A grey aeroplane engine, pulled apart into cylinders, pistons and rods"><br><b>Take it apart</b><br>Turn the crank, pull everything apart, or cut it open, and see how it works inside.</td><td width="50%" valign="top"><img src="docs/made/see-life.webp" alt="A green mechanical dragon on a desk breathes fire"><br><b>Bring it to life</b><br>Put it on a desk, make it move, let it breathe fire, and save it as a video.</td></tr>
<tr><td width="50%" valign="top"><img src="docs/made/see-print.webp" alt="The check says: Nothing speaks against it"><br><b>Print it</b><br>It checks if your design will print. Then download the file, or press "Have it printed": we email you a price, and print it for you.</td><td width="50%" valign="top"><img src="docs/made/see-projects.webp" alt="Folders and designs as pictures, like in a file manager"><br><b>My projects</b><br>All your designs, in folders, on your own Mac.</td></tr>
<tr><td width="50%" valign="top"><img src="docs/made/see-plugins.webp" alt="A list of plugins, each with a switch or a button that says Add"><br><b>Plugins</b><br>Teach your AI something new, like Gridfinity bins or real screw sizes.</td><td width="50%" valign="top"><img src="docs/made/see-community.webp" alt="Our designs on coloured cards: a stepwell organiser, a phone stand, a toothbrush holder"><br><b>Community, coming soon</b><br>Share what you made, and start from what others made. Until then, start from one of ours.</td></tr>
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
| Steps for putting it together, with a shopping list | ✅ | Working on it |
| Push it and see if it falls over | ✅ | Working on it |
| Stress test | ✅ | Working on it |
| Open a CAD file and change it | ✅ | Working on it |
| Things to cut from wood or cardboard | ✅ | Working on it |
| Share it with a link, use it on your phone | ✅ | Later |
| Which AI | Claude | Claude Code, Codex, Cursor, OpenCode |
| Runs on your own computer | No | ✅ |
| Read the code and change it | No | ✅ |
| Price | Paid Claude plan | Free, you bring your own AI |

## Where we're going

We want Open Maker to be good enough for real engineering, and still as easy as typing a sentence. This is what we're building:

| | What you'll be able to do | When |
| --- | --- | --- |
| **Windows** | The same app on your PC | Next |
| **The web for your AI** | Say "a lamp for a light I can buy", and it finds a real one and uses its sizes | Next |
| **Your own printer** | Pick yours from a list, and every design fits it | Next |
| **Real parts** | Screws, bearings, motors and boards in their true sizes, or load your own | Then |
| **Test pieces** | Print a small piece first, say how it fits, and the design gets corrected | Then |
| **Strength** | Say what it has to carry and in which material, and see where it would bend or break | Then |
| **Big assemblies** | Hundreds of parts with joints you can move, and a warning where two of them hit | Then |
| **Technical drawings** | A proper drawing with sizes and tolerances, for any workshop | Then |
| **Milling, laser and sheet metal** | Design it for the machine you have, and get the right file | Then |
| **Any room, and a community** | See it standing in a place you describe, and share it with others | Then |
| **Electronics and code** | The motors, the sensors, the wiring, and the program that runs on it | Later |
| **Whole machines** | "A little lamp that wakes up when I walk in", or a robot arm: body, motors, wiring and code as one design | Later |

Is something missing? [Tell us](https://github.com/afterlight-engineering/open-maker/discussions), or build it with us.

## Is it safe?

Every design is a small program that your AI writes. We run that program in a locked box on your Mac, so it can't get at your files. [How that works](SECURITY.md)

Your designs are yours and stay in a folder on your Mac.

## Help us build it

If you make something with it, please show us in [Discussions](https://github.com/afterlight-engineering/open-maker/discussions). We'd love to see it. If something breaks, [tell us](https://github.com/afterlight-engineering/open-maker/issues/new/choose) and we'll fix it.

If you want to build with us, [start here](CONTRIBUTING.md). A new example or a plugin is an afternoon of work.

## Who we are

We're [Afterlight Engineering](https://afterlight.engineering), four founders in Bengaluru, India. We make personalised products. Our AI designs them and we 3D print them ourselves.

We think everyone should be able to say what they want and get it made. Open Maker is our way of giving that to everybody.

[afterlight.engineering](https://afterlight.engineering) · [X](https://x.com/openmakerapp) · [YouTube](https://www.youtube.com/@openmakerapp) · [hello@afterlight.engineering](mailto:hello@afterlight.engineering)

## Licence

Everything you design is yours. Sell it, print it, do what you want with it.

Open Maker is free to use, at home and at work, and you can read, change and share the code. The one thing you can't do is turn it into a product that competes with ours. [The exact words](LICENSE.md)

<sub>Anthropic didn't make Open Maker and has nothing to do with it. We compared the two on 24 December 2026. [Questions](docs/questions.md) · [What it can't do yet](docs/limits.md) · [What we build on](THIRD_PARTY.md)</sub>
