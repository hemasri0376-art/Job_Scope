"use client";

import { useMemo, useState } from "react";
import { Building2, Factory, Layers, Search } from "lucide-react";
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
import { formatCurrency, formatNumber, truncateChartLabel } from "@/lib/format";
import type { CompaniesData } from "@/types/jobscope";

export default function CompaniesPage() {
  const { data, loading, error, reload } = useJobScopeData<CompaniesData>("companies.json");
  const [searchTerm, setSearchTerm] = useState("");
  const [industryFilter, setIndustryFilter] = useState("ALL");

  const industryOptions = useMemo(() => {
    if (!data) return [];
    return Array.from(
      new Set(data.topHiringCompanies.map((c) => c.primaryIndustry))
    ).sort();
  }, [data]);

  const filteredCompanies = useMemo(() => {
    if (!data) return [];
    const q = searchTerm.trim().toLowerCase();
    return data.topHiringCompanies.filter((c) => {
      if (industryFilter !== "ALL" && c.primaryIndustry !== industryFilter) return false;
      if (
        q &&
        !c.companyName.toLowerCase().includes(q) &&
        !c.primaryIndustry.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [data, searchTerm, industryFilter]);

  if (loading) return <LoadingState label="Loading company & industry insights..." />;
  if (error || !data) {
    return <ErrorState message={error ?? "Company data unavailable."} onRetry={reload} />;
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Company & Industry Insights"
        description={`Employer hiring activity across ${formatNumber(data.summary.totalCompanies)} LinkedIn companies and ${formatNumber(data.summary.totalIndustries)} distinct industries.`}
      />

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <KpiCard
          label="Total Companies"
          value={formatNumber(data.summary.totalCompanies)}
          subtext={`${formatNumber(data.summary.activeHiringCompanies)} linked to postings`}
          icon={<Building2 className="h-5 w-5" />}
        />
        <KpiCard
          label="Distinct Industries"
          value={formatNumber(data.summary.totalIndustries)}
          subtext="Multi-industry companies supported"
          icon={<Factory className="h-5 w-5" />}
        />
        <KpiCard
          label="Unlinked Postings"
          value={formatNumber(data.summary.unlinkedPostings)}
          subtext="Postings without verified company_id"
          icon={<Layers className="h-5 w-5" />}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard
          title="Top 15 Hiring Companies"
          subtitle="Ranked by total linked job postings"
        >
          <div className="h-[420px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={data.topHiringCompanies.slice(0, 15)}
                layout="vertical"
                margin={{ top: 5, right: 24, left: 20, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                <YAxis
                  type="category"
                  dataKey="companyName"
                  width={170}
                  fontSize={11}
                  tickFormatter={(v: string) => truncateChartLabel(v, 25)}
                />
                <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
                <Bar dataKey="totalPostings" fill="#1D4ED8" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard
          title="Top 15 Industries by Posting Volume"
          subtitle="Distinct job postings linked to each industry"
        >
          <div className="h-[420px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={data.topIndustries.slice(0, 15)}
                layout="vertical"
                margin={{ top: 5, right: 24, left: 20, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                <YAxis
                  type="category"
                  dataKey="industry"
                  width={170}
                  fontSize={11}
                  tickFormatter={(v: string) => truncateChartLabel(v, 25)}
                />
                <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
                <Bar dataKey="postingCount" fill="#0F172A" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </div>

      <ChartCard
        title="Company Size Tier Analysis (LinkedIn Scale 1-7)"
        subtitle="Posting volume and validated USD mean salary across company size tiers"
      >
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={data.companySizeBreakdown}
              margin={{ top: 10, right: 24, left: 10, bottom: 20 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
              <XAxis dataKey="sizeLabel" fontSize={11} interval={0} angle={-10} textAnchor="end" />
              <YAxis tickFormatter={(v) => formatNumber(v)} fontSize={12} />
              <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
              <Bar dataKey="postingCount" name="Postings" fill="#2563EB" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>

      {/* Searchable Companies Directory */}
      <ChartCard
        title="Top 250 Hiring Companies Directory"
        subtitle="Search companies or filter by primary industry"
      >
        <div className="mb-4 flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search company name or industry..."
              className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
            />
          </div>
          <select
            value={industryFilter}
            onChange={(e) => setIndustryFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
          >
            <option value="ALL">All Primary Industries</option>
            {industryOptions.map((ind) => (
              <option key={ind} value={ind}>
                {ind}
              </option>
            ))}
          </select>
        </div>

        {filteredCompanies.length === 0 ? (
          <EmptyState
            onReset={() => {
              setSearchTerm("");
              setIndustryFilter("ALL");
            }}
          />
        ) : (
          <div className="overflow-x-auto max-h-[440px] overflow-y-auto">
            <table className="min-w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-600 border-b border-slate-200 sticky top-0">
                <tr>
                  <th className="py-2.5 px-3">Company</th>
                  <th className="py-2.5 px-3">Primary Industry</th>
                  <th className="py-2.5 px-3 text-right">Postings</th>
                  <th className="py-2.5 px-3 text-right">Unique Titles</th>
                  <th className="py-2.5 px-3 text-right">Employees (Latest)</th>
                  <th className="py-2.5 px-3 text-right">Median USD</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredCompanies.slice(0, 100).map((c) => (
                  <tr key={c.companyId} className="hover:bg-slate-50">
                    <td className="py-2 px-3 font-medium text-slate-900">{c.companyName}</td>
                    <td className="py-2 px-3 text-slate-600">{c.primaryIndustry}</td>
                    <td className="py-2 px-3 text-right font-medium">
                      {formatNumber(c.totalPostings)}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-600">
                      {formatNumber(c.uniqueJobTitles)}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-600">
                      {formatNumber(c.latestEmployeeCount)}
                    </td>
                    <td className="py-2 px-3 text-right font-medium text-slate-900">
                      {formatCurrency(c.medianSalaryUsd)}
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
