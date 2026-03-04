// settings.js — Settings modal & tunnel management
import { apiGet, apiPut, apiPost, toast } from './app.js';

export function initSettings() {
  const modal = document.getElementById('settings-modal');
  const openBtn = document.getElementById('settings-btn');
  const closeBtn = document.getElementById('settings-close');
  const saveBtn = document.getElementById('settings-save-btn');
  const testBtn = document.getElementById('settings-test-btn');
  const toggleKeyBtn = document.getElementById('toggle-api-key');
  const startTunnelBtn = document.getElementById('tunnel-start-btn');
  const stopTunnelBtn = document.getElementById('tunnel-stop-btn');
  const copyUrlBtn = document.getElementById('tunnel-copy-btn');
  const apiKeyInput = document.getElementById('settings-api-key');
  const modelInput = document.getElementById('settings-model');
  const testResult = document.getElementById('settings-test-result');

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
        gemini_api_key: apiKeyInput.value,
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
      // Save current values first
      await apiPut('/api/settings', {
        gemini_api_key: apiKeyInput.value,
        gemini_model: modelInput.value,
      });
      const res = await apiPost('/api/settings/test-api', {});
      testResult.style.display = '';
      testResult.style.color = '#15803d';
      testResult.innerHTML = `✅ Connected to <strong>${res.model}</strong>`;
    } catch (e) {
      testResult.style.display = '';
      testResult.style.color = '#dc2626';
      testResult.textContent = `❌ ${e.message}`;
    } finally {
      testBtn.disabled = false;
      testBtn.textContent = '🧪 Test Connection';
    }
  });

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
      apiKeyInput.placeholder = res.gemini_api_key_set ? '●●●●●●●●●●' + (res.gemini_api_key || '') : 'AIza…';
      apiKeyInput.value = '';
      modelInput.value = res.gemini_model || 'gemini-3-pro';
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
