import { useEffect, useRef, useState, type RefObject } from "react";
import type { Brought } from "./useBrought";
import { Drawing } from "./signs";
import { isHosted } from "../lib/hosted";

interface BringProps {
  brought: Brought;
  /** The field that chooses files on this computer. The menu and the shortcut open it. */
  files: RefObject<HTMLInputElement | null>;
  /** Something arrived: now the box should be seen. */
  onArrived: () => void;
}

const withFiles = (event: DragEvent) => event.dataTransfer?.types.includes("Files") ?? false;
/** A table or a text from an office program has a picture of itself along. What is meant is its text. */
const isText = (from: DataTransfer) => from.types.includes("text/plain") && ["text/html", "text/rtf"].some((type) => from.types.includes(type)) && from.getData("text/plain").trim() !== "";

/** Files from everywhere: chosen, pasted, or dropped anywhere on the window, which says that it takes them. */
export function Bring({ brought, files, onArrived }: BringProps) {
  const [over, setOver] = useState(false);
  const does = useRef({ brought, onArrived });
  useEffect(() => {
    does.current = { brought, onArrived };
  });
  useEffect(() => {
    const add = (given: File[]) => {
      if (!given.length) return;
      does.current.onArrived();
      does.current.brought.add(given);
    };
    const drag = (event: DragEvent) => {
      if (!withFiles(event)) return;
      event.preventDefault(); // or the browser would open the file in place of the page
      if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
      setOver(true);
    };
    const leave = (event: DragEvent) => {
      if (event.relatedTarget === null) setOver(false);
    };
    const drop = (event: DragEvent) => {
      setOver(false);
      if (!withFiles(event) || !event.dataTransfer) return;
      event.preventDefault();
      const folders = Array.from(event.dataTransfer.items ?? []).map((item) => item.webkitGetAsEntry?.()?.isDirectory === true);
      add(Array.from(event.dataTransfer.files).filter((_, at) => !folders[at]));
      if (folders.includes(true)) {
        does.current.onArrived();
        does.current.brought.say(isHosted() ? "A folder can’t be added here. Choose the files in it." : "A folder is added with the plus: then you choose it in a window of your computer.");
      }
    };
    const paste = (event: ClipboardEvent) => {
      const given = Array.from(event.clipboardData?.files ?? []);
      if (!given.length || isText(event.clipboardData!)) return;
      event.preventDefault();
      add(given);
    };
    const press = (event: KeyboardEvent) => {
      if (!(event.metaKey || event.ctrlKey) || event.shiftKey || event.altKey || event.key.toLowerCase() !== "u") return;
      event.preventDefault();
      files.current?.click();
    };
    document.addEventListener("dragenter", drag);
    document.addEventListener("dragover", drag);
    document.addEventListener("dragleave", leave);
    document.addEventListener("drop", drop);
    document.addEventListener("paste", paste);
    document.addEventListener("keydown", press);
    return () => {
      document.removeEventListener("dragenter", drag);
      document.removeEventListener("dragover", drag);
      document.removeEventListener("dragleave", leave);
      document.removeEventListener("drop", drop);
      document.removeEventListener("paste", paste);
      document.removeEventListener("keydown", press);
    };
  }, [files]);
  return (
    <>
      <input
        ref={files}
        type="file"
        multiple
        hidden
        aria-label="Files or photos"
        onChange={(event) => {
          const given = Array.from(event.target.files ?? []);
          event.target.value = "";
          if (!given.length) return;
          onArrived();
          brought.add(given);
        }}
      />
      {over ? (
        <div className="drop-here" role="status">
          <p><Drawing of="files" size="large" /> <b>Drop it anywhere</b> <span>Photos, PDFs, texts and 3D files. They go to your AI and to nobody else.</span></p>
        </div>
      ) : null}
    </>
  );
}
