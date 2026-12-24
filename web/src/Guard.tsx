import { Component, type ReactNode } from "react";

/** Whatever goes wrong while the page draws itself, the window never stays empty. How this looks stands in `index.html`, which says the same when the page doesn't even come. */
export class Guard extends Component<{ children: ReactNode }, { broken: boolean }> {
  override state = { broken: false };
  static getDerivedStateFromError = () => ({ broken: true });
  override render() {
    if (!this.state.broken) return this.props.children;
    return (
      <div className="load" role="alert">
        <p className="late now"><b>Something went wrong on this page.</b><br />Your designs are safe in their folder.<br /><a href="/">Load it again</a></p>
      </div>
    );
  }
}
