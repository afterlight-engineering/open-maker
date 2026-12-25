import type { About } from "../parts/about";
import type { Said } from "../steps/said";
import { trial } from "./client";

/** What the app asks its server about a design in several parts, `parts/about.ts` and `steps/said.ts`. Here it stands in the list. */
export const aboutParts = async (revision: string): Promise<About | null> => (await trial(revision.split("/")[0]!)).about ?? null;
export const stepsOf = async (revision: string): Promise<Said> => ({ steps: (await trial(revision.split("/")[0]!)).steps ?? [], version: 1 });
