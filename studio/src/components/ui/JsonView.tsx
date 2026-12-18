import type { JsonValue } from "@/types/api";
import { jsonText } from "@/utils/format";
import { CodeBlock } from "./CodeBlock";

/** JSON as escaped text. Strings that look like HTML/URLs remain inert text. */
export function JsonView({ value, label, maxHeight }: { value: JsonValue | undefined; label?: string; maxHeight?: string }) {
  return <CodeBlock text={jsonText(value)} label={label} maxHeight={maxHeight} />;
}
