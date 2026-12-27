import { tryAgain, useLong, useWaiting } from "../lib/awake";
import { OUR_APP } from "../shell/places";

/** On a server, under the box: why nothing comes yet. While all is as usual it says nothing. */
export function GettingReady() {
  const { waits, place, says } = useWaiting();
  const long = useLong();
  const app = <a className="done" href={OUR_APP} target="_blank" rel="noopener noreferrer">Get the free app</a>;
  if (waits === "failed") {
    return <p className="under-box getting" role="alert">Open Maker couldn’t start. <button type="button" className="link" onClick={tryAgain}>Try again</button></p>;
  }
  if (waits === "full") {
    return (
      <div className="under-box used-up getting" role="status">
        <p>A lot of people are designing right now. {place > 1 ? `You’re number ${place} in line` : "You’re next in line"}, and it starts automatically. If you’d rather not wait, you can use the free app right now.</p>
        {app}
      </div>
    );
  }
  if (waits === "rests") {
    return (
      <div className="under-box used-up getting" role="status">
        <p>{says} You can use the free app right now.</p>
        {app}
      </div>
    );
  }
  return long ? <p className="under-box getting" role="status">Open Maker is still getting ready. Your message will be sent as soon as it is.</p> : null;
}
