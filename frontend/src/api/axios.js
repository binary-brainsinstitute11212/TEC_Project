import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api';

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
});

// Automatically attach Part 1's shared JWT token when present
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('smartattend_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export const adminApi = {
  // Module 5: Admin Approval Management
  getPending: (params) => api.get('/admin/pending', { params }),
  approveAttendance: (id) => api.put(`/admin/attendance/${id}/approve`),
  rejectAttendance: (id) => api.put(`/admin/attendance/${id}/reject`),

  // Attendance & Leave Management
  getAttendance: (params) => api.get('/admin/attendance', { params }),

  // Module 6: Reports & CSV Download
  downloadReport: (params) =>
    api.get('/admin/attendance/download', {
      params,
      responseType: 'blob',
    }),
};

export default api;
