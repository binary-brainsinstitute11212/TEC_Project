import { useEffect, useState, useCallback } from 'react';
import { Check, X, RefreshCw, Inbox } from 'lucide-react';
import AdminLayout from '../components/AdminLayout';
import { StatusBadge, TypeBadge } from '../components/StatusBadge';
import Toast from '../components/Toast';
import { adminApi } from '../api/axios';

const TABS = [
  { key: '', label: 'All Pending' },
  { key: 'PRESENT', label: 'Present Requests' },
  { key: 'LEAVE', label: 'Leave Requests' },
];

export default function PendingRequestsPage() {
  const [activeTab, setActiveTab] = useState('');
  const [requests, setRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState(null);
  const [toast, setToast] = useState(null);

  const loadPending = useCallback(async () => {
    setLoading(true);
    try {
      const params = activeTab ? { type: activeTab } : {};
      const res = await adminApi.getPending(params);
      setRequests(res.data.requests || []);
    } catch (err) {
      setToast({
        type: 'error',
        message: err.response?.data?.error || 'Failed to load pending requests.',
      });
    } finally {
      setLoading(false);
    }
  }, [activeTab]);

  useEffect(() => {
    loadPending();
  }, [loadPending]);

  const handleDecision = async (req, decision) => {
    setBusyId(req.id);
    try {
      const res =
        decision === 'approve'
          ? await adminApi.approveAttendance(req.id)
          : await adminApi.rejectAttendance(req.id);

      setToast({ type: 'success', message: res.data.message });
      setRequests((prev) => prev.filter((item) => item.id !== req.id));
    } catch (err) {
      setToast({
        type: 'error',
        message: err.response?.data?.error || 'Action failed. Refreshing queue...',
      });
      await loadPending();
    } finally {
      setBusyId(null);
    }
  };

  return (
    <AdminLayout
      title="Admin Approval Management"
      subtitle="Approve or reject PENDING attendance and leave requests"
      pendingCount={activeTab === '' ? requests.length : undefined}
      headerAction={
        <button onClick={loadPending} disabled={loading} className="btn-secondary">
          <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      }
    >
      {/* Filter Tabs */}
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-xl border border-slate-200 bg-white p-1 shadow-sm">
          {TABS.map((tab) => (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              className={`rounded-lg px-4 py-2 text-sm font-semibold transition ${
                activeTab === tab.key
                  ? 'bg-brand-600 text-white shadow-sm'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <p className="text-sm font-medium text-slate-500">
          {requests.length} pending {requests.length === 1 ? 'request' : 'requests'}
        </p>
      </div>

      {/* Pending Table */}
      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          {loading ? (
            <div className="p-12 text-center text-sm text-slate-500">Loading pending requests...</div>
          ) : requests.length === 0 ? (
            <div className="p-14 text-center">
              <Inbox className="mx-auto h-10 w-10 text-slate-300" />
              <p className="mt-3 text-sm font-semibold text-slate-800">No pending requests found</p>
              <p className="mt-1 text-xs text-slate-500">
                All submitted {activeTab ? activeTab.toLowerCase() : ''} requests have been processed.
              </p>
            </div>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">User ID</th>
                  <th className="px-5 py-3.5">User Name</th>
                  <th className="px-5 py-3.5">Email</th>
                  <th className="px-5 py-3.5">Attendance Date</th>
                  <th className="px-5 py-3.5">Request Type</th>
                  <th className="px-5 py-3.5">Request Status</th>
                  <th className="px-5 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {requests.map((req) => (
                  <tr key={req.id} className="transition hover:bg-slate-50/70">
                    <td className="whitespace-nowrap px-5 py-4 font-mono text-xs font-semibold text-slate-600">
                      #{req.userId}
                    </td>
                    <td className="whitespace-nowrap px-5 py-4 font-semibold text-slate-900">
                      {req.userName}
                    </td>
                    <td className="whitespace-nowrap px-5 py-4 text-slate-600">{req.email}</td>
                    <td className="whitespace-nowrap px-5 py-4 tabular-nums text-slate-700">
                      {req.attendanceDate}
                    </td>
                    <td className="whitespace-nowrap px-5 py-4">
                      <TypeBadge value={req.type} />
                    </td>
                    <td className="whitespace-nowrap px-5 py-4">
                      <StatusBadge value={req.status} />
                    </td>
                    <td className="whitespace-nowrap px-5 py-4">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          onClick={() => handleDecision(req, 'approve')}
                          disabled={busyId === req.id}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:opacity-50"
                        >
                          <Check className="h-3.5 w-3.5" />
                          Accept
                        </button>
                        <button
                          onClick={() => handleDecision(req, 'reject')}
                          disabled={busyId === req.id}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-rose-700 disabled:opacity-50"
                        >
                          <X className="h-3.5 w-3.5" />
                          Reject
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      <p className="mt-4 text-xs text-slate-500">
        Note: Approved <strong>LEAVE</strong> requests are displayed as <strong>LEAVE</strong> on the
        user dashboard and do not count toward the 75% attendance percentage. Rejected requests
        display as <strong>REJECTED</strong>.
      </p>

      <Toast toast={toast} onClose={() => setToast(null)} />
    </AdminLayout>
  );
}
