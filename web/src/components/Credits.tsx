import { creditsOf, percent, type Part } from "../lib/credits";
import type { Left } from "../api/types";
import { canUpgrade, useMe } from "../lib/me";
import { PRICING } from "../shell/places";

const many = (number: number) => number.toLocaleString("en");

/** Its name, how much of it is used, and a bar that fills with that. What is used up has no bar. */
function Row({ part, name = part.name, up = false }: { part: Part; name?: string; up?: boolean }) {
  const used = percent(part);
  return (
    <>
      <dt>{name}{up ? <a className="up" href={PRICING}>Upgrade</a> : null}</dt>
      <dd>{part.left > 0 ? `${used}% used` : "Used up"}</dd>
      {part.left > 0 ? <i aria-hidden="true"><b style={{ width: `${used}%` }} /></i> : null}
    </>
  );
}

/** What is left, by how much of it is used. In the menu of the models as short as it goes, and `large` in the settings, with the exact numbers of each. */
export function CreditsLeft({ left, large = false }: { left: Left | undefined; large?: boolean }) {
  const me = useMe();
  const all = creditsOf(me, left);
  const several = all.some((one) => one.free && one.parts.length > 1); // then what is one's own is for all of them, and the free ones aren't
  const own = all.some((one) => !one.free && one.left > 0);
  return (
    <div className="credits" data-large={large || undefined} role={large ? "status" : undefined}>
      {!own && me?.sells && !large ? <a className="link" href={PRICING}>Get more credits</a> : null}
      {all.map((one) =>
        one.free && one.parts.length > 1 ? (
          <section key={one.name} aria-label={one.name}>
            <h4>{one.name}{one.ends ? <small>{one.ends}</small> : null}</h4>
            {one.parts.map((part) => <dl key={part.name}><Row part={part} />{large && part.left > 0 ? <dd className="exact">{many(part.left)} of {many(part.of)} left</dd> : null}</dl>)}
          </section>
        ) : (
          <section key={one.name} aria-label={one.name}>
            <dl>
              <Row part={one} name={one.name} up={large && one.plan && canUpgrade(me)} />
              <dd className="exact">{one.left > 0 ? <span>{`${many(one.left)}${large ? ` of ${many(one.of)}` : one.left === 1 ? " credit" : " credits"} left${several && large ? ", for all models" : ""}`}</span> : null}<span>{one.ends}</span></dd>
            </dl>
          </section>
        ),
      )}
    </div>
  );
}
