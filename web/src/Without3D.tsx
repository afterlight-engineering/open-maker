import { Component, type ReactNode } from "react";

/**
 * Around the 3D view alone. A computer without a graphics card that the browser trusts can't show it, and neither can one whose graphics have
 * just failed. The talk, the sizes and the downloads need none of that, so they stay.
 */
export class Without3D extends Component<{ children: ReactNode }, { broken: boolean }> {
  override state = { broken: false };
  static getDerivedStateFromError = () => ({ broken: true });
  override render() {
    if (!this.state.broken) return this.props.children;
    return (
      <div className="no-view" role="status">
        <p><b>The 3D view can’t be shown on this computer right now.</b><br />You can go on designing, change the sizes and download it.<br /><button type="button" className="link" onClick={() => this.setState({ broken: false })}>Try it again</button></p>
      </div>
    );
  }
}
