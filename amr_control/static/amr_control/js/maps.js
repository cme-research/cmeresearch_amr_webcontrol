// Maps card on the navigation page: shows the robot's current and saved maps
// and asks for confirmation before anything that discards an unsaved map.
(function () {
  'use strict';
  const card = document.getElementById('maps-card');
  if (!card) return;
  const el = (id) => document.getElementById(id);
  const current = el('maps-current'), result = el('maps-result'), list = el('maps-list');
  const saveBtn = el('maps-save-btn'), navBtn = el('maps-navigate-btn'), newBtn = el('maps-new-btn');
  const loadForm = el('maps-load-form');
  let status = { available: false };
  let busy = false;      // save & navigate is running, the page reloads after it
  let shown = null;      // last rendered list, to leave the DOM alone between changes

  function emptyRow(text) {
    const li = document.createElement('li');
    li.className = 'list-group-item text-muted';
    li.textContent = text;
    list.replaceChildren(li);
  }

  function renderList() {
    const key = JSON.stringify([status.available, status.mode, status.map_name, status.maps]);
    if (key === shown) return;
    shown = key;
    if (!status.available) return emptyRow('Navigation is not running.');
    if (!status.maps.length) return emptyRow('No saved maps yet.');
    list.replaceChildren(...status.maps.map((map) => {
      const active = status.mode === 'localization' && status.map_name === map.name;
      const li = document.createElement('li');
      li.className = 'list-group-item d-flex justify-content-between align-items-center gap-2';
      const label = document.createElement('span');
      const date = document.createElement('span');
      date.className = 'small text-muted ms-2';
      date.textContent = String(map.saved_at || '').replace('T', ' ').slice(0, 16);
      label.append(map.name, date);
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn btn-primary btn-sm';
      btn.textContent = active ? 'Loaded' : 'Load';
      btn.setAttribute('aria-label', btn.textContent + ' ' + map.name);
      btn.disabled = active;
      btn.addEventListener('click', () => load(map.name));
      li.append(label, btn);
      return li;
    }));
  }

  function render() {
    const mapping = status.available && status.mode === 'mapping';
    current.textContent = !status.available ? 'navigation is not running'
      : status.locating ? `${status.map_name}: locating the robot…`
      : mapping ? 'recording a new map' : (status.map_id || `${status.map_name} (not usable)`);
    saveBtn.disabled = !mapping || !status.map_available || status.saving;
    navBtn.disabled = saveBtn.disabled;
    newBtn.disabled = !status.available;
    renderList();

    const last = status.available ? status.last_result : null;
    if (status.saving) {
      result.hidden = false;
      result.className = 'small mb-3 text-muted';
      result.textContent = 'Saving map…';
    } else if (last && !last.ok && status.mode === 'localization') {
      result.hidden = false;
      result.className = 'small mb-3 text-danger';
      result.textContent = last.message;
    } else if (last && card.dataset.saveId && last.id === card.dataset.saveId) {
      result.hidden = false;
      result.className = 'small mb-3 ' + (last.ok ? 'text-success' : 'text-danger');
      result.textContent = last.message;
    } else {
      result.hidden = true;
    }
  }

  const warning = () => (status.mode === 'mapping'
    ? '\n\nThe map being recorded is lost unless you saved it.' : '');

  function load(name) {
    if (!confirm(`Load map "${name}"? Navigation restarts. The robot must be where the map was started.${warning()}`)) return;
    loadForm.elements.map_name.value = name;
    loadForm.submit();
  }

  el('maps-new-form').addEventListener('submit', (e) => {
    if (!confirm(`Start a new map? Navigation restarts.${warning()}`)) e.preventDefault();
  });

  el('maps-save-form').addEventListener('submit', (e) => {
    if (e.submitter !== navBtn) return;
    if (!confirm('Save the map, stop mapping and navigate on it? Navigation restarts. Don\'t move the robot meanwhile.')) {
      e.preventDefault();
      return;
    }
    // After the form data was collected: a disabled button is not submitted.
    setTimeout(() => {
      saveBtn.disabled = navBtn.disabled = newBtn.disabled = true;
      busy = true;
      result.hidden = false;
      result.className = 'small mb-3 text-muted';
      result.textContent = 'Saving the map and restarting navigation…';
    });
  });

  async function poll() {
    if (busy) return;
    try {
      const resp = await fetch(card.dataset.statusUrl, { headers: { Accept: 'application/json' } });
      if (!resp.ok || resp.redirected) throw new Error(resp.status);
      status = await resp.json();
    } catch (e) {
      status = { available: false };
    }
    if (!busy) render();
    setTimeout(poll, 2000);
  }
  poll();
})();
