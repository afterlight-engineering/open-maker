import { creditsOf, percent, type Credits } from "../lib/credits";
import type { Left } from "../api/types";
import { canUpgrade, useMe } from "../lib/me";
import { PRICING } from "../shell/places";

/** Show subscriptions first, then one-time packs. Keep the design and any unsent words open. */
export function CreditActions({ href }: { href: string }) {
  const me = useMe();
  if (!me?.sells) return null;
  const upgrade = canUpgrade(me);
  const page = { href, target: "_blank", rel: "noopener noreferrer" };
  return (
    <span className="credit-actions">
      {upgrade ? <a className="strong" {...page}>Upgrade plan</a> : null}
      <a className={upgrade ? "done" : "strong"} {...page}>
        <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7">
          <path d="M4 7v10a8 3.5 0 0 0 16 0V7M4 12a8 3.5 0 0 0 16 0" />
          <ellipse cx="12" cy="7" rx="8" ry="3.5" />
        </svg>
        Buy credits
      </a>
    </span>
  );
}

const many = (number: number) => number.toLocaleString("en");

/** Its name, how much of it is used, and a bar that fills with that. What is used up has no bar. */
function Row({ part }: { part: Credits }) {
  if (part.free) return <><dt>{part.name}</dt><dd>{many(part.left)} {part.left === 1 ? "credit" : "credits"} left</dd></>;
  const used = percent(part);
  return (
    <>
      <dt>{part.name}</dt>
      <dd>{part.left > 0 ? `${used}% used` : "Used up"}</dd>
      {part.left > 0 ? <i aria-hidden="true"><b style={{ width: `${used}%` }} /></i> : null}
    </>
  );
}

/** What is left, by how much of it is used. In the menu of the models as short as it goes, and `large` in the settings, with the exact numbers of each. */
export function CreditsLeft({ left, large = false, pricing = PRICING }: { left: Left | undefined; large?: boolean; pricing?: string }) {
  const me = useMe();
  const all = creditsOf(me, left);
  return (
    <div className="credits" data-large={large || undefined} role={large ? "status" : undefined}>
      {large ? null : <CreditActions href={pricing} />}
      {all.map((one) =>
        (
          <section key={one.name} aria-label={one.name}>
            <dl>
              <Row part={one} />
              {one.free ? (one.ends ? <dd className="exact">{one.ends}</dd> : null) : <dd className="exact">{one.left > 0 ? <span>{`${many(one.left)}${large ? ` of ${many(one.of)}` : one.left === 1 ? " credit" : " credits"} left`}</span> : null}<span>{one.ends}</span></dd>}
            </dl>
          </section>
        ),
      )}
    </div>
  );
}
