# Visitor Management System (VMS)

**Built by:** Srinivas  
**College:** Engineering College — Computer Science  
**Internship Project** — July 2026

---

## What is this?

A web app that replaces the paper register at a building's entrance. Security guards can check visitors in/out, employees can pre-approve appointments, and admins get a dashboard with visit stats and reports.

I built this during my internship after seeing how our college still uses a handwritten logbook for visitors. The idea was simple — make a digital version that's actually faster than writing on paper.

## Why Flask?

I went with Flask because it's the lightest Python web framework I could find. I didn't need a full Django-level ORM or admin panel — just a simple API server that talks to a SQLite database. Flask also made it easy to serve the frontend HTML directly without needing a separate web server.

SQLite was the obvious choice for the database — zero setup, runs on any machine, and the file just lives in the project folder. For a system used by one building's front desk, it's more than enough.

## Features

- **Role-based access** — admins, security guards, and employees each see different things
- **Check-in / Check-out flow** — security scans visitors in, hosts approve via their dashboard
- **Appointment pre-approval** — employees can schedule visitors ahead of time
- **QR badge generation** — approved visitors get a QR pass with their details
- **Live dashboard** — real-time stats, weekly trends chart, category breakdown
- **Blacklist management** — block problematic visitors from entering again
- **Overstay alerts** — flag visitors who've been inside too long
- **Visit reports** — filter by date range, export data
- **Notification system** — hosts get pinged when a visitor arrives for them
- **Audit logging** — every action is recorded (who did what, when)

## Tech Stack

| Layer | Tech | Why |
|-------|------|-----|
| Frontend | HTML, CSS, vanilla JS | No build tools needed — just open in a browser |
| Backend | Python + Flask | Lightweight, easy REST APIs |
| Database | SQLite | Zero config, single file |
| Charts | Chart.js | Simple pie/line charts for the dashboard |

## Project Structure

```
backend/
├── app.py              ← entry point, registers all routes
├── config.py           ← paths, secrets, logging setup
├── db.py               ← database connection + migrations
├── helpers.py          ← passwords, badges, input validation
├── middleware.py        ← auth decorators, audit logging
├── routes/
│   ├── auth.py         ← login / logout / session check
│   ├── dashboard.py    ← dashboard stats API
│   ├── visitors.py     ← visitor CRUD
│   ├── appointments.py ← appointment booking + approve/reject
│   ├── checkin.py      ← check-in/out flow
│   ├── users.py        ← employee management
│   ├── blacklist.py    ← ban/unban visitors
│   ├── notifications.py
│   ├── reports.py      ← visit reports + overstay alerts
│   └── misc.py         ← categories, departments, visit logs
├── requirements.txt
database/
├── schema.sql          ← table definitions + seed data
frontend/
├── index.html          ← login page
├── css/
│   ├── style.css       ← main styles
│   └── login.css       ← login page styles
├── js/
│   └── app.js          ← shared utilities (API, auth, toast, modals)
├── pages/
│   ├── dashboard.html
│   ├── checkin.html
│   ├── visitors.html
│   ├── appointments.html
│   ├── active-visitors.html
│   ├── users.html
│   ├── blacklist.html
│   ├── reports.html
│   └── visit-logs.html
```

## How to Run

**Requirements:** Python 3.8+ installed

### Quick start (Windows)
```
start.bat
```

### Quick start (Linux/Mac)
```bash
chmod +x start.sh
./start.sh
```

### Manual setup
```bash
cd backend
pip install flask flask-cors
python app.py
```

Then open **http://localhost:5000** in your browser.

## Default Accounts

| Role | Username | Password |
|------|----------|----------|
| Admin | admin@gmail.com | admin@gmail.com |
| Security | security@gmail.com | security123 |
| Employee | employee@gmail.com | employ123 |

## Problems I Ran Into

1. **CORS issues** — The frontend and Flask kept blocking each other's requests. Had to add `flask-cors` and set `credentials: 'include'` on every fetch call.

2. **Session not persisting** — Turns out Flask sessions need `supports_credentials=True` in CORS config AND the frontend needs to send cookies. Took me a while to figure out both sides.

3. **Role-based dashboard** — The dashboard had to show different stats depending on whether you're admin, security, or a regular employee. I ended up splitting the query logic with an `is_restricted` flag instead of writing 3 separate endpoints.

4. **Check-in approval flow** — The tricky part was handling two scenarios: visitors with pre-approved appointments (direct check-in) vs walk-ins who need host approval first. I solved this by creating a pending visit request and polling its status.

5. **Database schema design** — Figuring out the relationship between `visit_requests` (appointments) and `visit_logs` (actual check-ins) took a few tries. They're separate because not every visit comes from an appointment.

## Future Improvements

- [ ] Email/SMS notifications when a visitor arrives
- [ ] Webcam photo capture at check-in
- [ ] Export reports to Excel/PDF
- [ ] Dark mode toggle
- [ ] Multi-building support
- [ ] Visitor self-check-in kiosk mode
