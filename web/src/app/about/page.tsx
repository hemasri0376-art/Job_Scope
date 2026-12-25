"use client";

import { Database, FileCheck2, Layers, ShieldAlert } from "lucide-react";
import { ChartCard, PageHeader } from "@/components/DashboardUI";

export default function AboutPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="About JobScope & Methodology"
        description="End-to-end data analytics engineering pipeline transforming 123,849 historical LinkedIn job postings into validated market insights."
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard
          title="Project Objective"
          subtitle="Why JobScope was built"
        >
          <p className="text-sm text-slate-700 leading-relaxed">
            <strong>JobScope – Job Market Insights Analyzer</strong> is a full-stack data analytics
            portfolio project designed to evaluate real-world job postings across technical skill
            demand, validated compensation benchmarks, popular roles, hiring companies, and
            geographic/remote opportunities without fabricating missing data or mixing currencies.
          </p>
        </ChartCard>

        <ChartCard
          title="Dataset Attribution & Collection Window"
          subtitle="Historical snapshot, not a live recruitment feed"
        >
          <ul className="text-sm text-slate-700 space-y-2">
            <li>
              <strong>Source:</strong> Historical LinkedIn Job Postings multi-table dataset (
              <code>postings.csv</code>, <code>companies.csv</code>,{" "}
              <code>company_industries.csv</code>, <code>company_specialities.csv</code>, and{" "}
              <code>employee_counts.csv</code>).
            </li>
            <li>
              <strong>Scale:</strong> 123,849 job postings, 24,473 companies, and 35,474 validated
              USD salary records.
            </li>
            <li>
              <strong>Listing Window:</strong> <code>2024-03-24</code> to{" "}
              <code>2024-04-20</code> (UTC).
            </li>
          </ul>
        </ChartCard>
      </div>

      <ChartCard
        title="Technology Stack"
        subtitle="Pipeline from raw ingestion to interactive web analytics"
      >
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-sm">
          <div className="p-4 rounded-lg bg-slate-50 border border-slate-200">
            <div className="flex items-center gap-2 font-semibold text-slate-900 mb-1">
              <Layers className="h-4 w-4 text-blue-700" />
              <span>Data Engineering</span>
            </div>
            <p className="text-xs text-slate-600">
              Python, Pandas, NumPy, unit-aware salary validation, millisecond UTC timestamps, and
              token-based skill extraction.
            </p>
          </div>
          <div className="p-4 rounded-lg bg-slate-50 border border-slate-200">
            <div className="flex items-center gap-2 font-semibold text-slate-900 mb-1">
              <Database className="h-4 w-4 text-blue-700" />
              <span>SQL & EDA</span>
            </div>
            <p className="text-xs text-slate-600">
              SQLite relational schema (5 tables, 4 views, 21 queries), Matplotlib, Seaborn, and
              SciPy statistical testing.
            </p>
          </div>
          <div className="p-4 rounded-lg bg-slate-50 border border-slate-200">
            <div className="flex items-center gap-2 font-semibold text-slate-900 mb-1">
              <FileCheck2 className="h-4 w-4 text-blue-700" />
              <span>Business Intelligence</span>
            </div>
            <p className="text-xs text-slate-600">
              Power BI star-schema CSV datasets, DAX measures, and validated semantic model
              documentation.
            </p>
          </div>
          <div className="p-4 rounded-lg bg-slate-50 border border-slate-200">
            <div className="flex items-center gap-2 font-semibold text-slate-900 mb-1">
              <ShieldAlert className="h-4 w-4 text-blue-700" />
              <span>Web Application</span>
            </div>
            <p className="text-xs text-slate-600">
              Next.js (App Router), TypeScript, Tailwind CSS, Recharts, Lucide Icons, and
              deployment-safe aggregated JSON exports (1.18 MB across 8 files; 11.91 MB locally
              when optional Location Explorer shards are present).
            </p>
          </div>
        </div>
      </ChartCard>

      <ChartCard
        title="Methodology & Key Data Limitations"
        subtitle="Transparent guardrails applied throughout JobScope"
      >
        <ul className="list-disc pl-5 text-sm text-slate-700 space-y-2">
          <li>
            <strong>Strict USD Compensation Filtering:</strong> All salary averages, medians, and
            distributions use <code>annual_salary_usd_clean</code> (35,474 postings). Pay-period
            outliers (585 flagged rows) and non-USD currencies (15 rows) are excluded rather than
            mixed or fabricated.
          </li>
          <li>
            <strong>Salary Transparency Coverage:</strong> 28.64% of postings disclose validated
            salaries; 87,776 missing salaries remain null and are never zero-filled.
          </li>
          <li>
            <strong>Detected Skill Mentions:</strong> Technical skills are extracted from job
            descriptions and <code>skills_desc</code>. To avoid inflating skill demand with
            ordinary English verb usage (e.g., &ldquo;ability to excel in&rdquo;),{" "}
            <strong>Microsoft Excel</strong> is counted only in verified spreadsheet/Office-suite
            contexts (13,715 postings, including 2,490 explicit <em>Microsoft/MS Excel</em>{" "}
            mentions), excluding 3,985 non-tool/ambiguous uses from the legacy broad-token match.
          </li>
          <li>
            <strong>Remote Work Semantics:</strong> Only postings with{" "}
            <code>remote_allowed = 1</code> (12.31%) are labeled <em>Remote Allowed</em>; missing
            values are labeled <em>Unspecified / Not Marked Remote</em> rather than assumed on-site.
          </li>
          <li>
            <strong>Geographic Granularity:</strong> Country-only aggregates (&ldquo;United
            States&rdquo;, 8,125 rows) and unstructured metro strings (6,072 rows) are separated
            from city-level hub rankings.
          </li>
          <li>
            <strong>Attribution, License &amp; Public Redistribution:</strong> Derived from a
            historical, publicly shared LinkedIn job-postings snapshot (verify original source
            license terms, e.g., Kaggle CC BY-SA 4.0, and LinkedIn Terms of Service before
            redistributing raw records). The public Vercel deployment serves{" "}
            <strong>aggregated market insights only</strong> (<code>1.18 MB</code>) and excludes
            raw CSVs, the local SQLite database (<code>671 MB</code>), Power BI{" "}
            <code>.pbix</code> workbook, and individual job-posting shards.
          </li>
        </ul>
      </ChartCard>
    </div>
  );
}
