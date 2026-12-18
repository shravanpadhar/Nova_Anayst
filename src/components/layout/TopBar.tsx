"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";

const NAV = [
  { href: "/app", label: "Workspace" },
  { href: "/evals", label: "Evals" },
  { href: "/about", label: "How it works" },
  { href: "/settings", label: "Settings" },
];

export function TopBar({ right }: { right?: React.ReactNode }) {
  const path = usePathname();
  return (
    <header className="sticky top-0 z-30 border-b border-border bg-bg/90 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-[1600px] items-center gap-4 px-4">
        <Logo />
        <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
          {NAV.map((n) => (
            <Link
              key={n.href}
              href={n.href}
              aria-current={path?.startsWith(n.href) ? "page" : undefined}
              className={`rounded-[10px] px-3 py-2 text-sm hover:bg-surface-2 ${path?.startsWith(n.href) ? "text-text" : "text-muted"}`}
            >
              {n.label}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-2">
          {right}
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
