// batch.js — Batch processing page
import { apiGet, apiPostForm, setupDropZone, toast, formatDate } from './app.js';

let sheetTmpPath = null;
let uploadedImages = [];
let uploadedZip = null;
let activeJobId = null;
let pollInterval = null;

export function initBatch() {
  const sheetInput = document.getElementById('sheet-file-input');
  const imgInput = document.getElementById('img-file-input');
  const zipInput = document.getElementById('zip-file-input');
  const startBtn = document.getElementById('batch-start-btn');
  const sheetClearBtn = document.getElementById('sheet-clear-btn');

  // Spreadsheet drop zone
  setupDropZone(document.getElementById('sheet-drop-zone'), files => handleSheetUpload(files[0]));
  sheetInput.addEventListener('change', () => { if (sheetInput.files[0]) handleSheetUpload(sheetInput.files[0]); });

  // Image drop zone
  setupDropZone(document.getElementById('img-drop-zone'), files => handleImagesUpload(files));
  imgInput.addEventListener('change', () => handleImagesUpload(Array.from(imgInput.files)));

  // ZIP drop zone
  setupDropZone(document.getElementById('zip-drop-zone'), files => handleZipUpload(files[0]));
  zipInput.addEventListener('change', () => { if (zipInput.files[0]) handleZipUpload(zipInput.files[0]); });

  sheetClearBtn.addEventListener('click', clearSheet);
  startBtn.addEventListener('click', startBatch);

  window.addEventListener('batch:refresh', loadRecentJobs);
  loadRecentJobs();
  loadPrompts();
}

async function handleSheetUpload(file) {
  const zone = document.getElementById('sheet-drop-zone');
  zone.innerHTML = '<div class="spinner"></div><div style="margin-top:8px;font-size:13px;color:#64748b;">Parsing spreadsheet…</div>';

  const fd = new FormData();
  fd.append('spreadsheet', file);

  try {
    const res = await apiPostForm('/api/batch/preview', fd);
    sheetTmpPath = res.tmp_path;
    renderSheetPreview(res, file.name);
    document.getElementById('batch-start-btn').disabled = false;
  } catch (e) {
    toast(`Error parsing spreadsheet: ${e.message}`, 'error');
    resetDropZone();
  }
}

function renderSheetPreview(data, filename) {
  document.getElementById('sheet-drop-zone').style.display = 'none';
  const preview = document.getElementById('sheet-preview');
  preview.style.display = '';

  document.getElementById('sheet-filename').textContent = filename + '  ';
  document.getElementById('sheet-row-count').textContent = `(${data.total_rows} rows)`;

  // Column detection badges
  const colInfo = document.getElementById('sheet-column-info');
  colInfo.innerHTML = '';
  const detected = data.detected;
  const colItems = [
    { label: 'Product ID', val: detected.product_id, req: true },
    { label: 'Image column', val: detected.image, req: false },
    { label: 'Prompt column', val: detected.prompt, req: false },
  ];
  colItems.forEach(({ label, val, req }) => {
    const badge = document.createElement('span');
    badge.className = `badge ${val ? 'badge-green' : req ? 'badge-red' : 'badge-gray'}`;
    badge.textContent = val ? `✓ ${label}: "${val}"` : `${req ? '✗' : '–'} ${label}: not found`;
    colInfo.appendChild(badge);
  });
  // Show embedded image count if any
  if (data.embedded_images > 0) {
    const eb = document.createElement('span');
    eb.className = 'badge badge-blue';
    eb.textContent = `🖼️ ${data.embedded_images} embedded image(s) detected`;
    colInfo.appendChild(eb);
  }

  // Preview table
  const thead = document.getElementById('preview-table-head');
  const tbody = document.getElementById('preview-table-body');
  const cols = data.columns;
  thead.innerHTML = `<tr>${cols.map(c => `<th>${c}</th>`).join('')}</tr>`;
  tbody.innerHTML = data.preview.map(row =>
    `<tr>${Object.values(row).map(v => `<td>${v ?? ''}</td>`).join('')}</tr>`
  ).join('');
}

function clearSheet() {
  sheetTmpPath = null;
  document.getElementById('sheet-preview').style.display = 'none';
  document.getElementById('sheet-drop-zone').style.display = '';
  resetDropZone();
  document.getElementById('batch-start-btn').disabled = true;
  document.getElementById('sheet-file-input').value = '';
}

function resetDropZone() {
  document.getElementById('sheet-drop-zone').innerHTML = `
    <div style="font-size:36px;margin-bottom:8px;">📊</div>
    <div style="font-weight:600;color:#475569;margin-bottom:4px;">Drop spreadsheet here or click to browse</div>
    <div style="font-size:13px;color:#94a3b8;">Supports .xlsx and .csv · Columns: ProductID, ImageFile, Prompt (optional)</div>
  `;
}

function handleImagesUpload(files) {
  uploadedImages = [...uploadedImages, ...files];
  const preview = document.getElementById('batch-img-preview');
  preview.innerHTML = `<span class="badge badge-blue">🖼️ ${uploadedImages.length} image(s) uploaded</span>`;
}

function handleZipUpload(file) {
  uploadedZip = file;
  const preview = document.getElementById('batch-img-preview');
  preview.innerHTML = `<span class="badge badge-blue">📦 ZIP: ${file.name}</span>`;
}

async function startBatch() {
  if (!sheetTmpPath) return;

  const btn = document.getElementById('batch-start-btn');
  btn.disabled = true;
  btn.innerHTML = '<div class="spinner" style="border-color:#fff;border-top-color:rgba(255,255,255,0.4);"></div> Starting…';

  const fd = new FormData();
  fd.append('spreadsheet_path', sheetTmpPath);

  const promptSel = document.getElementById('batch-prompt-select');
  if (promptSel.value) fd.append('prompt_id', promptSel.value);

  uploadedImages.forEach(img => fd.append('images', img));
  if (uploadedZip) fd.append('images_zip', uploadedZip);

  try {
    const res = await apiPostForm('/api/batch/process', fd);
    activeJobId = res.job_id;
    showProgressSection();
    startPolling(res.job_id);
    toast(`Batch job started: ${res.total_items} items`, 'success');
  } catch (e) {
    toast(`Error: ${e.message}`, 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = '⚡ Start Batch Processing';
  }
}

function showProgressSection() {
  document.getElementById('batch-progress-section').style.display = '';
  document.getElementById('batch-items-list').innerHTML = '';
  document.getElementById('batch-progress-bar').style.width = '0%';
  document.getElementById('batch-progress-text').textContent = '0 / 0 completed';
  document.getElementById('batch-progress-pct').textContent = '0%';
  document.getElementById('batch-status-badge').textContent = 'Running';
  document.getElementById('batch-status-badge').className = 'badge badge-blue';
}

function startPolling(jobId) {
  if (pollInterval) clearInterval(pollInterval);
  pollInterval = setInterval(() => pollJobStatus(jobId), 2000);
}

async function pollJobStatus(jobId) {
  try {
    const res = await apiGet(`/api/batch/${jobId}/status`);
    updateProgressUI(res);

    if (res.status === 'completed' || res.status === 'completed_with_errors' || res.status === 'failed') {
      clearInterval(pollInterval);
      pollInterval = null;
      loadRecentJobs();
      if (res.status === 'failed') toast('Batch job failed', 'error');
      else toast(`Batch complete: ${res.processed_items} succeeded, ${res.failed_items} failed`, res.failed_items > 0 ? 'info' : 'success');
    }
  } catch (e) {
    // ignore transient errors
  }
}

function updateProgressUI(data) {
  const pct = data.progress_pct || 0;
  document.getElementById('batch-progress-bar').style.width = `${pct}%`;
  document.getElementById('batch-progress-text').textContent = `${data.processed_items} / ${data.total_items} completed`;
  document.getElementById('batch-progress-pct').textContent = `${pct}%`;

  const badge = document.getElementById('batch-status-badge');
  const statusMap = {
    processing: ['Running', 'badge-blue'],
    completed: ['Completed ✓', 'badge-green'],
    completed_with_errors: ['Done with errors', 'badge-yellow'],
    failed: ['Failed', 'badge-red'],
  };
  const [label, cls] = statusMap[data.status] || ['Unknown', 'badge-gray'];
  badge.textContent = label;
  badge.className = `badge ${cls}`;

  if (data.failed_items > 0) {
    const failEl = document.getElementById('batch-failed-count');
    failEl.style.display = '';
    failEl.textContent = `${data.failed_items} item(s) failed`;
  }

  // Render items
  const list = document.getElementById('batch-items-list');
  list.innerHTML = data.items.map(item => {
    const statusCls = item.status === 'completed' ? 'success' : item.status === 'failed' ? 'error' : 'processing';
    const icon = item.status === 'completed' ? '✅' : item.status === 'failed' ? '❌' : '<div class="spinner" style="width:16px;height:16px;border-width:2px;"></div>';
    const thumb = item.thumbnail_url
      ? `<img src="${item.thumbnail_url}" style="width:40px;height:40px;border-radius:6px;object-fit:cover;" onclick="openLightbox('${item.thumbnail_url}','${item.product_id}')" />`
      : '<div style="width:40px;height:40px;border-radius:6px;background:#e2e8f0;"></div>';
    const errText = item.error_message
      ? `<div style="font-size:11px;color:#dc2626;margin-top:2px;word-break:break-word;">${item.error_message}</div>` : '';
    return `<div class="batch-item-row ${statusCls}">
      ${thumb}
      <div style="flex:1;min-width:0;">
        <div style="font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${item.product_id}</div>
        <div style="font-size:11px;color:#64748b;">${item.status}</div>
        ${errText}
      </div>
      <span>${typeof icon === 'string' && icon.startsWith('<') ? icon : icon}</span>
    </div>`;
  }).join('');
}

async function loadPrompts() {
  try {
    const prompts = await apiGet('/api/prompts');
    const sel = document.getElementById('batch-prompt-select');
    sel.innerHTML = '<option value="">— Use default prompt —</option>';
    prompts.forEach(p => {
      const opt = document.createElement('option');
      opt.value = p.id;
      opt.textContent = p.name + (p.is_default ? ' (default)' : '');
      if (p.is_default) opt.selected = true;
      sel.appendChild(opt);
    });
  } catch (e) { /* ignore */ }
}

async function loadRecentJobs() {
  try {
    const jobs = await apiGet('/api/batch');
    const container = document.getElementById('recent-jobs-list');
    if (!jobs.length) {
      container.innerHTML = '<div style="font-size:13px;color:#94a3b8;">No batch jobs yet.</div>';
      return;
    }
    container.innerHTML = jobs.map(job => {
      const statusColor = { completed: '#15803d', completed_with_errors: '#a16207', failed: '#dc2626', processing: '#1d4ed8' }[job.status] || '#475569';
      return `<div class="card" style="padding:14px 16px;margin-bottom:10px;display:flex;align-items:center;gap:12px;cursor:pointer;" onclick="loadJob(${job.id})">
        <div style="flex:1;min-width:0;">
          <div style="font-weight:600;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${job.spreadsheet_filename || 'Batch Job #' + job.id}</div>
          <div style="font-size:12px;color:#64748b;">${formatDate(job.created_at)}</div>
        </div>
        <div style="text-align:right;flex-shrink:0;">
          <div style="font-size:12px;font-weight:600;color:${statusColor};">${job.status}</div>
          <div style="font-size:11px;color:#94a3b8;">${job.processed_items}/${job.total_items} items</div>
        </div>
      </div>`;
    }).join('');
  } catch (e) { /* ignore */ }
}

window.loadJob = function(jobId) {
  activeJobId = jobId;
  showProgressSection();
  pollJobStatus(jobId);
  if (pollInterval) clearInterval(pollInterval);
  // Only poll if still in progress
  apiGet(`/api/batch/${jobId}/status`).then(res => {
    if (res.status === 'processing') startPolling(jobId);
  });
};
