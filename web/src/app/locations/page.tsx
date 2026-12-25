"use client";

import { useMemo, useState } from "react";
import { Globe, MapPin, Navigation, Search } from "lucide-react";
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
  formatCurrency,
  formatNumber,
  formatPercent,
  getFullStateName,
} from "@/lib/format";
import type { LocationsData } from "@/types/jobscope";

export default function LocationsPage() {
  const { data, loading, error, reload } = useJobScopeData<LocationsData>("locations.json");
  const [citySearch, setCitySearch] = useState("");
  const [stateFilter, setStateFilter] = useState("ALL");

  const filteredCities = useMemo(() => {
    if (!data) return [];
    const q = citySearch.trim().toLowerCase();
    return data.topCities.filter((c) => {
      if (stateFilter !== "ALL" && c.state !== stateFilter) return false;
      if (q && !c.location.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [data, citySearch, stateFilter]);

  if (loading) return <LoadingState label="Loading geographic insights..." />;
  if (error || !data) {
    return <ErrorState message={error ?? "Locations data unavailable."} onRetry={reload} />;
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Location & Remote Work Insights"
        description={`Regional distribution across ${formatNumber(data.summary.totalUniqueLocations)} unique locations with city-level hubs separated from country-only aggregates.`}
      />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          label="Unique Location Strings"
          value={formatNumber(data.summary.totalUniqueLocations)}
          subtext="City, state, country, and metro labels"
          icon={<MapPin className="h-5 w-5" />}
        />
        <KpiCard
          label="Remote Allowed Postings"
          value={formatNumber(data.summary.remoteAllowedPostings)}
          subtext={`${formatPercent(data.summary.remoteAllowedPct)} explicitly marked remote`}
          icon={<Globe className="h-5 w-5" />}
        />
        <KpiCard
          label="Country-Only Aggregates"
          value={formatNumber(data.summary.countryOnlyAggregateRows)}
          subtext="Excluded from city-level rankings"
          icon={<Navigation className="h-5 w-5" />}
        />
        <KpiCard
          label="Top City Hub"
          value={data.topCities[0]?.location ?? "N/A"}
          subtext={`${formatNumber(data.topCities[0]?.totalPostings)} postings`}
          icon={<MapPin className="h-5 w-5" />}
        />
      </div>

      <DisclaimerNote>
        <strong>Geographic &amp; Remote Accuracy:</strong> Country-level rows such as &ldquo;United States&rdquo; (
        {formatNumber(data.summary.countryOnlyAggregateRows)} postings) and unstructured metro labels (
        {formatNumber(data.summary.unstructuredMetroRows)} postings) are separated from city rankings. Note:
        this table ranks exact raw <code>location</code> strings (e.g., &ldquo;Austin, TX&rdquo; = 1,083), whereas{" "}
        <strong>Location Explorer</strong> groups by parsed city/state (1,083 &ldquo;Austin, TX&rdquo; + 2
        &ldquo;Austin, Texas, United States&rdquo; = 1,085). Rows without <code>remote_allowed = 1</code> are
        labeled <em>Unspecified / Not Marked Remote</em> rather than confirmed on-site.
      </DisclaimerNote>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard
          title="Top 15 U.S. States by Job Volume"
          subtitle="State-level posting concentration"
        >
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={data.topStates.slice(0, 15).map((s) => ({
                  ...s,
                  stateName: getFullStateName(s.state),
                }))}
                layout="vertical"
                margin={{ top: 5, right: 24, left: 10, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                <YAxis type="category" dataKey="stateName" width={130} fontSize={11.5} />
                <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
                <Bar dataKey="postingCount" fill="#0F172A" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard
          title="Top 15 City Hubs (Country Aggregates Excluded)"
          subtitle="Ranked by total postings at the city granularity"
        >
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={data.topCities.slice(0, 15)}
                layout="vertical"
                margin={{ top: 5, right: 24, left: 20, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                <YAxis type="category" dataKey="location" width={125} fontSize={11.5} />
                <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
                <Bar dataKey="totalPostings" fill="#1D4ED8" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </div>

      {/* Remote Comparison */}
      <ChartCard
        title="Remote Allowed vs. Unspecified / Not Marked Remote"
        subtitle="Posting share and validated USD median annual salary comparison"
      >
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {data.remoteComparison.map((item) => (
            <div
              key={item.arrangement}
              className="rounded-xl border border-slate-200 bg-slate-50 p-4 flex flex-col justify-between"
            >
              <div>
                <p className="text-sm font-semibold text-slate-900">{item.arrangement}</p>
                <p className="text-xs text-slate-500 mt-0.5">
                  {formatNumber(item.postingCount)} postings ({formatPercent(item.sharePct)})
                </p>
              </div>
              <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
                <div>
                  <p className="text-slate-500">Median USD Salary</p>
                  <p className="text-lg font-bold text-blue-800">
                    {formatCurrency(item.medianSalaryUsd)}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">Mean USD Salary</p>
                  <p className="text-lg font-bold text-slate-900">
                    {formatCurrency(item.avgSalaryUsd)}
                  </p>
                </div>
              </div>
            </div>
          ))}
        </div>
      </ChartCard>

      {/* Searchable City Table */}
      <ChartCard
        title="Top 100 City-Level Job Hubs"
        subtitle="Filter by U.S. state or search specific cities"
      >
        <div className="mb-4 flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={citySearch}
              onChange={(e) => setCitySearch(e.target.value)}
              placeholder="Search city (e.g., Austin, Chicago, Seattle)..."
              className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
            />
          </div>
          <select
            value={stateFilter}
            onChange={(e) => setStateFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
          >
            <option value="ALL">All States</option>
            {data.topStates.map((s) => (
              <option key={s.state} value={s.state}>
                {getFullStateName(s.state)}
              </option>
            ))}
          </select>
        </div>

        {filteredCities.length === 0 ? (
          <EmptyState
            onReset={() => {
              setCitySearch("");
              setStateFilter("ALL");
            }}
          />
        ) : (
          <div className="overflow-x-auto max-h-[420px] overflow-y-auto">
            <table className="min-w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-600 border-b border-slate-200 sticky top-0">
                <tr>
                  <th className="py-2.5 px-3">City / Location</th>
                  <th className="py-2.5 px-3 text-right">Postings</th>
                  <th className="py-2.5 px-3 text-right">Remote Allowed</th>
                  <th className="py-2.5 px-3 text-right">Companies</th>
                  <th className="py-2.5 px-3 text-right">Valid Salary N</th>
                  <th className="py-2.5 px-3 text-right">Median USD</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredCities.map((c) => (
                  <tr key={c.location} className="hover:bg-slate-50">
                    <td className="py-2 px-3 font-medium text-slate-900">{c.location}</td>
                    <td className="py-2 px-3 text-right font-medium">
                      {formatNumber(c.totalPostings)}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-600">
                      {formatNumber(c.remotePostings)}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-600">
                      {formatNumber(c.uniqueCompanies)}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-600">
                      {formatNumber(c.validatedSalaryCount)}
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
