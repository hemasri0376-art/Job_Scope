"use client";

import { useMemo, useState } from "react";
import {
  Briefcase,
  Building2,
  DollarSign,
  Globe,
  GraduationCap,
} from "lucide-react";
import {
  Area,
  AreaChart,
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
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingState,
  PageHeader,
} from "@/components/DashboardUI";
import { useJobScopeData } from "@/hooks/useJobScopeData";
import { formatCurrency, formatNumber, formatPercent } from "@/lib/format";
import type { OverviewData } from "@/types/jobscope";

export default function OverviewPage() {
  const { data, loading, error, reload } = useJobScopeData<OverviewData>("overview.json");
  const [selectedExp, setSelectedExp] = useState<string>("ALL");
  const [selectedEmp, setSelectedEmp] = useState<string>("ALL");
  const [remoteFilter, setRemoteFilter] = useState<string>("ALL");

  const filtered = useMemo(() => {
    if (!data) return null;

    const isUnfiltered =
      selectedExp === "ALL" && selectedEmp === "ALL" && remoteFilter === "ALL";

    const matchingSlices = data.filterSlices.filter((s) => {
      if (selectedExp !== "ALL" && s.experienceLevel !== selectedExp) return false;
      if (selectedEmp !== "ALL" && s.employmentType !== selectedEmp) return false;
      if (remoteFilter === "REMOTE" && s.isRemoteAllowed !== 1) return false;
      if (remoteFilter === "UNSPECIFIED" && s.isRemoteAllowed !== 0) return false;
      return true;
    });

    const totalPostings = matchingSlices.reduce((acc, s) => acc + s.postingCount, 0);
    const remoteAllowed = matchingSlices
      .filter((s) => s.isRemoteAllowed === 1)
      .reduce((acc, s) => acc + s.postingCount, 0);
    const entryLevel = matchingSlices
      .filter((s) => s.experienceLevel === "Entry level")
      .reduce((acc, s) => acc + s.postingCount, 0);
    const salaryCount = matchingSlices.reduce((acc, s) => acc + s.salaryCount, 0);
    const salarySum = matchingSlices.reduce((acc, s) => acc + s.salarySum, 0);
    const avgSalary = salaryCount > 0 ? salarySum / salaryCount : null;

    const empMap = new Map<string, number>();
    for (const slice of matchingSlices) {
      empMap.set(
        slice.employmentType,
        (empMap.get(slice.employmentType) ?? 0) + slice.postingCount
      );
    }
    const employmentBars = data.employmentDistribution
      .map((item) => ({
        employmentType: item.employmentType,
        postingCount: empMap.get(item.employmentType) ?? 0,
        sharePct:
          totalPostings > 0
            ? ((empMap.get(item.employmentType) ?? 0) / totalPostings) * 100
            : 0,
      }))
      .filter((x) => x.postingCount > 0);

    const expMap = new Map<string, number>();
    for (const slice of matchingSlices) {
      expMap.set(
        slice.experienceLevel,
        (expMap.get(slice.experienceLevel) ?? 0) + slice.postingCount
      );
    }
    const experienceBars = data.experienceDistribution
      .map((item) => ({
        experienceLevel: item.experienceLevel,
        postingCount: expMap.get(item.experienceLevel) ?? 0,
      }))
      .filter((x) => x.postingCount > 0);

    return {
      isUnfiltered,
      totalPostings,
      remoteAllowed,
      remoteSharePct: totalPostings > 0 ? (remoteAllowed / totalPostings) * 100 : 0,
      entryLevel,
      salaryCount,
      avgSalary,
      employmentBars,
      experienceBars,
    };
  }, [data, selectedExp, selectedEmp, remoteFilter]);

  if (loading) return <LoadingState label="Loading job market overview..." />;
  if (error || !data || !filtered) {
    return <ErrorState message={error ?? "Overview data unavailable."} onRetry={reload} />;
  }

  const resetFilters = () => {
    setSelectedExp("ALL");
    setSelectedEmp("ALL");
    setRemoteFilter("ALL");
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Job Market Overview"
        description={`Historical snapshot of ${formatNumber(data.metadata.totalPostings)} LinkedIn job postings collected between ${data.metadata.datasetDateMin} and ${data.metadata.datasetDateMax}.`}
      />

      {/* Interactive Filter Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
        <div>
          <label
            htmlFor="ov-exp"
            className="block text-xs font-semibold text-slate-600 mb-1"
          >
            Experience Level
          </label>
          <select
            id="ov-exp"
            value={selectedExp}
            onChange={(e) => setSelectedExp(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-600 focus:outline-none"
          >
            <option value="ALL">All Experience Levels</option>
            {data.experienceDistribution.map((e) => (
              <option key={e.experienceLevel} value={e.experienceLevel}>
                {e.experienceLevel}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="ov-emp"
            className="block text-xs font-semibold text-slate-600 mb-1"
          >
            Employment Type
          </label>
          <select
            id="ov-emp"
            value={selectedEmp}
            onChange={(e) => setSelectedEmp(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-600 focus:outline-none"
          >
            <option value="ALL">All Employment Types</option>
            {data.employmentDistribution.map((e) => (
              <option key={e.employmentType} value={e.employmentType}>
                {e.employmentType}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="ov-rem"
            className="block text-xs font-semibold text-slate-600 mb-1"
          >
            Remote Eligibility
          </label>
          <select
            id="ov-rem"
            value={remoteFilter}
            onChange={(e) => setRemoteFilter(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-600 focus:outline-none"
          >
            <option value="ALL">All Work Arrangements</option>
            <option value="REMOTE">Remote Allowed Only</option>
            <option value="UNSPECIFIED">Unspecified / Not Marked Remote</option>
          </select>
        </div>

        <div className="flex justify-end">
          <button
            type="button"
            onClick={resetFilters}
            disabled={filtered.isUnfiltered}
            className="w-full sm:w-auto px-4 py-2 rounded-lg border border-slate-300 bg-slate-50 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-40"
          >
            Reset Filters
          </button>
        </div>
      </div>

      {filtered.totalPostings === 0 ? (
        <EmptyState
          title="No job postings match this filter combination"
          description="Try resetting one or more filters to view postings."
          onReset={resetFilters}
        />
      ) : (
        <>
          {/* KPI Row */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <KpiCard
              label="Total Job Postings"
              value={formatNumber(filtered.totalPostings)}
              subtext={
                filtered.isUnfiltered
                  ? `${formatNumber(data.metadata.uniqueJobTitles)} unique titles`
                  : "Filtered posting count"
              }
              icon={<Briefcase className="h-5 w-5" />}
            />
            <KpiCard
              label="Total Companies"
              value={formatNumber(data.metadata.totalCompanies)}
              subtext="Verified companies dimension"
              icon={<Building2 className="h-5 w-5" />}
            />
            <KpiCard
              label="Avg / Median USD Salary"
              value={
                filtered.isUnfiltered
                  ? `${formatCurrency(data.metadata.averageAnnualSalaryUsd)} / ${formatCurrency(data.metadata.medianAnnualSalaryUsd)}`
                  : formatCurrency(filtered.avgSalary)
              }
              subtext={
                filtered.isUnfiltered
                  ? `Mean / Median (${formatNumber(data.metadata.validatedUsdSalaryCount)} valid USD)`
                  : `Mean across ${formatNumber(filtered.salaryCount)} valid USD rows`
              }
              icon={<DollarSign className="h-5 w-5" />}
            />
            <KpiCard
              label="Entry-Level Jobs"
              value={formatNumber(filtered.entryLevel)}
              subtext={`${formatPercent((filtered.entryLevel / filtered.totalPostings) * 100)} of visible postings`}
              icon={<GraduationCap className="h-5 w-5" />}
            />
            <KpiCard
              label="Remote Job Share"
              value={formatPercent(filtered.remoteSharePct)}
              subtext={`${formatNumber(filtered.remoteAllowed)} explicitly marked remote`}
              icon={<Globe className="h-5 w-5" />}
            />
          </div>

          <DisclaimerNote>
            <strong>Historical Snapshot Notice:</strong> This dashboard analyzes archived LinkedIn postings from{" "}
            <strong>{data.metadata.datasetDateMin}</strong> to <strong>{data.metadata.datasetDateMax}</strong>{" "}
            (not live job openings). Unspecified <code>remote_allowed</code> values are treated as{" "}
            <em>Unspecified / Not Marked Remote</em> rather than confirmed on-site mandates.
          </DisclaimerNote>

          {/* Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <ChartCard
              title="Employment-Type Distribution"
              subtitle="Volume of postings by employment category"
            >
              <div className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={filtered.employmentBars}
                    layout="vertical"
                    margin={{ top: 5, right: 24, left: 20, bottom: 5 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                    <YAxis
                      type="category"
                      dataKey="employmentType"
                      width={100}
                      fontSize={12}
                    />
                    <Tooltip
                      formatter={(val: number) => [formatNumber(val), "Postings"]}
                    />
                    <Bar dataKey="postingCount" fill="#1D4ED8" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard
              title="Job Postings by Experience Level"
              subtitle="Ordered from Internship to Executive"
            >
              <div className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={filtered.experienceBars}
                    margin={{ top: 5, right: 20, left: 10, bottom: 30 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis
                      dataKey="experienceLevel"
                      fontSize={11}
                      angle={-20}
                      textAnchor="end"
                      interval={0}
                    />
                    <YAxis tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                    <Tooltip
                      formatter={(val: number) => [formatNumber(val), "Postings"]}
                    />
                    <Bar dataKey="postingCount" fill="#0F172A" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>
          </div>

          <ChartCard
            title="Historical Daily Posting Timeline"
            subtitle={`Actual dataset collection window (${data.metadata.datasetDateMin} to ${data.metadata.datasetDateMax}, UTC)`}
          >
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart
                  data={data.dailyTrend}
                  margin={{ top: 10, right: 24, left: 10, bottom: 5 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="date" fontSize={11} minTickGap={24} />
                  <YAxis tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                  <Tooltip
                    formatter={(val: number) => [formatNumber(val), "Postings Listed"]}
                  />
                  <Area
                    type="monotone"
                    dataKey="postingCount"
                    stroke="#1D4ED8"
                    fill="#DBEAFE"
                    strokeWidth={2}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </ChartCard>
        </>
      )}
    </div>
  );
}
