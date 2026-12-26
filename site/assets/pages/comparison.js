/* The complete comparison stays in the document; controls filter table rows and columns. */
(() => {
  'use strict';
  const app = document.querySelector('.comparison-app');
  if (!app) return;
  document.getElementById('comparison-city')?.addEventListener('change', event => {
    const destination = new URL(event.target.value, location.origin);
    const current = new URLSearchParams(location.search);
    for (const key of ['topics', 'topic', 'q', 'compare']) {
      if (current.has(key)) destination.searchParams.set(key, current.get(key));
    }
    location.assign(destination.href);
  });
  const input = document.getElementById('comparison-search');
  const topicFilters = Array.from(document.querySelectorAll('[data-topic-filter]'));
  const topicLabel = document.getElementById('selected-topic-label');
  const topicSelection = document.getElementById('topic-selection');
  const comparable = document.getElementById('only-comparable');
  const clearSearch = document.getElementById('clear-search');
  const scroller = document.querySelector('.comparison-table-scroll');
  const stickyHead = document.querySelector('.mobile-sticky-head');
  const stickyHeadInner = stickyHead?.querySelector('.mobile-sticky-head-inner');
  const tableHint = document.querySelector('.table-hint');
  const siteNav = document.querySelector('.site-nav');
  const stickyHeadHeight = () => stickyHead?.offsetHeight || (mobile.matches ? 58 : 0);
  const stickyContext = document.getElementById('mobile-sticky-context');
  const sections = Array.from(document.querySelectorAll('.comparison-topic'));
  const filters = Array.from(document.querySelectorAll('[data-candidate-filter]'));
  const columns = Array.from(document.querySelectorAll('[data-candidate]'));
  const mobile = window.matchMedia('(max-width: 699px)');
  const resetScroll = (fromInput = false) => {
    if (!mobile.matches) { scroller.scrollTop = 0; return; }
    if (fromInput) return;
    const top = scroller.getBoundingClientRect().top;
    const scrollY = Number.isFinite(window.scrollY) ? window.scrollY : 0;
    if (top < stickyHeadHeight() && typeof window.scrollTo === 'function') window.scrollTo({ top: Math.max(0, top + scrollY - stickyHeadHeight() - 8), behavior: 'smooth' });
  };
  const params = new URLSearchParams(location.search);
  const selected = params.get('candidates')?.split(',').filter(id => filters.some(f => f.dataset.candidateFilter === id));
  if (selected?.length) filters.forEach(f => { f.checked = selected.includes(f.dataset.candidateFilter); });
  const initialTopics = (params.get('topics') || params.get('topic') || '').split(',');
  topicFilters.forEach(f => { f.checked = initialTopics.includes(f.dataset.topicFilter); });
  comparable.checked = params.get('compare') === '1';
  input.value = params.get('q') || '';
  if (clearSearch) clearSearch.hidden = !input.value;

  // Candidates without sources start hidden; the URL only records departures from that default.
  const defaultShown = filters.filter(f => f.defaultChecked).map(f => f.dataset.candidateFilter);
  const toggleUnsourced = document.getElementById('toggle-unsourced');
  if (toggleUnsourced) toggleUnsourced.hidden = false;

  function updateColumns() {
    const shown = new Set(filters.filter(f => f.checked).map(f => f.dataset.candidateFilter));
    setView(preferredView || (shown.size > 2 ? 'stack' : 'side'));
    // On phones the column headers are clipped. Feed links live in the picker instead.
    scroller.querySelectorAll('thead a').forEach(a => { a.tabIndex = mobile.matches ? -1 : 0; });
    columns.forEach(c => { c.hidden = !shown.has(c.dataset.candidate); });
    document.querySelectorAll('[data-table-span]').forEach(c => { c.colSpan = shown.size + (mobile.matches ? 0 : 1); });
    document.getElementById('selected-candidate-count').textContent = `${shown.size} / ${filters.length}`;
    if (toggleUnsourced) toggleUnsourced.textContent = shown.size === filters.length ? '只列有來源的' : '全部列出';
    if (tableHint) tableHint.hidden = mobile.matches ? shown.size <= 2 : scroller.scrollWidth <= scroller.clientWidth + 2;
    scroller.style.setProperty('--candidate-count', shown.size);
    stickyHead?.style.setProperty('--candidate-count', shown.size);
    if (mobile.matches) {
      // A third candidate peeks in from the edge, which is the cue that the table scrolls sideways.
      const candidateWidth = shown.size === 1 ? '100%' : `calc((100vw - 32px)/${shown.size > 2 ? 2.2 : 2})`;
      scroller.style.setProperty('--candidate-width', candidateWidth);
      stickyHead?.style.setProperty('--candidate-width', candidateWidth);
      scroller.scrollLeft = 0;
      if (stickyHeadInner) stickyHeadInner.style.transform = 'translateX(0)';
    } else {
      // The desktop table uses its fixed reading width. Dynamic mobile widths
      // must not leak into the desktop layout after a viewport resize.
      scroller.style.removeProperty('--candidate-width');
      stickyHead?.style.removeProperty('--candidate-width');
    }
  }

  function updateStickyContext() {
    if (!stickyContext || !mobile.matches) return;
    const head = stickyHead?.getBoundingClientRect();
    if (!head) return;
    const cutoff = head.top + stickyHead.offsetHeight + 8;
    const markers = [];
    // Document order: a search can move topics.
    document.querySelectorAll('.comparison-topic').forEach(section => {
      if (section.hidden) return;
      const divider = section.querySelector('.topic-divider');
      if (divider && !divider.hidden) markers.push({ node: divider, text: section.dataset.topicName || '' });
      section.querySelectorAll('.mobile-question-heading').forEach(heading => {
        if (heading.hidden) return;
        const link = heading.querySelector('a');
        if (!link) return;
        const label = `${section.dataset.topicName || ''} · ${link.textContent.trim()}`;
        markers.push({ node: heading, text: label });
        // One person at a time: also say whose words are on screen.
        if (app.classList.contains('is-stacked')) heading.nextElementSibling.querySelectorAll('td[data-name]').forEach(cell => {
          if (!cell.hidden) markers.push({ node: cell, text: `${cell.dataset.name}｜${link.textContent.trim()}` });
        });
      });
    });
    let current = markers[0];
    markers.forEach(marker => {
      if (marker.node.getBoundingClientRect().top <= cutoff) current = marker;
    });
    stickyHead.classList.toggle('is-stuck', head.top < 1);
    if (current?.text) stickyContext.textContent = `正在閱讀：${current.text}`;
  }

  function openForSearch(detail) {
    if (detail && !detail.open) { detail.open = true; detail.dataset.searchOpened = 'true'; }
  }
  function restoreSearchOpen(detail) {
    if (detail?.dataset.searchOpened) { detail.open = false; delete detail.dataset.searchOpened; }
  }

  // The address of the page itself, without counting the evidence reader's own history entry.
  let pageURL = location.href;
  const setPageURL = url => { history.replaceState(null, '', url); pageURL = location.href; };

  function update(writeURL = true) {
    const query = input.value.trim().toLocaleLowerCase();
    const chosenTopics = topicFilters.filter(f => f.checked).map(f => f.dataset.topicFilter);
    const allTopics = !chosenTopics.length || chosenTopics.length === topicFilters.length;
    topicLabel.textContent = allTopics ? '所有議題' : (chosenTopics.length === 1 ? topicFilters.find(f => f.checked).nextElementSibling.textContent : `已選 ${chosenTopics.length} 個議題`);
    topicSelection.replaceChildren();
    topicSelection.hidden = allTopics;
    if (!allTopics) topicFilters.filter(f => f.checked).forEach(f => {
      const chip = document.createElement('button'); chip.type = 'button';
      chip.textContent = f.nextElementSibling.textContent + ' ×';
      chip.setAttribute('aria-label', '移除議題：' + f.nextElementSibling.textContent);
      chip.addEventListener('click', () => { f.checked = false; update(); });
      topicSelection.append(chip);
    });
    const shownCandidates = new Set(filters.filter(f => f.checked).map(f => f.dataset.candidateFilter));
    let count = 0;
    sections.forEach(section => {
      const matchesTopic = allTopics || chosenTopics.includes(section.dataset.topic);
      const questions = Array.from(section.querySelectorAll('.comparison-question'));
      let matches = 0;
      questions.forEach(q => {
        const candidateCount = q.dataset.claimCandidates ? q.dataset.claimCandidates.split(',').filter(id => shownCandidates.has(id)).length : 0;
        // Only the people on screen can match; a row must not stay for words of somebody who was deselected.
        const matchesQuery = !query || q.dataset.search.includes(query) || Array.from(q.querySelectorAll('td[data-search]')).some(cell => !cell.hidden && cell.dataset.search.includes(query));
        q.hidden = !matchesQuery || (comparable.checked && candidateCount < 2);
        const titleMatches = !query || q.querySelector('.question-label a').textContent.toLocaleLowerCase().includes(query);
        q.querySelectorAll('.facet-detail').forEach(detail => {
          detail.hidden = !!query && !titleMatches && !detail.dataset.detailSearch.includes(query);
          const quotes = detail.querySelector('.detail-quotes');
          if (query && !detail.hidden && detail.querySelector('blockquote') && Array.from(detail.querySelectorAll('blockquote')).some(b => b.textContent.toLocaleLowerCase().includes(query))) {
            openForSearch(quotes);
          } else restoreSearchOpen(quotes);
        });
        const detailList = q.querySelectorAll('.facet-evidence');
        detailList.forEach(list => {
          const details = Array.from(list.querySelectorAll('.facet-detail'));
          if (query && details.some(d => !d.hidden)) openForSearch(list);
          else {
            restoreSearchOpen(list);
            // The row matched by topic, candidate or key point only: keep its evidence readable.
            details.forEach(d => { d.hidden = false; });
          }
        });
        q.previousElementSibling.hidden = q.hidden;
        if (!q.hidden) matches++;
      });
      section.hidden = !matchesTopic || !matches;
      if (!section.hidden) count += matches;
    });
    // While searching, topics whose title or key points match come before ones matched only in quotations.
    const table = scroller.querySelector('table');
    const direct = section => Array.from(section.querySelectorAll('.comparison-question:not([hidden])')).some(q =>
      Array.from(q.querySelectorAll('.question-label, td:not([hidden]) .facet-highlights')).some(n => n.textContent.toLocaleLowerCase().includes(query)));
    const wanted = query ? [...sections.filter(s => !s.hidden && direct(s)), ...sections.filter(s => s.hidden || !direct(s))] : sections;
    if (wanted.some((s, i) => s !== table.tBodies[i])) wanted.forEach(s => table.append(s));
    window.MO?.highlight(scroller, query ? [query] : []);
    document.getElementById('result-count').textContent = `${count} 個比較項目`;
    document.getElementById('comparison-no-results').hidden = count !== 0;
    app.classList.toggle('is-empty', count === 0);
    if (clearSearch) clearSearch.hidden = !input.value.trim();
    if (writeURL) {
      const url = new URL(location.href);
      url.searchParams.delete('topic');
      allTopics ? url.searchParams.delete('topics') : url.searchParams.set('topics', chosenTopics.join(','));
      query ? url.searchParams.set('q', input.value.trim()) : url.searchParams.delete('q');
      comparable.checked ? url.searchParams.set('compare', '1') : url.searchParams.delete('compare');
      const selected = filters.filter(f => f.checked).map(f => f.dataset.candidateFilter);
      selected.join() === defaultShown.join() ? url.searchParams.delete('candidates') : url.searchParams.set('candidates', selected.join(','));
      setPageURL(url);
    }
  }
  toggleUnsourced?.addEventListener('click', () => {
    const showAll = filters.some(f => !f.checked);
    filters.forEach(f => { f.checked = showAll || f.defaultChecked; });
    updateColumns(); update();
  });

  // Phones: two half-width columns to compare, or one full-width block per person to read.
  const viewSeg = document.querySelector('.view-seg');
  const viewButtons = Array.from(document.querySelectorAll('[data-compare-view]'));
  let preferredView;
  const setView = view => {
    app.classList.toggle('is-stacked', view === 'stack');
    viewButtons.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.compareView === view)));
  };
  if (viewSeg) {
    try { preferredView = localStorage.getItem('moCompareView'); } catch { /* private mode */ }
    viewSeg.hidden = false;
    viewButtons.forEach(b => b.addEventListener('click', () => {
      preferredView = b.dataset.compareView;
      setView(preferredView);
      try { localStorage.setItem('moCompareView', preferredView); } catch { /* private mode */ }
      scroller.scrollLeft = 0;
      if (stickyHeadInner) stickyHeadInner.style.transform = 'translateX(0)';
      resetScroll();
      updateStickyContext();
    }));
  }
  topicFilters.forEach(f => f.addEventListener('change', () => { update(); resetScroll(); }));
  document.getElementById('all-topics').addEventListener('click', () => { topicFilters.forEach(f => { f.checked = false; }); update(); resetScroll(); });
  document.getElementById('reset-comparison').addEventListener('click', () => { topicFilters.forEach(f => { f.checked = false; }); input.value = ''; comparable.checked = false; update(); resetScroll(); input.focus({ preventScroll: true }); });
  input.addEventListener('input', () => { update(); resetScroll(true); });
  comparable.addEventListener('change', () => { update(); resetScroll(); });
  clearSearch?.addEventListener('click', () => { input.value = ''; update(); input.focus(); });
  filters.forEach(filter => filter.addEventListener('change', () => {
    if (!filters.some(f => f.checked)) filter.checked = true;
    updateColumns();
    update();
    if (mobile.matches) resetScroll();
  }));
  mobile.addEventListener('change', () => { updateColumns(); if (stickyHeadInner && !mobile.matches) stickyHeadInner.style.transform = ''; });
  scroller.addEventListener('scroll', () => {
    if (stickyHeadInner && mobile.matches) stickyHeadInner.style.transform = `translateX(${-scroller.scrollLeft}px)`;
    if (tableHint && mobile.matches && scroller.scrollLeft > 8) tableHint.hidden = true;
  }, { passive: true });
  const menus = Array.from(document.querySelectorAll('.candidate-menu'));
  document.addEventListener('click', event => { menus.forEach(menu => { if (!menu.contains(event.target)) menu.open = false; }); });
  menus.forEach(menu => {
    menu.addEventListener('toggle', () => { if (menu.open) menus.forEach(other => { if (other !== menu) other.open = false; }); });
    menu.addEventListener('keydown', event => { if (event.key === 'Escape') { menu.open = false; menu.querySelector('summary').focus(); } });
  });

  function revealHash(preserveFilters = false) {
    let id;
    try { id = decodeURIComponent(location.hash.slice(1)); } catch { return; }
    const target = document.getElementById(id) || (id.startsWith('source-') ? document.querySelector('[data-source-id="' + CSS.escape(id.slice(7)) + '"]') : null);
    if (!target) return;
    const topic = target.closest('.comparison-topic');
    const hasUrlFilters = ['topics', 'topic', 'q', 'compare', 'candidates'].some(key => new URLSearchParams(location.search).has(key));
    if (topic && !preserveFilters && !hasUrlFilters) {
      topicFilters.forEach(f => { f.checked = f.dataset.topicFilter === topic.dataset.topic; });
      input.value = '';
      comparable.checked = false;
      const cell = target.closest('[data-candidate]');
      if (cell) {
        const filter = filters.find(f => f.dataset.candidateFilter === cell.dataset.candidate);
        if (filter) filter.checked = true;
        updateColumns();
      }
      update();
    }
    for (let element = target; element; element = element.parentElement) {
      if (element.tagName === 'DETAILS') element.open = true;
    }
    requestAnimationFrame(() => {
      if (topic) {
        scroller.scrollIntoView({ block: 'start' });
        const row = target.closest('.comparison-question');
        const scrollTarget = mobile.matches && target === row ? row.previousElementSibling : target;
        const bounds = scrollTarget.getBoundingClientRect();
        const viewport = scroller.getBoundingClientRect();
        const headerHeight = mobile.matches ? stickyHeadHeight() : scroller.querySelector('thead').getBoundingClientRect().height;
        if (mobile.matches && typeof window.scrollBy === 'function') window.scrollBy({ top: bounds.top - headerHeight - 12, behavior: 'auto' });
        else scroller.scrollTop += bounds.top - viewport.top - headerHeight - 12;
        const cell = target.closest('td');
        if (cell) {
          const labelWidth = scroller.querySelector('.corner-cell').getBoundingClientRect().width;
          scroller.scrollLeft += cell.getBoundingClientRect().left - viewport.left - labelWidth;
        }
      } else target.scrollIntoView({ block: 'start' });
    });
  }
  document.querySelectorAll('a[href^="#"]').forEach(a => a.addEventListener('click', event => {
    const inComparisonRow = a.closest('.comparison-question,.mobile-question-heading');
    if (inComparisonRow) {
      event.preventDefault();
      setPageURL(a.getAttribute('href'));
      requestAnimationFrame(() => revealHash(true));
    } else requestAnimationFrame(() => revealHash());
  }));
  window.addEventListener('hashchange', revealHash);
  updateColumns();
  update(false);
  // Reloading the reader must not replace its history entry with a topic filter.
  if (location.hash) revealHash(!!history.state?.evidence);

  // Keep the current issue visible while a long policy row is being read.
  updateStickyContext();
  window.addEventListener('scroll', () => requestAnimationFrame(updateStickyContext), { passive: true });
  scroller.addEventListener('scroll', () => requestAnimationFrame(updateStickyContext), { passive: true });

  // On a phone, open the dense facet evidence in a full-width reading layer.
  // The original details element is restored in place when the reader closes it.
  let activeEvidence = null;
  let evidencePlaceholder = null;
  let readingLayer = null;
  let previousBodyOverflow = '';
  const pageParts = () => Array.from(document.body.children).filter(node => node !== readingLayer && node.tagName !== 'SCRIPT' && !node.classList.contains('toast'));
  const closeEvidence = (fromHistory = false, keepOpen = false) => {
    if (!activeEvidence) return;
    const detail = activeEvidence;
    activeEvidence = null;
    detail.open = keepOpen;
    if (evidencePlaceholder?.parentNode) evidencePlaceholder.parentNode.insertBefore(detail, evidencePlaceholder.nextSibling);
    evidencePlaceholder?.remove();
    detail.classList.remove('mobile-reading-portal');
    evidencePlaceholder = null;
    if (readingLayer) readingLayer.hidden = true;
    pageParts().forEach(node => { node.inert = false; });
    if (siteNav) siteNav.inert = document.body.classList.contains('comparison-reading');
    document.body.style.overflow = previousBodyOverflow;
    document.body.classList.remove('mobile-evidence-open');
    detail.querySelector('summary')?.focus({ preventScroll: true });
    // The reader added one history entry so the phone's back gesture closes it.
    if (!fromHistory && history.state?.evidence) history.back();
  };
  const evidenceKey = detail => [detail.closest('.comparison-question')?.id, detail.closest('td')?.dataset.candidate].join('|');
  const openEvidence = (detail, addEntry = true) => {
    if (!mobile.matches || !detail || activeEvidence === detail) return;
    closeEvidence(true);
    readingLayer ||= (() => {
      const layer = document.createElement('div');
      layer.className = 'mobile-reading-layer';
      layer.hidden = true;
      layer.setAttribute('role', 'dialog');
      layer.setAttribute('aria-modal', 'true');
      layer.setAttribute('aria-labelledby', 'mobile-reading-title');
      layer.innerHTML = '<div class="mobile-reading-toolbar"><strong id="mobile-reading-title"></strong><button type="button" class="text-button mobile-reading-close">關閉</button></div><div class="mobile-reading-content"></div>';
      layer.querySelector('.mobile-reading-close').addEventListener('click', () => closeEvidence());
      document.body.append(layer);
      return layer;
    })();
    const key = evidenceKey(detail);
    const cell = detail.closest('td');
    const topic = cell?.parentElement.querySelector('.question-label')?.textContent.trim();
    readingLayer.querySelector('#mobile-reading-title').textContent = [cell?.dataset.name, topic].filter(Boolean).join('：') || '細項與原文';
    evidencePlaceholder = document.createComment('facet evidence position');
    detail.parentNode.insertBefore(evidencePlaceholder, detail);
    readingLayer.querySelector('.mobile-reading-content').append(detail);
    detail.classList.add('mobile-reading-portal');
    detail.open = true;
    activeEvidence = detail;
    previousBodyOverflow = document.body.style.overflow;
    readingLayer.hidden = false;
    readingLayer.scrollTop = 0;
    document.body.style.overflow = 'hidden';
    document.body.classList.add('mobile-evidence-open');
    pageParts().forEach(node => { node.inert = true; });
    readingLayer.querySelector('.mobile-reading-close').focus({ preventScroll: true });
    // The entry says whose evidence it is, so Forward (or a reload) can show it again.
    if (addEntry) history.pushState({ evidence: key }, '');
    else history.replaceState({ evidence: key }, '', pageURL);
  };
  const restoreEvidence = () => {
    const key = history.state?.evidence;
    if (!key) { closeEvidence(true); pageURL = location.href; return; }
    const detail = Array.from(document.querySelectorAll('td .facet-evidence')).find(d => evidenceKey(d) === key);
    if (detail && activeEvidence === detail) return;
    // Nothing to show on a wide screen, or for a person or topic filtered out since: skip the entry.
    if (!mobile.matches || !detail || detail.closest('[hidden]')) history.back();
    else openEvidence(detail, false);
  };
  window.addEventListener('popstate', restoreEvidence);
  mobile.addEventListener('change', () => { if (!mobile.matches) closeEvidence(false, true); });
  if (history.state?.evidence) restoreEvidence();
  document.querySelectorAll('.facet-evidence').forEach(detail => {
    detail.addEventListener('click', event => {
      const summary = event.target.closest('summary');
      if (summary?.parentElement === detail) detail.dataset.userToggle = 'true';
    }, true);
    detail.addEventListener('toggle', () => {
      const userToggle = detail.dataset.userToggle === 'true';
      delete detail.dataset.userToggle;
      if (!userToggle || !mobile.matches) return;
      if (detail.open) openEvidence(detail);
      else if (activeEvidence === detail) closeEvidence();
    });
  });
  window.addEventListener('keydown', event => { if (event.key === 'Escape') closeEvidence(); });

  // On a phone's comparison page, hide the global bottom navigation while reading
  // downward so the policy table is the only persistent focus. It returns as
  // soon as the reader scrolls up or reaches the top.
  if (document.body.classList.contains('comparison-detail')) {
    let lastScrollY = window.scrollY;
    let direction = 0;
    let distance = 0;
    let scrollTick = false;
    const setReading = on => {
      document.body.classList.toggle('comparison-reading', on);
      if (siteNav) siteNav.inert = on;
    };
    // On wide screens the navigation is a sidebar that stays in view, so it must stay usable.
    mobile.addEventListener('change', () => { if (!mobile.matches) setReading(false); });
    const syncReadingChrome = () => {
      const current = window.scrollY;
      const delta = current - lastScrollY;
      const nextDirection = delta > 0 ? 1 : delta < 0 ? -1 : direction;
      if (nextDirection !== direction) distance = 0;
      direction = nextDirection;
      distance += Math.abs(delta);
      if (current <= 12 || (direction < 0 && distance >= 32)) {
        setReading(false);
      } else if (mobile.matches && direction > 0 && distance >= 24) {
        setReading(true);
      }
      lastScrollY = current;
      scrollTick = false;
    };
    window.addEventListener('scroll', () => {
      if (!scrollTick) { scrollTick = true; requestAnimationFrame(syncReadingChrome); }
    }, { passive: true });
  }
})();
