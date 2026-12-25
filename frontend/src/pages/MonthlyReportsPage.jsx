import { useEffect, useState, useCallback } from 'react';
import { Download, FileSpreadsheet, AlertTriangle } from 'lucide-react';
import AdminLayout from '../components/AdminLayout';
import { StatusBadge, TypeBadge, AttendancePercentCell } from '../components/StatusBadge';
import Toast from '../components/Toast';
import { adminApi } from '../api/axios';

const MONTHS = [
  { value: 1, label: 'January' },
  { value: 2, label: 'February' },
  { value: 3, label: 'March' },
  { value: 4, label: 'April' },
  { value: 5, label: 'May' },
  { value: 6, label: 'June' },
  { value: 7, label: 'July' },
  { value: 8, label: 'August' },
  { value: 9, label: 'September' },
  { value: 10, label: 'October' },
  { value: 11, label: 'November' },
  { value: 12, label: 'December' },
];

export default function MonthlyReportsPage() {
  const now = new Date();
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [year, setYear] = useState(now.getFullYear());
  const [data, setData] = useState({ records: [], usersSummary: [], workingDays: 0, period: '' });
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState(false);
  const [toast, setToast] = useState(null);

  const years = [];
  for (let y = now.getFullYear() - 3; y <= now.getFullYear() + 1; y += 1) {
    years.push(y);
  }

  const loadReport = useCallback(async () => {
    setLoading(true);
    try {
      const res = await adminApi.getAttendance({ month, year });
      setData(res.data);
    } catch (err) {
      setToast({
        type: 'error',
        message: err.response?.data?.error || 'Failed to load monthly report preview.',
      });
    } finally {
      setLoading(false);
    }
  }, [month, year]);

  useEffect(() => {
    loadReport();
  }, [loadReport]);

  const handleDownloadCsv = async () => {
    setDownloading(true);
    try {
      const res = await adminApi.downloadReport({ month, year });
      const blob = new Blob([res.data], { type: 'text/csv;charset=utf-8;' });
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      const paddedMonth = String(month).padStart(2, '0');
      link.href = url;
      link.setAttribute('download', `smartattend-report-${year}-${paddedMonth}.csv`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      setToast({
        type: 'success',
        message: `Downloaded smartattend-report-${year}-${paddedMonth}.csv`,
      });
    } catch (err) {
      setToast({
        type: 'error',
        message: 'Failed to download CSV report.',
      });
    } finally {
      setDownloading(false);
    }
  };

  const monthLabel = MONTHS.find((m) => m.value === month)?.label || '';

  return (
    <AdminLayout
      title="Reports & CSV Download"
      subtitle={`Generate and download CSV reports for ${monthLabel} ${year}`}
      headerAction={
        <button onClick={handleDownloadCsv} disabled={downloading} className="btn-primary">
          <Download className="h-4 w-4" />
          {downloading ? 'Preparing CSV...' : 'Download CSV Report'}
        </button>
      }
    >
      {/* Period Selector */}
      <div className="card mb-6 p-5">
        <div className="flex flex-wrap items-end gap-4">
          <div className="w-48">
            <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-500">
              Month
            </label>
            <select
              value={month}
              onChange={(e) => setMonth(Number(e.target.value))}
              className="input-field"
            >
              {MONTHS.map((m) => (
                <option key={m.value} value={m.value}>
                  {m.label}
                </option>
              ))}
            </select>
          </div>

          <div className="w-36">
            <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-500">
              Year
            </label>
            <select
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
              className="input-field"
            >
              {years.map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          </div>

          <div className="flex flex-1 flex-wrap items-center justify-end gap-4 text-sm">
            <div className="rounded-xl bg-slate-50 px-4 py-2.5 text-center">
              <p className="text-[11px] font-semibold uppercase text-slate-400">Working Days</p>
              <p className="text-lg font-bold text-slate-900 tabular-nums">{data.workingDays}</p>
            </div>
            <div className="rounded-xl bg-slate-50 px-4 py-2.5 text-center">
              <p className="text-[11px] font-semibold uppercase text-slate-400">Total Records</p>
              <p className="text-lg font-bold text-slate-900 tabular-nums">{data.records.length}</p>
            </div>
          </div>
        </div>
      </div>

      {/* Per-User Monthly Summary */}
      <div className="card mb-6 overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-4">
          <h2 className="text-base font-bold text-slate-900">User Attendance Summary</h2>
          <p className="text-xs text-slate-500">
            Mon–Fri working days • Approved PRESENT only (approved LEAVE excluded)
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-5 py-3">User Name</th>
                <th className="px-5 py-3">Email</th>
                <th className="px-5 py-3 text-center">Approved Present</th>
                <th className="px-5 py-3 text-center">Approved Leave</th>
                <th className="px-5 py-3">Attendance %</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={5} className="p-8 text-center text-slate-500">
                    Calculating summary...
                  </td>
                </tr>
              ) : (data.usersSummary || []).length === 0 ? (
                <tr>
                  <td colSpan={5} className="p-8 text-center text-slate-500">
                    No users found.
                  </td>
                </tr>
              ) : (
                data.usersSummary.map((u) => (
                  <tr
                    key={u.userId}
                    className={u.belowThreshold ? 'bg-rose-50/40' : 'hover:bg-slate-50/60'}
                  >
                    <td className="whitespace-nowrap px-5 py-3.5 font-semibold text-slate-900">
                      <span className="inline-flex items-center gap-2">
                        {u.userName}
                        {u.belowThreshold && <AlertTriangle className="h-4 w-4 text-rose-500" />}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 text-slate-600">{u.email}</td>
                    <td className="px-5 py-3.5 text-center font-semibold text-emerald-700 tabular-nums">
                      {u.approvedPresentDays}
                    </td>
                    <td className="px-5 py-3.5 text-center font-semibold text-sky-700 tabular-nums">
                      {u.approvedLeaveDays}
                    </td>
                    <td className="px-5 py-3.5">
                      <AttendancePercentCell
                        percentage={u.attendancePercentage}
                        belowThreshold={u.belowThreshold}
                        approvedPresentDays={u.approvedPresentDays}
                        workingDays={u.workingDays}
                      />
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Detailed CSV Preview */}
      <div className="card overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div className="flex items-center gap-2">
            <FileSpreadsheet className="h-5 w-5 text-brand-600" />
            <div>
              <h2 className="text-base font-bold text-slate-900">CSV Report Preview</h2>
              <p className="text-xs text-slate-500">
                Columns: User Name, Email, Attendance Date, Type, Status
              </p>
            </div>
          </div>
        </div>
        <div className="overflow-x-auto">
          {loading ? (
            <div className="p-10 text-center text-sm text-slate-500">Loading monthly records...</div>
          ) : data.records.length === 0 ? (
            <div className="p-10 text-center text-sm text-slate-500">
              No attendance entries recorded for {monthLabel} {year}.
            </div>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">User Name</th>
                  <th className="px-5 py-3">Email</th>
                  <th className="px-5 py-3">Date</th>
                  <th className="px-5 py-3">Type</th>
                  <th className="px-5 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.records.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50/70">
                    <td className="whitespace-nowrap px-5 py-3 font-medium text-slate-900">
                      {r.userName}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3 text-slate-600">{r.email}</td>
                    <td className="whitespace-nowrap px-5 py-3 tabular-nums text-slate-700">
                      {r.attendanceDate}
                    </td>
                    <td className="px-5 py-3">
                      <TypeBadge value={r.type} />
                    </td>
                    <td className="px-5 py-3">
                      <StatusBadge value={r.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      <Toast toast={toast} onClose={() => setToast(null)} />
    </AdminLayout>
  );
}
