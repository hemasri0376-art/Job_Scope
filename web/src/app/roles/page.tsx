"use client";

import { useMemo, useState } from "react";
import { Award, Briefcase, GraduationCap, Search } from "lucide-react";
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
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingState,
  PageHeader,
} from "@/components/DashboardUI";
import { useJobScopeData } from "@/hooks/useJobScopeData";
import {
  formatCurrency,
  formatNumber,
  formatPercent,
  truncateChartLabel,
} from "@/lib/format";
import type { RolesData } from "@/types/jobscope";

export default function RolesPage() {
  const { data, loading, error, reload } = useJobScopeData<RolesData>("roles.json");
  const [searchTerm, setSearchTerm] = useState("");
  const [salaryOnly, setSalaryOnly] = useState(false);

  const filteredRoles = useMemo(() => {
    if (!data) return [];
    const q = searchTerm.trim().toLowerCase();
    return data.topRoles.filter((r) => {
      if (salaryOnly && r.validatedSalaryCount === 0) return false;
      if (q && !r.jobTitle.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [data, searchTerm, salaryOnly]);

  if (loading) return <LoadingState label="Loading job roles analysis..." />;
  if (error || !data) {
    return <ErrorState message={error ?? "Roles data unavailable."} onRetry={reload} />;
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Job Roles & Early-Career Opportunities"
        description={`Demand analysis across ${formatNumber(data.summary.uniqueJobTitles)} unique job titles, highlighting entry-level and internship pipelines.`}
      />

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <KpiCard
          label="Unique Job Titles"
          value={formatNumber(data.summary.uniqueJobTitles)}
          subtext={`Across ${formatNumber(data.summary.totalPostings)} total postings`}
          icon={<Briefcase className="h-5 w-5" />}
        />
        <KpiCard
          label="Entry-Level Postings"
          value={formatNumber(data.summary.entryLevelCount)}
          subtext={`${formatPercent(data.summary.entryLevelPct)} tagged Entry level`}
          icon={<GraduationCap className="h-5 w-5" />}
        />
        <KpiCard
          label="Internship Postings"
          value={formatNumber(data.summary.internshipCount)}
          subtext={`${formatPercent(data.summary.internshipPct)} (experience or employment tag)`}
          icon={<Award className="h-5 w-5" />}
        />
      </div>

      <ChartCard
        title="Top 20 Most Advertised Job Titles"
        subtitle="Ranked by total posting frequency"
      >
        <div className="h-[460px]">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={data.topRoles.slice(0, 20)}
              layout="vertical"
              margin={{ top: 5, right: 24, left: 20, bottom: 5 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
              <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
              <YAxis
                type="category"
                dataKey="jobTitle"
                width={175}
                fontSize={11}
                tickFormatter={(v: string) => truncateChartLabel(v, 26)}
              />
              <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
              <Bar dataKey="postingCount" fill="#1D4ED8" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard
          title="Top Entry-Level Opportunities"
          subtitle="Most frequent titles where experience_level = 'Entry level'"
        >
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={data.entryLevelTopRoles.slice(0, 12)}
                layout="vertical"
                margin={{ top: 5, right: 24, left: 20, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                <YAxis
                  type="category"
                  dataKey="jobTitle"
                  width={165}
                  fontSize={11}
                  tickFormatter={(v: string) => truncateChartLabel(v, 24)}
                />
                <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
                <Bar dataKey="postingCount" fill="#0F172A" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard
          title="Top Internship Opportunities"
          subtitle="Titles tagged as Internship in experience_level or employment_type"
        >
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={data.internshipTopRoles.slice(0, 12)}
                layout="vertical"
                margin={{ top: 5, right: 24, left: 20, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                <YAxis
                  type="category"
                  dataKey="jobTitle"
                  width={165}
                  fontSize={11}
                  tickFormatter={(v: string) => truncateChartLabel(v, 24)}
                />
                <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
                <Bar dataKey="postingCount" fill="#2563EB" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </div>

      {/* Searchable Roles Explorer */}
      <ChartCard
        title="Searchable Top 500 Job Titles"
        subtitle="Explore volume, entry-level counts, remote availability, and validated USD compensation"
      >
        <div className="mb-4 flex flex-col sm:flex-row gap-3 sm:items-center">
          <div className="relative flex-1">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search job titles (e.g., Data Analyst, Nurse, Engineer)..."
              className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
            />
          </div>
          <label className="inline-flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={salaryOnly}
              onChange={(e) => setSalaryOnly(e.target.checked)}
              className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
            />
            Has validated USD salary
          </label>
        </div>

        {filteredRoles.length === 0 ? (
          <EmptyState
            onReset={() => {
              setSearchTerm("");
              setSalaryOnly(false);
            }}
          />
        ) : (
          <div className="overflow-x-auto max-h-[460px] overflow-y-auto">
            <table className="min-w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-600 border-b border-slate-200 sticky top-0">
                <tr>
                  <th className="py-2.5 px-3">Rank</th>
                  <th className="py-2.5 px-3">Job Title</th>
                  <th className="py-2.5 px-3 text-right">Postings</th>
                  <th className="py-2.5 px-3 text-right">Entry Level</th>
                  <th className="py-2.5 px-3 text-right">Remote</th>
                  <th className="py-2.5 px-3 text-right">Valid Salary N</th>
                  <th className="py-2.5 px-3 text-right">Median USD</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredRoles.slice(0, 100).map((r) => (
                  <tr key={r.jobTitle} className="hover:bg-slate-50">
                    <td className="py-2 px-3 text-slate-500">#{r.roleRank}</td>
                    <td className="py-2 px-3 font-medium text-slate-900">{r.jobTitle}</td>
                    <td className="py-2 px-3 text-right font-medium">
                      {formatNumber(r.postingCount)}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-600">
                      {formatNumber(r.entryLevelPostings)}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-600">
                      {formatNumber(r.remotePostings)}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-600">
                      {formatNumber(r.validatedSalaryCount)}
                    </td>
                    <td className="py-2 px-3 text-right font-medium text-slate-900">
                      {formatCurrency(r.medianSalaryUsd)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </ChartCard>
    </div>
  );
}
