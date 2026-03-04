// ============================================================
// app.js — Main app controller: navigation, utilities, init
// ============================================================

import { initBatch } from './batch.js';
import { initManual } from './manual.js';
import { initPrompts } from './prompts.js';
import { initHistory } from './history.js';
import { initSettings } from './settings.js';

// ---- Navigation ----
const pages = ['batch', 'manual', 'prompts', 'history'];
let currentPage = 'batch';

function showPage(name) {
  currentPage = name;
  pages.forEach(p => {
    const el = document.getElementById(`page-${p}`);
    if (el) el.style.display = p === name ? '' : 'none';
  });

  // Update nav tabs (desktop)
  document.querySelectorAll('.nav-tab').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.page === name);
  });
  // Update nav tabs (mobile)
  document.querySelectorAll('.nav-tab-mobile').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.page === name);
  });

  // Close mobile menu
  document.getElementById('mobile-menu').style.display = 'none';

  // Trigger page-specific refresh
  if (name === 'history') window.dispatchEvent(new Event('history:refresh'));
  if (name === 'prompts') window.dispatchEvent(new Event('prompts:refresh'));
  if (name === 'batch')   window.dispatchEvent(new Event('batch:refresh'));
}

// Attach tab click events
document.querySelectorAll('.nav-tab, .nav-tab-mobile').forEach(btn => {
  btn.addEventListener('click', () => showPage(btn.dataset.page));
});

// Mobile menu toggle
const mobileMenuBtn = document.getElementById('mobile-menu-btn');
const mobileMenu = document.getElementById('mobile-menu');
mobileMenuBtn.addEventListener('click', () => {
  mobileMenu.style.display = mobileMenu.style.display === 'none' ? '' : 'none';
});

// Responsive: show/hide mobile menu button
function handleResize() {
  const isMobile = window.innerWidth < 768;
  mobileMenuBtn.style.display = isMobile ? '' : 'none';
  document.getElementById('desktop-nav').style.display = isMobile ? 'none' : 'flex';
  if (!isMobile) mobileMenu.style.display = 'none';
}
window.addEventListener('resize', handleResize);
handleResize();

// ---- API helpers ----
export async function apiGet(path) {
  const res = await fetch(path);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Request failed');
  }
  return res.json();
}

export async function apiPost(path, data) {
  const res = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Request failed');
  }
  return res.json();
}

export async function apiPut(path, data) {
  const res = await fetch(path, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Request failed');
  }
  return res.json();
}

export async function apiDelete(path) {
  const res = await fetch(path, { method: 'DELETE' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Request failed');
  }
  return res.json();
}

export async function apiPostForm(path, formData) {
  const res = await fetch(path, { method: 'POST', body: formData });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || 'Request failed');
  }
  return res.json();
}

// ---- Toast ----
export function toast(message, type = 'info', duration = 3500) {
  const container = document.getElementById('toast-container');
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  const icons = { success: '✅', error: '❌', info: 'ℹ️' };
  el.innerHTML = `<span>${icons[type] || 'ℹ️'}</span><span>${message}</span>`;
  container.appendChild(el);
  setTimeout(() => {
    el.style.animation = 'none';
    el.style.opacity = '0';
    el.style.transform = 'translateX(100%)';
    el.style.transition = 'all 0.2s';
    setTimeout(() => el.remove(), 200);
  }, duration);
}

// ---- Lightbox ----
window.openLightbox = function(src, info = '') {
  document.getElementById('lightbox-img').src = src;
  document.getElementById('lightbox-info').textContent = info;
  document.getElementById('lightbox').style.display = 'flex';
  document.body.style.overflow = 'hidden';
};
window.closeLightbox = function() {
  document.getElementById('lightbox').style.display = 'none';
  document.body.style.overflow = '';
};

// ---- Drag-and-drop helper ----
export function setupDropZone(dropEl, onFiles) {
  dropEl.addEventListener('dragover', e => {
    e.preventDefault();
    dropEl.classList.add('drag-over');
  });
  dropEl.addEventListener('dragleave', () => dropEl.classList.remove('drag-over'));
  dropEl.addEventListener('drop', e => {
    e.preventDefault();
    dropEl.classList.remove('drag-over');
    const files = Array.from(e.dataTransfer.files);
    if (files.length) onFiles(files);
  });
}

// ---- Format helpers ----
export function formatDate(iso) {
  if (!iso) return '—';
  return new Date(iso).toLocaleString(undefined, {
    year: 'numeric', month: 'short', day: 'numeric',
    hour: '2-digit', minute: '2-digit',
  });
}

export function formatFileSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

// ---- Init all modules ----
initBatch();
initManual();
initPrompts();
initHistory();
initSettings();

// Show default page
showPage('batch');
