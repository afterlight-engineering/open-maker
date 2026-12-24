import { Panel } from "../components/Panel";
import type { Command } from "./commands";
import { DELETES, keys } from "./context";

/** What one can type and press. */
export function Help({ commands, onClose }: { commands: Command[]; onClose: () => void }) {
  const pressed: [string, string][] = [[keys("U"), "Add files or photos"], [keys("B"), "The list at the left"], [keys(","), "Settings"], ["Enter", "Send"], ["Shift Enter", "A new line"], [DELETES, "Delete the designs you chose in My projects"], ["Esc", "Close what is open"]];
  return (
    <Panel title="Help" onClose={onClose}>
      <p>Say what you want in your own words. A slash in the empty box shows these, too:</p>
      <dl className="help">{commands.map((command) => <div key={command.name}><dt>/{command.name}{command.takes ? ` ${command.takes}` : ""}</dt><dd>{command.says}</dd></div>)}</dl>
      <p>And on the keyboard:</p>
      <dl className="help">{pressed.map(([key, says]) => <div key={key}><dt>{key}</dt><dd>{says}</dd></div>)}</dl>
    </Panel>
  );
}
