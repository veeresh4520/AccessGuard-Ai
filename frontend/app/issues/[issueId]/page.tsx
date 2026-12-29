import Link from "next/link";
import { AppShell } from "@/components/layout/app-shell";
export default function IssuePage() {
  return <AppShell><div className="space-y-4"><h1 className="text-xl font-semibold">Issue details</h1><p>Choose the project, snapshot, audit and finding in Issue Explorer to see the current evidence and source.</p><Link className="text-accent underline" href="/issues">Open Issue Explorer</Link></div></AppShell>;
}
