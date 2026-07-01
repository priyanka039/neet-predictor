"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { GraduationCap } from "lucide-react";
import { cn } from "@/lib/utils";

export function SiteHeader() {
  const pathname = usePathname();

  const navLink = (href: string, label: string) => {
    const active =
      pathname === href || (href === "/predict" && pathname === "/");
    return (
      <Link
        href={href}
        className={cn(
          "rounded-full px-4 py-2 text-sm font-semibold transition-all",
          active
            ? "gradient-primary text-white shadow-md"
            : "text-brand-800 hover:bg-brand-50 hover:text-brand-600",
        )}
      >
        {label}
      </Link>
    );
  };

  return (
    <header className="sticky top-0 z-50 glass-header">
      <div className="page-container flex items-center justify-between py-3">
        <Link
          href="/predict"
          className="group flex items-center gap-3 text-lg font-bold text-brand-950"
        >
          <span className="flex h-10 w-10 items-center justify-center rounded-xl gradient-primary shadow-md transition-transform group-hover:scale-105">
            <GraduationCap className="h-5 w-5 text-white" />
          </span>
          <span className="hidden sm:inline">NEET College Finder</span>
          <span className="sm:hidden">NEET Finder</span>
        </Link>
        <nav className="flex items-center gap-1">
          {navLink("/predict", "Find colleges")}
          {navLink("/about", "About")}
        </nav>
      </div>
    </header>
  );
}
