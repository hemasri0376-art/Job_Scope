# Power BI Dashboard Documentation – JobScope

This document tracks the Power BI data model, relationships, DAX measures, and report page specifications for **JobScope – Job Market Insights Analyzer**.

---

## 1. Data Source & Connection
- **Primary Source:** PostgreSQL analytical database (or exported CSV/Parquet files in `data/processed/` during local prototyping).
- **Tables:**
  - `job_postings` (Fact table)
  - `companies` (Dimension)
  - `locations` (Dimension)
  - `skills` (Dimension)
  - `job_skills` (Bridge table for many-to-many skill relationships)

---

## 2. Planned Report Pages
1. **Executive Overview:** Total postings, unique companies, median/average salary, top roles, and posting trend over time.
2. **Technical Skills Demand:** Top skills by role, skill co-occurrence, and salary premium by skill.
3. **Compensation & Roles:** Salary distribution by seniority, role category, and industry.
4. **Geography & Work Mode:** Map of job opportunities, remote vs. hybrid vs. on-site breakdown, and regional salary comparison.

---

## 3. DAX Measures (To Be Finalized in Phase 4)
- `Total Job Postings`
- `Median Midpoint Salary`
- `Remote Share %`
- `Skill Demand %`

---

## 4. Refresh & Maintenance Notes
- Store `.pbix` artifacts or screenshot exports in `assets/` as appropriate once dashboard development begins.

