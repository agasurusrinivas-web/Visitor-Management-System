/*    VMS - Shared App Utilities */

// Base wrapper for API calls to Flask backend
const API = {
  BASE: '',

  async req(method, path, body = null) {
    console.log("API Call: " + method + " -> " + path); // debug api path
    const opts = {
      method: method,
      credentials: 'include',
      headers: { 
        'Content-Type': 'application/json' 
      }
    };
    
    if (body) {
      opts.body = JSON.stringify(body);
    }
    
    try {
      const res = await fetch(this.BASE + path, opts);
      const data = await res.json();
      
      if (!res.ok) {
        console.warn("API response status is not OK:", data);
        throw { status: res.status, ...data };
      }
      return data;
    } catch (err) {
      console.error("Fetch request failed for path " + path + ":", err);
      throw err;
    }
  },

  get(path) { return API.req('GET', path); },
  post(path, body) { return API.req('POST', path, body); },
  put(path, body) { return API.req('PUT', path, body); },
  delete(path) { return API.req('DELETE', path); }
};

// AUTHENTICATION STATE & HELPER METHODS
const Auth = {
  user: null,

  // Check if user has active session on page init
  async init() {
    console.log("Checking active login status...");
    try {
      const data = await API.get('/api/auth/me');
      if (!data.authenticated) { 
        console.log("User not logged in, redirecting to login page");
        window.location.href = '/'; 
        return false; 
      }
      this.user = data.user;
      console.log("Session verified: User is " + this.user.username);
      return true;
    } catch (error) { 
      console.log("Authentication check error, going back to index");
      window.location.href = '/'; 
      return false; 
    }
  },

  async logout() {
    console.log("Logging out user...");
    await API.post('/api/auth/logout');
    window.location.href = '/';
  },

  hasRole(...roles) { 
    // Map custom sub-roles to standard 'employee' group permission
    const effectiveRole = (this.user?.role !== 'admin' && this.user?.role !== 'security') ? 'employee' : this.user?.role;
    return roles.includes(effectiveRole) || roles.includes(this.user?.role); 
  },
  isAdmin() { return this.user?.role === 'admin'; },
  isSecurity() { return this.user?.role === 'security'; },
  isEmployee() { return this.user?.role !== 'admin' && this.user?.role !== 'security'; }
};

// TOAST NOTIFICATIONS HELPER
function toast(type, title, msg, duration = 3500) {
  let container = document.getElementById('toastContainer');
  if (!container) {
    // build container element if missing
    container = document.createElement('div');
    container.id = 'toastContainer';
    document.body.appendChild(container);
  }
  
  const icons = { 
    success: 'fa-circle-check', 
    error: 'fa-circle-xmark', 
    warning: 'fa-triangle-exclamation', 
    info: 'fa-circle-info' 
  };
  
  const iconClass = icons[type] || icons.info;
  const t = document.createElement('div');
  t.className = 'toast ' + type;
  
  // construct html body for toast block
  let innerHtml = '<i class="fa-solid ' + iconClass + '"></i>';
  innerHtml += '<div class="toast-body">';
  innerHtml += '  <div class="title">' + title + '</div>';
  if (msg) {
    innerHtml += '  <div class="msg">' + msg + '</div>';
  }
  innerHtml += '</div>';
  t.innerHTML = innerHtml;
  
  container.appendChild(t);
  
  // fade out toast smoothly
  setTimeout(() => { 
    t.style.opacity = '0'; 
    t.style.transform = 'translateX(30px)'; 
    t.style.transition = 'all 0.3s ease'; 
    
    setTimeout(() => {
      t.remove();
    }, 300); 
  }, duration);
}

// MODAL
function openModal(id) { document.getElementById(id)?.classList.add('show'); }
function closeModal(id) { document.getElementById(id)?.classList.remove('show'); }
function closeAllModals() { document.querySelectorAll('.modal-overlay.show').forEach(m => m.classList.remove('show')); }

// Click outside to close
document.addEventListener('click', (e) => {
  if (e.target.classList.contains('modal-overlay')) closeAllModals();
});

// SIDEBAR
function renderHeaderBrand() {
  const header = document.querySelector('.top-header');
  if (!header) return;

  let brand = document.getElementById('headerBrandBar');
  if (!brand) {
    brand = document.createElement('div');
    brand.id = 'headerBrandBar';
    brand.className = 'header-brand-bar';
    const title = header.querySelector('.header-title');
    if (title) title.insertAdjacentElement('beforebegin', brand);
    else header.insertAdjacentElement('afterbegin', brand);
  }

  const user = Auth.user;
  const fullName = user?.full_name || 'System Administrator';
  const role = user?.role || 'admin';
  const initials = getInitials(fullName);

  brand.innerHTML = `
    <div class="brand-block">
      <div class="brand-text">
        <div class="brand-title">Visitor Management System</div>
      </div>
    </div>
    <div class="header-user-pill">
      <div class="avatar">${initials}</div>
      <div class="user-meta">
        <div class="user-name">${fullName}</div>
        <div class="user-role">${role}</div>
      </div>
      <button class="logout-chip" onclick="Auth.logout()"><i class="fa-solid fa-right-from-bracket"></i> Sign Out</button>
    </div>
  `;
}

function renderPageSubnav(activeItem) {
  const header = document.querySelector('.top-header');
  if (!header) return;

  let nav = document.getElementById('pageSubnav');
  if (!nav) {
    nav = document.createElement('div');
    nav.id = 'pageSubnav';
    nav.className = 'page-subnav';
    const title = header.querySelector('.header-title');
    if (title) title.insertAdjacentElement('afterend', nav);
    else header.insertAdjacentElement('afterbegin', nav);
  }

  const user = Auth.user;
  const items = [
    { page: 'dashboard', href: 'dashboard.html', label: 'Dashboard' },
    { page: 'checkin', href: 'checkin.html', label: 'Check In / Out', role: 'admin,security' },
    { page: 'active', href: 'active-visitors.html', label: 'Active Visitors', role: 'admin,security' },
    { page: 'visitors', href: 'visitors.html', label: 'Visitors', role: 'admin,security,employee' },
    { page: 'appointments', href: 'appointments.html', label: 'Appointments' },
    { page: 'users', href: 'users.html', label: 'Employees', role: 'admin' },
    { page: 'blacklist', href: 'blacklist.html', label: 'Blacklist', role: 'admin,security' },
    { page: 'reports', href: 'reports.html', label: 'Reports', role: 'admin' },
    { page: 'logs', href: 'visit-logs.html', label: 'Visit Logs', role: 'admin' }
  ];

  const visibleItems = items.filter(item => {
    if (item.page === activeItem) return false;
    if (!item.role) return true;
    const roles = item.role.split(',');
    return roles.includes(user?.role);
  });

  nav.innerHTML = visibleItems.map(item => `
    <a class="subnav-link" href="${item.href}">${item.label}</a>
  `).join('');
}

function initSidebar(activeItem) {
  const user = Auth.user;
  if (!user) return;

  const sidebarUserName = document.getElementById('sidebarUserName');
  const sidebarUserRole = document.getElementById('sidebarUserRole');
  const sidebarAvatar = document.getElementById('sidebarAvatar');

  if (sidebarUserName && sidebarUserRole && sidebarAvatar) {
    const initials = user.full_name.split(' ').map(n => n[0]).join('').slice(0, 2).toUpperCase();
    sidebarUserName.textContent = user.full_name;
    sidebarUserRole.textContent = user.role;
    sidebarAvatar.textContent = initials;
  }

  document.querySelectorAll('.nav-item').forEach(item => {
    item.classList.remove('active');
    if (item.dataset.page === activeItem) item.classList.add('active');
  });

  if (!Auth.hasRole('admin')) {
    document.querySelectorAll('[data-role]').forEach(el => {
      const roles = el.dataset.role.split(',');
      if (!roles.includes(user.role)) el.style.display = 'none';
    });
  }

  renderHeaderBrand();
  renderPageSubnav(activeItem);
  loadNotificationCount();
}

async function loadNotificationCount() {
  try {
    const data = await API.get('/api/notifications');
    const count = data.unread_count;
    document.querySelectorAll('.notif-badge').forEach(el => {
      el.textContent = count;
      el.style.display = count > 0 ? 'inline' : 'none';
    });
  } catch {}
}

// FORMAT HELPERS
function formatDate(dt) {
  if (!dt) return '–';
  return new Date(dt).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
}

function formatDateTime(dt) {
  if (!dt) return '–';
  return new Date(dt).toLocaleString('en-IN', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
}

function formatTime(dt) {
  if (!dt) return '–';
  return new Date(dt).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
}

function formatDuration(mins) {
  if (!mins || mins < 0) return '–';
  if (mins < 60) return `${Math.round(mins)}m`;
  return `${Math.floor(mins / 60)}h ${Math.round(mins % 60)}m`;
}

// Get initials from user's full name (for avatar)
function getInitials(name) {
  if (!name) return '?';
  
  // split by spaces to extract letters
  const parts = name.trim().split(' ');
  let initials = '';
  for (let i = 0; i < parts.length; i++) {
    if (parts[i].length > 0) {
      initials += parts[i][0];
    }
  }
  
  // keep max 2 characters
  return initials.slice(0, 2).toUpperCase();
}

function avatarColor(name) {
  const colors = ['#2563eb','#7c3aed','#059669','#d97706','#dc2626','#0891b2','#db2777'];
  let hash = 0;
  for (const c of (name || '')) hash = c.charCodeAt(0) + ((hash << 5) - hash);
  return colors[Math.abs(hash) % colors.length];
}

// Helper to display styled HTML badge for status values
function statusBadge(status) {
  const map = {
    checked_in: ['success', 'In Premises'],
    checked_out: ['secondary', 'Checked Out'],
    overstay: ['danger', 'Overstay'],
    pending: ['warning', 'Pending'],
    approved: ['success', 'Approved'],
    rejected: ['danger', 'Rejected'],
    cancelled: ['secondary', 'Cancelled'],
  };
  
  let match = map[status];
  if (!match) {
    match = ['secondary', status];
  }
  
  const cls = match[0];
  const label = match[1];
  
  // Return standard html badge template string
  return '<span class="badge badge-' + cls + '">' + label + '</span>';
}

function categoryBadge(name, color) {
  if (!name) return '–';
  const bg = color || '#3498db';
  const text = lightenColor(bg);
  return `<span class="badge" style="background:${bg}22;color:${bg};border:1px solid ${bg}44">${name}</span>`;
}

function lightenColor(hex) { return hex; }

// PAGINATION
function renderPagination(container, total, page, perPage, onPage) {
  const totalPages = Math.ceil(total / perPage);
  if (totalPages <= 1) { container.innerHTML = ''; return; }
  
  container.innerHTML = '';
  
  const prevBtn = document.createElement('button');
  prevBtn.className = 'page-btn';
  prevBtn.innerHTML = '<i class="fa-solid fa-chevron-left"></i>';
  if (page <= 1) {
    prevBtn.disabled = true;
  } else {
    prevBtn.addEventListener('click', () => onPage(page - 1));
  }
  container.appendChild(prevBtn);
  
  for (let i = Math.max(1, page - 2); i <= Math.min(totalPages, page + 2); i++) {
    const btn = document.createElement('button');
    btn.className = `page-btn ${i === page ? 'active' : ''}`;
    btn.textContent = i;
    const targetPage = i;
    btn.addEventListener('click', () => onPage(targetPage));
    container.appendChild(btn);
  }
  
  const nextBtn = document.createElement('button');
  nextBtn.className = 'page-btn';
  nextBtn.innerHTML = '<i class="fa-solid fa-chevron-right"></i>';
  if (page >= totalPages) {
    nextBtn.disabled = true;
  } else {
    nextBtn.addEventListener('click', () => onPage(page + 1));
  }
  container.appendChild(nextBtn);
}

// CONFIRM DIALOG
function confirm(message, onConfirm, title = 'Confirm Action') {
  document.getElementById('confirmTitle').textContent = title;
  document.getElementById('confirmMessage').textContent = message;
  document.getElementById('confirmOk').onclick = () => { closeModal('confirmModal'); onConfirm(); };
  openModal('confirmModal');
}

// TAB SWITCHER
function initTabs(tabsSelector, panelsSelector) {
  document.querySelectorAll(tabsSelector).forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll(tabsSelector).forEach(b => b.classList.remove('active'));
      document.querySelectorAll(panelsSelector).forEach(p => p.classList.remove('active'));
      btn.classList.add('active');
      document.getElementById(btn.dataset.tab)?.classList.add('active');
    });
  });
}
