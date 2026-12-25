"use client";

import { useState } from "react";
import { BookOpen, Compass, DollarSign, GraduationCap, Users } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ChartCard,
  DisclaimerNote,
  ErrorState,
  KpiCard,
  LoadingState,
  PageHeader,
} from "@/components/DashboardUI";
import { useJobScopeData } from "@/hooks/useJobScopeData";
import { formatCurrency, formatNumber, formatPercent } from "@/lib/format";
import type { CareerData } from "@/types/jobscope";

export default function CareerPage() {
  const { data, loading, error, reload } = useJobScopeData<CareerData>("career.json");
  const [selectedRoleId, setSelectedRoleId] = useState<string>("data-analyst");

  if (loading) return <LoadingState label="Loading career pathway insights..." />;
  if (error || !data || data.roles.length === 0) {
    return <ErrorState message={error ?? "Career data unavailable."} onRetry={reload} />;
  }

  const activeRole =
    data.roles.find((r) => r.id === selectedRoleId) ?? data.roles[0];

  const comparisonData = data.roles.map((r) => ({
    roleName: r.roleName,
    totalPostings: r.totalPostings,
    entryLevelPct: r.entryLevelPct,
    medianSalaryUsd: r.medianSalaryUsd ?? 0,
    avgSalaryUsd: r.avgSalaryUsd ?? 0,
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Career Insights: Data & BI Roles"
        description="Side-by-side comparison of Data Analyst, Data Scientist, Data Engineer, and BI Analyst opportunities, detected skills, and evidence-based learning paths."
      />

      <DisclaimerNote>
        <strong>Cohort Transparency:</strong> {data.methodologyNote} Note that the{" "}
        <strong>BI Analyst</strong> cohort combines 5 exact &ldquo;BI Analyst&rdquo; titles with broader{" "}
        <em>Business Intelligence Analyst/Developer/Engineer</em> postings (137 total) for meaningful sample coverage.
      </DisclaimerNote>

      {/* Role Comparison Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard
          title="Median vs. Mean Validated USD Salary by Data Role"
          subtitle="Calculated strictly from validated USD annual salary postings"
        >
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={comparisonData}
                margin={{ top: 5, right: 20, left: 10, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="roleName" fontSize={12} />
                <YAxis tickFormatter={(v) => `$${Math.round(v / 1000)}K`} fontSize={12} />
                <Tooltip formatter={(v: number) => formatCurrency(v)} />
                <Bar dataKey="medianSalaryUsd" name="Median USD" fill="#0F172A" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avgSalaryUsd" name="Mean USD" fill="#1D4ED8" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard
          title="Posting Volume vs. Entry-Level Share (%)"
          subtitle="Comparison of total openings and entry-level accessibility"
        >
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={comparisonData}
                margin={{ top: 5, right: 20, left: 10, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="roleName" fontSize={12} />
                <YAxis fontSize={12} />
                <Tooltip />
                <Bar dataKey="totalPostings" name="Total Postings" fill="#1D4ED8" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </div>

      {/* Role Selector Tabs */}
      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Select career track">
        {data.roles.map((r) => {
          const active = r.id === activeRole.id;
          return (
            <button
              key={r.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setSelectedRoleId(r.id)}
              className={`px-4 py-2 rounded-lg text-sm font-semibold border transition-colors ${
                active
                  ? "bg-slate-900 text-white border-slate-900"
                  : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
              }`}
            >
              {r.roleName} ({formatNumber(r.totalPostings)})
            </button>
          );
        })}
      </div>

      {/* Selected Role Deep Dive */}
      <div className="space-y-6">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <KpiCard
            label="Role Postings"
            value={formatNumber(activeRole.totalPostings)}
            subtext={activeRole.matchNote}
            icon={<Users className="h-5 w-5" />}
          />
          <KpiCard
            label="Median / Mean USD"
            value={formatCurrency(activeRole.medianSalaryUsd)}
            subtext={`Mean: ${formatCurrency(activeRole.avgSalaryUsd)} (n=${formatNumber(activeRole.validatedSalaryCount)})`}
            icon={<DollarSign className="h-5 w-5" />}
          />
          <KpiCard
            label="Entry-Level Opportunities"
            value={formatNumber(activeRole.entryLevelCount)}
            subtext={`${formatPercent(activeRole.entryLevelPct)} of ${activeRole.roleName} postings`}
            icon={<GraduationCap className="h-5 w-5" />}
          />
          <KpiCard
            label="Remote-Allowed Share"
            value={formatPercent(activeRole.remoteAllowedPct)}
            subtext={`${formatNumber(activeRole.remoteAllowedCount)} postings marked remote`}
            icon={<Compass className="h-5 w-5" />}
          />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <ChartCard
            title={`Most Frequently Detected Skills: ${activeRole.roleName}`}
            subtitle={`Share of ${formatNumber(activeRole.totalPostings)} postings mentioning each skill`}
          >
            <div className="h-96">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={activeRole.topSkills.slice(0, 12)}
                  layout="vertical"
                  margin={{ top: 5, right: 24, left: 10, bottom: 5 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis type="number" unit="%" fontSize={12} />
                  <YAxis type="category" dataKey="skill" width={105} fontSize={11.5} />
                  <Tooltip
                    formatter={(val: number) => [`${val.toFixed(1)}%`, "Role Share"]}
                  />
                  <Bar dataKey="pctOfRole" fill="#1D4ED8" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartCard>

          <div className="space-y-6">
            <ChartCard
              title={`Evidence-Based Learning Roadmap: ${activeRole.roleName}`}
              subtitle="Derived directly from observed skill frequencies in this cohort"
            >
              <div className="space-y-4 text-sm">
                <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="flex items-center gap-2 font-semibold text-slate-900 mb-1">
                    <BookOpen className="h-4 w-4 text-blue-700" />
                    <span>1. Core Technical Foundation</span>
                  </div>
                  <p className="text-xs text-slate-600">
                    Prioritize{" "}
                    <strong>
                      {activeRole.learningFocus.coreFoundation.join(", ") || "Core Domain Tools"}
                    </strong>
                    , which appear most consistently across {activeRole.roleName} job descriptions.
                  </p>
                </div>

                <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200">
                  <p className="font-semibold text-slate-900 mb-1">
                    2. Cloud & Data Platform Fluency
                  </p>
                  <p className="text-xs text-slate-600">
                    {activeRole.learningFocus.cloudPlatforms.length > 0
                      ? `Top cloud/warehouse mentions in this track include ${activeRole.learningFocus.cloudPlatforms.join(" and ")}.`
                      : "Cloud platforms appear less frequently than core querying/reporting tools in this role."}
                  </p>
                </div>

                <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200">
                  <p className="font-semibold text-slate-900 mb-1">
                    3. BI & Analytical Presentation
                  </p>
                  <p className="text-xs text-slate-600">
                    {activeRole.learningFocus.analyticsBiTools.length > 0
                      ? `Pair core programming/SQL with ${activeRole.learningFocus.analyticsBiTools.join(" and ")} for stakeholder reporting.`
                      : "Focus on pipeline reliability, ETL orchestration, and distributed processing rather than BI dashboards."}
                  </p>
                </div>
              </div>
            </ChartCard>

            <ChartCard
              title="Top Cities & Representative Titles"
              subtitle={`Sample job titles and city hubs for ${activeRole.roleName}`}
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                <div>
                  <p className="font-semibold text-slate-800 mb-2">Common Job Titles</p>
                  <ul className="space-y-1.5 text-slate-600">
                    {activeRole.sampleTitles.slice(0, 6).map((t) => (
                      <li key={t.jobTitle} className="flex justify-between gap-2">
                        <span className="truncate">{t.jobTitle}</span>
                        <span className="font-semibold text-slate-900">{t.postingCount}</span>
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="font-semibold text-slate-800 mb-2">Top City Hubs</p>
                  <ul className="space-y-1.5 text-slate-600">
                    {activeRole.topCities.slice(0, 6).map((c) => (
                      <li key={c.location} className="flex justify-between gap-2">
                        <span className="truncate">{c.location}</span>
                        <span className="font-semibold text-slate-900">{c.postingCount}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </ChartCard>
          </div>
        </div>
      </div>
    </div>
  );
}
