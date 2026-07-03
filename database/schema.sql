-- Visitor Management System Database Schema
-- SQLite Database

PRAGMA foreign_keys = ON;

-- Users / Staff Table
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    phone TEXT,
    department TEXT,
    role TEXT CHECK(role IN ('admin', 'employee', 'security', 'manager', 'developer', 'hr', 'professor', 'staff', 'librarian', 'hod', 'receptionist')) DEFAULT 'employee',
    is_active INTEGER DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Visitor Categories
CREATE TABLE IF NOT EXISTS visitor_categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    description TEXT,
    color TEXT DEFAULT '#3498db',
    badge_prefix TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Visitors Table
CREATE TABLE IF NOT EXISTS visitors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT,
    phone TEXT NOT NULL,
    company TEXT,
    id_type TEXT CHECK(id_type IN ('Aadhar', 'PAN', 'Passport', 'Driving License', 'Other')),
    id_number TEXT,
    photo_path TEXT,
    category_id INTEGER REFERENCES visitor_categories(id),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Visit Requests / Appointments
CREATE TABLE IF NOT EXISTS visit_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    visitor_id INTEGER REFERENCES visitors(id),
    host_user_id INTEGER REFERENCES users(id),
    purpose TEXT NOT NULL,
    expected_date DATE NOT NULL,
    expected_time TIME,
    expected_duration INTEGER DEFAULT 60, -- minutes
    visitor_count INTEGER DEFAULT 1,
    pre_approved INTEGER DEFAULT 0,
    status TEXT CHECK(status IN ('pending', 'approved', 'rejected', 'cancelled')) DEFAULT 'pending',
    approved_by INTEGER REFERENCES users(id),
    approval_note TEXT,
    approved_at DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Visit Logs (actual check-in/check-out)
CREATE TABLE IF NOT EXISTS visit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    visit_request_id INTEGER REFERENCES visit_requests(id),
    visitor_id INTEGER REFERENCES visitors(id),
    host_user_id INTEGER REFERENCES users(id),
    badge_number TEXT UNIQUE,
    check_in_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    check_out_time DATETIME,
    check_in_by INTEGER REFERENCES users(id),
    check_out_by INTEGER REFERENCES users(id),
    vehicle_number TEXT,
    items_carried TEXT,
    temperature REAL,
    status TEXT CHECK(status IN ('checked_in', 'checked_out', 'overstay')) DEFAULT 'checked_in',
    notes TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Departments
CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    floor TEXT,
    head_user_id INTEGER REFERENCES users(id),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Notifications
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id),
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    type TEXT CHECK(type IN ('info', 'warning', 'success', 'danger')) DEFAULT 'info',
    is_read INTEGER DEFAULT 0,
    related_visit_id INTEGER REFERENCES visit_logs(id),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Blacklist
CREATE TABLE IF NOT EXISTS blacklist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    visitor_id INTEGER REFERENCES visitors(id),
    reason TEXT NOT NULL,
    added_by INTEGER REFERENCES users(id),
    is_active INTEGER DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Audit Logs
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id),
    action TEXT NOT NULL,
    table_name TEXT,
    record_id INTEGER,
    old_values TEXT,
    new_values TEXT,
    ip_address TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Default visitor categories
INSERT OR IGNORE INTO visitor_categories (name, description, color, badge_prefix) VALUES
('Client', 'Business clients and customers', '#2ecc71', 'CL'),
('Vendor', 'Suppliers and vendors', '#e67e22', 'VN'),
('Interview Candidate', 'Job applicants', '#3498db', 'IC'),
('Employee Guest', 'Personal guests of employees', '#9b59b6', 'EG'),
('Delivery Personnel', 'Package and courier delivery', '#1abc9c', 'DP'),
('Service Provider', 'Maintenance and service staff', '#e74c3c', 'SP'),
('Government Official', 'Government representatives', '#c0392b', 'GO'),
('Other', 'Miscellaneous visitors', '#7f8c8d', 'OT');

-- Default departments
INSERT OR IGNORE INTO departments (name, floor) VALUES
('Administration', '1st Floor'),
('HR', '2nd Floor'),
('IT', '3rd Floor'),
('Finance', '4th Floor'),
('Security', 'Ground Floor');

-- Default users for VMS system
-- Admin (username: admin@gmail.com, password: admin@gmail.com)
-- Security (username: security@gmail.com, password: security123)
-- Employee (username: employee@gmail.com, password: employ123)
INSERT OR IGNORE INTO users (username, password_hash, full_name, email, phone, department, role) VALUES
('admin@gmail.com', 'pbkdf2:sha256:260000$08272588a3cb8948267146305cde784e$6bc8b5901a9c0f83f6e6b12c71ecf7f928cc564104c5b2599f226f8e9e5c0e72', 'Admin User', 'admin@gmail.com', '9876543210', 'Administration', 'admin'),
('security@gmail.com', 'pbkdf2:sha256:260000$a294fe3d834fb8e9b641073556eb8283$ea4a6777c48c083442e5c0c34a0b5a64c297eb0ca5aa281a3bd87b7061836d7c', 'Security Guard', 'security@gmail.com', '9123456780', 'Security', 'security'),
('employee@gmail.com', 'pbkdf2:sha256:260000$96f9edc4ce10c1466a3b92a8a22582a5$62a16235c2e2a7a0675ad57550fb40f809616810cadbc3b255b139f7e55658d5', 'CS Staff', 'employee@gmail.com', '9123456781', 'IT', 'employee');
