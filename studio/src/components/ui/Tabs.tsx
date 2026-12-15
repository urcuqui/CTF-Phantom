import * as RadixTabs from "@radix-ui/react-tabs";
import { cn } from "@/utils/cn";
import type { ReactNode } from "react";

export const Tabs = RadixTabs.Root;

export function TabList({ children, label }: { children: ReactNode; label: string }) {
  return (
    <RadixTabs.List aria-label={label} className="flex gap-1 overflow-x-auto border-b border-line">
      {children}
    </RadixTabs.List>
  );
}

export function Tab({ value, children }: { value: string; children: ReactNode }) {
  return (
    <RadixTabs.Trigger
      value={value}
      className={cn(
        "-mb-px inline-flex items-center gap-1.5 border-b-2 border-transparent px-3 py-2 text-sm font-medium whitespace-nowrap text-fg-2",
        "hover:text-fg data-[state=active]:border-phantom data-[state=active]:text-fg",
      )}
    >
      {children}
    </RadixTabs.Trigger>
  );
}

export function TabPanel({ value, children }: { value: string; children: ReactNode }) {
  return (
    <RadixTabs.Content value={value} className="pt-5 focus-visible:outline-none">
      {children}
    </RadixTabs.Content>
  );
}
