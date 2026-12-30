import { Fragment, useRef, useState, type ReactNode } from "react";
import { Icon } from "./Icon";
import { Pop } from "./Pop";
import "./choice.css";

interface Option {
  value: string;
  name: string;
  note?: string | undefined;
  summary?: string;
  keywords?: string;
  divider?: boolean;
}

interface ChoiceProps {
  label: string;
  options: Option[];
  value: string;
  choose: (value: string) => void;
  icon?: ReactNode;
  disabled?: boolean;
  search?: string;
  noMatches?: string;
  compact?: boolean;
  placeholder?: string;
  action?: { name: string; note: string; run: () => void } | undefined;
}

/** Labelled fields and compact selectors share the same searchable menu. */
export function Choice({ action, label, options, value, choose, icon, disabled = false, search, noMatches = "No matches.", compact, placeholder = "Choose one" }: ChoiceProps) {
  const [query, setQuery] = useState("");
  const rows = useRef<HTMLDivElement>(null);
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const visible = words.length ? options.filter((one) => {
    const text = [one.name, one.note, one.keywords].join(" ").toLowerCase();
    return words.every((word) => text.includes(word));
  }) : options;
  const selected = options.find((one) => one.value === value);
  const title = selected?.name ?? placeholder;

  return (
    <div className="choice-field">
      <Pop label={label} anchor="field" className={compact ? "drop" : "drop labelled"} disabled={disabled}
        onOpen={() => setQuery("")} button={<>
          {icon}
          {compact ? <span>{title}</span> : <span>
            <small>{label}</small><b>{title}</b>
            {selected?.summary ? <small>{selected.summary}</small> : null}
          </span>}
          <Icon name="down" size="small" />
        </>}>
        {(close) => <>
          {search ? <input type="search" aria-label={search} placeholder={search} value={query} autoComplete="off" spellCheck={false}
            onKeyDown={(event) => { if (event.key === "Enter") event.preventDefault(); }}
            onChange={(event) => {
              if (rows.current) rows.current.scrollTop = 0;
              setQuery(event.target.value);
            }} /> : null}
          <div ref={rows} className="rows-that-scroll">
            {visible.map((one, index) => (
              <Fragment key={one.value}>
                {one.divider && index > 0 && <hr />}
                <button type="button" aria-label={one.name} aria-description={one.note} aria-pressed={value === one.value}
                  onClick={() => { if (value !== one.value) choose(one.value); close(); }}>
                  <span className="two-lines"><b>{one.name}</b>{one.note ? <small className="soft">{one.note}</small> : null}</span>
                  {value === one.value ? <Icon name="good" size="small" /> : null}
                </button>
              </Fragment>
            ))}
            {visible.length ? null : <p role="status">{noMatches}</p>}
            {action && <>
              <hr />
              <button type="button" aria-label={action.name} aria-description={action.note} onClick={() => { close(); action.run(); }}>
                <span className="two-lines"><b>{action.name}</b><small className="soft">{action.note}</small></span>
              </button>
            </>}
          </div>
        </>}
      </Pop>
    </div>
  );
}
