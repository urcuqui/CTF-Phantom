import { NavLink } from "react-router";
import { PhantomLogo } from "@/components/brand/PhantomLogo";
import { cn } from "@/utils/cn";
import { NAV } from "./nav";

export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2.5 px-4 py-4">
        <PhantomLogo size={30} />
        <div className="leading-tight">
          <div className="text-sm font-semibold text-fg">CTF-Phantom</div>
          <div className="text-xs text-fg-2">Research Studio</div>
        </div>
      </div>
      <nav aria-label="Main" className="flex-1 space-y-5 overflow-y-auto px-2 pb-4">
        {NAV.map(({ section, items }) => (
          <div key={section}>
            <h2 className="px-2 pb-1 text-[11px] font-semibold tracking-wider text-fg-3 uppercase">{section}</h2>
            <ul className="space-y-0.5">
              {items.map((item) => (
                <li key={item.to}>
                  {item.planned ? (
                    <span
                      aria-disabled="true"
                      title="Planned for a later phase; not available yet"
                      className="flex cursor-not-allowed items-center gap-2.5 rounded-md px-2 py-1.5 text-sm text-fg-3"
                    >
                      <item.icon aria-hidden className="size-4" />
                      <span className="flex-1">{item.label}</span>
                      <span className="rounded border border-line px-1.5 text-[10px] font-medium tracking-wide uppercase">Planned</span>
                    </span>
                  ) : (
                    <NavLink
                      to={item.to}
                      end={item.end}
                      onClick={onNavigate}
                      className={({ isActive }) => cn(
                        "flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm",
                        isActive ? "bg-phantom-soft font-medium text-phantom-fg" : "text-fg-2 hover:bg-elevated hover:text-fg",
                      )}
                    >
                      <item.icon aria-hidden className="size-4" />
                      {item.label}
                    </NavLink>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>
    </div>
  );
}
