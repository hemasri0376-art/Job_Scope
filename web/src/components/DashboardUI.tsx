import { ReactNode } from "react";
import { AlertCircle, Inbox, RefreshCw } from "lucide-react";

export function PageHeader({
  title,
  description,
  badge,
}: {
  title: string;
  description: string;
  badge?: string;
}) {
  return (
    <div className="mb-6 flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3">
      <div>
        {badge && (
          <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-50 text-blue-800 border border-blue-200 mb-2">
            {badge}
          </span>
        )}
        <h2 className="text-2xl font-bold tracking-tight text-slate-900">{title}</h2>
        <p className="mt-1 text-sm text-slate-600 max-w-3xl">{description}</p>
      </div>
    </div>
  );
}

export function KpiCard({
  label,
  value,
  subtext,
  icon,
}: {
  label: string;
  value: string;
  subtext?: string;
  icon?: ReactNode;
}) {
  return (
    <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs flex flex-col justify-between">
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          {label}
        </p>
        {icon && <div className="text-blue-700 shrink-0">{icon}</div>}
      </div>
      <p className="mt-2 text-2xl font-bold tracking-tight text-slate-900">{value}</p>
      {subtext && <p className="mt-1 text-xs text-slate-500">{subtext}</p>}
    </div>
  );
}

export function ChartCard({
  title,
  subtitle,
  children,
  className = "",
}: {
  title: string;
  subtitle?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`bg-white rounded-xl border border-slate-200 p-5 shadow-xs ${className}`}
    >
      <div className="mb-4">
        <h3 className="text-base font-semibold text-slate-900">{title}</h3>
        {subtitle && <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>}
      </div>
      {children}
    </section>
  );
}

export function LoadingState({ label = "Loading market insights..." }: { label?: string }) {
  return (
    <div className="space-y-6" role="status" aria-live="polite">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        {[1, 2, 3, 4, 5].map((i) => (
          <div
            key={i}
            className="h-24 rounded-xl bg-white border border-slate-200 p-4 animate-pulse"
          >
            <div className="h-3 w-24 bg-slate-200 rounded mb-3" />
            <div className="h-6 w-20 bg-slate-200 rounded" />
          </div>
        ))}
      </div>
      <div className="h-72 rounded-xl bg-white border border-slate-200 flex items-center justify-center text-sm text-slate-500">
        {label}
      </div>
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      className="bg-red-50 border border-red-200 rounded-xl p-6 text-center max-w-xl mx-auto my-8"
      role="alert"
    >
      <AlertCircle className="h-8 w-8 text-red-600 mx-auto mb-2" />
      <h3 className="text-base font-semibold text-red-900">Unable to load dataset</h3>
      <p className="mt-1 text-sm text-red-700">{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-4 inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-red-600 text-white text-sm font-medium hover:bg-red-700"
        >
          <RefreshCw className="h-4 w-4" />
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title = "No matching records",
  description = "Adjust or reset your active filters to view results.",
  onReset,
}: {
  title?: string;
  description?: string;
  onReset?: () => void;
}) {
  return (
    <div className="bg-slate-50 border border-dashed border-slate-300 rounded-xl p-8 text-center">
      <Inbox className="h-8 w-8 text-slate-400 mx-auto mb-2" />
      <h4 className="text-sm font-semibold text-slate-800">{title}</h4>
      <p className="mt-1 text-xs text-slate-500">{description}</p>
      {onReset && (
        <button
          type="button"
          onClick={onReset}
          className="mt-3 px-3 py-1.5 rounded-lg bg-blue-600 text-white text-xs font-medium hover:bg-blue-700"
        >
          Reset Filters
        </button>
      )}
    </div>
  );
}

export function DisclaimerNote({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-lg bg-blue-50/70 border border-blue-200 px-4 py-2.5 text-xs text-slate-700">
      {children}
    </div>
  );
}
