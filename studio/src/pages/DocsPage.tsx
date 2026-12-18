import { useQuery } from "@tanstack/react-query";
import Markdown, { type Components } from "react-markdown";
import { Link, useParams } from "react-router";
import remarkGfm from "remark-gfm";
import { FileText } from "lucide-react";
import { Card, PageHeader } from "@/components/ui/Card";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { useDocuments } from "@/hooks/queries";
import { api } from "@/services/api";
import type { DocEntry } from "@/types/api";

function docLink(href: string | undefined, docs: DocEntry[]): string | null {
  if (!href) return null;
  const match = /^(?:\.\/|\.\.\/docs\/|docs\/)?([a-z0-9-]+)\.md(#.*)?$/.exec(href);
  if (match && docs.some((d) => d.id === match[1] && d.available)) return `/docs/${match[1]}${match[2] ?? ""}`;
  return null;
}

function components(docs: DocEntry[]): Components {
  return {
    a: ({ href, children }) => {
      const internal = docLink(href, docs);
      if (internal) return <Link to={internal}>{children}</Link>;
      if (href?.startsWith("#")) return <a href={href}>{children}</a>;
      if (href && /^https:\/\//.test(href)) return <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>;
      // Other links (repository-relative paths, http:, mailto:, javascript:) are shown as text, not followed.
      return <span title={href}>{children}</span>;
    },
    // Images are never fetched; show their alternative text.
    img: ({ alt }) => <span className="text-fg-2">[image: {alt ?? "no description"}]</span>,
  };
}

export function DocsIndexPage() {
  const { data, error, isLoading } = useDocuments();
  if (isLoading) return <LoadingState />;
  if (error || !data) return <ErrorState error={error} />;
  const groups = [["protocol", "Research protocol"], ["documentation", "Documentation"], ["integrity", "Integrity research"]] as const;
  return (
    <>
      <PageHeader eyebrow="Resources" title="Documentation" description="Project documents shipped in the repository's docs/ directory, rendered read-only." />
      <div className="grid gap-6 md:grid-cols-2">
        {groups.map(([cat, title]) => (
          <Card key={cat}>
            <h2 className="border-b border-line px-4 py-3 text-sm font-semibold">{title}</h2>
            <ul className="divide-y divide-line">
              {data.filter((d) => d.category === cat).map((d) => (
                <li key={d.id} className="flex items-center gap-2 px-4 py-2.5 text-sm">
                  <FileText aria-hidden className="size-4 text-fg-3" />
                  {d.available ? <Link to={`/docs/${d.id}`} className="text-fg hover:underline">{d.title}</Link> : <span className="text-fg-3">{d.title} (not found)</span>}
                </li>
              ))}
            </ul>
          </Card>
        ))}
      </div>
    </>
  );
}

export function DocPage() {
  const { docId = "" } = useParams();
  const docs = useDocuments();
  const { data, error, isLoading } = useQuery({ queryKey: ["doc", docId], queryFn: () => api.document(docId) });
  if (isLoading) return <LoadingState />;
  if (error || !data) return <ErrorState error={error} title="Document unavailable" />;
  return (
    <>
      <PageHeader eyebrow={<Link to="/docs" className="hover:underline">Documentation</Link>} title={data.title} description={<span className="font-mono text-xs">{data.source}</span>} />
      <Card className="px-5 py-6 sm:px-8">
        {data.markdown.trim() ? (
          <article className="prose-doc max-w-4xl">
            <Markdown remarkPlugins={[remarkGfm]} skipHtml components={components(docs.data ?? [])}>{data.markdown}</Markdown>
          </article>
        ) : <EmptyState title="This document is empty" />}
      </Card>
    </>
  );
}
