"use client";

import { useEffect } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  Bug,
  ChevronLeft,
  ChevronRight,
  FolderGit2,
  GitCompareArrows,
  History,
  LayoutDashboard,
  MessageSquareCode,
  MonitorSmartphone,
  Network,
  Settings,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";

import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/projects", label: "Projects", icon: FolderGit2 },
  { href: "/audit", label: "Live Audit", icon: Activity },
  { href: "/issues", label: "Issue Explorer", icon: Bug },
  { href: "/architecture", label: "Architecture", icon: Network },
  { href: "/fixes", label: "Suggested Fixes", icon: GitCompareArrows },
  { href: "/simulations", label: "Failure Simulations", icon: ShieldAlert },
  { href: "/ui-audit", label: "UI/UX Audit", icon: MonitorSmartphone },
  { href: "/chat", label: "Repository AI Chat", icon: MessageSquareCode },
  { href: "/history", label: "Scan History", icon: History },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}: {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}) {
  const pathname = usePathname();

  useEffect(() => {
    if (!mobileOpen) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onCloseMobile();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileOpen, onCloseMobile]);

  function renderNavContent(isMobile: boolean) {
    const narrow = !isMobile && collapsed;
    return (
      <div className="flex h-full flex-col border-r border-border bg-surface">
        <div className="flex h-14 items-center justify-between border-b border-border px-3">
          <Link
            href="/"
            className="flex items-center gap-2 overflow-hidden font-semibold text-foreground"
            title="AccessGuard AI"
          >
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-accent/15 text-accent">
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            </span>
            {!narrow ? (
              <span className="truncate text-sm tracking-tight">AccessGuard AI</span>
            ) : null}
          </Link>
          {isMobile ? (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close navigation menu"
              className="rounded-md p-1 text-muted hover:text-foreground"
            >
              <X className="h-4 w-4" />
            </button>
          ) : (
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              className="rounded-md p-1 text-muted hover:bg-background hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              {collapsed ? (
                <ChevronRight className="h-4 w-4" />
              ) : (
                <ChevronLeft className="h-4 w-4" />
              )}
            </button>
          )}
        </div>

        <nav className="flex-1 space-y-0.5 overflow-y-auto p-2" aria-label="Main navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              pathname === item.href ||
              (item.href !== "/dashboard" && pathname.startsWith(`${item.href}/`));
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={isMobile ? onCloseMobile : undefined}
                title={narrow ? item.label : undefined}
                className={cn(
                  "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
                  active
                    ? "bg-surface-hover text-accent"
                    : "text-muted hover:bg-surface-hover/70 hover:text-foreground",
                  narrow && "justify-center px-0"
                )}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                {!narrow ? <span className="truncate">{item.label}</span> : null}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-border p-3">
          {!narrow ? (
            <p className="font-mono text-[11px] text-muted">AccessGuard AI</p>
          ) : (
            <p className="text-center font-mono text-[10px] text-muted">AG</p>
          )}
        </div>
      </div>
    );
  }

  return (
    <>
      <aside
        className={cn(
          "hidden shrink-0 transition-[width] duration-200 lg:block",
          collapsed ? "w-16" : "w-60"
        )}
      >
        {renderNavContent(false)}
      </aside>
      {mobileOpen ? (
        <div
          className="fixed inset-0 z-50 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation menu"
        >
          <div className="w-64 max-w-[85vw]">{renderNavContent(true)}</div>
          <button
            type="button"
            className="flex-1 bg-foreground/35"
            aria-label="Close navigation overlay"
            onClick={onCloseMobile}
          />
        </div>
      ) : null}
    </>
  );
}
