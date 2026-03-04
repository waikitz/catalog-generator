// settings.js — Settings modal & tunnel management
import { apiGet, apiPut, apiPost, toast } from './app.js';

export function initSettings() {
  const modal = document.getElementById('settings-modal');
  const openBtn = document.getElementById('settings-btn');
  const closeBtn = document.getElementById('settings-close');
  const saveBtn = document.getElementById('settings-save-btn');
  const testBtn = document.getElementById('settings-test-btn');
  const listModelsBtn = document.getElementById('settings-list-models-btn');
  const toggleKeyBtn = document.getElementById('toggle-api-key');
  const startTunnelBtn = document.getElementById('tunnel-start-btn');
  const stopTunnelBtn = document.getElementById('tunnel-stop-btn');
  const copyUrlBtn = document.getElementById('tunnel-copy-btn');
  const apiKeyInput = document.getElementById('settings-api-key');
  const modelInput = document.getElementById('settings-model');
  const testResult = document.getElementById('settings-test-result');
  const modelsListEl = document.getElementById('settings-models-list');
  const modelsItemsEl = document.getElementById('settings-models-items');

  // Open modal
  openBtn.addEventListener('click', () => {
    modal.style.display = 'flex';
    loadSettings();
  });

  // Close modal
  closeBtn.addEventListener('click', () => modal.style.display = 'none');
  modal.addEventListener('click', e => { if (e.target === modal) modal.style.display = 'none'; });

  // Toggle API key visibility
  toggleKeyBtn.addEventListener('click', () => {
    const isPass = apiKeyInput.type === 'password';
    apiKeyInput.type = isPass ? 'text' : 'password';
    toggleKeyBtn.textContent = isPass ? '🙈' : '👁';
  });

  // Save settings
  saveBtn.addEventListener('click', async () => {
    saveBtn.disabled = true;
    saveBtn.textContent = 'Saving…';
    try {
      await apiPut('/api/settings', {
        gemini_api_key: apiKeyInput.value || undefined,
        gemini_model: modelInput.value,
      });
      toast('Settings saved', 'success');
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      saveBtn.disabled = false;
      saveBtn.textContent = '💾 Save';
    }
  });

  // Test connection
  testBtn.addEventListener('click', async () => {
    testBtn.disabled = true;
    testBtn.textContent = 'Testing…';
    testResult.style.display = 'none';
    try {
      if (apiKeyInput.value) {
        await apiPut('/api/settings', {
          gemini_api_key: apiKeyInput.value,
          gemini_model: modelInput.value,
        });
      }
      const res = await apiPost('/api/settings/test-api', {});
      testResult.style.display = '';
      testResult.style.color = '#15803d';
      testResult.innerHTML = `✅ Connected to <strong>${res.model}</strong>`;
    } catch (e) {
      testResult.style.display = '';
      testResult.style.color = '#dc2626';
      testResult.innerHTML = `❌ ${e.message}`;
    } finally {
      testBtn.disabled = false;
      testBtn.textContent = '🧪 Test Connection';
    }
  });

  // List available models
  listModelsBtn.addEventListener('click', async () => {
    listModelsBtn.disabled = true;
    listModelsBtn.textContent = 'Loading…';
    modelsListEl.style.display = 'none';
    testResult.style.display = 'none';

    try {
      // Save key first if a new one was entered
      if (apiKeyInput.value.trim()) {
        await apiPut('/api/settings', {
          gemini_api_key: apiKeyInput.value.trim(),
          gemini_model: modelInput.value,
        });
      }
      const res = await apiGet('/api/settings/list-models');
      renderModelsList(res.models);
      modelsListEl.style.display = '';
      testResult.style.display = '';
      testResult.style.color = '#15803d';
      testResult.textContent = `✅ Found ${res.count} models. Click one below to select it.`;
    } catch (e) {
      testResult.style.display = '';
      testResult.style.color = '#dc2626';
      testResult.innerHTML = `❌ List models failed: <br/><code style="font-size:11px;word-break:break-all;">${e.message}</code>`;
    } finally {
      listModelsBtn.disabled = false;
      listModelsBtn.textContent = '📋 List Available Models';
    }
  });

  function renderModelsList(models) {
    // Show models that support generateContent
    const generateModels = models.filter(m =>
      m.supported_actions.some(a => a.toLowerCase().includes('generate'))
    );
    const others = models.filter(m =>
      !m.supported_actions.some(a => a.toLowerCase().includes('generate'))
    );

    const rows = [...generateModels, ...others].map(m => {
      const shortName = m.name.replace('models/', '');
      const canGenerate = m.supported_actions.some(a => a.toLowerCase().includes('generate'));
      return `<button
        style="text-align:left;padding:7px 10px;border-radius:6px;border:1px solid #e2e8f0;background:#fff;cursor:pointer;font-size:12px;transition:background 0.1s;display:flex;align-items:center;gap:8px;"
        onmouseover="this.style.background='#eff6ff'"
        onmouseout="this.style.background='#fff'"
        onclick="window._pickModel('${shortName}')"
      >
        <span style="font-weight:600;flex:1;">${shortName}</span>
        ${canGenerate ? '<span style="background:#dcfce7;color:#15803d;padding:1px 6px;border-radius:99px;font-size:11px;">generateContent</span>' : ''}
      </button>`;
    });

    modelsItemsEl.innerHTML = rows.join('') ||
      '<div style="font-size:13px;color:#94a3b8;padding:8px;">No models found</div>';
  }

  window._pickModel = function(name) {
    modelInput.value = name;
    modelsListEl.style.display = 'none';
    toast(`Model set to: ${name}`, 'info');
  };

  // Start tunnel
  startTunnelBtn.addEventListener('click', async () => {
    startTunnelBtn.disabled = true;
    startTunnelBtn.textContent = 'Starting…';
    try {
      const res = await apiPost('/api/settings/tunnel/start', {});
      updateTunnelUI(true, res.url);
      toast('Tunnel started: ' + res.url, 'success');
    } catch (e) {
      toast('Tunnel error: ' + e.message, 'error');
    } finally {
      startTunnelBtn.disabled = false;
      startTunnelBtn.textContent = '🌐 Start Tunnel';
    }
  });

  // Stop tunnel
  stopTunnelBtn.addEventListener('click', async () => {
    stopTunnelBtn.disabled = true;
    try {
      await apiPost('/api/settings/tunnel/stop', {});
      updateTunnelUI(false, null);
      toast('Tunnel stopped', 'info');
    } catch (e) {
      toast('Error: ' + e.message, 'error');
    } finally {
      stopTunnelBtn.disabled = false;
    }
  });

  // Copy URL
  copyUrlBtn.addEventListener('click', () => {
    const url = document.getElementById('tunnel-url-text').textContent;
    navigator.clipboard.writeText(url).then(() => toast('URL copied!', 'success'));
  });

  async function loadSettings() {
    try {
      const res = await apiGet('/api/settings');
      apiKeyInput.placeholder = res.gemini_api_key_set ? '(API key saved — enter new key to change)' : 'AIza…';
      apiKeyInput.value = '';
      modelInput.value = res.gemini_model || 'gemini-2.0-flash';
      updateTunnelUI(res.tunnel_active, res.tunnel_url);
    } catch (e) {
      // ignore
    }
  }

  function updateTunnelUI(active, url) {
    document.getElementById('tunnel-status-text').textContent = active ? '🟢 Active' : '⚫ Inactive';
    document.getElementById('tunnel-url-text').textContent = url || '';
    startTunnelBtn.disabled = active;
    stopTunnelBtn.disabled = !active;
    copyUrlBtn.style.display = active ? '' : 'none';
  }
}
