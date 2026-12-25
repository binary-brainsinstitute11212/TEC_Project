import { AlertTriangle, CheckCircle2, Clock, XCircle, CalendarDays } from 'lucide-react';

const STATUS_STYLES = {
  APPROVED: 'bg-emerald-50 text-emerald-700 ring-emerald-200/80',
  PRESENT: 'bg-emerald-50 text-emerald-700 ring-emerald-200/80',
  LEAVE: 'bg-sky-50 text-sky-700 ring-sky-200/80',
  PENDING: 'bg-amber-50 text-amber-700 ring-amber-200/80',
  REJECTED: 'bg-rose-50 text-rose-700 ring-rose-200/80',
};

export function StatusBadge({ value }) {
  const key = String(value || '').toUpperCase();
  const style = STATUS_STYLES[key] || 'bg-slate-100 text-slate-700 ring-slate-200';

  const Icon =
    key === 'APPROVED' || key === 'PRESENT'
      ? CheckCircle2
      : key === 'PENDING'
      ? Clock
      : key === 'REJECTED'
      ? XCircle
      : key === 'LEAVE'
      ? CalendarDays
      : null;

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset ${style}`}
    >
      {Icon && <Icon className="h-3.5 w-3.5" />}
      {key}
    </span>
  );
}

export function TypeBadge({ value }) {
  const key = String(value || '').toUpperCase();
  const isLeave = key === 'LEAVE';
  return (
    <span
      className={`inline-flex items-center rounded-md px-2 py-0.5 text-xs font-semibold ${
        isLeave ? 'bg-indigo-50 text-indigo-700' : 'bg-teal-50 text-teal-700'
      }`}
    >
      {key}
    </span>
  );
}

export function AttendancePercentCell({ percentage, belowThreshold, approvedPresentDays, workingDays }) {
  const pct = Number(percentage ?? 0);
  const barWidth = Math.max(0, Math.min(100, pct));

  return (
    <div className="min-w-[140px]">
      <div className="flex items-center justify-between gap-2">
        <span
          className={`text-sm font-semibold tabular-nums ${
            belowThreshold ? 'text-rose-600' : 'text-slate-800'
          }`}
        >
          {pct.toFixed(1)}%
        </span>
        {belowThreshold && (
          <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2 py-0.5 text-[11px] font-semibold text-rose-700 ring-1 ring-inset ring-rose-200">
            <AlertTriangle className="h-3 w-3" />
            Below 75%
          </span>
        )}
      </div>
      <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
        <div
          className={`h-full rounded-full transition-all duration-300 ${
            belowThreshold ? 'bg-rose-500' : 'bg-emerald-500'
          }`}
          style={{ width: `${barWidth}%` }}
        />
      </div>
      {typeof workingDays === 'number' && (
        <p className="mt-1 text-[11px] text-slate-400">
          {approvedPresentDays ?? 0} / {workingDays} working days
        </p>
      )}
    </div>
  );
}
