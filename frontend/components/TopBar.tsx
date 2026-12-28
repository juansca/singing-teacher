"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export default function TopBar() {
  const path = usePathname() ?? "/";
  const current = (href: string) => (href === "/" ? path === "/" || path.startsWith("/practice") || path.startsWith("/compare") : path.startsWith(href));
  return (
    <header className="topbar">
      <Link href="/" className="brand">
        <span className="brand-mark" aria-hidden="true">
          <i style={{ height: 8 }} />
          <i style={{ height: 16 }} />
          <i style={{ height: 11 }} />
          <i style={{ height: 18 }} />
          <i style={{ height: 6 }} />
        </span>
        AI Vocal Coach
      </Link>
      <nav className="topnav" aria-label="Principal">
        <Link href="/" aria-current={current("/") ? "page" : undefined}>
          Practicar
        </Link>
        <Link href="/progress" aria-current={current("/progress") ? "page" : undefined}>
          Progreso
        </Link>
      </nav>
    </header>
  );
}
