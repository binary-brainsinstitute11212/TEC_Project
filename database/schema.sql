-- Shared MySQL Database Schema
-- Matches origin/sheik (cf7d530) tables plus users.status:
--   users:      id, name, email, password, role (Admin / User), status (ACTIVE / INACTIVE)
--   attendance: id, user_id, attendance_date, type (Present / Leave), status (Pending / Approved / Rejected)

CREATE DATABASE IF NOT EXISTS smartattend
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE smartattend;

CREATE TABLE IF NOT EXISTS users (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  email VARCHAR(190) NOT NULL UNIQUE,
  password VARCHAR(255) NOT NULL,
  role ENUM('Admin', 'User') NOT NULL DEFAULT 'User',
  status ENUM('ACTIVE', 'INACTIVE') NOT NULL DEFAULT 'ACTIVE',
  INDEX idx_users_role (role),
  INDEX idx_users_name (name)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS attendance (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id BIGINT NOT NULL,
  attendance_date DATE NOT NULL,
  type ENUM('Present', 'Leave') NOT NULL,
  status ENUM('Pending', 'Approved', 'Rejected') NOT NULL DEFAULT 'Pending',
  CONSTRAINT fk_attendance_user
    FOREIGN KEY (user_id) REFERENCES users(id)
    ON DELETE CASCADE,
  UNIQUE KEY uq_user_attendance_date (user_id, attendance_date),
  INDEX idx_attendance_date (attendance_date),
  INDEX idx_attendance_status (status),
  INDEX idx_attendance_type (type)
) ENGINE=InnoDB;
