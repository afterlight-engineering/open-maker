/** Slower than this for a while, in seconds a picture, and it takes fewer points. */
const SLOW = 1 / 38;
/** So long it may be slow, in seconds. */
const WHILE = 1.2;
/** So many of the points are left each time. */
const LEFT = 0.56;
/** After so many times it has to be faster. If not, the points were not the reason. */
const TRIES = 2;

/**
 * How many points a picture may have, so that it runs. Whoever has a strong graphics card gets all of them. If the pictures come slowly there are
 * fewer, step by step. Some browsers never draw more than thirty pictures a second, to save the battery: then fewer points help nobody, and it
 * goes back to all of them and stays there.
 */
export class Pace {
  private slow = 0;
  private takes = 0;
  private tries = 0;
  private before = { most: 0, takes: 0 };
  private stays = false;

  constructor(public most: number) {}

  /** After each picture: how long it took, how many points it had, and how few it may have. `true`: from now on there are others. */
  after(seconds: number, points: number, least: number): boolean {
    if (this.stays) return false;
    this.takes += (seconds - this.takes) * Math.min(1, seconds / 0.4);
    this.slow = seconds > SLOW ? this.slow + seconds : Math.max(0, this.slow - 2 * seconds);
    if (this.slow < WHILE) return false;
    this.slow = 0;
    const lowest = points <= least * 1.01;
    if (this.tries > 0 && (this.tries >= TRIES || lowest)) {
      if (this.takes > this.before.takes * 0.88) {
        this.most = this.before.most;
        this.stays = true;
        return true;
      }
      this.tries = 0;
    }
    if (lowest) return false;
    if (this.tries === 0) this.before = { most: this.most, takes: this.takes };
    this.tries += 1;
    this.most = Math.max(least, points * LEFT);
    return true;
  }
}
