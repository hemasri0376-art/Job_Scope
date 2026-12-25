"use client";

import { useMemo, useState } from "react";
import { Cloud, Code2, Cpu, Database, Search } from "lucide-react";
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
import { formatCurrency, formatNumber, formatPercent } from "@/lib/format";
import type { SkillsData } from "@/types/jobscope";

export default function SkillsPage() {
  const { data, loading, error, reload } = useJobScopeData<SkillsData>("skills.json");
  const [searchTerm, setSearchTerm] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("ALL");

  const categories = useMemo(() => {
    if (!data) return [];
    return Array.from(new Set(data.skills.map((s) => s.category))).sort();
  }, [data]);

  const filteredSkills = useMemo(() => {
    if (!data) return [];
    const q = searchTerm.trim().toLowerCase();
    return data.skills.filter((s) => {
      if (categoryFilter !== "ALL" && s.category !== categoryFilter) return false;
      if (q && !s.skill.toLowerCase().includes(q) && !s.category.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [data, searchTerm, categoryFilter]);

  if (loading) return <LoadingState label="Loading detected skills insights..." />;
  if (error || !data) {
    return <ErrorState message={error ?? "Skills data unavailable."} onRetry={reload} />;
  }

  const top20 = data.skills.slice(0, 20);
  const languages = data.skills.filter((s) => s.isProgrammingLanguage);
  const cloud = data.skills.filter((s) => s.isCloudTechnology);
  const analytics = data.skills.filter((s) => s.isDataAnalytics).slice(0, 12);

  const coreChart = [
    {
      name: "Microsoft Excel (Tool Context)",
      postings: data.summary.coreComparison.microsoftExcelContextual,
    },
    {
      name: "SQL",
      postings: data.summary.coreComparison.sql,
    },
    {
      name: "Python",
      postings: data.summary.coreComparison.python,
    },
    {
      name: "Microsoft / MS Excel (Explicit)",
      postings: data.summary.coreComparison.microsoftExcelExplicit,
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Technical Skills Insights"
        description={`Analysis of ${data.summary.uniqueSkillsDetected} technical skills extracted from detected mentions across ${formatNumber(data.summary.postingsWithDetectedSkills)} job postings.`}
      />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          label="Detected Skills Tracked"
          value={formatNumber(data.summary.uniqueSkillsDetected)}
          subtext={`${formatNumber(data.summary.postingsWithDetectedSkills)} postings with skill mentions`}
          icon={<Cpu className="h-5 w-5" />}
        />
        <KpiCard
          label="SQL Mentions"
          value={formatNumber(data.summary.coreComparison.sql)}
          subtext="Top unambiguous technical skill"
          icon={<Database className="h-5 w-5" />}
        />
        <KpiCard
          label="Python Mentions"
          value={formatNumber(data.summary.coreComparison.python)}
          subtext="Leading general-purpose analytics language"
          icon={<Code2 className="h-5 w-5" />}
        />
        <KpiCard
          label="Top Cloud Platform (AWS)"
          value={formatNumber(cloud[0]?.postingCount ?? 0)}
          subtext={`Followed by Azure (${formatNumber(cloud[1]?.postingCount ?? 0)})`}
          icon={<Cloud className="h-5 w-5" />}
        />
      </div>

      <DisclaimerNote>
        <strong>Skill Extraction Note:</strong> Skill counts represent{" "}
        <em>detected keyword mentions</em> in job descriptions and <code>skills_desc</code>.{" "}
        <strong>Microsoft Excel</strong> is filtered to spreadsheet/Office tool contexts (
        {formatNumber(data.summary.coreComparison.microsoftExcelContextual)} postings, including{" "}
        {formatNumber(data.summary.coreComparison.microsoftExcelExplicit)} naming{" "}
        <em>Microsoft/MS Excel</em> explicitly), excluding{" "}
        {formatNumber(
          data.summary.coreComparison.excelBroadTokenLegacy -
            data.summary.coreComparison.microsoftExcelContextual
        )}{" "}
        ordinary English verb or ambiguous uses of &ldquo;excel&rdquo; (such as &ldquo;excel in a
        fast-paced role&rdquo;).
      </DisclaimerNote>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard
          title="Top 20 Detected Technical Skills"
          subtitle="Unique job postings mentioning each skill"
        >
          <div className="h-[460px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={top20}
                layout="vertical"
                margin={{ top: 5, right: 24, left: 10, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                <YAxis type="category" dataKey="skill" width={115} fontSize={11.5} />
                <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
                <Bar dataKey="postingCount" fill="#1D4ED8" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <div className="space-y-6">
          <ChartCard
            title="Core Analytics Tools Comparison"
            subtitle="Microsoft Excel (Tool Context) vs. SQL vs. Python vs. Explicit Microsoft/MS Excel"
          >
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={coreChart}
                  layout="vertical"
                  margin={{ top: 5, right: 24, left: 20, bottom: 5 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                  <YAxis type="category" dataKey="name" width={185} fontSize={11} />
                  <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
                  <Bar dataKey="postings" fill="#0F172A" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartCard>

          <ChartCard
            title="Cloud Technology Demand"
            subtitle="Cloud platforms, warehouses, and container orchestration"
          >
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={cloud}
                  layout="vertical"
                  margin={{ top: 5, right: 24, left: 10, bottom: 5 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                  <YAxis type="category" dataKey="skill" width={115} fontSize={11.5} />
                  <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
                  <Bar dataKey="postingCount" fill="#2563EB" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartCard>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard
          title="Programming Language Demand"
          subtitle="Detected programming and query languages"
        >
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={languages}
                layout="vertical"
                margin={{ top: 5, right: 24, left: 10, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                <YAxis type="category" dataKey="skill" width={115} fontSize={11.5} />
                <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
                <Bar dataKey="postingCount" fill="#0F172A" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard
          title="Data Analytics & BI Skills"
          subtitle="Top BI, warehouse, ETL, and analytics tools"
        >
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={analytics}
                layout="vertical"
                margin={{ top: 5, right: 24, left: 10, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                <YAxis type="category" dataKey="skill" width={115} fontSize={11.5} />
                <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
                <Bar dataKey="postingCount" fill="#1D4ED8" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </div>

      {/* Searchable Skills Table */}
      <ChartCard
        title="Full Detected Skills Directory"
        subtitle="Filter by category or search specific technical skills"
      >
        <div className="mb-4 flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search skills (e.g., Python, Snowflake, Power BI)..."
              className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
            />
          </div>
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
          >
            <option value="ALL">All Categories</option>
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>
        </div>

        {filteredSkills.length === 0 ? (
          <EmptyState
            onReset={() => {
              setSearchTerm("");
              setCategoryFilter("ALL");
            }}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="py-2.5 px-3">Rank</th>
                  <th className="py-2.5 px-3">Skill</th>
                  <th className="py-2.5 px-3">Category</th>
                  <th className="py-2.5 px-3 text-right">Postings</th>
                  <th className="py-2.5 px-3 text-right">% All</th>
                  <th className="py-2.5 px-3 text-right">Valid Salary N</th>
                  <th className="py-2.5 px-3 text-right">Median USD</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredSkills.map((s) => (
                  <tr key={s.skill} className="hover:bg-slate-50">
                    <td className="py-2 px-3 text-slate-500">#{s.demandRank}</td>
                    <td className="py-2 px-3 font-medium text-slate-900">{s.skill}</td>
                    <td className="py-2 px-3 text-slate-600">{s.category}</td>
                    <td className="py-2 px-3 text-right font-medium">
                      {formatNumber(s.postingCount)}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-600">
                      {formatPercent(s.pctAllPostings, 2)}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-600">
                      {formatNumber(s.validatedSalaryPostings)}
                    </td>
                    <td className="py-2 px-3 text-right font-medium text-slate-900">
                      {formatCurrency(s.medianSalaryUsd)}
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
