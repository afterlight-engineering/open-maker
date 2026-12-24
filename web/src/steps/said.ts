import { ask } from "../api/client";

/** One step, as `open_maker/steps` gives it. */
export interface Step {
  do: "put" | "slide" | "press" | "screw" | "glue" | "fasten";
  /** Which parts, by their place in the list. With `fasten` none of them moves. */
  parts: number[];
  /** So far away from its place it begins, in the program's own millimetres, Z up. `null`: it stands there. */
  from: number[] | null;
  /** Empty when nobody has written the steps. */
  says: string;
  careful: string;
  needs: Need[];
}

export interface Need {
  what: string;
  size: string;
  number: number;
  /** It is there again afterwards. */
  tool: boolean;
}

export interface Said {
  steps: Step[];
  /** The version that an AI wrote them for. `null`: worked out from the shapes. */
  version: number | null;
}

/** Not remembered: an AI may have written them anew. */
export const stepsOf = (revision: string) => ask<Said>(`/api/designs/${revision}/steps`);
