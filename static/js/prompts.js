// prompts.js — Prompt management page
import { apiGet, apiPost, apiPut, apiDelete, toast } from './app.js';

let prompts = [];

export function initPrompts() {
  document.getElementById('add-prompt-btn').addEventListener('click', () => openModal(null));
  document.getElementById('prompt-modal-close').addEventListener('click', closeModal);
  document.getElementById('prompt-modal-cancel').addEventListener('click', closeModal);
  document.getElementById('prompt-modal-save').addEventListener('click', savePrompt);

  document.getElementById('prompt-modal').addEventListener('click', e => {
    if (e.target.id === 'prompt-modal') closeModal();
  });

  window.addEventListener('prompts:refresh', loadPrompts);
  loadPrompts();
}

async function loadPrompts() {
  try {
    prompts = await apiGet('/api/prompts');
    renderPrompts();
  } catch (e) {
    toast('Failed to load prompts', 'error');
  }
}

function renderPrompts() {
  const list = document.getElementById('prompts-list');
  const empty = document.getElementById('prompts-empty');

  if (!prompts.length) {
    list.innerHTML = '';
    empty.style.display = '';
    return;
  }
  empty.style.display = 'none';

  list.innerHTML = prompts.map(p => `
    <div class="prompt-card ${p.is_default ? 'is-default' : ''}">
      <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:12px;flex-wrap:wrap;">
        <div style="flex:1;min-width:0;">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
            <span style="font-weight:700;font-size:15px;">${escapeHtml(p.name)}</span>
            ${p.is_default ? '<span class="badge badge-blue">⭐ Default</span>' : ''}
          </div>
          <p style="font-size:13px;color:#475569;margin:0;white-space:pre-wrap;word-break:break-word;max-height:80px;overflow:hidden;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;">${escapeHtml(p.content)}</p>
          <div style="font-size:11px;color:#94a3b8;margin-top:8px;">Created ${formatRelative(p.created_at)}</div>
        </div>
        <div style="display:flex;gap:6px;flex-shrink:0;flex-wrap:wrap;">
          ${!p.is_default ? `<button class="btn btn-secondary btn-sm" onclick="setDefault(${p.id})">⭐ Set Default</button>` : ''}
          <button class="btn btn-secondary btn-sm" onclick="editPrompt(${p.id})">✏️ Edit</button>
          <button class="btn btn-danger btn-sm" onclick="deletePrompt(${p.id})">🗑</button>
        </div>
      </div>
    </div>
  `).join('');
}

function openModal(promptData) {
  const modal = document.getElementById('prompt-modal');
  document.getElementById('prompt-modal-title').textContent = promptData ? 'Edit Prompt' : 'Add Prompt';
  document.getElementById('prompt-modal-id').value = promptData ? promptData.id : '';
  document.getElementById('prompt-modal-name').value = promptData ? promptData.name : '';
  document.getElementById('prompt-modal-content').value = promptData ? promptData.content : '';
  document.getElementById('prompt-modal-default').checked = promptData ? promptData.is_default : false;
  modal.style.display = 'flex';
  setTimeout(() => document.getElementById('prompt-modal-name').focus(), 100);
}

function closeModal() {
  document.getElementById('prompt-modal').style.display = 'none';
}

async function savePrompt() {
  const name = document.getElementById('prompt-modal-name').value.trim();
  const content = document.getElementById('prompt-modal-content').value.trim();
  const isDefault = document.getElementById('prompt-modal-default').checked;
  const id = document.getElementById('prompt-modal-id').value;

  if (!name) { toast('Please enter a prompt name', 'error'); return; }
  if (!content) { toast('Please enter prompt content', 'error'); return; }

  const saveBtn = document.getElementById('prompt-modal-save');
  saveBtn.disabled = true;
  saveBtn.textContent = 'Saving…';

  try {
    if (id) {
      await apiPut(`/api/prompts/${id}`, { name, content, is_default: isDefault });
      toast('Prompt updated', 'success');
    } else {
      await apiPost('/api/prompts', { name, content, is_default: isDefault });
      toast('Prompt created', 'success');
    }
    closeModal();
    loadPrompts();
  } catch (e) {
    toast(e.message, 'error');
  } finally {
    saveBtn.disabled = false;
    saveBtn.textContent = '💾 Save Prompt';
  }
}

// Global handlers
window.editPrompt = function(id) {
  const p = prompts.find(x => x.id === id);
  if (p) openModal(p);
};

window.deletePrompt = async function(id) {
  const p = prompts.find(x => x.id === id);
  if (!confirm(`Delete prompt "${p?.name}"?`)) return;
  try {
    await apiDelete(`/api/prompts/${id}`);
    toast('Prompt deleted', 'success');
    loadPrompts();
  } catch (e) {
    toast(e.message, 'error');
  }
};

window.setDefault = async function(id) {
  try {
    await apiPost(`/api/prompts/${id}/set-default`, {});
    toast('Default prompt updated', 'success');
    loadPrompts();
  } catch (e) {
    toast(e.message, 'error');
  }
};

function escapeHtml(str) {
  return str.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

function formatRelative(iso) {
  if (!iso) return '';
  const diff = Date.now() - new Date(iso).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}
