"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ChevronRight, LogOut, Menu, Search, User } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/use-auth";
import { systemService } from "@/services/system-service";

const ROUTE_LABELS: Record<string, string> = {
  dashboard: "Overview",
  projects: "Projects",
  import: "Import Repository",
  audit: "Live Audit",
  issues: "Issue Explorer",
  architecture: "Architecture",
  fixes: "Suggested Fixes",
  simulations: "Failure Simulations",
  "ui-audit": "UI/UX Audit",
  chat: "Repository AI Chat",
  history: "Scan History",
  settings: "Settings",
};

export function Header({
  onOpenMenu,
  onOpenSearch,
}: {
  onOpenMenu: () => void;
  onOpenSearch: () => void;
}) {
  const { user, logout } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const [apiState, setApiState] = useState<"checking" | "online" | "offline">(
    "checking"
  );
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!menuOpen) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") setMenuOpen(false);
    }
    function onMouseDown(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("mousedown", onMouseDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("mousedown", onMouseDown);
    };
  }, [menuOpen]);

  useEffect(() => {
    let mounted = true;
    systemService
      .health()
      .then(() => {
        if (mounted) setApiState("online");
      })
      .catch(() => {
        if (mounted) setApiState("offline");
      });
    return () => {
      mounted = false;
    };
  }, []);

  async function handleLogout() {
    setMenuOpen(false);
    await logout();
    router.push("/login");
  }

  const segments = pathname.split("/").filter(Boolean);

  return (
    <header className="flex h-14 items-center justify-between gap-2 border-b border-border bg-surface px-4">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMenu}
          aria-label="Open navigation menu"
          className="rounded-md p-1.5 text-muted hover:bg-background hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent lg:hidden"
        >
          <Menu className="h-4 w-4" />
        </button>

        <nav aria-label="Breadcrumb" className="hidden items-center gap-1 text-xs sm:flex">
          <Link href="/dashboard" className="text-muted hover:text-foreground">
            Workspace
          </Link>
          {segments.map((seg, i) => {
            const href = "/" + segments.slice(0, i + 1).join("/");
            const label = ROUTE_LABELS[seg] ?? (seg.length > 14 ? `${seg.slice(0, 8)}...` : seg);
            const isLast = i === segments.length - 1;
            return (
              <span key={href} className="flex items-center gap-1">
                <ChevronRight className="h-3.5 w-3.5 text-muted" aria-hidden="true" />
                {isLast ? (
                  <span className="font-medium text-foreground">{label}</span>
                ) : (
                  <Link href={href} className="text-muted hover:text-foreground">
                    {label}
                  </Link>
                )}
              </span>
            );
          })}
        </nav>
      </div>

      <div className="flex items-center gap-2 sm:gap-3">
        <button
          type="button"
          onClick={onOpenSearch}
          aria-label="Open global search"
          className="flex h-8 items-center gap-2 rounded-md border border-border bg-background px-2.5 text-xs text-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          <Search className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="hidden md:inline">Search...</span>
          <kbd className="hidden rounded border border-border px-1 font-mono text-[10px] md:inline">
            Ctrl K
          </kbd>
        </button>

        <Badge
          variant={
            apiState === "online"
              ? "success"
              : apiState === "offline"
              ? "error"
              : "neutral"
          }
          className="hidden sm:inline-flex"
        >
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              apiState === "online"
                ? "bg-verified"
                : apiState === "offline"
                ? "bg-critical"
                : "bg-muted"
            }`}
          />
          {apiState === "online"
            ? "API Connected"
            : apiState === "offline"
            ? "API Offline"
            : "Checking..."}
        </Badge>

        {user ? (
          <div className="relative" ref={menuRef}>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setMenuOpen((prev) => !prev)}
              aria-expanded={menuOpen}
              aria-haspopup="menu"
            >
              <User className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">{user.username}</span>
            </Button>
            {menuOpen ? (
              <div
                role="menu"
                className="absolute right-0 top-10 z-40 w-52 rounded-md border border-border bg-surface p-1 shadow-xl"
              >
                <div className="border-b border-border px-2.5 py-2">
                  <p className="text-xs font-medium text-foreground">{user.username}</p>
                  <p className="truncate text-[11px] text-muted">{user.email}</p>
                </div>
                <Link
                  href="/settings"
                  role="menuitem"
                  onClick={() => setMenuOpen(false)}
                  className="mt-1 block rounded px-2.5 py-1.5 text-xs text-muted hover:bg-background hover:text-foreground"
                >
                  Settings
                </Link>
                <button
                  type="button"
                  role="menuitem"
                  onClick={handleLogout}
                  className="flex w-full items-center gap-2 rounded px-2.5 py-1.5 text-left text-xs text-critical hover:bg-background"
                >
                  <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Log out</span>
                </button>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </header>
  );
}
