// manual.js — Manual upload & generation page
import { apiGet, apiPostForm, setupDropZone, toast, formatDate } from './app.js';

let uploadedFiles = []; // { file, objectUrl, productId }

export function initManual() {
  const fileInput = document.getElementById('manual-file-input');
  const dropZone = document.getElementById('manual-drop-zone');
  const generateBtn = document.getElementById('manual-generate-btn');

  setupDropZone(dropZone, files => addFiles(files));

  fileInput.addEventListener('change', () => {
    addFiles(Array.from(fileInput.files));
    fileInput.value = '';
  });

  generateBtn.addEventListener('click', startGeneration);

  // Load prompts into select
  loadPrompts();
}

function addFiles(files) {
  const imageFiles = files.filter(f => f.type.startsWith('image/'));
  if (!imageFiles.length) { toast('Please upload image files only', 'error'); return; }

  imageFiles.forEach(file => {
    uploadedFiles.push({ file, objectUrl: URL.createObjectURL(file), productId: '' });
  });

  renderFileList();
  updateGenerateBtn();
}

function removeFile(idx) {
  URL.revokeObjectURL(uploadedFiles[idx].objectUrl);
  uploadedFiles.splice(idx, 1);
  renderFileList();
  updateGenerateBtn();
}

function renderFileList() {
  const list = document.getElementById('manual-img-list');
  if (!uploadedFiles.length) {
    list.innerHTML = '';
    return;
  }

  list.innerHTML = uploadedFiles.map((item, idx) => `
    <div class="upload-img-item" id="manual-item-${idx}">
      <img class="upload-img-thumb" src="${item.objectUrl}" alt="${item.file.name}" />
      <div style="flex:1;min-width:0;">
        <div style="font-size:13px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-bottom:6px;">${item.file.name}</div>
        <input
          class="form-input"
          style="font-size:13px;padding:7px 10px;"
          placeholder="Product ID *"
          value="${item.productId}"
          oninput="window._manualUpdatePid(${idx}, this.value)"
        />
      </div>
      <button class="upload-img-remove" onclick="window._manualRemove(${idx})" title="Remove">✕</button>
    </div>
  `).join('');

  // Status overlay (if results available)
  uploadedFiles.forEach((item, idx) => {
    if (item.status) {
      const el = document.getElementById(`manual-item-${idx}`);
      if (el) {
        el.style.borderColor = item.status === 'completed' ? '#bbf7d0' : item.status === 'failed' ? '#fecaca' : '#bfdbfe';
        el.style.background = item.status === 'completed' ? '#f0fdf4' : item.status === 'failed' ? '#fff5f5' : '#eff6ff';
      }
    }
  });
}

// Global handlers for inline events
window._manualRemove = removeFile;
window._manualUpdatePid = function(idx, val) {
  uploadedFiles[idx].productId = val.trim();
  updateGenerateBtn();
};

function updateGenerateBtn() {
  const btn = document.getElementById('manual-generate-btn');
  const hasFiles = uploadedFiles.length > 0;
  const allHavePids = uploadedFiles.every(f => f.productId.trim());
  btn.disabled = !(hasFiles && allHavePids);
  if (hasFiles && !allHavePids) {
    btn.title = 'Please enter a Product ID for each image';
  } else {
    btn.title = '';
  }
}

async function startGeneration() {
  const btn = document.getElementById('manual-generate-btn');
  btn.disabled = true;
  btn.innerHTML = '<div class="spinner" style="border-color:#fff;border-top-color:rgba(255,255,255,0.4);"></div> Generating…';

  const fd = new FormData();
  uploadedFiles.forEach(item => fd.append('images', item.file));
  fd.append('product_ids', uploadedFiles.map(f => f.productId).join(','));

  const promptSel = document.getElementById('manual-prompt-select');
  if (promptSel.value) fd.append('prompt_id', promptSel.value);

  const customPrompt = document.getElementById('manual-custom-prompt').value.trim();
  if (customPrompt) fd.append('custom_prompt', customPrompt);

  try {
    const res = await apiPostForm('/api/manual/generate', fd);
    toast(`Generation started for ${res.job_ids.length} image(s)`, 'info');
    pollResults(res.job_ids);

    document.getElementById('manual-results').style.display = '';
    document.getElementById('manual-results-list').innerHTML =
      res.items.map(item => renderResultItem(item.id, item.product_id, 'processing')).join('');
  } catch (e) {
    toast(`Error: ${e.message}`, 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = '⚡ Generate Catalog Images';
    updateGenerateBtn();
  }
}

function renderResultItem(id, productId, status, thumbUrl, errorMsg) {
  const statusIcon = status === 'completed' ? '✅' : status === 'failed' ? '❌' : '<div class="spinner" style="width:18px;height:18px;border-width:2px;display:inline-block;"></div>';
  const thumb = thumbUrl
    ? `<img src="${thumbUrl}" style="width:80px;height:80px;border-radius:8px;object-fit:cover;cursor:pointer;" onclick="openLightbox('${thumbUrl}','${productId}')" />`
    : `<div style="width:80px;height:80px;border-radius:8px;background:#e2e8f0;display:flex;align-items:center;justify-content:center;font-size:24px;">⏳</div>`;
  const dlBtn = thumbUrl
    ? `<a href="/api/history/${id}/download" class="btn btn-success btn-sm" style="text-decoration:none;">⬇ Download</a>` : '';
  const errText = errorMsg ? `<div style="font-size:12px;color:#dc2626;margin-top:4px;">${errorMsg}</div>` : '';

  return `<div id="result-item-${id}" style="display:flex;gap:14px;align-items:center;padding:14px;border-radius:10px;border:1px solid #e2e8f0;background:#fff;">
    ${thumb}
    <div style="flex:1;min-width:0;">
      <div style="font-weight:600;font-size:14px;">${productId}</div>
      <div style="font-size:13px;color:#64748b;margin-top:4px;display:flex;align-items:center;gap:6px;">
        ${statusIcon} <span>${status}</span>
      </div>
      ${errText}
      <div style="margin-top:8px;">${dlBtn}</div>
    </div>
  </div>`;
}

function pollResults(ids) {
  const remaining = new Set(ids);

  async function check() {
    for (const id of [...remaining]) {
      try {
        const res = await fetch(`/api/manual/status/${id}`);
        const data = await res.json();

        const el = document.getElementById(`result-item-${id}`);
        if (el) {
          el.outerHTML = renderResultItem(id, data.product_id, data.status, data.thumbnail_url, data.error_message);
        }

        if (data.status === 'completed' || data.status === 'failed') {
          remaining.delete(id);
          if (data.status === 'completed') toast(`Generated: ${data.product_id}`, 'success');
        }
      } catch (e) { /* ignore */ }
    }

    if (remaining.size > 0) setTimeout(check, 2000);
  }

  setTimeout(check, 1500);
}

async function loadPrompts() {
  try {
    const prompts = await apiGet('/api/prompts');
    const sel = document.getElementById('manual-prompt-select');
    sel.innerHTML = '<option value="">Use default prompt</option>';
    prompts.forEach(p => {
      const opt = document.createElement('option');
      opt.value = p.id;
      opt.textContent = p.name + (p.is_default ? ' (default)' : '');
      sel.appendChild(opt);
    });
  } catch (e) { /* ignore */ }
}
