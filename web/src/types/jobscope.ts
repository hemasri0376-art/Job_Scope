export interface OverviewMetadata {
  datasetDateMin: string;
  datasetDateMax: string;
  totalPostings: number;
  totalCompanies: number;
  activeHiringCompanies: number;
  validatedUsdSalaryCount: number;
  salaryCoveragePct: number;
  averageAnnualSalaryUsd: number;
  medianAnnualSalaryUsd: number;
  remoteAllowedCount: number;
  remoteAllowedPct: number;
  fullTimeCount: number;
  entryLevelCount: number;
  internshipCount: number;
  uniqueJobTitles: number;
  uniqueLocations: number;
  uniqueSkillsDetected: number;
}

export interface EmploymentItem {
  employmentType: string;
  postingCount: number;
  sharePct: number;
  remoteCount: number;
  validatedSalaryCount: number;
  avgSalaryUsd: number | null;
  medianSalaryUsd: number | null;
}

export interface ExperienceItem {
  experienceLevel: string;
  sortOrder: number;
  postingCount: number;
  sharePct: number;
  remoteCount: number;
  validatedSalaryCount: number;
  avgSalaryUsd: number | null;
  medianSalaryUsd: number | null;
  p25SalaryUsd: number | null;
  p75SalaryUsd: number | null;
}

export interface DailyTrendItem {
  date: string;
  postingCount: number;
}

export interface OverviewFilterSlice {
  experienceLevel: string;
  employmentType: string;
  isRemoteAllowed: number;
  postingCount: number;
  companyCount: number;
  salaryCount: number;
  salarySum: number;
}

export interface OverviewData {
  metadata: OverviewMetadata;
  employmentDistribution: EmploymentItem[];
  experienceDistribution: ExperienceItem[];
  dailyTrend: DailyTrendItem[];
  filterSlices: OverviewFilterSlice[];
}

export interface SkillItem {
  demandRank: number;
  skill: string;
  category: string;
  isProgrammingLanguage: boolean;
  isCloudTechnology: boolean;
  isDataAnalytics: boolean;
  postingCount: number;
  pctAllPostings: number;
  pctSkillPostings: number;
  validatedSalaryPostings: number;
  avgSalaryUsd: number | null;
  medianSalaryUsd: number | null;
  extractionNote: string;
}

export interface SkillsData {
  summary: {
    totalPostings: number;
    postingsWithDetectedSkills: number;
    postingsWithoutDetectedSkills: number;
    uniqueSkillsDetected: number;
    coreComparison: {
      sql: number;
      python: number;
      microsoftExcelContextual: number;
      microsoftExcelExplicit: number;
      excelBroadTokenLegacy: number;
    };
  };
  skills: SkillItem[];
}

export type CompactSalaryTuple = [number, number, number, number, number];

export interface TopPayingRole {
  jobTitle: string;
  postingCount: number;
  validatedSalaryCount: number;
  avgSalaryUsd: number | null;
  medianSalaryUsd: number | null;
  minSalaryUsd: number | null;
  maxSalaryUsd: number | null;
}

export interface StateSalaryItem {
  state: string;
  validatedSalaryCount: number;
  avgSalaryUsd: number;
  medianSalaryUsd: number;
}

export interface CitySalaryItem {
  location: string;
  city: string | null;
  state: string | null;
  validatedSalaryCount: number;
  avgSalaryUsd: number | null;
  medianSalaryUsd: number | null;
}

export interface SalariesData {
  overall: {
    count: number;
    totalPostings: number;
    coveragePct: number;
    meanUsd: number;
    medianUsd: number;
    stdUsd: number;
    minUsd: number;
    p25Usd: number;
    p75Usd: number;
    p90Usd: number;
    maxUsd: number;
    iqrUsd: number;
  };
  lookups: {
    experienceLevels: string[];
    employmentTypes: string[];
    usStates: string[];
  };
  records: CompactSalaryTuple[];
  topPayingRoles: TopPayingRole[];
  byState: StateSalaryItem[];
  byCity: CitySalaryItem[];
}

export interface RoleItem {
  roleRank: number;
  jobTitle: string;
  postingCount: number;
  sharePct: number;
  remotePostings: number;
  entryLevelPostings: number;
  internshipPostings: number;
  validatedSalaryCount: number;
  avgSalaryUsd: number | null;
  medianSalaryUsd: number | null;
}

export interface SimpleRoleCount {
  jobTitle: string;
  postingCount: number;
  validatedSalaryCount: number;
  avgSalaryUsd: number | null;
}

export interface RolesData {
  summary: {
    totalPostings: number;
    uniqueJobTitles: number;
    entryLevelCount: number;
    entryLevelPct: number;
    internshipCount: number;
    internshipPct: number;
  };
  topRoles: RoleItem[];
  entryLevelTopRoles: SimpleRoleCount[];
  internshipTopRoles: SimpleRoleCount[];
}

export interface CompanyItem {
  companyId: number;
  companyName: string;
  primaryIndustry: string;
  companySize: number | null;
  hqCity: string | null;
  hqState: string | null;
  hqCountry: string | null;
  latestEmployeeCount: number | null;
  totalPostings: number;
  uniqueJobTitles: number;
  remotePostings: number;
  validatedSalaryPostings: number;
  avgSalaryUsd: number | null;
  medianSalaryUsd: number | null;
}

export interface IndustryItem {
  industry: string;
  postingCount: number;
  companyCount: number;
  validatedSalaryPostings: number;
  avgSalaryUsd: number | null;
}

export interface CompanySizeItem {
  sizeTier: number;
  sizeLabel: string;
  uniqueCompanies: number;
  postingCount: number;
  validatedSalaryCount: number;
  avgSalaryUsd: number | null;
}

export interface CompaniesData {
  summary: {
    totalCompanies: number;
    activeHiringCompanies: number;
    totalIndustries: number;
    unlinkedPostings: number;
  };
  topHiringCompanies: CompanyItem[];
  mostDiverseCompanies: {
    companyId: number;
    companyName: string;
    primaryIndustry: string;
    uniqueJobTitles: number;
    totalPostings: number;
  }[];
  topIndustries: IndustryItem[];
  companySizeBreakdown: CompanySizeItem[];
}

export interface LocationsData {
  summary: {
    totalUniqueLocations: number;
    countryOnlyAggregateRows: number;
    unstructuredMetroRows: number;
    remoteAllowedPostings: number;
    remoteAllowedPct: number;
  };
  granularityBreakdown: {
    granularity: string;
    uniqueLocations: number;
    totalPostings: number;
    remotePostings: number;
  }[];
  topStates: {
    state: string;
    postingCount: number;
    remotePostings: number;
    validatedSalaryCount: number;
    avgSalaryUsd: number | null;
    medianSalaryUsd: number | null;
  }[];
  topCities: {
    location: string;
    city: string | null;
    state: string | null;
    country: string | null;
    totalPostings: number;
    uniqueCompanies: number;
    remotePostings: number;
    validatedSalaryCount: number;
    avgSalaryUsd: number | null;
    medianSalaryUsd: number | null;
  }[];
  remoteComparison: {
    arrangement: string;
    postingCount: number;
    sharePct: number;
    validatedSalaryCount: number;
    avgSalaryUsd: number | null;
    medianSalaryUsd: number | null;
  }[];
}

export interface CareerRoleProfile {
  id: string;
  roleName: string;
  matchNote: string;
  totalPostings: number;
  entryLevelCount: number;
  entryLevelPct: number;
  internshipCount: number;
  remoteAllowedCount: number;
  remoteAllowedPct: number;
  validatedSalaryCount: number;
  avgSalaryUsd: number | null;
  medianSalaryUsd: number | null;
  p25SalaryUsd: number | null;
  p75SalaryUsd: number | null;
  postingsWithDetectedSkills: number;
  topSkills: {
    skill: string;
    postingCount: number;
    pctOfRole: number;
    pctOfSkillMentioned: number;
  }[];
  sampleTitles: { jobTitle: string; postingCount: number }[];
  topCities: { location: string; postingCount: number }[];
  experienceBreakdown: { experienceLevel: string; postingCount: number }[];
  learningFocus: {
    coreFoundation: string[];
    cloudPlatforms: string[];
    analyticsBiTools: string[];
  };
}

export interface CareerData {
  roles: CareerRoleProfile[];
  methodologyNote: string;
}

export interface ExplorerCityNode {
  city: string;
  postingCount: number;
}

export interface ExplorerStateNode {
  state: string;
  stateName?: string;
  shardFile: string;
  postingCount: number;
  cities: ExplorerCityNode[];
}

export interface ExplorerCountryNode {
  country: string;
  postingCount: number;
  states: ExplorerStateNode[];
}

export interface ExplorerPostingRecord {
  jobId: number;
  jobTitle: string;
  companyName: string;
  location: string;
  city: string | null;
  state: string;
  country: string;
  experienceLevel: string;
  employmentType: string;
  isRemoteAllowed: number;
  salaryUsd: number | null;
  skills: string[];
  postingDate: string;
  industry: string;
}

export interface ExplorerIndexData {
  skillsTable: string[];
  filterOptions: {
    experienceLevels: string[];
    employmentTypes: string[];
    industries: string[];
  };
  geoTree: ExplorerCountryNode[];
  globalSnapshot: {
    totalPostings: number;
    hiringCompanies: number;
    validatedSalaryCount: number;
    avgSalaryUsd: number;
    medianSalaryUsd: number;
    entryLevelCount: number;
    topSkills: { name: string; count: number }[];
    topRoles: { name: string; count: number }[];
    topCompanies: { name: string; count: number }[];
    salaryHistogram: { band: string; count: number }[];
    samplePostings: ExplorerPostingRecord[];
  };
}

export type ExplorerShardTuple = [
  number,   // 0: job_id
  string,   // 1: job_title
  number,   // 2: company_idx
  number,   // 3: location_idx
  number,   // 4: city_idx (-1 if null)
  number,   // 5: experience_idx
  number,   // 6: employment_idx
  number,   // 7: is_remote_allowed
  number | null, // 8: salary_usd
  number[], // 9: skill_idxs
  number,   // 10: date_idx
  number,   // 11: industry_idx
];

export interface ExplorerShardData {
  country: string;
  state: string;
  tables: {
    companies: string[];
    industries: string[];
    cities: string[];
    locations: string[];
    dates: string[];
    experienceLevels: string[];
    employmentTypes: string[];
  };
  rows: ExplorerShardTuple[];
}
