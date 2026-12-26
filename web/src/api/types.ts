import type { PartOfDesign } from "../parts/pose";
import type { Feature } from "../viewer/features";

import type { Card, Takes } from "../bring/api";

/** What the server says. `open_maker/server.py` is the other side of it. */

export interface Mesh {
  vertices: number[];
  indices: number[];
  /** Whose these triangles are, one part after the other. Empty when the design is in one. */
  parts?: PartOfDesign[];
}

/** A number for a slider or a choice, the words of a text. */
export type SizeValue = number | string;

export interface Size {
  value: SizeValue;
  min: number;
  max: number;
  step: number;
  label: string;
  /** A choice: buttons instead of a slider, and the value is the number of the one chosen. */
  choices?: string[];
  /** It only picks which parts are shown, so nothing is drawn for it. */
  picks?: true;
  /** Headings in its list, each with the numbers of its choices. */
  groups?: Record<string, number[]>;
  /** Words instead of a number: a name on a stand. `longest` is how many characters it takes. */
  text?: true;
  longest?: number;
  /** A photo, one of My lithophanes, for the part of this name. The value is its number, or "" for none. */
  lithophane?: string;
  /** Of a photo: the choice that sets how big its panel is. It stands with the photo, and a lithophane brings the size it was made at. */
  sized_by?: string;
  /** Of a choice: those offered only while other sizes are so, by their number, `{"5": {"size": [0]}}`. One that isn't offered moves
   * to the nearest one before it (`offered` in program.py, `offeredAt` here). */
  only?: Record<string, Record<string, number[]>>;
  /** Of a text: shown only while any one of these holds, each with other sizes that all have to be so, like a name only with a
   * phone stand on either side, `[{"left": [3, 4, 5]}, {"right": [3, 4, 5]}]`. Hidden, it keeps its words. */
  shown_with?: Record<string, number[]>[];
}

export interface Version {
  design: string;
  number: number;
  why: string;
  made_at: string;
  size_mm: number[];
  notes: string[];
  sizes: Record<string, SizeValue>;
  schema: Record<string, Size>;
  code: string;
  /** This Open Maker wrote its program, so it may be drawn again. */
  ours: boolean;
  mesh: Mesh;
}

export interface Design {
  id: string;
  title: string;
  made_at: string;
  shown: number;
  versions: { number: number; why: string; made_at: string }[];
  /** What it is shown in, once somebody chose it. It changes nothing in the shape. */
  filament?: Filament | undefined;
  /** The parts that have one of their own, by name. */
  dressed?: Record<string, Filament> | undefined;
  /** What was changed by hand and not saved, by the number of the version that it was changed on. */
  unsaved?: Record<string, Change>;
}

/** What differs from a version: its sizes, and the joints by the names of their parts, in degrees. */
export interface Change {
  sizes: Record<string, SizeValue>;
  bent: Record<string, number>;
}

/** A real filament, or one of our own eight colours: then it has no maker and no `id`. */
export interface Filament {
  id: string;
  maker: string;
  /** What the maker calls it, such as “PLA Matte”. */
  line: string;
  name: string;
  /** Several when it changes its colour. */
  hexes: string[];
  finish: "" | "matte" | "silk" | "glossy" | "clear" | "glitter" | "marble" | "glow";
  material: string;
  /** In °C, from and to, or one number. */
  nozzle?: number[];
  bed?: number[];
  density?: number;
  /** Why the part stays in this filament: its program locks it, like a lithophane that light only comes through in white. */
  locked?: string | undefined;
  /** Of a part: the person chose it for this part alone. Without it, the part's colour came from its program or from the design's. */
  by_hand?: boolean | undefined;
}

export interface Filaments {
  on: boolean;
  makers: { name: string; lines: { line: string; colours: number }[] }[];
  mine: Filament[];
  sources: { name: string; by: string; link: string }[];
}

export interface FoundFilaments {
  groups: { maker: string; line: string; colours: Filament[] }[];
  /** So many more would fit. */
  more: number;
  /** They fit with every word. Otherwise they are the nearest. */
  exact: boolean;
}

export interface DesignInList {
  id: string;
  title: string;
  versions: number;
  /** The one that is looked at. */
  shown: number;
  /** An AI is working on it. */
  busy: boolean;
  changed_at: string;
  /** The first colour of its filament. Without it, it keeps the one that this browser remembers. */
  colour?: string;
  /** The same for the parts that have their own. */
  dressed?: Record<string, string>;
  /** The folder it lies in: in which root, and the way to it in there. */
  root: string;
  path: string;
  /** Put away: neither under Recent nor in the list, until somebody brings it back. */
  archived: boolean;
  /** The version that is looked at, in all. */
  size_mm: [number, number, number] | null;
}

/** A folder that stands in the list by itself: the first one, or one that somebody added. */
export interface Root {
  id: string;
  name: string;
  /** As a person reads it: `~/Desktop/Client work`. */
  shown: string;
  /** It isn't, when its drive is not plugged in. */
  there: boolean;
}

export interface FolderHere {
  name: string;
  path: string;
  /** There are folders in it. */
  more: boolean;
}

/** Everything in all folders, the newest first. */
export interface AllDesigns {
  designs: DesignInList[];
  roots: Root[];
  /** A large folder is still being looked through. What was found so far is there. */
  reading: boolean;
  /** How many deleted ones there are to bring back. */
  deleted_ones: number;
}

export interface Deleted {
  key: string;
  design: string;
  title: string;
  at: string;
  /** “Open Maker / Gifts” */
  from: string;
  bytes: number;
}

export interface Line {
  says: string;
  status: "now" | "done" | "failed";
}

export interface Question {
  question: string;
  unit?: string;
  suggestion?: string;
  why?: string;
}

export interface Said {
  who: "you" | "ai";
  text: string;
  /** What went along with it. */
  files?: Card[];
  lines?: Line[];
  versions?: number[];
  questions?: Question[];
  /** What the person might want after this, as they would say it. */
  next?: string[];
  seconds?: number;
  trouble?: string;
  /** When it was kept, so for an answer the end of the turn. What the page hears while it happens has none yet. */
  at?: string;
}

export interface WholeDesign {
  design: Design;
  version: Version | null;
  talk: Said[];
  /** An AI is working on it, and maybe asks for a permission. */
  busy: boolean;
  permission: Permission | null;
}

export interface CheckRow {
  id: string;
  label: string;
  status: "good" | "look";
  says: string;
}

/**
 * What the computer says about an AI right now. `missing` is not here, `untested` is here and has drawn nothing yet, `ready` has drawn
 * something, `failed` went wrong the last time. `elsewhere` and `soon` can't be chosen.
 */
export type AIState = "missing" | "no_key" | "signed_out" | "untested" | "testing" | "ready" | "failed" | "elsewhere" | "soon";

/** As its makers name it. The one without an id is the one that works when none is chosen. */
export interface Model {
  id: string;
  name: string;
  about: string;
  older: boolean;
  thinking: string[];
}

export interface AboutAI {
  id: string;
  name: string;
  chosen: boolean;
  state: AIState;
  says: string;
  /** One of us has made designs with it. */
  tried?: boolean;
  /** Its own, when its makers agreed to that: a picture as an address of its own. */
  logo?: string;
  /** The page that says how to get it. */
  get?: string;
  /** What to type in the Terminal to sign in. */
  sign_in?: string;
  /** The first two numbers of its own version. */
  version?: string;
  /** When it last drew something here. */
  worked_at?: string | null;
  /** It was asked for its models, and hasn't answered yet. */
  asking?: boolean;
  model?: string;
  /** How hard it thinks. "" is as its makers set it. */
  thinking?: string;
  models?: Model[];
  command?: string;
  can_forget?: boolean;
}

export interface PluginJob {
  kind: "install" | "update" | "remove";
  state: "waiting" | "fetching" | "comparing" | "removing" | "failed";
  done: number;
  of: number;
  /** Why it failed. */
  says: string;
}

export interface Plugin {
  name: string;
  title: string;
  /** The colours that it brings for the page. */
  theme?: unknown;
  /** What it belongs to, when it says so. One with "theme" brings colours. */
  kind: string;
  description: string;
  /** Which drawing stands beside it (shell/signs.tsx). Only from our list. */
  sign: string;
  /** What was different when the same wish was drawn with it and without it. Empty: it is knowledge for the AI, and nothing more. */
  tried: string;
  /** What stands in its pages, and what one should know before using it. Only from our list. */
  teaches: string;
  note: string;
  version: string;
  by: string;
  license: string;
  from: string;
  /** Its folder on GitHub, at this commit. */
  link: string;
  commit: string | null;
  mark: "made" | "checked" | "not_checked";
  mark_says: string;
  /** On our list. The others came from an address that somebody typed. */
  listed: boolean;
  /** A part of Open Maker with a switch, and nothing to install or to remove. */
  built_in: boolean;
  from_the_start: boolean;
  /** Its files came with Open Maker. */
  comes_along: boolean;
  installed: boolean;
  /** Installed and not switched off. */
  on: boolean;
  /** Our list names another version than the one that is installed. */
  newer: boolean;
  pages: string[];
  /** In all its pages together. */
  words: number | null;
  programs: { name: string; starts: string }[];
  programs_allowed: boolean;
  /** What goes on with it at the moment. The server knows, so each window shows the same. */
  job: PluginJob | null;
}

export type Facing = "top" | "bottom" | "left" | "right" | "front" | "back" | "mixed";

export interface Limits {
  facings: Partial<Record<Facing, string>>;
}

export interface Update {
  /** It was put here by its installer, which can also bring a newer version. */
  possible: boolean;
  /** It may look for one and bring it by itself. */
  on: boolean;
  version: string | null;
  what: string[];
  /** The one that they went back from. It isn't offered again. */
  passed: string | null;
  /** When it looked last, in seconds since 1970, and why it couldn't. */
  looked: { at: number; trouble: string } | null;
  looking: boolean;
  /** `ready`: it is in place, and the next start takes it. `failed`: it did not work here so far, and `says` why. `new-app`: on Windows, it needs a new app, which one gets by hand. */
  state: "" | "working" | "ready" | "failed" | "new-app" | "relaunching";
  says: string;
}

/** The folder of all designs. */
export interface Kept {
  /** As a person reads it: `~/Open Maker`. */
  folder: string;
  /** It isn't, when its drive is not plugged in. */
  there: boolean;
  count: number;
  moving: { done: number; of: number } | null;
  /** What happened since the last start, for example that a move was cut off. */
  note: string | null;
}

/** What would happen with another folder. */
export interface FolderPlan {
  folder: string;
  shown: string;
  from: string;
  /** How many designs would go there, and how many are there already. */
  here: number;
  there: number;
}

export interface Health extends Limits {
  version: string;
  /** Where the source code of exactly this version lies. Settings, About shows it. */
  source: string;
  draws: boolean;
  why_not: string | null;
  designs_folder: string;
  designs: Kept;
  /** What every AI should always know, in the person’s own words. */
  knows: string;
  knows_chars: number;
  ais: AboutAI[];
  message_chars: number;
  takes: Takes;
  /** Where “Have it printed” leads; without it there is no such button. */
  print_page: string | null;
  update: Update;
  /** The plugin “Filament colours” is switched on. */
  filaments?: boolean;
  /** A plugin is being fetched or removed. */
  plugins_busy?: boolean;
  examples: OurDesign[];
  /** Our product lines, which come with Open Maker, with or without internet. They stand among our designs, first. */
  lines?: ProductLine[];
  /** Our designs come from our server when the page is opened for the first time. */
  examples_state: "here" | "coming" | "missing";
  /** It looks for new ones of ours each day. */
  examples_on: boolean;
}

/** One of our own to begin with, and its pictures: by day, by night, and its shadow alone. */
export interface OurDesign {
  name: string;
  title: string;
  /** The name of the colour that it opens in. */
  colour: string;
  pictures: Record<"day" | "night" | "shade", string>;
  /** A product line: every option of it was printed, fitted and sold. Its tile says so. */
  kind?: "product line";
}

/** A product line of ours, which comes with Open Maker. It opens from its own program, in `open_maker/lines`. */
export type ProductLine = OurDesign;

export interface Permission {
  id: string;
  wants: string;
  options: { id: string; says: string; kind: "allow_once" | "allow_always" | "reject_once" | "reject_always" }[];
}

/** The shape as the 3D view takes it. */
export interface BuiltRevision {
  kind: string;
  revision: string;
  mesh: Mesh;
  of?: Version;
}

/** A spot on the shown version, in the program's own millimetres. */
export interface AreaSelection {
  revision: string;
  version: number;
  min: number[];
  max: number[];
  facing: Facing;
  image: string;
  /** The edge, the hole or the face that was pressed. Without it a box was drawn. */
  what?: { kind: "edge" | "hole" | "face"; says: string; detail: string };
  feature?: Feature;
}
