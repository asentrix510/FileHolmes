import { NavLink, Outlet } from "react-router-dom";
import {
  Bot,
  Copy,
  FolderTree,
  HardDrive,
  Layers,
  LayoutDashboard,
  Lightbulb,
  Search,
  Settings as SettingsIcon,
} from "lucide-react";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/explorer", label: "File Explorer", icon: FolderTree },
  { to: "/groups", label: "File Groups", icon: Layers },
  { to: "/search", label: "Smart Search", icon: Search },
  { to: "/assistant", label: "AI Assistant", icon: Bot },
  { to: "/duplicates", label: "Duplicates", icon: Copy },
  { to: "/analytics", label: "Analytics", icon: HardDrive },
  { to: "/recommendations", label: "Recommendations", icon: Lightbulb },
  { to: "/settings", label: "Settings", icon: SettingsIcon },
];

export function Layout() {
  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      <aside className="w-60 shrink-0 border-r border-slate-800 bg-slate-900/70 p-4">
        <div className="mb-6 px-2">
          <h1 className="text-lg font-bold tracking-tight text-sky-400">FileHolmes</h1>
          <p className="text-xs text-slate-400">Local File Intelligence</p>
        </div>
        <nav className="space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-sky-500/15 text-sky-300"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                }`
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-6xl">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
