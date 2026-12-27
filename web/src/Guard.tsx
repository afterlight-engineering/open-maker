import { Component, type ReactNode } from "react";
import { forget } from "./state";
import { below } from "./lib/below";
import { isHosted } from "./lib/hosted";

/** Whatever goes wrong while the page draws itself, the window never stays empty. How this looks stands in `index.html`, which says the same when the page doesn't even come.
 *
 * Usually it is the open design that can't be drawn. So that one is forgotten, or the page would open it again and stop again, for ever. */
export class Guard extends Component<{ children: ReactNode }, { broken: boolean; open: string | null }> {
  override state = { broken: false, open: null as string | null };
  static getDerivedStateFromError = () => ({ broken: true });
  override componentDidCatch() {
    const open = forget();
    if (open) this.setState({ open });
  }
  override render() {
    const { broken, open } = this.state;
    if (!broken) return this.props.children;
    return (
      <div className="load" role="alert">
        <p className="late now"><b>Something went wrong on this page{open ? ` while “${open}” was open` : ""}.</b><br />{isHosted() ? "Your designs are safe." : "Your designs are safe in their folder."}<br /><a href={below("/")}>Load it again</a></p>
      </div>
    );
  }
}
