import { useEffect, useState, useCallback } from 'react';
import { Search, RotateCcw, AlertTriangle, Calendar } from 'lucide-react';
import AdminLayout from '../components/AdminLayout';
import { StatusBadge, TypeBadge, AttendancePercentCell } from '../components/StatusBadge';
import Toast from '../components/Toast';
import { adminApi } from '../api/axios';

function getCurrentMonthInput() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
}

export default function AllAttendancePage() {
  const [search, setSearch] = useState('');
  const [month, setMonth] = useState(getCurrentMonthInput);
  const [type, setType] = useState('');
  const [status, setStatus] = useState('');
  const [data, setData] = useState({ records: [], usersSummary: [], workingDays: 0, period: '' });
  const [loading, setLoading] = useState(true);
  const [toast, setToast] = useState(null);

  const loadAttendance = useCallback(async () => {
    setLoading(true);
    try {
      const params = { month };
      if (search.trim()) params.search = search.trim();
      if (type) params.type = type;
      if (status) params.status = status;
      const res = await adminApi.getAttendance(params);
      setData(res.data);
    } catch (err) {
      setToast({
        type: 'error',
        message: err.response?.data?.error || 'Failed to load attendance records.',
      });
    } finally {
      setLoading(false);
    }
  }, [month, search, type, status]);

  useEffect(() => {
    const timer = setTimeout(loadAttendance, 250);
    return () => clearTimeout(timer);
  }, [loadAttendance]);

  const handleReset = () => {
    setSearch('');
    setMonth(getCurrentMonthInput());
    setType('');
    setStatus('');
  };

  const below75Count = (data.usersSummary || []).filter((u) => u.belowThreshold).length;

  return (
    <AdminLayout
      title="Attendance & Leave Management"
      subtitle={`Showing records for ${data.period || month} • ${data.workingDays} Mon–Fri working days`}
    >
      {/* Filters */}
      <div className="card mb-5 p-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-5">
          <div className="relative xl:col-span-2">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by user name or email..."
              className="input-field pl-10"
            />
          </div>

          <div className="relative">
            <Calendar className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="month"
              value={month}
              onChange={(e) => setMonth(e.target.value)}
              className="input-field pl-10"
            />
          </div>

          <select value={type} onChange={(e) => setType(e.target.value)} className="input-field">
            <option value="">All Types</option>
            <option value="PRESENT">PRESENT</option>
            <option value="LEAVE">LEAVE</option>
          </select>

          <div className="flex gap-2">
            <select
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              className="input-field flex-1"
            >
              <option value="">All Statuses</option>
              <option value="APPROVED">APPROVED</option>
              <option value="PENDING">PENDING</option>
              <option value="REJECTED">REJECTED</option>
            </select>
            <button onClick={handleReset} className="btn-secondary px-3" title="Reset filters">
              <RotateCcw className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Warning banner */}
      {below75Count > 0 && (
        <div className="mb-5 flex items-center gap-3 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          <AlertTriangle className="h-5 w-5 shrink-0 text-rose-600" />
          <p>
            <strong>{below75Count}</strong> {below75Count === 1 ? 'user is' : 'users are'} currently
            below the <strong>75%</strong> attendance requirement for {data.period}. Rows are
            highlighted below.
          </p>
        </div>
      )}

      {/* Attendance Table */}
      <div className="card overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
          <p className="text-sm font-semibold text-slate-800">
            Attendance Records{' '}
            <span className="ml-1 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-600">
              {data.records.length}
            </span>
          </p>
          <p className="text-xs text-slate-500">
            Percentage uses approved PRESENT records on Mon–Fri only
          </p>
        </div>

        <div className="overflow-x-auto">
          {loading ? (
            <div className="p-12 text-center text-sm text-slate-500">Loading attendance records...</div>
          ) : data.records.length === 0 ? (
            <div className="p-12 text-center text-sm text-slate-500">
              No attendance records match your current search or filter criteria.
            </div>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">User Name</th>
                  <th className="px-5 py-3.5">Email</th>
                  <th className="px-5 py-3.5">Attendance Date</th>
                  <th className="px-5 py-3.5">Type</th>
                  <th className="px-5 py-3.5">Status</th>
                  <th className="px-5 py-3.5">Attendance %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.records.map((rec) => (
                  <tr
                    key={rec.id}
                    className={`transition ${
                      rec.belowThreshold
                        ? 'bg-rose-50/40 hover:bg-rose-50/70'
                        : 'hover:bg-slate-50/70'
                    }`}
                  >
                    <td className="whitespace-nowrap px-5 py-3.5">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-slate-900">{rec.userName}</span>
                        {rec.belowThreshold && (
                          <AlertTriangle
                            className="h-4 w-4 text-rose-500"
                            title="Below 75% attendance warning"
                          />
                        )}
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 text-slate-600">{rec.email}</td>
                    <td className="whitespace-nowrap px-5 py-3.5 tabular-nums text-slate-700">
                      {rec.attendanceDate}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5">
                      <TypeBadge value={rec.type} />
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5">
                      <StatusBadge value={rec.status} />
                    </td>
                    <td className="px-5 py-3.5">
                      <AttendancePercentCell
                        percentage={rec.attendancePercentage}
                        belowThreshold={rec.belowThreshold}
                        approvedPresentDays={rec.approvedPresentDays}
                        workingDays={rec.workingDays}
                      />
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
