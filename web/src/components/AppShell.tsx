"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3,
  Briefcase,
  Building2,
  Compass,
  Cpu,
  DollarSign,
  Info,
  MapPin,
  MapPinned,
  Menu,
  X,
  CalendarRange,
} from "lucide-react";
import { ReactNode, useEffect, useState } from "react";

interface NavItem {
  href: string;
  label: string;
  icon: typeof BarChart3;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Job Market Overview", icon: BarChart3 },
  { href: "/skills", label: "Skills Insights", icon: Cpu },
  { href: "/salaries", label: "Salary Insights", icon: DollarSign },
  { href: "/roles", label: "Job Roles", icon: Briefcase },
  { href: "/companies", label: "Company Insights", icon: Building2 },
  { href: "/locations", label: "Location Insights", icon: MapPin },
  { href: "/explorer", label: "Location Explorer", icon: MapPinned },
  { href: "/career", label: "Career Insights", icon: Compass },
  { href: "/about", label: "About & Methodology", icon: Info },
];

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col lg:flex-row">
      {/* Mobile Header */}
      <header className="lg:hidden sticky top-0 z-30 bg-slate-900 text-white border-b border-slate-800 px-4 py-3 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="h-8 w-8 rounded-md bg-blue-600 flex items-center justify-center font-bold text-sm tracking-tight">
            JS
          </div>
          <div>
            <p className="text-sm font-semibold leading-tight">JobScope</p>
            <p className="text-[11px] text-slate-300 leading-tight">
              Job Market Insights Analyzer
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setMobileOpen((prev) => !prev)}
          aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
          className="p-2 rounded-md text-slate-200 hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-400"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </header>

      {/* Mobile Backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-950/50 lg:hidden"
          onClick={() => setMobileOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Responsive Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-slate-900 text-slate-100 flex flex-col border-r border-slate-800 transition-transform duration-200 lg:static lg:translate-x-0 ${mobileOpen ? "translate-x-0" : "-translate-x-full"
          }`}
      >
        <div className="px-5 py-5 border-b border-slate-800 flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-blue-600 flex items-center justify-center text-white font-bold text-sm shadow-sm">
            JS
          </div>
          <div>
            <h1 className="text-base font-bold tracking-tight text-white">JobScope</h1>
            <p className="text-xs text-slate-400">Market Insights Analyzer</p>
          </div>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto" aria-label="Main navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-blue-400 ${active
                  ? "bg-blue-600 text-white"
                  : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-800 text-xs text-slate-300 space-y-1.5 bg-slate-950/40">
          <div className="flex items-center gap-1.5 font-semibold text-blue-300">
            <CalendarRange className="h-3.5 w-3.5" />
            <span>Historical Snapshot</span>
          </div>
          <p className="text-slate-400 leading-relaxed">
            Mar 24 – Apr 20, 2024 • 123,849 LinkedIn postings (not live recruitment feed).
          </p>
          <p className="text-[11px] text-slate-400">
            Salaries: Validated USD only (<code className="text-slate-300">annual_salary_usd_clean</code>).
          </p>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 min-w-0 flex flex-col">
        <div className="bg-white border-b border-slate-200 px-4 sm:px-6 lg:px-8 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
          <div className="flex items-center gap-2">
            <span className="inline-block h-2 w-2 rounded-full bg-blue-600" />
            <span>
              <strong className="text-slate-900">Historical Dataset:</strong>{" "}
              2024-03-24 to 2024-04-20 (123,849 postings • 24,473 companies)
            </span>
          </div>
          <span className="text-slate-500">
            Validated USD Salary Base: 35,474 postings (28.64% coverage)
          </span>
        </div>

        <main className="flex-1 px-4 sm:px-6 lg:px-8 py-6 max-w-7xl w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
