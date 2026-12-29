// Shared helpers used by every page after login

// Call the Flask backend and return its JSON answer
async function api(path, method = 'GET', body) {
  const options = { method };
  if (body !== undefined) {
    options.headers = { 'Content-Type': 'application/json' };
    options.body = JSON.stringify(body);
  }
  const res = await fetch('/api' + path, options);
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && path !== '/login') window.location.href = '/login.html';
  if (!res.ok) {
    const error = new Error(data.error || 'Something went wrong.');
    error.data = data;
    throw error;
  }
  return data;
}

// Show text safely, so code like <div> appears as text and cannot run
function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

const USER_LINKS = [['dashboard', 'Dashboard'], ['home', 'New Interview'], ['history', 'History'],
  ['resources', 'Resources'], ['feedback', 'Feedback'], ['profile', 'Profile']];
const ADMIN_LINKS = [['admin_dashboard', 'Dashboard'], ['admin_users', 'Users'], ['admin_interviews', 'Interviews'],
  ['admin_resources', 'Resources'], ['admin_feedback', 'Feedback'], ['admin_logs', 'System Logs']];

// Build the top menu and return the logged-in user
async function loadPage() {
  const user = await api('/me');
  const current = window.location.pathname.split('/').pop().replace('.html', '');
  const isAdminPage = current.startsWith('admin_');
  const links = [...(isAdminPage ? ADMIN_LINKS : USER_LINKS)];
  if (user.role === 'admin') links.push(isAdminPage ? ['dashboard', 'User Side'] : ['admin_dashboard', 'Admin Panel']);
  const nav = document.getElementById('nav');
  nav.className = 'nav';
  nav.innerHTML = `
    <a class="nav-logo" href="/${isAdminPage ? 'admin_dashboard' : 'dashboard'}.html">Interviewy</a>
    <button class="nav-toggle" type="button" aria-expanded="false">Menu</button>
    <nav class="nav-links">
      ${links.map(([page, label]) => `<a href="/${page}.html"${page === current ? ' class="active"' : ''}>${label}</a>`).join('')}
      <button type="button" id="logoutBtn">Logout</button>
    </nav>`;
  const toggle = nav.querySelector('.nav-toggle');
  toggle.onclick = () => toggle.setAttribute('aria-expanded', nav.querySelector('.nav-links').classList.toggle('open'));
  document.getElementById('logoutBtn').onclick = async () => {
    await api('/logout', 'POST');
    window.location.href = '/login.html';
  };
  return user;
}

// "Try Demo" buttons: start as a guest, without registering
async function tryDemo(button) {
  button.disabled = true;
  try {
    await api('/guest', 'POST');
    window.location.href = '/dashboard.html';
  } catch (err) {
    button.disabled = false;
    alert(err.message);
  }
}

function showMessage(text, isError = false) {
  const box = document.getElementById('message');
  box.textContent = text;
  box.className = 'message' + (isError ? ' error' : '');
  box.hidden = false;
  box.scrollIntoView({ block: 'nearest' });
}

// Run an action and show its success or error message
async function run(action) {
  try {
    const data = await action();
    if (data && data.message) showMessage(data.message);
    return true;
  } catch (err) {
    showMessage(err.message, true);
    return false;
  }
}

function titleCase(text) {
  return String(text || '').replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
}

function badge(text) {
  const style = { active: 'good', approved: 'good', completed: 'good', blocked: 'bad', rejected: 'bad', cheated: 'bad', pending: 'wait', in_progress: 'wait' }[text] || '';
  return `<span class="badge ${style}">${esc(titleCase(text))}</span>`;
}

function stars(rating) {
  return `<span role="img" aria-label="${rating} out of 5 stars">${'★'.repeat(rating)}${'☆'.repeat(5 - rating)}</span>`;
}

// Horizontal bars with the value written beside each one
function bars(rows, unit, max) {
  if (!rows.length) return '<p class="empty">No data yet.</p>';
  const top = max || Math.max(...rows.map(r => r.value), 1);
  return rows.map(r => `<div class="bar-row" title="${esc(titleCase(r.label))}: ${r.value}${unit}">
      <span class="bar-label">${esc(titleCase(r.label))}</span>
      <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, (r.value || 0) / top * 100)}%"></div></div>
      <span>${r.value ?? 0}${unit}</span></div>`).join('');
}

function statCards(items) {
  return items.map(([label, value]) => `<div class="card"><div class="stat-label">${label}</div><div class="stat-value">${esc(value)}</div></div>`).join('');
}

// Wait until the user stops typing before searching
function whenTypingStops(action) {
  let timer;
  return () => { clearTimeout(timer); timer = setTimeout(action, 300); };
}

// Table of the user's own interviews (dashboard and history)
function interviewTable(rows) {
  return `<div class="table-box"><table class="data-table">
    <tr><th>Date</th><th>Major</th><th>Difficulty</th><th>Score</th><th>Level</th><th>Status</th><th></th></tr>
    ${rows.map(i => {
      const open = i.status === 'in_progress';
      return `<tr><td>${esc(i.datetime)}</td><td>${esc(titleCase(i.major))}</td><td>${esc(titleCase(i.difficulty))}</td>
        <td>${open ? '-' : `${i.score} / ${i.total_questions}`}</td><td>${open ? '-' : esc(i.performance_level)}</td><td>${badge(i.status)}</td>
        <td><a class="btn small ${open ? '' : 'plain'}" href="/${open ? 'int' : 'result'}.html?interviewId=${i.id}">${open ? 'Continue' : 'View Report'}</a></td></tr>`;
    }).join('')}</table></div>`;
}
