import { useState, type ReactNode } from "react";
import { Icon } from "./Icon";
import { Pop } from "./Pop";
import "./choice.css";

interface Option {
  value: string;
  name: string;
  note?: string | undefined;
  summary?: string;
}

interface ChoiceProps {
  label: string;
  options: Option[];
  value: string;
  choose: (value: string) => void;
  icon?: ReactNode;
  disabled?: boolean;
  search?: string;
  compact?: boolean;
  placeholder?: string;
}

/** Labelled fields and compact selectors share the same searchable menu. */
export function Choice({ label, options, value, choose, icon, disabled = false, search, compact, placeholder = "Choose one" }: ChoiceProps) {
  const [query, setQuery] = useState("");
  const match = query.trim().toLowerCase();
  const visible = match ? options.filter((one) => `${one.name} ${one.note ?? ""}`.toLowerCase().includes(match)) : options;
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
          {search ? <input type="search" aria-label={search} placeholder={search} value={query}
            onKeyDown={(event) => { if (event.key === "Enter") event.preventDefault(); }}
            onChange={(event) => setQuery(event.target.value)} /> : null}
          {visible.map((one) => (
            <button key={one.value} type="button" aria-label={one.name} aria-description={one.note} aria-pressed={value === one.value}
              onClick={() => { if (value !== one.value) choose(one.value); close(); }}>
              <span className="two-lines"><b>{one.name}</b>{one.note ? <small className="soft">{one.note}</small> : null}</span>
              {value === one.value ? <Icon name="good" size="small" /> : null}
            </button>
          ))}
          {visible.length ? null : <p role="status">No matches.</p>}
        </>}
      </Pop>
    </div>
  );
}
