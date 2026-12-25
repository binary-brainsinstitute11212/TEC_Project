import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import AllAttendancePage from './pages/AllAttendancePage';
import PendingRequestsPage from './pages/PendingRequestsPage';
import MonthlyReportsPage from './pages/MonthlyReportsPage';

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/attendance" element={<AllAttendancePage />} />
        <Route path="/approvals" element={<PendingRequestsPage />} />
        <Route path="/reports" element={<MonthlyReportsPage />} />
        <Route path="/" element={<Navigate to="/attendance" replace />} />
        <Route path="*" element={<Navigate to="/attendance" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
