import { Lock, Menu, X } from "lucide-react";
import { useState } from "react";
import { Outlet } from "react-router";
import { useHealth } from "@/hooks/queries";
import { Breadcrumbs } from "./Breadcrumbs";
import { Sidebar } from "./Sidebar";
import { ThemeSwitcher } from "./ThemeSwitcher";

export function AppShell() {
  const [open, setOpen] = useState(false);
  const health = useHealth();

  return (
    <div className="flex min-h-full">
      <a href="#main" className="sr-only-focusable fixed top-2 left-2 z-50 rounded bg-phantom px-3 py-2 text-sm text-white">
        Skip to content
      </a>
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 border-r border-line bg-surface lg:block">
        <Sidebar />
      </aside>
      {open ? (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <button type="button" aria-label="Close navigation" className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-64 border-r border-line bg-surface shadow-xl">
            <button type="button" aria-label="Close navigation" onClick={() => setOpen(false)} className="absolute top-4 right-3 rounded p-1 text-fg-2 hover:text-fg">
              <X aria-hidden className="size-5" />
            </button>
            <Sidebar onNavigate={() => setOpen(false)} />
          </div>
        </div>
      ) : null}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-3 border-b border-line bg-surface px-4">
          <button type="button" aria-label="Open navigation" onClick={() => setOpen(true)} className="rounded p-1 text-fg-2 hover:text-fg lg:hidden">
            <Menu aria-hidden className="size-5" />
          </button>
          <div className="min-w-0 flex-1"><Breadcrumbs /></div>
          <span className="hidden items-center gap-1 rounded-full border border-line px-2 py-0.5 text-xs text-fg-2 sm:inline-flex" title="The Studio never modifies research artifacts">
            <Lock aria-hidden className="size-3" /> Read-only
          </span>
          <span className="hidden text-xs text-fg-2 md:inline" title="Studio is bound to the loopback interface">
            Local · 127.0.0.1
          </span>
          <ThemeSwitcher />
          {health.data ? <span className="hidden font-mono text-xs text-fg-3 xl:inline">v{health.data.version}</span> : null}
        </header>
        <main id="main" tabIndex={-1} className="min-w-0 flex-1 px-4 py-6 sm:px-6 lg:px-8 focus:outline-none">
          <div className="mx-auto max-w-[1400px]">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
