import {
  Activity, BarChart3, BookOpen, FileText, FlaskConical, LayoutDashboard, Map, Settings, ShieldCheck, type LucideIcon,
} from "lucide-react";

export interface NavItem {
  label: string;
  to: string;
  icon: LucideIcon;
  /** Planned modules are shown disabled and labelled; they are never presented as functional. */
  planned?: boolean;
  end?: boolean;
}

export const NAV: { section: string; items: NavItem[] }[] = [
  {
    section: "Workspace",
    items: [
      { label: "Overview", to: "/", icon: LayoutDashboard, end: true },
      { label: "Experiments", to: "/experiments", icon: FlaskConical },
      { label: "Trace Explorer", to: "/traces", icon: Activity },
      { label: "Challenge Atlas", to: "/challenges", icon: Map, planned: true },
      { label: "Analytics", to: "/analytics", icon: BarChart3, planned: true },
      { label: "Evidence Review", to: "/review", icon: ShieldCheck, planned: true },
    ],
  },
  {
    section: "Resources",
    items: [
      { label: "Research Protocol", to: "/docs/experimental-protocol", icon: FileText },
      { label: "Documentation", to: "/docs", icon: BookOpen, end: true },
    ],
  },
  { section: "System", items: [{ label: "Settings", to: "/settings", icon: Settings }] },
];
