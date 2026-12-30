const steps = ["Adjust", "Prepare", "Preview"] as const;
type Step = typeof steps[number];

export interface PrintPathProps {
  current: Step;
  adjust?: (() => void) | undefined;
  prepare?: (() => void) | undefined;
  layers?: (() => void) | undefined;
}

export function PrintPath({ current, adjust, prepare, layers }: PrintPathProps) {
  const actions = { Adjust: adjust, Prepare: prepare, Preview: layers };
  return steps.map((name) => (
    <button key={name} type="button" aria-current={name === current ? "step" : undefined}
      disabled={name === current || !actions[name]} onClick={actions[name]}>{name}</button>
  ));
}
