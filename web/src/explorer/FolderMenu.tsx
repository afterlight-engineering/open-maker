import { More } from "../shell/More";
import { Row } from "../shell/DesignMenu";
import { FILES } from "../shell/words";
import { useHosted } from "../lib/hosted";

interface FolderMenuProps {
  name: string;
  /** It stands in the list by itself, so its name is a matter of Finder. */
  root: boolean;
  /** Its drive is plugged in. */
  there: boolean;
  onNew: () => void;
  onRename: () => void;
  onShow: () => void;
  /** Only for an empty one. */
  onRemove?: (() => void) | undefined;
  /** Not for the first one. */
  onOut?: (() => void) | undefined;
}

/** Everything one can do with a folder: the same in the tree and on its tile. */
export function FolderMenu({ name, root, there, onNew, onRename, onShow, onRemove, onOut }: FolderMenuProps) {
  const hosted = useHosted();
  if (!there && !onOut) return null;
  return (
    <More says={`More for ${name}`}>
      {(close) => {
        const then = (work: () => void) => () => { close(); work(); };
        return (
          <>
            {/* with these two a field for a name takes the focus, and that closes this */}
            {there ? <Row sign="new" says="New folder in it" onPress={onNew} /> : null}
            {there && !root ? <Row sign="rename" says="Rename" onPress={onRename} /> : null}
            {there && !hosted ? <Row sign="out" says={`Show in ${FILES}`} onPress={then(onShow)} /> : null}
            {onRemove ? <Row sign="delete" says="Remove this empty folder" apart onPress={then(onRemove)} /> : null}
            {onOut ? <Row sign="away" says="Take out of the list" apart onPress={then(onOut)} /> : null}
          </>
        );
      }}
    </More>
  );
}
