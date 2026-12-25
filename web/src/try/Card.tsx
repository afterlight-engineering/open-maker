import type { ComponentProps } from "react";
import { Card as Whole } from "../tryit/Card";

/** After a push: what came of it, and what would help. Here no AI can be asked for it. */
export const Card = (props: ComponentProps<typeof Whole>) => <Whole {...props} onAsk={undefined} />;
