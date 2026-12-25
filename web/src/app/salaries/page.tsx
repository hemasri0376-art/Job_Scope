"use client";

import { useMemo, useState } from "react";
import { DollarSign, Layers, Percent, TrendingUp } from "lucide-react";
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
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingState,
  PageHeader,
} from "@/components/DashboardUI";
import { useJobScopeData } from "@/hooks/useJobScopeData";
import {
  computeMedian,
  computeQuantile,
  formatCurrency,
  formatNumber,
  formatPercent,
  getFullStateName,
} from "@/lib/format";
import type { SalariesData } from "@/types/jobscope";

const HISTOGRAM_BINS = [
  { label: "$15K-$40K", min: 15000, max: 40000 },
  { label: "$40K-$65K", min: 40000, max: 65000 },
  { label: "$65K-$90K", min: 65000, max: 90000 },
  { label: "$90K-$120K", min: 90000, max: 120000 },
  { label: "$120K-$150K", min: 120000, max: 150000 },
  { label: "$150K-$200K", min: 150000, max: 200000 },
  { label: "$200K-$300K", min: 200000, max: 300000 },
  { label: "$300K+", min: 300000, max: Infinity },
];

export default function SalariesPage() {
  const { data, loading, error, reload } = useJobScopeData<SalariesData>("salaries.json");
  const [expFilter, setExpFilter] = useState("ALL");
  const [empFilter, setEmpFilter] = useState("ALL");
  const [remoteFilter, setRemoteFilter] = useState("ALL");
  const [stateFilter, setStateFilter] = useState("ALL");
  const [roleSearch, setRoleSearch] = useState("");

  const computed = useMemo(() => {
    if (!data) return null;

    const expIdx =
      expFilter === "ALL" ? -1 : data.lookups.experienceLevels.indexOf(expFilter);
    const empIdx =
      empFilter === "ALL" ? -1 : data.lookups.employmentTypes.indexOf(empFilter);
    const stIdx =
      stateFilter === "ALL" ? -1 : data.lookups.usStates.indexOf(stateFilter);

    const matched: number[] = [];
    const expBuckets = new Map<number, number[]>();
    const binCounts = HISTOGRAM_BINS.map((b) => ({ band: b.label, count: 0 }));

    for (const rec of data.records) {
      const [rExp, rEmp, rRem, rState, sal] = rec;
      if (expIdx !== -1 && rExp !== expIdx) continue;
      if (empIdx !== -1 && rEmp !== empIdx) continue;
      if (remoteFilter === "REMOTE" && rRem !== 1) continue;
      if (remoteFilter === "UNSPECIFIED" && rRem !== 0) continue;
      if (stIdx !== -1 && rState !== stIdx) continue;

      matched.push(sal);
      const arr = expBuckets.get(rExp);
      if (arr) {
        arr.push(sal);
      } else {
        expBuckets.set(rExp, [sal]);
      }

      for (let i = 0; i < HISTOGRAM_BINS.length; i++) {
        if (sal >= HISTOGRAM_BINS[i].min && sal < HISTOGRAM_BINS[i].max) {
          binCounts[i].count += 1;
          break;
        }
      }
    }

    matched.sort((a, b) => a - b);
    const count = matched.length;
    const mean =
      count > 0 ? matched.reduce((acc, v) => acc + v, 0) / count : null;
    const median = computeMedian(matched);
    const p25 = computeQuantile(matched, 0.25);
    const p75 = computeQuantile(matched, 0.75);

    const byExperience = data.lookups.experienceLevels
      .map((label, idx) => {
        const vals = expBuckets.get(idx) ?? [];
        if (vals.length === 0) return null;
        vals.sort((a, b) => a - b);
        const avg = vals.reduce((acc, v) => acc + v, 0) / vals.length;
        return {
          experienceLevel: label,
          count: vals.length,
          meanUsd: Math.round(avg),
          medianUsd: Math.round(computeMedian(vals) ?? 0),
        };
      })
      .filter((x): x is NonNullable<typeof x> => x !== null);

    return {
      count,
      mean,
      median,
      p25,
      p75,
      binCounts,
      byExperience,
      isUnfiltered:
        expFilter === "ALL" &&
        empFilter === "ALL" &&
        remoteFilter === "ALL" &&
        stateFilter === "ALL",
    };
  }, [data, expFilter, empFilter, remoteFilter, stateFilter]);

  const filteredTopRoles = useMemo(() => {
    if (!data) return [];
    const q = roleSearch.trim().toLowerCase();
    return data.topPayingRoles.filter((r) =>
      q ? r.jobTitle.toLowerCase().includes(q) : true
    );
  }, [data, roleSearch]);

  if (loading) return <LoadingState label="Loading validated USD salary insights..." />;
  if (error || !data || !computed) {
    return <ErrorState message={error ?? "Salary data unavailable."} onRetry={reload} />;
  }

  const resetFilters = () => {
    setExpFilter("ALL");
    setEmpFilter("ALL");
    setRemoteFilter("ALL");
    setStateFilter("ALL");
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Salary Insights (Validated USD Only)"
        description={`Compensation analysis across ${formatNumber(data.overall.count)} validated USD postings (${formatPercent(data.overall.coveragePct)} coverage of ${formatNumber(data.overall.totalPostings)} total postings).`}
      />

      {/* Interactive Filter Controls */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
        <div>
          <label htmlFor="sal-exp" className="block text-xs font-semibold text-slate-600 mb-1">
            Experience Level
          </label>
          <select
            id="sal-exp"
            value={expFilter}
            onChange={(e) => setExpFilter(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
          >
            <option value="ALL">All Levels</option>
            {data.lookups.experienceLevels.map((lvl) => (
              <option key={lvl} value={lvl}>
                {lvl}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="sal-emp" className="block text-xs font-semibold text-slate-600 mb-1">
            Employment Type
          </label>
          <select
            id="sal-emp"
            value={empFilter}
            onChange={(e) => setEmpFilter(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
          >
            <option value="ALL">All Types</option>
            {data.lookups.employmentTypes.map((emp) => (
              <option key={emp} value={emp}>
                {emp}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="sal-rem" className="block text-xs font-semibold text-slate-600 mb-1">
            Remote Flag
          </label>
          <select
            id="sal-rem"
            value={remoteFilter}
            onChange={(e) => setRemoteFilter(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
          >
            <option value="ALL">All</option>
            <option value="REMOTE">Remote Allowed</option>
            <option value="UNSPECIFIED">Unspecified / Not Remote</option>
          </select>
        </div>

        <div>
          <label htmlFor="sal-st" className="block text-xs font-semibold text-slate-600 mb-1">
            U.S. State
          </label>
          <select
            id="sal-st"
            value={stateFilter}
            onChange={(e) => setStateFilter(e.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
          >
            <option value="ALL">All Locations</option>
            {data.lookups.usStates.map((st) => (
              <option key={st} value={st}>
                {getFullStateName(st)}
              </option>
            ))}
          </select>
        </div>

        <button
          type="button"
          onClick={resetFilters}
          disabled={computed.isUnfiltered}
          className="px-4 py-2 rounded-lg border border-slate-300 bg-slate-50 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-40"
        >
          Reset Filters
        </button>
      </div>

      {computed.count === 0 ? (
        <EmptyState
          title="No validated USD salaries match these filters"
          onReset={resetFilters}
        />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <KpiCard
              label="Validated Sample Size"
              value={formatNumber(computed.count)}
              subtext={
                computed.isUnfiltered
                  ? `${formatPercent(data.overall.coveragePct)} of all postings`
                  : "Matching validated USD records"
              }
              icon={<Layers className="h-5 w-5" />}
            />
            <KpiCard
              label="Median Annual USD"
              value={formatCurrency(computed.median)}
              subtext="50th percentile (annual_salary_usd_clean)"
              icon={<DollarSign className="h-5 w-5" />}
            />
            <KpiCard
              label="Mean Annual USD"
              value={formatCurrency(computed.mean)}
              subtext="Right-skewed by senior/tech roles"
              icon={<TrendingUp className="h-5 w-5" />}
            />
            <KpiCard
              label="Interquartile Range (25th-75th)"
              value={`${formatCurrency(computed.p25)} - ${formatCurrency(computed.p75)}`}
              subtext={`Global range: ${formatCurrency(data.overall.minUsd)} to ${formatCurrency(data.overall.maxUsd)}`}
              icon={<Percent className="h-5 w-5" />}
            />
          </div>

          <DisclaimerNote>
            <strong>Validation Guardrails:</strong> Uses <code>annual_salary_usd_clean</code> strictly for{" "}
            <code>USD</code> postings passing unit-aware pay-period thresholds (585 implausible outliers and 15 non-USD
            postings are excluded; 87,776 rows without salary data remain missing).
          </DisclaimerNote>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <ChartCard
              title="Annual USD Salary Distribution"
              subtitle={`Binned across ${formatNumber(computed.count)} matching validated USD postings`}
            >
              <div className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={computed.binCounts}
                    margin={{ top: 5, right: 20, left: 10, bottom: 25 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis
                      dataKey="band"
                      fontSize={11}
                      angle={-20}
                      textAnchor="end"
                      interval={0}
                    />
                    <YAxis tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                    <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
                    <Bar dataKey="count" fill="#1D4ED8" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard
              title="Salary by Experience Level"
              subtitle="Median vs. Mean validated USD annual salary"
            >
              <div className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={computed.byExperience}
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
                    <YAxis tickFormatter={(v) => `$${Math.round(v / 1000)}K`} fontSize={12} />
                    <Tooltip formatter={(v: number) => formatCurrency(v)} />
                    <Bar dataKey="medianUsd" name="Median USD" fill="#0F172A" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="meanUsd" name="Mean USD" fill="#3B82F6" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>
          </div>
        </>
      )}

      {/* Location & Role Salary Benchmarks */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard
          title="Top-Paying U.S. States (Median USD)"
          subtitle="States with at least 20 validated USD postings"
        >
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={data.byState.slice(0, 12).map((s) => ({
                  ...s,
                  stateName: getFullStateName(s.state),
                }))}
                layout="vertical"
                margin={{ top: 5, right: 24, left: 10, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis type="number" tickFormatter={(v) => `$${Math.round(v / 1000)}K`} fontSize={12} />
                <YAxis type="category" dataKey="stateName" width={135} fontSize={11.5} />
                <Tooltip
                  formatter={(v: number, name: string) => [formatCurrency(v), name]}
                />
                <Bar dataKey="medianSalaryUsd" name="Median USD" fill="#1D4ED8" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard
          title="Top-Paying City Hubs (Median USD)"
          subtitle="City-level locations only (>= 25 validated USD postings)"
        >
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={data.byCity.slice(0, 12)}
                layout="vertical"
                margin={{ top: 5, right: 24, left: 20, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis type="number" tickFormatter={(v) => `$${Math.round(v / 1000)}K`} fontSize={12} />
                <YAxis type="category" dataKey="location" width={125} fontSize={11.5} />
                <Tooltip formatter={(v: number) => [formatCurrency(v), "Median USD"]} />
                <Bar dataKey="medianSalaryUsd" fill="#0F172A" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </div>

      {/* Highest-Paying Job Roles Table */}
      <ChartCard
        title="Highest-Paying Job Roles (Minimum 15 Validated USD Postings)"
        subtitle="Ranked by median validated annual USD salary with exact sample sizes"
      >
        <div className="mb-4 max-w-sm">
          <input
            type="text"
            value={roleSearch}
            onChange={(e) => setRoleSearch(e.target.value)}
            placeholder="Filter job roles..."
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
          />
        </div>
        {filteredTopRoles.length === 0 ? (
          <EmptyState onReset={() => setRoleSearch("")} />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="py-2.5 px-3">Job Title</th>
                  <th className="py-2.5 px-3 text-right">Total Postings</th>
                  <th className="py-2.5 px-3 text-right">Valid Salary N</th>
                  <th className="py-2.5 px-3 text-right">Median USD</th>
                  <th className="py-2.5 px-3 text-right">Mean USD</th>
                  <th className="py-2.5 px-3 text-right">Min - Max USD</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredTopRoles.map((r) => (
                  <tr key={r.jobTitle} className="hover:bg-slate-50">
                    <td className="py-2 px-3 font-medium text-slate-900">{r.jobTitle}</td>
                    <td className="py-2 px-3 text-right">{formatNumber(r.postingCount)}</td>
                    <td className="py-2 px-3 text-right text-slate-600">
                      {formatNumber(r.validatedSalaryCount)}
                    </td>
                    <td className="py-2 px-3 text-right font-semibold text-blue-800">
                      {formatCurrency(r.medianSalaryUsd)}
                    </td>
                    <td className="py-2 px-3 text-right">{formatCurrency(r.avgSalaryUsd)}</td>
                    <td className="py-2 px-3 text-right text-xs text-slate-500">
                      {formatCurrency(r.minSalaryUsd)} - {formatCurrency(r.maxSalaryUsd)}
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
