"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Search } from "lucide-react";

import { Header } from "@/components/layout/header";
import { Sidebar } from "@/components/layout/sidebar";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/hooks/use-auth";

const QUICK_LINKS = [
  { label: "Overview Dashboard", href: "/dashboard", group: "Pages" },
  { label: "Projects", href: "/projects", group: "Pages" },
  { label: "Import Repository", href: "/projects/import", group: "Pages" },
  { label: "Live Audit", href: "/audit", group: "Pages" },
  { label: "Issue Explorer", href: "/issues", group: "Pages" },
  { label: "Suggested Fixes / Diffs", href: "/fixes", group: "Pages" },
  { label: "Architecture Graph", href: "/architecture", group: "Pages" },
  { label: "Failure Simulations", href: "/simulations", group: "Pages" },
  { label: "UI/UX Audit", href: "/ui-audit", group: "Pages" },
  { label: "Repository AI Chat", href: "/chat", group: "Pages" },
  { label: "Scan History", href: "/history", group: "Pages" },
  { label: "Settings", href: "/settings", group: "Pages" },
];

export function AppShell({ children }: { children: ReactNode }) {
  const { user, isLoading } = useAuth();
  const router = useRouter();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!isLoading && !user) {
      router.replace("/login");
    }
  }, [isLoading, user, router]);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return QUICK_LINKS.slice(0, 10);
    return QUICK_LINKS.filter((item) =>
      item.label.toLowerCase().includes(q)
    ).slice(0, 12);
  }, [query]);

  if (isLoading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background text-xs text-muted">
        Verifying session...
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <Sidebar
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((prev) => !prev)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header
          onOpenMenu={() => setMobileOpen(true)}
          onOpenSearch={() => setSearchOpen(true)}
        />
        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
          {children}
        </main>
      </div>

      <Dialog
        open={searchOpen}
        onClose={() => setSearchOpen(false)}
        title="Quick Search"
        description="Jump to workspace pages"
      >
        <div className="space-y-3">
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted" />
            <Input
              autoFocus
              aria-label="Search pages"
              placeholder="Search pages..."
              className="pl-8"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
          <ul className="max-h-72 space-y-1 overflow-y-auto">
            {filtered.length === 0 ? (
              <li className="py-6 text-center text-xs text-muted">
                No matching pages.
              </li>
            ) : (
              filtered.map((item) => (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={() => {
                      setSearchOpen(false);
                      setQuery("");
                    }}
                    className="flex items-center justify-between gap-2 rounded-md px-2.5 py-2 text-xs text-foreground hover:bg-background"
                  >
                    <span className="truncate">{item.label}</span>
                    <span className="shrink-0 font-mono text-[10px] text-muted">
                      {item.group}
                    </span>
                  </Link>
                </li>
              ))
            )}
          </ul>
        </div>
      </Dialog>
    </div>
  );
}
