// static/js/admin_trainer.js
(function () {
  'use strict';

  const pageEl = document.getElementById('trainerPageEl');
  if (!pageEl) return;

  const urlsRoot = document.getElementById('trainer-api-urls');
  if (!urlsRoot) return;

  const URLS = {
    trainerList: urlsRoot.dataset.listUrl,
    trainerDelete: urlsRoot.dataset.deleteUrl,
    trainerDownload: urlsRoot.dataset.downloadUrl,
    tpoList: urlsRoot.dataset.tpoListUrl,
    tpoDelete: urlsRoot.dataset.tpoDeleteUrl,
    resend: urlsRoot.dataset.resendUrl,
  };

  const trainerTbody = document.querySelector('#trainerTable tbody');
  const tpoTbody = document.querySelector('#tpoTable tbody');
  const cardsGrid = document.getElementById('trainerCardsGrid');
  const trainerTableWrapper = document.getElementById('trainerTableWrapper');
  const tpoTableWrapper = document.getElementById('tpoTableWrapper');

  const searchInput = document.getElementById('trainerSearch');
  const authStatusFilter = document.getElementById('authStatusFilter');
  const refreshBtn = document.getElementById('refreshBtn');
  const viewGridBtn = document.getElementById('viewGridBtn');
  const viewTableBtn = document.getElementById('viewTableBtn');

  const switchTrainersBtn = document.getElementById('switchTrainersBtn');
  const switchTposBtn = document.getElementById('switchTposBtn');
  const hubTitle = document.getElementById('hubTitle');
  const hubSubtitle = document.getElementById('hubSubtitle');

  let paginationEl = document.getElementById('trainerPagination');
  if (!paginationEl) {
    paginationEl = document.createElement('div');
    paginationEl.id = 'trainerPagination';
    paginationEl.className = 'pagination-container table-footer-controls';
    pageEl.appendChild(paginationEl);
  }

  // ---------------- State ----------------
  const initialQueryTab = new URLSearchParams(window.location.search).get('tab');
  let activeRole = initialQueryTab === 'tpo' ? 'tpo' : 'trainer'; // 'trainer' | 'tpo'
  let RECORDS = [];
  let FILTER = '';
  let AUTH_FILTER = 'all';
  let currentPage = 1;
  const perPage = 12;
  let viewMode = localStorage.getItem('trainer_view_mode') || 'grid';
  let isLoading = false;

  let pageMeta = {
    page: 1,
    num_pages: 1,
    total: 0,
    has_next: false,
    has_prev: false,
  };

  // ---------------- Utilities ----------------
  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function getCsrfFromCookie(name = 'csrftoken') {
    const input = document.querySelector('[name=csrfmiddlewaretoken]');
    if (input && input.value) return input.value;
    const cookies = (document.cookie || '').split(';');
    for (const c of cookies) {
      const [k, v] = c.trim().split('=');
      if (k === name) return decodeURIComponent(v || '');
    }
    return '';
  }

  function toast(msg, type = 'info') {
    const container = document.querySelector('.toast-container');
    if (!container) return;
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.setAttribute('role', type === 'error' ? 'alert' : 'status');
    el.textContent = msg;
    container.appendChild(el);
    setTimeout(() => {
      el.classList.add('toast-fade-out');
      setTimeout(() => el.remove(), 400);
    }, 3500);
  }

  function replaceIdInUrl(url, id) {
    return String(url).replace(/00000000-0000-0000-0000-000000000000/g, String(id));
  }

  function debounce(fn, wait = 250) {
    let t;
    return (...args) => {
      clearTimeout(t);
      t = setTimeout(() => fn.apply(null, args), wait);
    };
  }

  const AVATAR_GRADIENTS = [
    'linear-gradient(135deg, #008037 0%, #10b981 100%)',
    'linear-gradient(135deg, #090d0b 0%, #334155 100%)',
    'linear-gradient(135deg, #047857 0%, #065f46 100%)',
    'linear-gradient(135deg, #1e293b 0%, #008037 100%)',
  ];

  function getAvatarStyle(name) {
    let hash = 0;
    const str = name || 'US';
    for (let i = 0; i < str.length; i++) {
      hash = str.charCodeAt(i) + ((hash << 5) - hash);
    }
    return AVATAR_GRADIENTS[Math.abs(hash) % AVATAR_GRADIENTS.length];
  }

  function getInitials(name) {
    if (!name) return activeRole === 'tpo' ? 'TP' : 'TR';
    const parts = name.split(/\s+/).filter(Boolean);
    if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
    return parts[0].slice(0, 2).toUpperCase();
  }

  function emailStatusPillHtml(rec) {
    const raw = String(rec.email_status || 'Pending');
    const tok = raw.toLowerCase();
    let cls = 'pill-pending';
    if (tok === 'sent' || tok === 'verified') cls = 'pill-verified';
    else if (tok === 'failed') cls = 'pill-failed';
    const ts = rec.email_sent_at && rec.email_sent_at !== '-' ? ` · ${escapeHtml(rec.email_sent_at)}` : '';
    return `<span class="status-pill ${cls}">${escapeHtml(raw)}${ts}</span>`;
  }

  function passwordStatusPillHtml(rec) {
    if (rec.password_set && rec.is_active) {
      return `<span class="status-pill pill-verified">Password Set (Active)</span>`;
    }
    if (rec.password_set) {
      return `<span class="status-pill pill-pending">Password Set (Inactive)</span>`;
    }
    return `<span class="status-pill pill-pending">Pending Setup</span>`;
  }

  function matchesAuthFilter(rec) {
    if (AUTH_FILTER === 'pending') return !rec.password_set || !rec.is_verified || !rec.is_active;
    if (AUTH_FILTER === 'verified') return Boolean(rec.password_set && rec.is_verified && rec.is_active);
    if (AUTH_FILTER === 'failed') return String(rec.email_status || '').toLowerCase() === 'failed';
    return true;
  }

  function getFilteredRecords() {
    return RECORDS.filter(matchesAuthFilter);
  }

  function setLoader(state = true) {
    if (!state) return;
    const roleWord = activeRole === 'tpo' ? 'TPO' : 'trainer';
    if (viewMode === 'grid' && cardsGrid) {
      cardsGrid.innerHTML = `
        <div class="loading-td" style="grid-column: 1 / -1;">
          <div class="loader-wrapper">
            <div class="spinner"></div>
            <p>Querying ${roleWord} database profiles...</p>
          </div>
        </div>
      `;
    } else {
      const targetBody = activeRole === 'tpo' ? tpoTbody : trainerTbody;
      const cols = activeRole === 'tpo' ? 8 : 9;
      if (targetBody) {
        targetBody.innerHTML = `
          <tr>
            <td colspan="${cols}" class="loading-td">
              <div class="loader-wrapper">
                <div class="spinner"></div>
                <p>Querying ${roleWord} database profiles...</p>
              </div>
            </td>
          </tr>
        `;
      }
    }
  }

  // ---------------- Role Header & Tab Sync ----------------
  function syncRoleSwitchUI() {
    const isTpo = activeRole === 'tpo';
    if (switchTrainersBtn) {
      switchTrainersBtn.classList.toggle('active-role', !isTpo);
      switchTrainersBtn.setAttribute('aria-selected', String(!isTpo));
    }
    if (switchTposBtn) {
      switchTposBtn.classList.toggle('active-role', isTpo);
      switchTposBtn.setAttribute('aria-selected', String(isTpo));
    }
    if (hubTitle) {
      hubTitle.textContent = isTpo ? 'TPO Management Hub' : 'Trainer Management Hub';
    }
    if (hubSubtitle) {
      hubSubtitle.textContent = isTpo
        ? 'Inspect Placement Officer email IDs, password setup status, resend verification emails, and manage TPO accounts.'
        : 'Configure trainer credentials, inspect password setup status, resend verification emails, and manage accounts.';
    }
    if (searchInput) {
      searchInput.placeholder = isTpo
        ? 'Search by TPO name, email, mobile or college...'
        : 'Search by name, email, domain or skill...';
    }
  }

  // ---------------- Rendering: Cards Grid ----------------
  function createActionFooter(rec) {
    const footerActions = document.createElement('div');
    footerActions.className = 'trainer-card-footer';

    const leftGroup = document.createElement('div');
    leftGroup.className = 'card-action-btns';

    if (activeRole === 'trainer') {
      if (rec.profile_pdf_url) {
        const viewLink = document.createElement('a');
        viewLink.href = rec.profile_pdf_url;
        viewLink.target = '_blank';
        viewLink.rel = 'noopener';
        viewLink.className = 'btn btn-primary-sm btn-icon-left';
        viewLink.textContent = 'View PDF';
        leftGroup.appendChild(viewLink);
      } else {
        const noPdf = document.createElement('span');
        noPdf.className = 'badge';
        noPdf.style.background = '#f1f5f9';
        noPdf.style.color = '#64748b';
        noPdf.textContent = 'No PDF';
        leftGroup.appendChild(noPdf);
      }
    } else {
      const stateTag = document.createElement('span');
      stateTag.className = `status-pill ${rec.password_set && rec.is_active ? 'pill-verified' : 'pill-pending'}`;
      stateTag.textContent = rec.password_set && rec.is_active ? 'Verified' : 'Setup Pending';
      leftGroup.appendChild(stateTag);
    }

    const rightGroup = document.createElement('div');
    rightGroup.className = 'card-action-btns';

    if (rec.can_resend_verification) {
      const resendBtn = document.createElement('button');
      resendBtn.type = 'button';
      resendBtn.className = 'btn-resend-email';
      resendBtn.textContent = 'Resend Email';
      resendBtn.addEventListener('click', () => resendVerification(rec, resendBtn));
      rightGroup.appendChild(resendBtn);
    }

    const delBtn = document.createElement('button');
    delBtn.type = 'button';
    delBtn.className = 'btn btn-neutral-sm';
    delBtn.style.color = '#dc2626';
    delBtn.style.border = '1px solid #fecaca';
    delBtn.style.background = '#fef2f2';
    delBtn.textContent = 'Delete';
    delBtn.addEventListener('click', () => deleteAccount(rec));
    rightGroup.appendChild(delBtn);

    footerActions.append(leftGroup, rightGroup);
    return footerActions;
  }

  function renderAuthStatusPanel(rec) {
    const panel = document.createElement('div');
    panel.className = 'auth-status-panel';
    panel.innerHTML = `
      <div class="auth-status-row">
        <span class="auth-status-lbl">Email</span>
        ${emailStatusPillHtml(rec)}
      </div>
      <div class="auth-status-row">
        <span class="auth-status-lbl">Password</span>
        ${passwordStatusPillHtml(rec)}
      </div>
      <div class="auth-status-row">
        <span class="auth-status-lbl">Logins</span>
        <span class="auth-status-sub">${Number(rec.login_count || 0)} · Last: ${escapeHtml(rec.last_login || 'Never')}</span>
      </div>
    `;
    return panel;
  }

  function renderCards(rows) {
    if (!cardsGrid) return;
    cardsGrid.innerHTML = '';

    const roleLabel = activeRole === 'tpo' ? 'TPOs' : 'trainers';
    if (!rows.length) {
      cardsGrid.innerHTML = `
        <div class="no-data-td" style="grid-column: 1 / -1;">
          <div class="no-data-wrapper">
            <span class="no-data-icon"><svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.5" style="display: inline-block; vertical-align: middle;"><path stroke-linecap="round" stroke-linejoin="round" d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z" /></svg></span>
            <p>${FILTER || AUTH_FILTER !== 'all' ? `No ${roleLabel} match your filters.` : `No ${roleLabel} registered yet.`}</p>
          </div>
        </div>
      `;
      return;
    }

    rows.forEach(rec => {
      const card = document.createElement('div');
      card.className = 'trainer-card card card-hover animate-slide-up';

      const avatarDiv = document.createElement('div');
      avatarDiv.className = 'trainer-avatar-circle';
      avatarDiv.style.background = getAvatarStyle(rec.name);
      avatarDiv.textContent = getInitials(rec.name);

      const nameH3 = document.createElement('h3');
      nameH3.textContent = rec.name || '—';

      const emailP = document.createElement('p');
      emailP.className = 'trainer-email';
      const mobileNote = rec.mobile_number && rec.mobile_number !== '-' ? `<br><span style="font-size:12px;color:#475569;">${escapeHtml(rec.mobile_number)}</span>` : '';
      emailP.innerHTML = `<a href="mailto:${escapeHtml(rec.email)}">${escapeHtml(rec.email || '—')}</a>${mobileNote}`;

      card.append(avatarDiv, nameH3, emailP);

      if (activeRole === 'tpo') {
        const colBadge = document.createElement('div');
        colBadge.className = 'tpo-college-pill';
        colBadge.textContent = rec.college_name || 'Unassigned College';
        card.appendChild(colBadge);
      } else {
        const summaryDiv = document.createElement('div');
        summaryDiv.className = 'trainer-skills-block';
        summaryDiv.innerHTML = `
          <span class="block-label">Skills Overview:</span>
          <p>${escapeHtml(rec.skill_summary || 'No skills summary provided.')}</p>
        `;
        card.appendChild(summaryDiv);

        const domainsDiv = document.createElement('div');
        domainsDiv.className = 'trainer-domains-block';
        const domains = Array.isArray(rec.domains) ? rec.domains : [];
        const subs = Array.isArray(rec.subdomains) ? rec.subdomains : [];
        const allTags = [...domains, ...subs].filter(Boolean);
        if (allTags.length) {
          allTags.forEach(tag => {
            const tagSpan = document.createElement('span');
            tagSpan.className = 'text-tag';
            tagSpan.textContent = tag;
            domainsDiv.appendChild(tagSpan);
          });
        } else {
          domainsDiv.innerHTML = '<span class="text-tag" style="background:#f1f5f9; color:#64748b;">No domains configured</span>';
        }
        card.appendChild(domainsDiv);
      }

      card.append(renderAuthStatusPanel(rec), createActionFooter(rec));
      cardsGrid.appendChild(card);
    });
  }

  // ---------------- Rendering: Tables ----------------
  function renderTrainerTable(rows) {
    if (!trainerTbody) return;
    trainerTbody.innerHTML = '';

    if (!rows.length) {
      trainerTbody.innerHTML = `
        <tr><td colspan="9" class="no-data-td"><div class="no-data-wrapper"><p>${FILTER || AUTH_FILTER !== 'all' ? 'No trainers match your filters.' : 'No trainer profiles registered yet.'}</p></div></td></tr>
      `;
      return;
    }

    const startIndex = (pageMeta.page - 1) * perPage;
    rows.forEach((t, idx) => {
      const tr = document.createElement('tr');
      tr.className = 'hover-row-effect';

      const domains = Array.isArray(t.domains) ? t.domains : [];
      const subs = Array.isArray(t.subdomains) ? t.subdomains : [];
      const tagsHtml = [...domains, ...subs].filter(Boolean).map(tag => `<span class="text-tag">${escapeHtml(tag)}</span>`).join(' ');

      tr.innerHTML = `
        <td style="text-align:center;font-weight:700;">${startIndex + idx + 1}</td>
        <td class="td-bold">${escapeHtml(t.name || '—')}</td>
        <td>
          <a href="mailto:${escapeHtml(t.email)}">${escapeHtml(t.email || '—')}</a>
          ${t.mobile_number && t.mobile_number !== '-' ? `<div style="font-size:11.5px;color:#475569;">${escapeHtml(t.mobile_number)}</div>` : ''}
        </td>
        <td>
          <div style="font-weight:600;margin-bottom:4px;">${escapeHtml(t.skill_summary || '—')}</div>
          <div>${tagsHtml}</div>
        </td>
        <td>${emailStatusPillHtml(t)}</td>
        <td>${passwordStatusPillHtml(t)}</td>
        <td style="text-align:center;">
          <strong>${Number(t.login_count || 0)}</strong>
          <div style="font-size:11px;color:#475569;">${escapeHtml(t.last_login || 'Never')}</div>
        </td>
        <td style="text-align:center;">
          ${t.profile_pdf_url
            ? `<a href="${escapeHtml(t.profile_pdf_url)}" target="_blank" rel="noopener" class="btn btn-primary-sm">View PDF</a>`
            : `<span class="badge" style="background:#f1f5f9; color:#64748b;">No PDF</span>`}
        </td>
        <td style="text-align:center;">
          <div class="card-action-btns">
            ${t.can_resend_verification ? `<button type="button" class="btn-resend-email" data-resend-id="${escapeHtml(t.id)}">Resend Email</button>` : ''}
            <button type="button" class="btn btn-neutral-sm" data-delete-id="${escapeHtml(t.id)}" style="color:#dc2626;border:1px solid #fecaca;background:#fef2f2;">Delete</button>
          </div>
        </td>
      `;

      tr.querySelector('button[data-resend-id]')?.addEventListener('click', (e) => resendVerification(t, e.currentTarget));
      tr.querySelector('button[data-delete-id]')?.addEventListener('click', () => deleteAccount(t));
      trainerTbody.appendChild(tr);
    });
  }

  function renderTpoTable(rows) {
    if (!tpoTbody) return;
    tpoTbody.innerHTML = '';

    if (!rows.length) {
      tpoTbody.innerHTML = `
        <tr><td colspan="8" class="no-data-td"><div class="no-data-wrapper"><p>${FILTER || AUTH_FILTER !== 'all' ? 'No TPOs match your filters.' : 'No TPO profiles registered yet.'}</p></div></td></tr>
      `;
      return;
    }

    const startIndex = (pageMeta.page - 1) * perPage;
    rows.forEach((tp, idx) => {
      const tr = document.createElement('tr');
      tr.className = 'hover-row-effect';

      tr.innerHTML = `
        <td style="text-align:center;font-weight:700;">${startIndex + idx + 1}</td>
        <td class="td-bold">${escapeHtml(tp.name || '—')}</td>
        <td>
          <a href="mailto:${escapeHtml(tp.email)}">${escapeHtml(tp.email || '—')}</a>
          ${tp.mobile_number && tp.mobile_number !== '-' ? `<div style="font-size:11.5px;color:#475569;">${escapeHtml(tp.mobile_number)}</div>` : ''}
        </td>
        <td><span class="tpo-college-pill" style="margin:0;">${escapeHtml(tp.college_name || 'Unassigned')}</span></td>
        <td>${emailStatusPillHtml(tp)}</td>
        <td>${passwordStatusPillHtml(tp)}</td>
        <td style="text-align:center;">
          <strong>${Number(tp.login_count || 0)}</strong>
          <div style="font-size:11px;color:#475569;">${escapeHtml(tp.last_login || 'Never')}</div>
        </td>
        <td style="text-align:center;">
          <div class="card-action-btns">
            ${tp.can_resend_verification ? `<button type="button" class="btn-resend-email" data-resend-id="${escapeHtml(tp.id)}">Resend Email</button>` : ''}
            <button type="button" class="btn btn-neutral-sm" data-delete-id="${escapeHtml(tp.id)}" style="color:#dc2626;border:1px solid #fecaca;background:#fef2f2;">Delete</button>
          </div>
        </td>
      `;

      tr.querySelector('button[data-resend-id]')?.addEventListener('click', (e) => resendVerification(tp, e.currentTarget));
      tr.querySelector('button[data-delete-id]')?.addEventListener('click', () => deleteAccount(tp));
      tpoTbody.appendChild(tr);
    });
  }

  function renderPagination() {
    if (!paginationEl) return;
    const { page, num_pages, has_prev, has_next, total } = pageMeta;
    paginationEl.innerHTML = '';

    if (num_pages <= 1) {
      paginationEl.style.display = 'none';
      return;
    }
    paginationEl.style.display = 'flex';

    const roleLabel = activeRole === 'tpo' ? 'TPOs' : 'trainers';
    const infoDiv = document.createElement('div');
    infoDiv.className = 'pagination-info';
    const startIndex = (page - 1) * perPage + 1;
    const endIndex = Math.min(startIndex + perPage - 1, total);
    infoDiv.textContent = total > 0 ? `Showing ${startIndex} to ${endIndex} of ${total} ${roleLabel}` : `No ${roleLabel}`;
    paginationEl.appendChild(infoDiv);

    const controlsDiv = document.createElement('div');
    controlsDiv.className = 'pagination-controls';

    const prevBtn = document.createElement('button');
    prevBtn.className = `btn btn-neutral-sm ${!has_prev ? 'disabled' : ''}`;
    prevBtn.disabled = !has_prev;
    prevBtn.innerHTML = '&larr; Prev';
    prevBtn.addEventListener('click', () => {
      if (has_prev) {
        currentPage = Math.max(1, page - 1);
        loadAccounts();
      }
    });
    controlsDiv.appendChild(prevBtn);

    const maxPages = 5;
    let startPage = Math.max(1, page - Math.floor(maxPages / 2));
    const endPage = Math.min(num_pages, startPage + maxPages - 1);
    if (endPage - startPage + 1 < maxPages) {
      startPage = Math.max(1, endPage - maxPages + 1);
    }

    for (let i = startPage; i <= endPage; i++) {
      const pageBtn = document.createElement('button');
      pageBtn.className = `btn btn-neutral-sm ${i === page ? 'active-page' : ''}`;
      pageBtn.textContent = i;
      pageBtn.addEventListener('click', () => {
        currentPage = i;
        loadAccounts();
      });
      controlsDiv.appendChild(pageBtn);
    }

    const nextBtn = document.createElement('button');
    nextBtn.className = `btn btn-neutral-sm ${!has_next ? 'disabled' : ''}`;
    nextBtn.disabled = !has_next;
    nextBtn.innerHTML = 'Next &rarr;';
    nextBtn.addEventListener('click', () => {
      if (has_next) {
        currentPage = Math.min(num_pages, page + 1);
        loadAccounts();
      }
    });
    controlsDiv.appendChild(nextBtn);

    paginationEl.appendChild(controlsDiv);
  }

  function syncViewToggleUI() {
    const isGrid = viewMode === 'grid';
    if (cardsGrid) cardsGrid.style.display = isGrid ? 'grid' : 'none';
    if (trainerTableWrapper) trainerTableWrapper.style.display = (!isGrid && activeRole === 'trainer') ? 'block' : 'none';
    if (tpoTableWrapper) tpoTableWrapper.style.display = (!isGrid && activeRole === 'tpo') ? 'block' : 'none';

    if (viewGridBtn) viewGridBtn.className = isGrid ? 'btn btn-primary toggle-btn active-toggle' : 'btn btn-neutral toggle-btn';
    if (viewTableBtn) viewTableBtn.className = !isGrid ? 'btn btn-primary toggle-btn active-toggle' : 'btn btn-neutral toggle-btn';
  }

  function render() {
    syncRoleSwitchUI();
    syncViewToggleUI();
    const visibleRows = getFilteredRecords();
    if (viewMode === 'grid') {
      renderCards(visibleRows);
    } else if (activeRole === 'tpo') {
      renderTpoTable(visibleRows);
    } else {
      renderTrainerTable(visibleRows);
    }
    renderPagination();
  }

  // ---------------- Data Loading & Account Actions ----------------
  async function loadAccounts() {
    if (isLoading) return;
    isLoading = true;
    if (refreshBtn) refreshBtn.disabled = true;
    syncRoleSwitchUI();
    syncViewToggleUI();
    setLoader(true);

    try {
      const baseListUrl = activeRole === 'tpo' ? URLS.tpoList : URLS.trainerList;
      const url = new URL(baseListUrl, window.location.origin);
      if (FILTER) url.searchParams.set('q', FILTER);
      url.searchParams.set('page', String(currentPage));
      url.searchParams.set('per_page', String(perPage));

      const res = await fetch(url.toString(), { credentials: 'same-origin' });
      if (!res.ok) throw new Error(`List failed: ${res.status}`);

      const data = await res.json();
      RECORDS = data.results || [];
      pageMeta = {
        page: data.page || 1,
        num_pages: data.num_pages || 1,
        total: data.total || 0,
        has_next: Boolean(data.has_next),
        has_prev: Boolean(data.has_prev),
      };

      render();
    } catch (e) {
      console.error(e);
      toast(`Unable to load ${activeRole === 'tpo' ? 'TPO' : 'trainer'} profiles.`, 'error');
    } finally {
      isLoading = false;
      if (refreshBtn) refreshBtn.disabled = false;
    }
  }

  async function resendVerification(rec, btnEl) {
    if (!rec?.id || !URLS.resend) return;
    const origText = btnEl ? btnEl.textContent : 'Resend Email';
    if (btnEl) {
      btnEl.disabled = true;
      btnEl.textContent = 'Sending...';
    }
    try {
      const res = await fetch(URLS.resend, {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': getCsrfFromCookie(),
        },
        body: JSON.stringify({ user_id: rec.id, role: activeRole }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data.status === 'success') {
        toast(data.message || `Verification email sent to ${rec.email}.`, 'success');
        loadAccounts();
      } else {
        toast(data.message || 'Could not resend verification email.', 'error');
        if (btnEl) {
          btnEl.disabled = false;
          btnEl.textContent = origText;
        }
      }
    } catch (e) {
      console.error(e);
      toast('Network error while sending verification email.', 'error');
      if (btnEl) {
        btnEl.disabled = false;
        btnEl.textContent = origText;
      }
    }
  }

  async function deleteAccount(rec) {
    if (!rec?.id) return;
    const label = activeRole === 'tpo' ? 'TPO' : 'trainer';
    if (!confirm(`Are you sure you want to delete this ${label} profile (${rec.email})? This action is irreversible.`)) {
      return;
    }
    try {
      const tpl = activeRole === 'tpo' ? URLS.tpoDelete : URLS.trainerDelete;
      const res = await fetch(replaceIdInUrl(tpl, rec.id), {
        method: 'DELETE',
        headers: { 'X-CSRFToken': getCsrfFromCookie() },
        credentials: 'same-origin',
      });
      if (!res.ok) throw new Error(`Deletion failed: ${res.status}`);
      toast(`${activeRole === 'tpo' ? 'TPO' : 'Trainer'} profile removed.`, 'success');
      loadAccounts();
    } catch (e) {
      console.error(e);
      toast(`Failed to remove ${label} profile.`, 'error');
    }
  }

  function switchRole(newRole) {
    if (newRole === activeRole) return;
    activeRole = newRole;
    FILTER = '';
    AUTH_FILTER = 'all';
    if (searchInput) searchInput.value = '';
    if (authStatusFilter) authStatusFilter.value = 'all';
    currentPage = 1;
    loadAccounts();
  }

  // ---------------- Event Listeners ----------------
  switchTrainersBtn?.addEventListener('click', () => switchRole('trainer'));
  switchTposBtn?.addEventListener('click', () => switchRole('tpo'));

  if (searchInput) {
    searchInput.addEventListener('input', debounce(() => {
      FILTER = searchInput.value.trim();
      currentPage = 1;
      loadAccounts();
    }, 350));
  }

  authStatusFilter?.addEventListener('change', () => {
    AUTH_FILTER = authStatusFilter.value || 'all';
    render();
  });

  refreshBtn?.addEventListener('click', () => {
    toast('Syncing records...');
    loadAccounts();
  });

  viewGridBtn?.addEventListener('click', () => {
    if (viewMode === 'grid') return;
    viewMode = 'grid';
    localStorage.setItem('trainer_view_mode', 'grid');
    render();
  });

  viewTableBtn?.addEventListener('click', () => {
    if (viewMode === 'table') return;
    viewMode = 'table';
    localStorage.setItem('trainer_view_mode', 'table');
    render();
  });

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') {
      loadAccounts();
    }
  });

  // ---------------- Init ----------------
  loadAccounts();
})();
