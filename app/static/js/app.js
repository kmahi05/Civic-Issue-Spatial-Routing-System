// Global Application State
let citizenMap = null;
let citizenMarker = null;
let opsMap = null;
let opsIncidentLayer = null;
let opsWorkerLayer = null;

const API_BASE = '/api/v1';

// Default center: NYC Midtown
const DEFAULT_LAT = 40.7527;
const DEFAULT_LON = -73.9818;

// Severity Color Mapping
const SEVERITY_COLORS = {
  critical: '#ff3366',
  high: '#ff9900',
  medium: '#ffcc00',
  low: '#00e676',
};

// Department Icons
const DEPT_ICONS = {
  roadways: '🛣️',
  sanitation: '🗑️',
  water_sewage: '🚰',
  electrical_lighting: '⚡',
};

// Initialize on DOM ready
document.addEventListener('DOMContentLoaded', () => {
  setupNavigation();
  initCitizenMap();
  setupCitizenForm();
  setupTrackingForm();
  setupOpsRefresh();
});

// Tab Navigation
function setupNavigation() {
  const tabs = document.querySelectorAll('.nav-btn');
  tabs.forEach((btn) => {
    btn.addEventListener('click', () => {
      tabs.forEach((t) => t.classList.remove('active'));
      document.querySelectorAll('.tab-content').forEach((c) => c.classList.remove('active'));

      btn.classList.add('active');
      const targetId = btn.getAttribute('data-tab');
      document.getElementById(targetId).classList.add('active');

      if (targetId === 'tab-ops') {
        setTimeout(() => {
          initOpsMap();
          loadOpsData();
        }, 150);
      } else if (targetId === 'tab-analytics') {
        loadAnalyticsData();
      }
    });
  });
}

// 1. Citizen Map & Form
function initCitizenMap() {
  const mapElement = document.getElementById('citizen-map');
  if (!mapElement || citizenMap) return;

  citizenMap = L.map('citizen-map').setView([DEFAULT_LAT, DEFAULT_LON], 13);

  L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
    attribution: '&copy; OpenStreetMap &copy; CARTO',
    subdomains: 'abcd',
    maxZoom: 19,
  }).addTo(citizenMap);

  // Set initial pin
  citizenMarker = L.marker([DEFAULT_LAT, DEFAULT_LON], { draggable: true }).addTo(citizenMap);
  updateCoordInputs(DEFAULT_LAT, DEFAULT_LON);

  citizenMarker.on('dragend', (e) => {
    const { lat, lng } = e.target.getLatLng();
    updateCoordInputs(lat, lng);
  });

  citizenMap.on('click', (e) => {
    const { lat, lng } = e.latlng;
    citizenMarker.setLatLng([lat, lng]);
    updateCoordInputs(lat, lng);
  });
}

function updateCoordInputs(lat, lon) {
  document.getElementById('report-lat').value = lat.toFixed(6);
  document.getElementById('report-lon').value = lon.toFixed(6);
}

function setLocationPreset(lat, lon, label) {
  if (citizenMap && citizenMarker) {
    citizenMap.setView([lat, lon], 14);
    citizenMarker.setLatLng([lat, lon]);
    updateCoordInputs(lat, lon);
    document.getElementById('report-address').value = label;
    showToast(`Pinned location to ${label}`);
  }
}

function setupCitizenForm() {
  const form = document.getElementById('citizen-report-form');
  const previewBtn = document.getElementById('btn-preview-triage');
  const resultContainer = document.getElementById('report-result');

  // Instant AI Triage Preview
  previewBtn.addEventListener('click', async () => {
    const desc = document.getElementById('report-desc').value.trim();
    if (desc.length < 8) {
      showToast('Please enter a descriptive complaint first (min 8 chars).');
      return;
    }

    previewBtn.disabled = true;
    previewBtn.innerText = 'Analyzing with LLM...';

    try {
      const res = await fetch(`${API_BASE}/triage/classify`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ description: desc }),
      });
      const data = await res.json();
      renderTriagePreview(data);
      showToast('AI Triage classification complete');
    } catch (err) {
      showToast('Failed to connect to AI triage service.');
    } finally {
      previewBtn.disabled = false;
      previewBtn.innerText = '⚡ Preview AI Triage';
    }
  });

  // Submit Issue & Auto-Dispatch
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const submitBtn = document.getElementById('btn-submit-report');
    submitBtn.disabled = true;
    submitBtn.innerText = 'Submitting & Dispatching...';

    const payload = {
      description: document.getElementById('report-desc').value.trim(),
      latitude: parseFloat(document.getElementById('report-lat').value),
      longitude: parseFloat(document.getElementById('report-lon').value),
      title: document.getElementById('report-title').value.trim() || null,
      address_text: document.getElementById('report-address').value.trim() || null,
      citizen_contact: document.getElementById('report-contact').value.trim() || null,
    };

    try {
      const res = await fetch(`${API_BASE}/issues/report`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!res.ok) throw new Error('Submission failed');
      const data = await res.json();
      renderSubmittedTicket(data);
      showToast(`Ticket ${data.ticket_number} created & dispatched!`);
      form.reset();
      updateCoordInputs(DEFAULT_LAT, DEFAULT_LON);
      if (citizenMarker) citizenMarker.setLatLng([DEFAULT_LAT, DEFAULT_LON]);
    } catch (err) {
      showToast('Error submitting civic issue report.');
    } finally {
      submitBtn.disabled = false;
      submitBtn.innerText = '🚀 Submit Report & Auto-Dispatch';
    }
  });
}

function renderTriagePreview(triage) {
  const container = document.getElementById('triage-preview-box');
  container.innerHTML = `
    <div class="ai-feedback-card">
      <div class="ai-header">
        <span class="ai-badge">AI Triage Assessment (${triage.source})</span>
        <span class="badge badge-${triage.severity}">${triage.severity} Severity</span>
      </div>
      <p style="font-size: 0.95rem; font-weight: 600; margin-bottom: 4px;">${triage.title_suggestion}</p>
      <p style="font-size: 0.85rem; color: var(--text-secondary); margin-bottom: 8px;">${triage.reasoning}</p>
      <div style="display: flex; gap: 8px; flex-wrap: wrap;">
        <span class="badge badge-dept">${DEPT_ICONS[triage.department] || '🏛️'} ${triage.department.replace('_', ' ')}</span>
        <span class="badge" style="background: rgba(255,255,255,0.08); color: #fff;">Confidence: ${(triage.confidence * 100).toFixed(0)}%</span>
        ${triage.requires_immediate_evacuation ? '<span class="badge badge-critical">🚨 Life Safety Emergency</span>' : ''}
      </div>
    </div>
  `;
}

function renderSubmittedTicket(issue) {
  const container = document.getElementById('report-result');
  container.style.display = 'block';

  let workerHtml = '<p style="font-size: 0.85rem; color: var(--text-muted);">No immediate worker within radius (Queued for dispatcher)</p>';
  if (issue.assigned_worker) {
    workerHtml = `
      <div class="assigned-unit-box">
        <div>
          <p style="font-size: 0.75rem; color: var(--text-muted); text-transform: uppercase; font-weight: 700;">Dispatched Unit</p>
          <p style="font-weight: 700; color: var(--accent-cyan); font-size: 1rem;">👷 ${issue.assigned_worker.name}</p>
          <p style="font-size: 0.8rem; color: var(--text-secondary);">📞 ${issue.assigned_worker.phone || 'N/A'}</p>
        </div>
        <div style="text-align: right;">
          <span class="badge badge-dispatched" style="margin-bottom: 4px;">Dispatched</span>
          <p style="font-size: 0.8rem; color: var(--text-primary); font-weight: 600;">📍 ${issue.assigned_worker.distance_km ? issue.assigned_worker.distance_km.toFixed(2) + ' km away' : 'Nearby'}</p>
        </div>
      </div>
    `;
  }

  container.innerHTML = `
    <div class="glass-panel" style="border: 1px solid var(--accent-cyan); margin-top: 1.5rem;">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem;">
        <div>
          <span class="badge badge-dept" style="margin-bottom: 6px;">${issue.department_name || issue.department_code || 'General'}</span>
          <h3 style="font-size: 1.2rem; font-weight: 700;">${issue.title}</h3>
          <p style="font-size: 0.85rem; color: var(--text-muted);">Ticket ID: <strong>${issue.ticket_number}</strong></p>
        </div>
        <span class="badge badge-${issue.severity}">${issue.severity}</span>
      </div>
      <p style="font-size: 0.9rem; color: var(--text-secondary); margin-bottom: 1rem;">${issue.raw_description}</p>
      ${workerHtml}
    </div>
  `;
}

// 2. Ticket Tracking
function setupTrackingForm() {
  const form = document.getElementById('tracking-form');
  const details = document.getElementById('ticket-details-box');

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const query = document.getElementById('track-input').value.trim();
    if (!query) return;

    try {
      const res = await fetch(`${API_BASE}/issues/${encodeURIComponent(query)}`);
      if (!res.ok) throw new Error('Not found');
      const issue = await res.json();
      renderTrackingDetails(issue);
    } catch (err) {
      details.innerHTML = `
        <div class="glass-panel" style="border-color: var(--sev-critical); text-align: center; padding: 2rem;">
          <p style="color: var(--sev-critical); font-weight: 700;">Ticket Not Found</p>
          <p style="font-size: 0.85rem; color: var(--text-muted); margin-top: 4px;">Check your ticket ID (e.g. CIVIC-2026-1001) and try again.</p>
        </div>
      `;
    }
  });
}

function renderTrackingDetails(issue) {
  const container = document.getElementById('ticket-details-box');
  const isAssigned = issue.status === 'assigned' || issue.status === 'in_progress' || issue.status === 'resolved';
  const isResolved = issue.status === 'resolved';

  container.innerHTML = `
    <div class="glass-panel" style="margin-top: 1.5rem;">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.5rem;">
        <div>
          <span class="badge badge-dept">${issue.department_name || issue.department_code}</span>
          <h2 style="font-size: 1.4rem; font-weight: 800; margin-top: 4px;">${issue.title}</h2>
          <p style="font-size: 0.85rem; color: var(--text-muted);">Ticket: ${issue.ticket_number}</p>
        </div>
        <span class="badge badge-${issue.severity}">${issue.severity} Severity</span>
      </div>

      <div class="timeline">
        <div class="timeline-item done">
          <p style="font-weight: 700; font-size: 0.9rem;">Issue Reported & AI Triaged</p>
          <p style="font-size: 0.8rem; color: var(--text-muted);">${new Date(issue.created_at).toLocaleString()}</p>
          <p style="font-size: 0.85rem; color: var(--text-secondary); margin-top: 2px;">${issue.triage_reasoning || 'Categorized automatically'}</p>
        </div>
        <div class="timeline-item ${isAssigned ? 'done' : ''}">
          <p style="font-weight: 700; font-size: 0.9rem;">Technician Dispatched</p>
          <p style="font-size: 0.8rem; color: var(--text-muted);">${issue.assigned_at ? new Date(issue.assigned_at).toLocaleString() : 'Pending dispatch'}</p>
          ${issue.assigned_worker ? `<p style="font-size: 0.85rem; color: var(--accent-cyan); font-weight: 600;">Unit: ${issue.assigned_worker.name} (📞 ${issue.assigned_worker.phone || 'N/A'})</p>` : ''}
        </div>
        <div class="timeline-item ${isResolved ? 'done' : ''}">
          <p style="font-weight: 700; font-size: 0.9rem;">Resolution & Verification</p>
          <p style="font-size: 0.8rem; color: var(--text-muted);">${issue.resolved_at ? new Date(issue.resolved_at).toLocaleString() : 'In progress'}</p>
        </div>
      </div>
    </div>
  `;
}

// 3. Municipal Ops Map & Fleet Control
function initOpsMap() {
  const mapEl = document.getElementById('map');
  if (!mapEl || opsMap) return;

  opsMap = L.map('map').setView([DEFAULT_LAT, DEFAULT_LON], 13);

  L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
    attribution: '&copy; OpenStreetMap &copy; CARTO',
    subdomains: 'abcd',
    maxZoom: 19,
  }).addTo(opsMap);

  opsIncidentLayer = L.layerGroup().addTo(opsMap);
  opsWorkerLayer = L.layerGroup().addTo(opsMap);
}

async function loadOpsData() {
  try {
    const [issuesRes, workersRes, analyticsRes] = await Promise.all([
      fetch(`${API_BASE}/issues?page=1&page_size=50`),
      fetch(`${API_BASE}/workers`),
      fetch(`${API_BASE}/analytics/overview`),
    ]);

    const issuesData = await issuesRes.json();
    const workersData = await workersRes.json();
    const analyticsData = await analyticsRes.json();

    renderKPIs(analyticsData);
    renderOpsMapMarkers(issuesData.issues, workersData.workers);
    renderIncidentTable(issuesData.issues);
    renderWorkerTable(workersData.workers);
  } catch (err) {
    showToast('Failed to refresh operational data.');
  }
}

function renderKPIs(analytics) {
  document.getElementById('kpi-open-issues').innerText = analytics.reported_issues + analytics.assigned_issues + analytics.in_progress_issues;
  document.getElementById('kpi-critical-issues').innerText = analytics.critical_unresolved;
  document.getElementById('kpi-avail-workers').innerText = `${analytics.available_workers} / ${analytics.total_workers}`;
  document.getElementById('kpi-mttr').innerText = `${analytics.avg_resolution_time_minutes.toFixed(0)}m`;
}

function renderOpsMapMarkers(issues, workers) {
  if (!opsMap || !opsIncidentLayer || !opsWorkerLayer) return;

  opsIncidentLayer.clearLayers();
  opsWorkerLayer.clearLayers();

  // 1. Plot Incident Markers
  issues.forEach((iss) => {
    if (iss.status === 'resolved') return;

    const isCrit = iss.severity === 'critical';
    const markerHtml = isCrit
      ? `<div class="incident-pulse-marker"></div>`
      : `<div style="width: 14px; height: 14px; border-radius: 50%; background: ${SEVERITY_COLORS[iss.severity]}; border: 2px solid #fff; box-shadow: 0 0 8px ${SEVERITY_COLORS[iss.severity]};"></div>`;

    const customIcon = L.divIcon({
      html: markerHtml,
      className: '',
      iconSize: [20, 20],
      iconAnchor: [10, 10],
    });

    const marker = L.marker([iss.latitude, iss.longitude], { icon: customIcon });
    marker.bindPopup(`
      <div style="font-family: inherit; font-size: 0.85rem;">
        <span class="badge badge-${iss.severity}" style="margin-bottom: 4px;">${iss.severity}</span>
        <p style="font-weight: 700; color: #fff; margin-top: 4px;">${iss.title}</p>
        <p style="color: #94a3b8; font-size: 0.8rem;">${iss.ticket_number}</p>
        <p style="margin-top: 4px; font-size: 0.8rem;">${iss.raw_description.substring(0, 80)}...</p>
        <div style="margin-top: 8px;">
          ${iss.assigned_worker ? `<strong>Assigned:</strong> ${iss.assigned_worker.name}` : '<span style="color: #ffcc00;">Unassigned</span>'}
        </div>
      </div>
    `);
    opsIncidentLayer.addLayer(marker);
  });

  // 2. Plot Worker Markers
  workers.forEach((w) => {
    const iconHtml = `<div class="worker-marker-icon" title="${w.name} (${w.status})">${DEPT_ICONS[w.department_code] || '👷'}</div>`;
    const wIcon = L.divIcon({
      html: iconHtml,
      className: '',
      iconSize: [28, 28],
      iconAnchor: [14, 14],
    });

    const marker = L.marker([w.latitude, w.longitude], { icon: wIcon });
    marker.bindPopup(`
      <div style="font-family: inherit; font-size: 0.85rem;">
        <span class="badge badge-${w.status}" style="margin-bottom: 4px;">${w.status}</span>
        <p style="font-weight: 700; color: #fff;">${w.name}</p>
        <p style="color: #94a3b8; font-size: 0.8rem;">${w.department_name}</p>
        <p style="font-size: 0.8rem;">📞 ${w.phone || 'N/A'}</p>
      </div>
    `);
    opsWorkerLayer.addLayer(marker);
  });
}

function renderIncidentTable(issues) {
  const tbody = document.getElementById('incidents-tbody');
  if (!tbody) return;

  if (issues.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; color: var(--text-muted); padding: 2rem;">No incidents found</td></tr>`;
    return;
  }

  tbody.innerHTML = issues
    .map((iss) => `
      <tr>
        <td style="font-weight: 700; font-family: monospace; color: var(--accent-cyan);">${iss.ticket_number}</td>
        <td style="font-weight: 600;">${iss.title}</td>
        <td><span class="badge badge-dept">${DEPT_ICONS[iss.department_code] || ''} ${iss.department_name || iss.department_code}</span></td>
        <td><span class="badge badge-${iss.severity}">${iss.severity}</span></td>
        <td><span class="badge badge-${iss.status}">${iss.status}</span></td>
        <td>${iss.assigned_worker ? `👷 ${iss.assigned_worker.name}` : '<span style="color: var(--text-muted);">-</span>'}</td>
        <td style="text-align: right;">
          ${iss.status !== 'resolved' ? `
            ${!iss.assigned_worker ? `<button class="btn-secondary" onclick="triggerAutoDispatch(${iss.id})">⚡ Dispatch</button>` : ''}
            <button class="btn-secondary" style="background: rgba(0,230,118,0.15); color: #00e676; border-color: #00e676;" onclick="triggerResolve(${iss.id})">✓ Resolve</button>
          ` : '<span style="color: #00e676; font-weight: 600;">✓ Done</span>'}
        </td>
      </tr>
    `)
    .join('');
}

function renderWorkerTable(workers) {
  const tbody = document.getElementById('workers-tbody');
  if (!tbody) return;

  tbody.innerHTML = workers
    .map((w) => `
      <tr>
        <td style="font-weight: 700;">${w.name}</td>
        <td><span class="badge badge-dept">${DEPT_ICONS[w.department_code] || ''} ${w.department_name}</span></td>
        <td>
          <select class="form-select" style="padding: 4px 8px; font-size: 0.8rem; width: auto;" onchange="updateWorkerStatus(${w.id}, this.value)">
            <option value="available" ${w.status === 'available' ? 'selected' : ''}>Available</option>
            <option value="dispatched" ${w.status === 'dispatched' ? 'selected' : ''}>Dispatched</option>
            <option value="on_site" ${w.status === 'on_site' ? 'selected' : ''}>On Site</option>
            <option value="offline" ${w.status === 'offline' ? 'selected' : ''}>Offline</option>
          </select>
        </td>
        <td style="color: var(--text-muted); font-size: 0.8rem;">${w.latitude.toFixed(4)}, ${w.longitude.toFixed(4)}</td>
        <td>${w.phone || 'N/A'}</td>
      </tr>
    `)
    .join('');
}

// Action Handlers
async function triggerAutoDispatch(issueId) {
  try {
    const res = await fetch(`${API_BASE}/assignment/${issueId}/auto-dispatch`, { method: 'POST' });
    const data = await res.json();
    if (data.success) {
      showToast(data.message);
      loadOpsData();
    } else {
      showToast(`Dispatch failed: ${data.message}`);
    }
  } catch (err) {
    showToast('Failed to auto-dispatch worker.');
  }
}

async function triggerResolve(issueId) {
  try {
    const res = await fetch(`${API_BASE}/issues/${issueId}/resolve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ resolution_notes: 'Remediated by municipal dispatcher.', free_worker: true }),
    });
    const data = await res.json();
    if (data.success) {
      showToast(data.message);
      loadOpsData();
    }
  } catch (err) {
    showToast('Failed to resolve issue.');
  }
}

async function updateWorkerStatus(workerId, newStatus) {
  try {
    const res = await fetch(`${API_BASE}/workers/${workerId}/status`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status: newStatus }),
    });
    if (res.ok) {
      showToast(`Worker status updated to ${newStatus}`);
      loadOpsData();
    }
  } catch (err) {
    showToast('Failed to update worker status.');
  }
}

// 4. Analytics Tab Loader
async function loadAnalyticsData() {
  try {
    const res = await fetch(`${API_BASE}/analytics/overview`);
    const data = await res.json();

    const container = document.getElementById('dept-analytics-grid');
    container.innerHTML = data.department_metrics
      .map((d) => `
        <div class="glass-panel">
          <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem;">
            <span class="badge badge-dept">${DEPT_ICONS[d.department_code] || ''} ${d.department_name}</span>
            <span style="font-size: 0.8rem; color: var(--text-muted);">${d.total_workers} Personnel</span>
          </div>
          <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; margin-bottom: 1rem;">
            <div style="background: rgba(0,0,0,0.25); padding: 10px; border-radius: 8px;">
              <p style="font-size: 0.75rem; color: var(--text-muted);">Active / Open</p>
              <p style="font-size: 1.4rem; font-weight: 800; color: #ff9900;">${d.open_issues}</p>
            </div>
            <div style="background: rgba(0,0,0,0.25); padding: 10px; border-radius: 8px;">
              <p style="font-size: 0.75rem; color: var(--text-muted);">Resolved</p>
              <p style="font-size: 1.4rem; font-weight: 800; color: #00e676;">${d.resolved_issues}</p>
            </div>
          </div>
          <p style="font-size: 0.85rem; color: var(--text-secondary);">
            Avg Resolution Time: <strong>${d.avg_resolution_time_minutes.toFixed(1)} mins</strong>
          </p>
          <p style="font-size: 0.85rem; color: var(--text-secondary); margin-top: 4px;">
            Available Technicians: <strong>${d.available_workers} / ${d.total_workers}</strong>
          </p>
        </div>
      `)
      .join('');
  } catch (err) {
    showToast('Failed to load analytics KPIs.');
  }
}

function setupOpsRefresh() {
  const refreshBtn = document.getElementById('btn-refresh-ops');
  if (refreshBtn) {
    refreshBtn.addEventListener('click', () => {
      loadOpsData();
      showToast('Dashboard data refreshed.');
    });
  }
}

// Toast Notifications Helper
function showToast(message) {
  let container = document.getElementById('toast-container');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toast-container';
    document.body.appendChild(container);
  }

  const toast = document.createElement('div');
  toast.className = 'toast';
  toast.innerText = message;
  container.appendChild(toast);

  setTimeout(() => {
    toast.remove();
  }, 4000);
}
