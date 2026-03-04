// history.js — History page: gallery, delete, download
import { apiGet, apiPost, apiDelete, toast, formatDate } from './app.js';

let currentPage = 1;
let selectedIds = new Set();
let totalPages = 1;
let currentSearch = '';
let currentStatus = '';
let searchDebounce = null;

export function initHistory() {
  document.getElementById('history-refresh-btn').addEventListener('click', () => loadHistory(1));
  document.getElementById('history-download-btn').addEventListener('click', downloadSelected);
  document.getElementById('history-delete-btn').addEventListener('click', deleteSelected);

  document.getElementById('history-select-all').addEventListener('change', e => {
    toggleSelectAll(e.target.checked);
  });

  document.getElementById('history-search').addEventListener('input', e => {
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(() => {
      currentSearch = e.target.value.trim();
      loadHistory(1);
    }, 400);
  });

  document.getElementById('history-status-filter').addEventListener('change', e => {
    currentStatus = e.target.value;
    loadHistory(1);
  });

  window.addEventListener('history:refresh', () => loadHistory(1));
}

async function loadHistory(page = 1) {
  currentPage = page;
  selectedIds.clear();
  updateSelectionUI();

  const params = new URLSearchParams({
    page,
    per_page: 24,
    ...(currentSearch && { product_id: currentSearch }),
    ...(currentStatus && { status: currentStatus }),
  });

  try {
    const data = await apiGet(`/api/history?${params}`);
    totalPages = data.pages;
    renderGrid(data.items);
    renderPagination(data);
  } catch (e) {
    toast('Failed to load history', 'error');
  }
}

function renderGrid(items) {
  const grid = document.getElementById('history-grid');
  const empty = document.getElementById('history-empty');

  if (!items.length) {
    grid.innerHTML = '';
    empty.style.display = '';
    return;
  }
  empty.style.display = 'none';

  grid.innerHTML = items.map(img => {
    const hasImg = img.thumbnail_url && img.status === 'completed';
    const thumb = hasImg
      ? `<img src="${img.thumbnail_url}" alt="${img.product_id}" loading="lazy" style="width:100%;aspect-ratio:1;object-fit:cover;display:block;cursor:pointer;" onclick="openLightbox('${img.thumbnail_url}','${img.product_id} · ${formatDate(img.created_at)}')" />`
      : `<div style="width:100%;aspect-ratio:1;background:${img.status === 'failed' ? '#fee2e2' : '#f1f5f9'};display:flex;align-items:center;justify-content:center;flex-direction:column;gap:6px;">
          <span style="font-size:32px;">${img.status === 'failed' ? '❌' : img.status === 'processing' ? '⏳' : '🖼️'}</span>
          <span style="font-size:11px;color:#94a3b8;">${img.status}</span>
        </div>`;

    return `<div class="img-card ${selectedIds.has(img.id) ? 'selected' : ''}" id="hist-card-${img.id}">
      ${thumb}
      <div class="img-card-overlay">
        <div class="img-card-info">
          <div style="font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${img.product_id}</div>
          <div style="font-size:10px;opacity:0.8;">${formatDate(img.created_at)}</div>
        </div>
      </div>
      <div class="img-card-checkbox" onclick="toggleSelect(${img.id})">
        ${selectedIds.has(img.id) ? '✓' : ''}
      </div>
      <div class="img-card-actions">
        ${img.status === 'completed' ? `<button class="img-action-btn" onclick="downloadOne(${img.id})" title="Download">⬇</button>` : ''}
        <button class="img-action-btn" onclick="deleteOne(${img.id})" title="Delete" style="color:#dc2626;">🗑</button>
      </div>
    </div>`;
  }).join('');
}

function renderPagination(data) {
  const pag = document.getElementById('history-pagination');
  if (data.pages <= 1) { pag.innerHTML = ''; return; }

  let html = `<button class="page-btn" onclick="goPage(${currentPage - 1})" ${currentPage === 1 ? 'disabled' : ''}>‹</button>`;

  const start = Math.max(1, currentPage - 2);
  const end = Math.min(data.pages, currentPage + 2);

  if (start > 1) html += `<button class="page-btn" onclick="goPage(1)">1</button>${start > 2 ? '<span style="padding:0 4px;color:#94a3b8;">…</span>' : ''}`;

  for (let p = start; p <= end; p++) {
    html += `<button class="page-btn ${p === currentPage ? 'active' : ''}" onclick="goPage(${p})">${p}</button>`;
  }

  if (end < data.pages) {
    html += `${end < data.pages - 1 ? '<span style="padding:0 4px;color:#94a3b8;">…</span>' : ''}<button class="page-btn" onclick="goPage(${data.pages})">${data.pages}</button>`;
  }

  html += `<button class="page-btn" onclick="goPage(${currentPage + 1})" ${currentPage === data.pages ? 'disabled' : ''}>›</button>`;
  html += `<span style="font-size:13px;color:#94a3b8;margin-left:8px;">${data.total} total</span>`;

  pag.innerHTML = html;
}

// ---- Selection ----
window.toggleSelect = function(id) {
  if (selectedIds.has(id)) {
    selectedIds.delete(id);
  } else {
    selectedIds.add(id);
  }
  const card = document.getElementById(`hist-card-${id}`);
  if (card) {
    card.classList.toggle('selected', selectedIds.has(id));
    const cb = card.querySelector('.img-card-checkbox');
    if (cb) cb.textContent = selectedIds.has(id) ? '✓' : '';
  }
  updateSelectionUI();
};

function toggleSelectAll(checked) {
  document.querySelectorAll('[id^="hist-card-"]').forEach(card => {
    const id = parseInt(card.id.split('-')[2]);
    if (checked) selectedIds.add(id);
    else selectedIds.delete(id);
    card.classList.toggle('selected', checked);
    const cb = card.querySelector('.img-card-checkbox');
    if (cb) cb.textContent = checked ? '✓' : '';
  });
  updateSelectionUI();
}

function updateSelectionUI() {
  const count = selectedIds.size;
  const dlBtn = document.getElementById('history-download-btn');
  const delBtn = document.getElementById('history-delete-btn');
  const bar = document.getElementById('history-selection-bar');
  const barText = document.getElementById('history-selection-text');

  dlBtn.disabled = count === 0;
  delBtn.disabled = count === 0;

  if (count > 0) {
    bar.style.display = 'flex';
    barText.textContent = `${count} image${count > 1 ? 's' : ''} selected`;
  } else {
    bar.style.display = 'none';
  }

  // Sync select-all checkbox
  const cards = document.querySelectorAll('[id^="hist-card-"]');
  const allCb = document.getElementById('history-select-all');
  if (cards.length > 0) {
    allCb.checked = count === cards.length;
    allCb.indeterminate = count > 0 && count < cards.length;
  } else {
    allCb.checked = false;
    allCb.indeterminate = false;
  }
}

// ---- Downloads ----
window.downloadOne = function(id) {
  const a = document.createElement('a');
  a.href = `/api/history/${id}/download`;
  a.download = '';
  a.click();
};

async function downloadSelected() {
  const ids = [...selectedIds];
  if (!ids.length) return;

  if (ids.length === 1) {
    window.downloadOne(ids[0]);
    return;
  }

  const btn = document.getElementById('history-download-btn');
  btn.disabled = true;
  btn.textContent = 'Preparing ZIP…';

  try {
    const res = await fetch('/api/history/download-zip', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ids }),
    });
    if (!res.ok) throw new Error('Download failed');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `catalog_images_${Date.now()}.zip`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
    toast(`Downloaded ${ids.length} images`, 'success');
  } catch (e) {
    toast('Download failed: ' + e.message, 'error');
  } finally {
    btn.disabled = selectedIds.size === 0;
    btn.textContent = '⬇ Download Selected';
  }
}

// ---- Delete ----
window.deleteOne = async function(id) {
  if (!confirm('Delete this generated image?')) return;
  try {
    await apiDelete(`/api/history/${id}`);
    selectedIds.delete(id);
    toast('Image deleted', 'success');
    loadHistory(currentPage);
  } catch (e) {
    toast(e.message, 'error');
  }
};

async function deleteSelected() {
  const ids = [...selectedIds];
  if (!ids.length) return;
  if (!confirm(`Delete ${ids.length} selected image(s)? This cannot be undone.`)) return;

  const btn = document.getElementById('history-delete-btn');
  btn.disabled = true;
  btn.textContent = 'Deleting…';

  try {
    await apiPost('/api/history/delete-bulk', { ids });
    toast(`Deleted ${ids.length} image(s)`, 'success');
    selectedIds.clear();
    loadHistory(currentPage);
  } catch (e) {
    toast(e.message, 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = '🗑 Delete Selected';
  }
}

// ---- Pagination ----
window.goPage = function(page) {
  if (page < 1 || page > totalPages) return;
  loadHistory(page);
  window.scrollTo({ top: 0, behavior: 'smooth' });
};
