import type { SetupEdit } from "../printing/useChatSetup";
import { meshType, readMesh } from "./mesh";
import type { Edit } from "../byhand/edits";
import type { Where } from "../explorer/where";
import type { AboutAI, AllDesigns, Change, CheckRow, Deleted, Design, DesignInList, FolderHere, FolderPlan, Filament, Filaments, FoundFilaments, FoundInSlicers, Health, Kept, Line, ListedPrinter, Mesh, OnPhone, Outside, Permission, Plugin, PrinterWanted, Question, SigningIn, Update, Version, WholeDesign } from "./types";
import { through } from "../lib/awake";
import { below } from "../lib/below";
import { isHosted, setHosted } from "../lib/hosted";

/** An error whose message can be shown as it is. `silent`: nobody answered, so nothing was refused either. `code`: which one it is, for the page. */
export class Trouble extends Error {
  constructor(message: string, readonly silent = false, readonly code = "", readonly fields?: Record<string, string>) {
    super(message);
  }
}

// The mesh wire format uses little-endian typed arrays. Other hosts keep the JSON path.
const meshHeaders = new Uint8Array(Uint32Array.of(1).buffer)[0] === 1 ? { Accept: meshType } : undefined;

const gone = () => (isHosted() ? "Open Maker does not answer. Are you online? Then try it again in a moment." : "Open Maker does not answer. Is it still running in the Terminal?");

/** `body` goes as JSON, and a file goes as it is. `keepalive`: it arrives also when the page is closed in this moment. */
export async function ask<T>(path: string, body?: object, signal: AbortSignal | null = null, more: Record<string, string> = {}, keepalive = false): Promise<T> {
  let answer: Response;
  const file = body instanceof Blob;
  try {
    answer = await through(() => fetch(below(path), body ? { method: "POST", headers: { "Content-Type": file ? "application/octet-stream" : "application/json", ...more }, body: file ? body : JSON.stringify(body), signal, keepalive } : signal ? { signal } : undefined), signal);
  } catch {
    throw new Trouble(gone(), true);
  }
  const binary = more.Accept === meshType && answer.headers?.get("Content-Type") === meshType;
  const said = (await (binary ? answer.arrayBuffer().then(readMesh) : answer.json()).catch(() => null)) as { ok: boolean; data: T; error?: { message: string; code?: string; fields?: Record<string, string>; traceback?: string } } | null;
  if (!said?.ok) throw new Trouble([said?.error?.message ?? gone(), said?.error?.traceback].filter(Boolean).join(" "), false, said?.error?.code, said?.error?.fields);
  return said.data;
}

interface Added {
  design: Design;
  version: Version;
}

export const api = {
  health: async () => {
    const health = await ask<Health>("/api/health");
    setHosted(health.hosted === true);
    return health;
  },
  /** What somebody typed before they signed in. Whoever stands in front of Open Maker kept it, and gives it once. */
  typed: async (address: string): Promise<string> => {
    const said = (await fetch(address, { method: "POST" }).then((answer) => answer.json()).catch(() => null)) as { data?: { words?: unknown } | null } | null;
    const words = said?.data?.words;
    return typeof words === "string" ? words.trim() : "";
  },
  designs: () => ask<AllDesigns>("/api/designs"),
  open: (design: string) => ask<WholeDesign>(`/api/designs/${design}`),
  /** What agents outside did since `after`. The answer waits until there is something, for half a minute at most. */
  outside: (after: number | undefined, signal: AbortSignal) => ask<Outside>("/api/outside", { after }, signal),
  /** What came of the wish to show a design of theirs. `null`: it could not be opened. */
  wentThere: (number: number, went: boolean | null) => ask<object>("/api/outside", { number, went }),
  example: (name: string, into: Where | null) => ask<WholeDesign>("/api/examples", { name, ...into }),
  show: (design: string, number: number) => ask<Added>("/api/show", { design, number }),
  /** One version with all that was changed by hand. */
  resize: (design: string, number: number, change: Change) => ask<Added>("/api/resize", { design, number, ...change }),
  /** Until it is saved it waits beside its version. */
  unsaved: (design: string, number: number, change: Change) => ask<object>("/api/unsaved", { design, number, ...change }, null, {}, true),
  /** For a design that isn't open: what was not saved becomes a version, and this is the number to take. */
  settle: (design: string) => ask<{ number: number }>("/api/settle", { design }),
  /** The shape with these sizes, roughly and soon, or `fine` as a version would have it. There is none when newer ones were asked for meanwhile. */
  moving: (design: string, number: number, sizes: Record<string, number>, fine: boolean, signal: AbortSignal, edits?: Edit[]) => ask<{ mesh: Mesh | null; size_mm?: number[] }>("/api/moving", { design, number, sizes, fine, ...(edits ? { edits } : {}) }, signal, meshHeaders),
  /** How much longer, deeper and higher a design of ours gets with each size. Nothing for any other. */
  moves: (design: string, number: number) => ask<{ slopes: Record<string, number[]> }>("/api/moves", { design, number }),
  program: (design: string, code: string) => ask<Added>("/api/program", { design, code }),
  sizeLock: (design: string, number: number, name: string, locked: boolean) => ask<{ design: Design }>("/api/size-lock", { design, number, name, locked }),
  check: (design: string, number: number) => ask<{ rows: CheckRow[] }>("/api/check", { design, number }),
  /** Opens a door in this Wi-Fi, for a phone to see this version in its AR. One at a time: it closes the one before. */
  phone: (design: string, number: number) => ask<OnPhone>("/api/phone", { design, number }),
  phoneStop: () => ask<object>("/api/phone/stop", {}),
  rename: (design: string, title: string) => ask<{ design: Design }>("/api/rename", { design, title }),
  duplicate: (design: string) => ask<AllDesigns & { design: string }>("/api/designs/duplicate", { design }),
  archive: (designs: string[], archived: boolean) => ask<AllDesigns>("/api/designs/archive", { designs, archived }),
  delete: (designs: string[]) => ask<AllDesigns & { deleted: string[]; stopped: number; removed?: string[]; trouble?: string }>("/api/designs/delete", { designs }),
  deleted: () => ask<{ deleted: Deleted[] }>("/api/deleted", {}),
  bringBack: (deleted: string[]) => ask<AllDesigns & { back: string[] }>("/api/deleted/back", { deleted }),
  removeForGood: (deleted: string[]) => ask<{ deleted: Deleted[] }>("/api/deleted/remove", { deleted }),
  /** Only what lies in this one folder, as it is on the disk now. */
  lookInto: ({ root, path }: Where) => ask<{ folders: FolderHere[]; designs: DesignInList[] }>("/api/folders/look", { root, path }),
  /** The `path` is that of the new one. */
  newFolder: ({ root, path }: Where, name: string) => ask<AllDesigns & { path: string }>("/api/folders/new", { root, path, name }),
  renameFolder: ({ root, path }: Where, name: string) => ask<AllDesigns & { path: string }>("/api/folders/rename", { root, path, name }),
  removeFolder: ({ root, path }: Where) => ask<AllDesigns>("/api/folders/remove", { root, path }),
  showFolder: ({ root, path }: Where) => ask<object>("/api/folders/show", { root, path }),
  /** `moved`: all of them, or those that had gone when one couldn’t. Then `trouble` says why. */
  put: (designs: string[], { root, path }: Where) => ask<AllDesigns & { moved: string[]; trouble: string }>("/api/folders/put", { designs, root, path }),
  /** Opens the computer's own window. `added` is null when nobody chose one, and says where it is when it was in the list already. */
  askRoot: () => ask<AllDesigns & { added: Where | null }>("/api/roots/ask", {}),
  addRoot: (folder: string) => ask<AllDesigns & { added: Where | null }>("/api/roots/add", { folder }),
  /** Out of the list. Nothing is deleted. */
  removeRoot: (root: string) => ask<AllDesigns>("/api/roots/remove", { root }),
  askFolder: () => ask<{ plan: FolderPlan | null }>("/api/folder/ask", {}),
  planFolder: (folder: string) => ask<{ plan: FolderPlan }>("/api/folder/plan", { folder }),
  useFolder: (folder: string, move: boolean) => ask<{ moved: number; left: number; folder: string; from: string; designs: Kept }>("/api/folder/use", { folder, move }),
  noted: () => ask<object>("/api/folder/noted", {}),
  know: (text: string) => ask<{ knows: string }>("/api/knows", { text }),
  folder: (design?: string) => ask<object>("/api/folder", design ? { design } : {}),
  stop: (design: string) => ask<object>("/api/stop", { design }),
  permission: (design: string, id: string, option: string | null) => ask<object>("/api/permission", { design, id, option }),
  ai: (change: { id?: string; model?: string; thinking?: string; api_key?: string; command?: string }) => ask<{ ais: AboutAI[] }>("/api/ai", change),
  /** Asks the agents on this computer whether somebody is signed in. It sends no message to any AI. */
  aiLook: () => ask<{ ais: AboutAI[] }>("/api/ai/look", {}),
  refreshCredits: () => ask<{ ais: AboutAI[] }>("/api/ai/look", { credits: true }),
  signInByEmail: (email: string, code?: string) => ask<SigningIn>("/api/sign-in", { do: "email", email, code }),
  signInWithGoogle: () => ask<SigningIn>("/api/sign-in", { do: "google" }),
  signingIn: () => ask<SigningIn>("/api/sign-in"),
  stopSigningIn: () => ask<SigningIn>("/api/sign-in", { do: "stop" }),
  signOut: () => ask<SigningIn>("/api/sign-out", {}),
  aiTest: (id: string) => ask<{ ais: AboutAI[] }>("/api/ai/test", { id }),
  plugins: () => ask<{ plugins: Plugin[] }>("/api/plugins"),
  install: (what: { name: string } | { repo: string }) => ask<{ plugins: Plugin[] }>("/api/plugins/install", what),
  remove: (name: string) => ask<{ plugins: Plugin[] }>("/api/plugins/remove", { name }),
  stopPlugin: (name: string) => ask<{ plugins: Plugin[] }>("/api/plugins/stop", { name }),
  switchPlugin: (name: string, yes: boolean) => ask<{ plugins: Plugin[] }>("/api/plugins/switch", { name, yes }),
  allow: (name: string, yes: boolean, starts: string[]) => ask<{ plugins: Plugin[] }>("/api/plugins/allow", { name, yes, starts }),
  /** Fetch the newest version and try it. The one that runs goes on. */
  update: () => ask<Update>("/api/update", {}),
  /** Start again with the new version, as soon as nothing is being drawn. */
  relaunch: () => ask<Update>("/api/update", { relaunch: true }),
  updates: (on: boolean) => ask<Update>("/api/updates", { on }),
  /** Whether the AI may look things up on the web. */
  looksUp: (on: boolean) => ask<{ on: boolean }>("/api/ai/looks-up", { on }),
  /** Look for new designs of ours each day. */
  ours: (on: boolean) => ask<{ on: boolean }>("/api/ours", { on }),
  /** Look for a new version: at once, or only if the last time was six hours ago. */
  look: (now: boolean) => ask<Update>("/api/updates/look", { now }),
  printers: (slicer?: string) => ask<{ printers: ListedPrinter[] }>(`/api/printers${slicer ? "?slicer=" + encodeURIComponent(slicer) : ""}`),
  /** For all designs, or for this one alone. */
  choosePrinter: (wanted: PrinterWanted, design?: string) => ask<Pick<Health, "printer" | "own_printers">>("/api/printer", { ...wanted, design }),
  /** Looks into the slicers on this computer. Only when somebody pressed the button for it. */
  printersInSlicers: () => ask<FoundInSlicers>("/api/printer/slicers", {}),
  filaments: () => ask<Filaments>("/api/filaments"),
  findFilaments: (what: { words?: string; maker?: string; line?: string; material?: string; offset?: number }) => ask<FoundFilaments>("/api/filaments/find", what),
  myFilament: (id: string, yes: boolean) => ask<{ mine: Filament[] }>("/api/filaments/mine", { id, yes }),
  paint: (design: string, colour: Filament, part?: string, keepParts = false) => {
    const { id, name, hexes } = colour;
    const paint = colour.profile || (!id && colour.material) ? { swatch: colour } : id ? { id } : { name, hex: hexes[0] };
    return ask<{ design: Design }>("/api/filaments/paint", { design, part, ...(keepParts ? { keep_parts: true } : {}), ...paint });
  },
};

export interface Message {
  session?: string;
  verifiedEdit?: true;
  message: string;
  design?: string;
  shown?: number;
  spot?: { min: number[]; max: number[]; facing: string; what?: string };
  /** What goes along, by its number. */
  files?: string[];
  /** The folder for a new design. Without it, the first one. */
  root?: string;
  path?: string;
}

/** What comes back while the AI works, one after the other. */
export type Heard =
  | { kind: "begun"; design: Design }
  | { kind: "text"; piece: string }
  | { kind: "model"; name: string }
  | { kind: "note"; says: string }
  | { kind: "credits"; number: number }
  | { kind: "after"; says: string }
  | ({ kind: "line" } & Line)
  | { kind: "version"; design: Design; version: Version }
  | { kind: "checked"; number: number; rows: CheckRow[] }
  | { kind: "filament"; design: Design }
  | { kind: "prepare"; design: string; number: number; edit: SetupEdit }
  | { kind: "printer"; design: string; printer: NonNullable<Health["printer"]> }
  | { kind: "scene"; design: Design }
  | { kind: "questions"; questions: Question[] }
  | ({ kind: "permission" } & Permission)
  | { kind: "permission_over"; id: string }
  | { kind: "trouble"; message: string }
  | { kind: "over"; design: Design; seconds: number; next: string[] };

export async function say(message: Message, hear: (heard: Heard) => void, signal: AbortSignal | null = null): Promise<void> {
  let answer: Response;
  try {
    answer = await through(() => fetch(below("/api/say"), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(message), signal }), signal);
  } catch {
    throw new Trouble(gone());
  }
  if (!answer.ok || !answer.body) {
    const said = (await answer.json().catch(() => null)) as { error?: { message: string } } | null;
    throw new Trouble(said?.error?.message ?? gone());
  }
  let over = false;
  await readEvents(answer.body, (kind, data) => {
    over ||= kind === "over";
    hear({ kind, ...(data as object) } as Heard);
  });
  if (!over) throw new Trouble("The connection to Open Maker broke off. What was drawn is saved.");
}

/** Server-sent events, as `fetch` gives them: in pieces that begin and end anywhere. */
export async function readEvents(body: ReadableStream<Uint8Array>, hear: (kind: string, data: unknown) => void): Promise<void> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let left = "";
  for (;;) {
    const { value, done } = await reader.read().catch(() => ({ value: undefined, done: true }));
    left += decoder.decode(value, { stream: !done });
    const whole = left.split("\n\n");
    left = whole.pop() ?? "";
    for (const event of whole) {
      const kind = /^event: (.+)$/m.exec(event)?.[1];
      const data = /^data: (.+)$/m.exec(event)?.[1];
      if (kind && data) hear(kind, JSON.parse(data));
    }
    if (done) return;
  }
}
