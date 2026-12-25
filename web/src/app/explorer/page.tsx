"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Briefcase,
  Building2,
  CalendarRange,
  ChevronLeft,
  ChevronRight,
  Cpu,
  DollarSign,
  Download,
  GraduationCap,
  RotateCcw,
  Search,
} from "lucide-react";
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
  downloadCsvFile,
  formatCurrency,
  formatNumber,
  formatPercent,
  getFullStateName,
  truncateChartLabel,
} from "@/lib/format";
import type {
  ExplorerIndexData,
  ExplorerPostingRecord,
  ExplorerShardData,
} from "@/types/jobscope";

const PAGE_SIZE = 20;
const IS_PUBLIC_AGGREGATE_MODE = process.env.NEXT_PUBLIC_EXPLORER_MODE === "aggregate";

const SALARY_BINS = [
  { label: "$15K-$40K", min: 15000, max: 40000 },
  { label: "$40K-$65K", min: 40000, max: 65000 },
  { label: "$65K-$90K", min: 65000, max: 90000 },
  { label: "$90K-$120K", min: 90000, max: 120000 },
  { label: "$120K-$150K", min: 120000, max: 150000 },
  { label: "$150K-$200K", min: 150000, max: 200000 },
  { label: "$200K-$300K", min: 200000, max: 300000 },
  { label: "$300K+", min: 300000, max: Infinity },
];

type SortOption =
  | "date_desc"
  | "date_asc"
  | "salary_desc"
  | "salary_asc"
  | "title_asc"
  | "company_asc";

function decodeShard(
  shard: ExplorerShardData,
  skillsTable: string[]
): ExplorerPostingRecord[] {
  const { companies, industries, cities, locations, dates, experienceLevels, employmentTypes } =
    shard.tables;

  return shard.rows.map((r) => ({
    jobId: r[0],
    jobTitle: r[1],
    companyName: companies[r[2]] ?? "Unknown Company",
    location: locations[r[3]] ?? "",
    city: r[4] >= 0 ? cities[r[4]] ?? null : null,
    state: shard.state,
    country: shard.country,
    experienceLevel: experienceLevels[r[5]] ?? "Not Specified",
    employmentType: employmentTypes[r[6]] ?? "Other",
    isRemoteAllowed: r[7],
    salaryUsd: r[8],
    skills: r[9].map((idx) => skillsTable[idx]).filter(Boolean),
    postingDate: dates[r[10]] ?? "",
    industry: industries[r[11]] ?? "Not Specified",
  }));
}

function sortRecords(rows: ExplorerPostingRecord[], sortBy: SortOption): ExplorerPostingRecord[] {
  return [...rows].sort((a, b) => {
    if (sortBy === "date_asc") {
      return a.postingDate.localeCompare(b.postingDate) || a.jobId - b.jobId;
    }
    if (sortBy === "salary_desc") {
      return (b.salaryUsd ?? -1) - (a.salaryUsd ?? -1) || b.postingDate.localeCompare(a.postingDate);
    }
    if (sortBy === "salary_asc") {
      return (
        (a.salaryUsd ?? Infinity) - (b.salaryUsd ?? Infinity) ||
        b.postingDate.localeCompare(a.postingDate)
      );
    }
    if (sortBy === "title_asc") return a.jobTitle.localeCompare(b.jobTitle);
    if (sortBy === "company_asc") return a.companyName.localeCompare(b.companyName);
    return b.postingDate.localeCompare(a.postingDate) || b.jobId - a.jobId;
  });
}

export default function LocationExplorerPage() {
  const { data: indexData, loading: indexLoading, error: indexError, reload } =
    useJobScopeData<ExplorerIndexData>(
      IS_PUBLIC_AGGREGATE_MODE ? "explorer-public.json" : "explorer-index.json"
    );

  // Geographical dependent filters
  const [country, setCountry] = useState<string>("ALL");
  const [stateVal, setStateVal] = useState<string>("ALL");
  const [city, setCity] = useState<string>("ALL");

  // Additional filters
  const [jobTitleQuery, setJobTitleQuery] = useState<string>("");
  const [industry, setIndustry] = useState<string>("ALL");
  const [experienceLevel, setExperienceLevel] = useState<string>("ALL");
  const [employmentType, setEmploymentType] = useState<string>("ALL");
  const [remoteFilter, setRemoteFilter] = useState<string>("ALL");

  // Table & export state
  const [sortBy, setSortBy] = useState<SortOption>("date_desc");
  const [page, setPage] = useState<number>(1);
  const [exportingCsv, setExportingCsv] = useState<boolean>(false);

  // Shard cache & loading state
  const shardCacheRef = useRef<Map<string, ExplorerPostingRecord[]>>(new Map());
  const [loadedRecords, setLoadedRecords] = useState<ExplorerPostingRecord[] | null>(null);
  const [shardProgress, setShardProgress] = useState<{
    loading: boolean;
    done: number;
    total: number;
    error: string | null;
  }>({ loading: false, done: 0, total: 0, error: null });

  const availableStates = useMemo(() => {
    if (!indexData || country === "ALL") return [];
    const cNode = indexData.geoTree.find((c) => c.country === country);
    return cNode ? cNode.states : [];
  }, [indexData, country]);

  const availableCities = useMemo(() => {
    if (!indexData || country === "ALL" || stateVal === "ALL") return [];
    const sNode = availableStates.find((s) => s.state === stateVal);
    return sNode ? sNode.cities : [];
  }, [indexData, country, stateVal, availableStates]);

  const hasAnyFilter =
    country !== "ALL" ||
    stateVal !== "ALL" ||
    city !== "ALL" ||
    jobTitleQuery.trim() !== "" ||
    industry !== "ALL" ||
    experienceLevel !== "ALL" ||
    employmentType !== "ALL" ||
    remoteFilter !== "ALL";

  const targetShardFiles = useMemo(() => {
    if (IS_PUBLIC_AGGREGATE_MODE || !indexData || !hasAnyFilter) return [];

    if (country !== "ALL") {
      const cNode = indexData.geoTree.find((c) => c.country === country);
      if (!cNode) return [];
      if (stateVal !== "ALL") {
        const sNode = cNode.states.find((s) => s.state === stateVal);
        return sNode ? [sNode.shardFile] : [];
      }
      return cNode.states.map((s) => s.shardFile);
    }

    return indexData.geoTree.flatMap((c) => c.states.map((s) => s.shardFile));
  }, [indexData, hasAnyFilter, country, stateVal]);

  const fetchShardsToCache = useCallback(
    async (
      files: string[],
      skillsTable: string[],
      onBatchProgress?: (done: number, total: number) => void
    ): Promise<ExplorerPostingRecord[]> => {
      const missing = files.filter((f) => !shardCacheRef.current.has(f));
      if (missing.length > 0) {
        const batchSize = 8;
        let completed = files.length - missing.length;
        onBatchProgress?.(completed, files.length);

        for (let i = 0; i < missing.length; i += batchSize) {
          const batch = missing.slice(i, i + batchSize);
          await Promise.all(
            batch.map(async (fname) => {
              const res = await fetch(`/data/explorer/${fname}`);
              if (!res.ok) {
                throw new Error(`Failed to fetch location shard ${fname} (HTTP ${res.status})`);
              }
              const shardJson = (await res.json()) as ExplorerShardData;
              const decoded = decodeShard(shardJson, skillsTable);
              shardCacheRef.current.set(fname, decoded);
            })
          );
          completed += batch.length;
          onBatchProgress?.(completed, files.length);
        }
      }
      return files.flatMap((f) => shardCacheRef.current.get(f) ?? []);
    },
    []
  );

  const loadShards = useCallback(
    async (files: string[], skillsTable: string[], cancelledFlag: { cancelled: boolean }) => {
      if (files.length === 0) {
        setLoadedRecords(null);
        setShardProgress({ loading: false, done: 0, total: 0, error: null });
        return;
      }

      setShardProgress({
        loading: true,
        done: 0,
        total: files.length,
        error: null,
      });

      try {
        const combined = await fetchShardsToCache(files, skillsTable, (done, total) => {
          if (!cancelledFlag.cancelled) {
            setShardProgress({ loading: true, done, total, error: null });
          }
        });
        if (!cancelledFlag.cancelled) {
          setLoadedRecords(combined);
          setShardProgress({
            loading: false,
            done: files.length,
            total: files.length,
            error: null,
          });
        }
      } catch (err: unknown) {
        if (!cancelledFlag.cancelled) {
          const msg = err instanceof Error ? err.message : "Failed to load location records.";
          setShardProgress({ loading: false, done: 0, total: files.length, error: msg });
        }
      }
    },
    [fetchShardsToCache]
  );

  useEffect(() => {
    if (!indexData) return;
    const flag = { cancelled: false };
    loadShards(targetShardFiles, indexData.skillsTable, flag);
    return () => {
      flag.cancelled = true;
    };
  }, [indexData, targetShardFiles, loadShards]);

  const handleCountryChange = (nextCountry: string) => {
    setCountry(nextCountry);
    setStateVal("ALL");
    setCity("ALL");
    setPage(1);
  };

  const handleStateChange = (nextState: string) => {
    setStateVal(nextState);
    setCity("ALL");
    setPage(1);
  };

  const handleClearFilters = () => {
    setCountry("ALL");
    setStateVal("ALL");
    setCity("ALL");
    setJobTitleQuery("");
    setIndustry("ALL");
    setExperienceLevel("ALL");
    setEmploymentType("ALL");
    setRemoteFilter("ALL");
    setSortBy("date_desc");
    setPage(1);
  };

  const analysis = useMemo(() => {
    if (!indexData) return null;

    if (IS_PUBLIC_AGGREGATE_MODE) {
      const g = indexData.globalSnapshot;
      const cNode =
        country !== "ALL"
          ? indexData.geoTree.find((c) => c.country === country) ?? null
          : null;
      const sNode =
        cNode && stateVal !== "ALL"
          ? cNode.states.find((s) => s.state === stateVal) ?? null
          : null;
      const ctNode =
        sNode && city !== "ALL"
          ? sNode.cities.find((ct) => ct.city === city) ?? null
          : null;

      const selectedPostingCount = ctNode
        ? ctNode.postingCount
        : sNode
        ? sNode.postingCount
        : cNode
        ? cNode.postingCount
        : g.totalPostings;

      return {
        isGlobalSnapshot: true,
        isAggregatePublic: true,
        totalPostings: selectedPostingCount,
        hiringCompanies: g.hiringCompanies,
        validatedSalaryCount: g.validatedSalaryCount,
        avgSalaryUsd: g.avgSalaryUsd,
        medianSalaryUsd: g.medianSalaryUsd,
        entryLevelCount: g.entryLevelCount,
        topSkill: g.topSkills[0] ?? null,
        topRoles: g.topRoles,
        topCompanies: g.topCompanies,
        topSkills: g.topSkills,
        salaryHistogram: g.salaryHistogram,
        matchingRows: [] as ExplorerPostingRecord[],
        displayTotalRows: 0,
      };
    }

    if (!hasAnyFilter) {
      const g = indexData.globalSnapshot;
      const sampleSorted = sortRecords(g.samplePostings, sortBy);
      return {
        isGlobalSnapshot: true,
        isAggregatePublic: false,
        totalPostings: g.totalPostings,
        hiringCompanies: g.hiringCompanies,
        validatedSalaryCount: g.validatedSalaryCount,
        avgSalaryUsd: g.avgSalaryUsd,
        medianSalaryUsd: g.medianSalaryUsd,
        entryLevelCount: g.entryLevelCount,
        topSkill: g.topSkills[0] ?? null,
        topRoles: g.topRoles,
        topCompanies: g.topCompanies,
        topSkills: g.topSkills,
        salaryHistogram: g.salaryHistogram,
        matchingRows: sampleSorted,
        displayTotalRows: g.samplePostings.length,
      };
    }

    if (!loadedRecords) return null;

    const titleNeedle = jobTitleQuery.trim().toLowerCase();
    const filtered: ExplorerPostingRecord[] = [];
    const companiesSet = new Set<string>();
    const roleCounts = new Map<string, number>();
    const companyCounts = new Map<string, number>();
    const skillCounts = new Map<string, number>();
    const salaries: number[] = [];
    const hist = SALARY_BINS.map((b) => ({ band: b.label, count: 0 }));
    let entryLevelCount = 0;

    for (const rec of loadedRecords) {
      if (city !== "ALL" && rec.city !== city) continue;
      if (industry !== "ALL" && rec.industry !== industry) continue;
      if (experienceLevel !== "ALL" && rec.experienceLevel !== experienceLevel) continue;
      if (employmentType !== "ALL" && rec.employmentType !== employmentType) continue;
      if (remoteFilter === "REMOTE" && rec.isRemoteAllowed !== 1) continue;
      if (remoteFilter === "UNSPECIFIED" && rec.isRemoteAllowed !== 0) continue;
      if (titleNeedle && !rec.jobTitle.toLowerCase().includes(titleNeedle)) continue;

      filtered.push(rec);
      companiesSet.add(rec.companyName);
      roleCounts.set(rec.jobTitle, (roleCounts.get(rec.jobTitle) ?? 0) + 1);
      companyCounts.set(rec.companyName, (companyCounts.get(rec.companyName) ?? 0) + 1);

      if (rec.experienceLevel === "Entry level") {
        entryLevelCount += 1;
      }

      for (const sk of rec.skills) {
        skillCounts.set(sk, (skillCounts.get(sk) ?? 0) + 1);
      }

      if (rec.salaryUsd !== null) {
        salaries.push(rec.salaryUsd);
        for (let i = 0; i < SALARY_BINS.length; i++) {
          if (rec.salaryUsd >= SALARY_BINS[i].min && rec.salaryUsd < SALARY_BINS[i].max) {
            hist[i].count += 1;
            break;
          }
        }
      }
    }

    salaries.sort((a, b) => a - b);
    const avgSalaryUsd =
      salaries.length > 0
        ? Math.round(salaries.reduce((a, b) => a + b, 0) / salaries.length)
        : null;
    const medianSalaryUsd = computeMedian(salaries);

    const topMap = (m: Map<string, number>, limit = 10) =>
      Array.from(m.entries())
        .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
        .slice(0, limit)
        .map(([name, count]) => ({ name, count }));

    const topSkills = topMap(skillCounts, 10);
    const sorted = sortRecords(filtered, sortBy);

    return {
      isGlobalSnapshot: false,
      isAggregatePublic: false,
      totalPostings: filtered.length,
      hiringCompanies: companiesSet.size,
      validatedSalaryCount: salaries.length,
      avgSalaryUsd,
      medianSalaryUsd,
      entryLevelCount,
      topSkill: topSkills[0] ?? null,
      topRoles: topMap(roleCounts, 10),
      topCompanies: topMap(companyCounts, 10),
      topSkills,
      salaryHistogram: hist,
      matchingRows: sorted,
      displayTotalRows: sorted.length,
    };
  }, [
    indexData,
    hasAnyFilter,
    loadedRecords,
    country,
    stateVal,
    city,
    industry,
    experienceLevel,
    employmentType,
    remoteFilter,
    jobTitleQuery,
    sortBy,
  ]);

  const handleDownloadCsv = async () => {
    if (!indexData || !analysis || analysis.totalPostings === 0) return;

    setExportingCsv(true);
    try {
      let rowsToExport = analysis.matchingRows;

      // When unfiltered, load all shards so every matching record (all 123,849) is exported
      if (analysis.isGlobalSnapshot) {
        const allShardFiles = indexData.geoTree.flatMap((c) =>
          c.states.map((s) => s.shardFile)
        );
        const allRows = await fetchShardsToCache(allShardFiles, indexData.skillsTable);
        rowsToExport = sortRecords(allRows, sortBy);
      }

      const headers = [
        "job_id",
        "job_title",
        "company_name",
        "industry",
        "location",
        "city",
        "state",
        "country",
        "experience_level",
        "employment_type",
        "remote_status",
        "annual_salary_usd_clean",
        "detected_skills",
        "historical_posting_date",
      ];

      const csvRows = rowsToExport.map((job) => [
        job.jobId,
        job.jobTitle,
        job.companyName,
        job.industry,
        job.location,
        job.city ?? "",
        getFullStateName(job.state),
        job.country,
        job.experienceLevel,
        job.employmentType,
        job.isRemoteAllowed === 1 ? "Remote Allowed" : "Unspecified / Not Marked Remote",
        job.salaryUsd ?? "",
        job.skills.join("; "),
        job.postingDate,
      ]);

      const locationTag = [country, stateVal, city]
        .filter((v) => v !== "ALL")
        .map((v) => v.toLowerCase().replace(/[^a-z0-9]+/g, "_"))
        .join("_");
      const filename = locationTag
        ? `jobscope_filtered_${locationTag}.csv`
        : "jobscope_filtered_postings.csv";

      downloadCsvFile(filename, headers, csvRows);
    } finally {
      setExportingCsv(false);
    }
  };

  if (indexLoading) return <LoadingState label="Loading Location Explorer index..." />;
  if (indexError || !indexData) {
    return (
      <ErrorState
        message={indexError ?? "Unable to load Location Explorer index."}
        onRetry={reload}
      />
    );
  }

  if (shardProgress.error) {
    return (
      <ErrorState
        message={shardProgress.error}
        onRetry={() => {
          const flag = { cancelled: false };
          loadShards(targetShardFiles, indexData.skillsTable, flag);
        }}
      />
    );
  }

  const totalPages = analysis
    ? Math.max(1, Math.ceil(analysis.displayTotalRows / PAGE_SIZE))
    : 1;
  const safePage = Math.min(page, totalPages);
  const pageRows = analysis
    ? analysis.matchingRows.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Location-Based Job Explorer"
        description="Discover and analyze historical LinkedIn job postings by country, state, and city with live role, industry, experience, and salary filters."
      />

      <DisclaimerNote>
        <div className="flex items-start gap-2">
          <CalendarRange className="h-4 w-4 text-blue-700 shrink-0 mt-0.5" />
          <span>
            <strong>Historical Job Archive Notice:</strong> All job postings shown here are from the
            archived March 24 – April 20, 2024 LinkedIn snapshot and{" "}
            <strong>may no longer be active or open for applications</strong>. Salary figures use
            validated USD records (<code>annual_salary_usd_clean</code>) only. City counts group
            parsed city/state names (e.g., Austin, TX = 1,083 &ldquo;Austin, TX&rdquo; + 2
            &ldquo;Austin, Texas, United States&rdquo; = 1,085).
            {IS_PUBLIC_AGGREGATE_MODE && (
              <>
                {" "}
                <strong>Public Deployment Mode:</strong> Displays aggregated location counts and
                global market distributions only. Individual job-posting records and CSV downloads
                are disabled pending dataset redistribution confirmation.
              </>
            )}
          </span>
        </div>
      </DisclaimerNote>

      {/* Filter Panel */}
      <section className="bg-white rounded-xl border border-slate-200 p-4 sm:p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-900">
            Geographical &amp; Role Filters
          </h3>
          <div className="flex flex-wrap items-center gap-2">
            {!IS_PUBLIC_AGGREGATE_MODE && (
              <button
                type="button"
                onClick={handleDownloadCsv}
                disabled={exportingCsv || !analysis || analysis.totalPostings === 0}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700 disabled:opacity-40"
              >
                <Download className="h-3.5 w-3.5" />
                {exportingCsv
                  ? "Preparing CSV..."
                  : `Download Filtered Jobs (CSV${
                      analysis ? ` • ${formatNumber(analysis.totalPostings)}` : ""
                    })`}
              </button>
            )}
            <button
              type="button"
              onClick={handleClearFilters}
              disabled={!hasAnyFilter && sortBy === "date_desc"}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-slate-50 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-40"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Clear Filters
            </button>
          </div>
        </div>

        {/* Row 1: Dependent Geographical Filters */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div>
            <label
              htmlFor="exp-country"
              className="block text-xs font-semibold text-slate-600 mb-1"
            >
              1. Country / Region
            </label>
            <select
              id="exp-country"
              value={country}
              onChange={(e) => handleCountryChange(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-600 focus:outline-none"
            >
              <option value="ALL">
                All Countries ({formatNumber(indexData.globalSnapshot.totalPostings)})
              </option>
              {indexData.geoTree.map((c) => (
                <option key={c.country} value={c.country}>
                  {c.country} ({formatNumber(c.postingCount)})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="exp-state"
              className="block text-xs font-semibold text-slate-600 mb-1"
            >
              2. State / Territory
            </label>
            <select
              id="exp-state"
              value={stateVal}
              onChange={(e) => handleStateChange(e.target.value)}
              disabled={country === "ALL"}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-600 focus:outline-none disabled:bg-slate-100 disabled:text-slate-400"
            >
              <option value="ALL">
                {country === "ALL"
                  ? "Select a Country first"
                  : `All States (${availableStates.length})`}
              </option>
              {availableStates.map((s) => (
                <option key={s.state} value={s.state}>
                  {s.stateName ?? getFullStateName(s.state)} ({formatNumber(s.postingCount)})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="exp-city"
              className="block text-xs font-semibold text-slate-600 mb-1"
            >
              3. City
            </label>
            <select
              id="exp-city"
              value={city}
              onChange={(e) => {
                setCity(e.target.value);
                setPage(1);
              }}
              disabled={stateVal === "ALL" || availableCities.length === 0}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-600 focus:outline-none disabled:bg-slate-100 disabled:text-slate-400"
            >
              <option value="ALL">
                {stateVal === "ALL"
                  ? "Select a State first"
                  : availableCities.length === 0
                  ? "No city breakdown for this bucket"
                  : `All Cities (${availableCities.length})`}
              </option>
              {availableCities.map((ct) => (
                <option key={ct.city} value={ct.city}>
                  {ct.city} ({formatNumber(ct.postingCount)})
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Row 2: Secondary Attribute Filters (local full-explorer mode only) */}
        {!IS_PUBLIC_AGGREGATE_MODE && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div>
            <label
              htmlFor="exp-title"
              className="block text-xs font-semibold text-slate-600 mb-1"
            >
              Job Title Search
            </label>
            <div className="relative">
              <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                id="exp-title"
                type="text"
                value={jobTitleQuery}
                onChange={(e) => {
                  setJobTitleQuery(e.target.value);
                  setPage(1);
                }}
                placeholder="e.g., Data Analyst"
                className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="exp-ind"
              className="block text-xs font-semibold text-slate-600 mb-1"
            >
              Industry
            </label>
            <select
              id="exp-ind"
              value={industry}
              onChange={(e) => {
                setIndustry(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
            >
              <option value="ALL">All Industries</option>
              {indexData.filterOptions.industries.map((ind) => (
                <option key={ind} value={ind}>
                  {ind}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="exp-lvl"
              className="block text-xs font-semibold text-slate-600 mb-1"
            >
              Experience Level
            </label>
            <select
              id="exp-lvl"
              value={experienceLevel}
              onChange={(e) => {
                setExperienceLevel(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
            >
              <option value="ALL">All Levels</option>
              {indexData.filterOptions.experienceLevels.map((lvl) => (
                <option key={lvl} value={lvl}>
                  {lvl}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="exp-emp"
              className="block text-xs font-semibold text-slate-600 mb-1"
            >
              Employment Type
            </label>
            <select
              id="exp-emp"
              value={employmentType}
              onChange={(e) => {
                setEmploymentType(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
            >
              <option value="ALL">All Types</option>
              {indexData.filterOptions.employmentTypes.map((emp) => (
                <option key={emp} value={emp}>
                  {emp}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="exp-rem"
              className="block text-xs font-semibold text-slate-600 mb-1"
            >
              Remote Availability
            </label>
            <select
              id="exp-rem"
              value={remoteFilter}
              onChange={(e) => {
                setRemoteFilter(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-600 focus:outline-none"
            >
              <option value="ALL">All Arrangements</option>
              <option value="REMOTE">Remote Allowed</option>
              <option value="UNSPECIFIED">Unspecified / Not Marked Remote</option>
            </select>
          </div>
        </div>
        )}
      </section>

      {/* Shard Loading Progress */}
      {shardProgress.loading && (
        <LoadingState
          label={`Loading location records (${shardProgress.done}/${shardProgress.total} regional shards)...`}
        />
      )}

      {!shardProgress.loading && analysis && analysis.totalPostings === 0 && (
        <EmptyState
          title="No job postings found for this location"
          description="No historical postings matched your selected geographical and attribute filters."
          onReset={handleClearFilters}
        />
      )}

      {!shardProgress.loading && analysis && analysis.totalPostings > 0 && (
        <>
          {/* Dynamic KPI Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <KpiCard
              label="Matching Job Postings"
              value={formatNumber(analysis.totalPostings)}
              subtext={
                analysis.isGlobalSnapshot
                  ? "Select a Country/State to drill into all rows"
                  : "Exact filtered posting count"
              }
              icon={<Briefcase className="h-5 w-5" />}
            />
            <KpiCard
              label="Hiring Companies"
              value={formatNumber(analysis.hiringCompanies)}
              subtext="Unique employers in selection"
              icon={<Building2 className="h-5 w-5" />}
            />
            <KpiCard
              label="Avg / Median USD Salary"
              value={
                analysis.validatedSalaryCount > 0
                  ? `${formatCurrency(analysis.avgSalaryUsd)} / ${formatCurrency(analysis.medianSalaryUsd)}`
                  : "N/A"
              }
              subtext={`${formatNumber(analysis.validatedSalaryCount)} validated USD rows`}
              icon={<DollarSign className="h-5 w-5" />}
            />
            <KpiCard
              label="Most Mentioned Skill"
              value={analysis.topSkill ? analysis.topSkill.name : "None detected"}
              subtext={
                analysis.topSkill
                  ? `${formatNumber(analysis.topSkill.count)} postings mentioning skill`
                  : "No skill mentions in slice"
              }
              icon={<Cpu className="h-5 w-5" />}
            />
            <KpiCard
              label="Entry-Level Postings"
              value={formatNumber(analysis.entryLevelCount)}
              subtext={`${formatPercent((analysis.entryLevelCount / analysis.totalPostings) * 100)} of matching jobs`}
              icon={<GraduationCap className="h-5 w-5" />}
            />
          </div>

          {/* 4 Location-Specific Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <ChartCard
              title="Most Popular Job Roles"
              subtitle="Top 10 job titles in selected location"
            >
              {analysis.topRoles.length === 0 ? (
                <EmptyState title="No job role data" description="No roles in current slice." />
              ) : (
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={analysis.topRoles}
                      layout="vertical"
                      margin={{ top: 5, right: 20, left: 10, bottom: 5 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                      <YAxis
                        type="category"
                        dataKey="name"
                        width={160}
                        fontSize={11}
                        tickFormatter={(v: string) => truncateChartLabel(v, 24)}
                      />
                      <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
                      <Bar dataKey="count" fill="#1D4ED8" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>

            <ChartCard
              title="Top Hiring Companies"
              subtitle="Top 10 employers hiring in selected location"
            >
              {analysis.topCompanies.length === 0 ? (
                <EmptyState title="No company data" description="No companies in current slice." />
              ) : (
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={analysis.topCompanies}
                      layout="vertical"
                      margin={{ top: 5, right: 20, left: 10, bottom: 5 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                      <YAxis
                        type="category"
                        dataKey="name"
                        width={160}
                        fontSize={11}
                        tickFormatter={(v: string) => truncateChartLabel(v, 24)}
                      />
                      <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
                      <Bar dataKey="count" fill="#0F172A" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>

            <ChartCard
              title="Most Frequently Detected Skills"
              subtitle="Top 10 technical skill mentions in selected location"
            >
              {analysis.topSkills.length === 0 ? (
                <EmptyState
                  title="No detected technical skills"
                  description="None of the matching postings contained matched skill keywords."
                />
              ) : (
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={analysis.topSkills}
                      layout="vertical"
                      margin={{ top: 5, right: 20, left: 10, bottom: 5 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis type="number" tickFormatter={(v) => formatNumber(v)} fontSize={12} />
                      <YAxis type="category" dataKey="name" width={115} fontSize={11.5} />
                      <Tooltip formatter={(v: number) => [formatNumber(v), "Postings"]} />
                      <Bar dataKey="count" fill="#2563EB" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartCard>

            <ChartCard
              title="Validated USD Salary Distribution"
              subtitle={`Across ${formatNumber(analysis.validatedSalaryCount)} postings with validated USD pay`}
            >
              {analysis.validatedSalaryCount === 0 ? (
                <EmptyState
                  title="No validated USD salaries in this slice"
                  description="Matching postings did not disclose plausible USD compensation."
                />
              ) : (
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={analysis.salaryHistogram}
                      margin={{ top: 5, right: 16, left: 5, bottom: 28 }}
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
              )}
            </ChartCard>
          </div>

          <ChartCard
            title={
              IS_PUBLIC_AGGREGATE_MODE
                ? "Aggregated Location Posting Counts"
                : "Matching Historical Job Postings"
            }
            subtitle={
              IS_PUBLIC_AGGREGATE_MODE
                ? "Individual job-posting records are excluded from the public deployment. Select a Country, State, or City above to inspect aggregate posting counts."
                : analysis.isGlobalSnapshot
                ? "Showing most recent 100 sample postings globally. Select a Country or State (or apply a filter) to browse all matching postings."
                : `Showing ${(safePage - 1) * PAGE_SIZE + 1}-${Math.min(
                    safePage * PAGE_SIZE,
                    analysis.displayTotalRows
                  )} of ${formatNumber(analysis.displayTotalRows)} matching postings`
            }
          >
            {IS_PUBLIC_AGGREGATE_MODE ? (
              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left">
                  <thead className="bg-slate-50 text-slate-600 text-xs uppercase border-b border-slate-200">
                    <tr>
                      <th className="py-2.5 px-3 font-semibold">
                        {stateVal !== "ALL"
                          ? "City"
                          : country !== "ALL"
                          ? "State / Territory"
                          : "Country / Region"}
                      </th>
                      <th className="py-2.5 px-3 font-semibold text-right">Posting Count</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(stateVal !== "ALL"
                      ? availableCities.slice(0, 30).map((ct) => ({
                          label: ct.city,
                          count: ct.postingCount,
                        }))
                      : country !== "ALL"
                      ? availableStates.slice(0, 30).map((s) => ({
                          label: s.stateName ?? getFullStateName(s.state),
                          count: s.postingCount,
                        }))
                      : indexData.geoTree.map((c) => ({
                          label: c.country,
                          count: c.postingCount,
                        }))
                    ).map((row) => (
                      <tr key={row.label} className="hover:bg-slate-50/70">
                        <td className="py-2 px-3 text-slate-800 font-medium">{row.label}</td>
                        <td className="py-2 px-3 text-right text-slate-700 tabular-nums">
                          {formatNumber(row.count)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="mt-3 text-xs text-slate-500">
                  Note: KPI summary cards and charts above reflect global market totals (123,849
                  postings) when individual shards are not hosted. For city-level salary and remote
                  breakdowns, see the <strong>Locations</strong> page.
                </p>
              </div>
            ) : (
            <>
            <div className="mb-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="text-xs text-slate-500">
                Page {safePage} of {formatNumber(totalPages)}
              </div>
              <div className="flex items-center gap-2">
                <label htmlFor="exp-sort" className="text-xs font-semibold text-slate-600">
                  Sort by:
                </label>
                <select
                  id="exp-sort"
                  value={sortBy}
                  onChange={(e) => {
                    setSortBy(e.target.value as SortOption);
                    setPage(1);
                  }}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 focus:border-blue-600 focus:outline-none"
                >
                  <option value="date_desc">Posting Date (Newest)</option>
                  <option value="date_asc">Posting Date (Oldest)</option>
                  <option value="salary_desc">Salary (Highest USD)</option>
                  <option value="salary_asc">Salary (Lowest USD)</option>
                  <option value="title_asc">Job Title (A-Z)</option>
                  <option value="company_asc">Company Name (A-Z)</option>
                </select>
              </div>
            </div>

            <div className="space-y-3">
              {pageRows.map((job) => (
                <article
                  key={job.jobId}
                  className="rounded-xl border border-slate-200 bg-slate-50/60 p-4 hover:border-blue-300 transition-colors"
                >
                  <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-2">
                    <div className="min-w-0">
                      <h4 className="text-base font-semibold text-slate-900 break-words">
                        {job.jobTitle}
                      </h4>
                      <p className="text-sm text-slate-700 break-words">
                        {job.companyName}{" "}
                        <span className="text-slate-400">•</span>{" "}
                        <span className="text-slate-600">{job.industry}</span>
                      </p>
                    </div>
                    <div className="md:text-right shrink-0">
                      <p className="text-sm font-bold text-blue-800">
                        {job.salaryUsd !== null
                          ? `${formatCurrency(job.salaryUsd)} / yr (USD)`
                          : "Salary not disclosed"}
                      </p>
                      <p className="text-xs text-slate-500">
                        Listed: {job.postingDate} (Historical)
                      </p>
                    </div>
                  </div>

                  <div className="mt-3 flex flex-wrap gap-2 text-xs">
                    <span className="px-2.5 py-1 rounded-md bg-white border border-slate-200 text-slate-700 font-medium">
                      {job.location}
                      {job.state &&
                      job.state !== "Country-Only / Unspecified State" &&
                      job.state !== "Metro / Region Unstructured"
                        ? ` (${getFullStateName(job.state)})`
                        : ""}
                    </span>
                    <span className="px-2.5 py-1 rounded-md bg-white border border-slate-200 text-slate-700">
                      {job.experienceLevel}
                    </span>
                    <span className="px-2.5 py-1 rounded-md bg-white border border-slate-200 text-slate-700">
                      {job.employmentType}
                    </span>
                    <span
                      className={`px-2.5 py-1 rounded-md border font-medium ${
                        job.isRemoteAllowed === 1
                          ? "bg-blue-50 border-blue-200 text-blue-800"
                          : "bg-slate-100 border-slate-200 text-slate-600"
                      }`}
                    >
                      {job.isRemoteAllowed === 1
                        ? "Remote Allowed"
                        : "Unspecified / Not Marked Remote"}
                    </span>
                  </div>

                  <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
                    <span className="font-semibold text-slate-600 mr-1">
                      Detected Skills:
                    </span>
                    {job.skills.length > 0 ? (
                      job.skills.map((sk) => (
                        <span
                          key={sk}
                          className="px-2 py-0.5 rounded-full bg-slate-900 text-white text-[11px]"
                        >
                          {sk}
                        </span>
                      ))
                    ) : (
                      <span className="text-slate-400">No matched technical skill keywords</span>
                    )}
                  </div>
                </article>
              ))}
            </div>

            {totalPages > 1 && (
              <div className="mt-5 pt-4 border-t border-slate-200 flex items-center justify-between">
                <button
                  type="button"
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={safePage <= 1}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
                >
                  <ChevronLeft className="h-4 w-4" />
                  Previous
                </button>
                <span className="text-xs font-medium text-slate-600">
                  Page {safePage} of {formatNumber(totalPages)}
                </span>
                <button
                  type="button"
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  disabled={safePage >= totalPages}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
                >
                  Next
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            )}
            </>
            )}
          </ChartCard>
        </>
      )}
    </div>
  );
}
