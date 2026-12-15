import { ChevronRight } from "lucide-react";
import { Link, useLocation } from "react-router";

const STATIC: Record<string, string> = {
  experiments: "Experiments", traces: "Trace Explorer", docs: "Documentation", settings: "Settings", episodes: "Episodes",
};

export function Breadcrumbs() {
  const { pathname } = useLocation();
  const parts = pathname.split("/").filter(Boolean).map(decodeURIComponent);
  const crumbs: { label: string; to: string }[] = [{ label: "Overview", to: "/" }];
  let acc = "";
  parts.forEach((part, i) => {
    acc += `/${encodeURIComponent(part)}`;
    if (part === "episodes" && parts[i - 2] === "experiments") return; // no standalone episodes page
    crumbs.push({ label: STATIC[part] && i % 2 === 0 ? STATIC[part] : part, to: acc });
  });
  return (
    <nav aria-label="Breadcrumb" className="min-w-0">
      <ol className="flex min-w-0 items-center gap-1 text-sm text-fg-2">
        {crumbs.map((c, i) => {
          const last = i === crumbs.length - 1;
          return (
            <li key={c.to} className="flex min-w-0 items-center gap-1">
              {i > 0 ? <ChevronRight aria-hidden className="size-3.5 shrink-0 text-fg-3" /> : null}
              {last ? (
                <span aria-current="page" className="truncate font-medium text-fg">{c.label}</span>
              ) : (
                <Link to={c.to} className="truncate hover:text-fg hover:underline">{c.label}</Link>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
