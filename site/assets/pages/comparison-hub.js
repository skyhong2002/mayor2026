/* /compare/: the county list navigates; the map (and hovering the list) previews candidates. */
(() => {
  const stage = document.querySelector('#comparison-map-stage');
  if (!stage) return;
  const preview = stage.querySelector('#map-candidate-preview');
  const previewBody = preview.querySelector('.map-preview-body');
  const links = [...document.querySelectorAll('.county-link')];
  const regions = [...stage.querySelectorAll('.taiwan-map-region')];
  const slugOf = (region) => (region.getAttribute('href') || '').split('/').filter(Boolean).pop();
  const regionFor = (slug) => regions.find((region) => slugOf(region) === slug);
  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  // Without a hovering pointer the first tap on a county previews it and the button opens it.
  const tapPreviews = () => window.matchMedia('(max-width: 699px), (hover: none)').matches;
  let closeTimer = null;

  const mark = (slug) => {
    links.forEach((link) => link.classList.toggle('is-active', link.dataset.city === slug));
    regions.forEach((region) => region.classList.toggle('is-active', slugOf(region) === slug));
  };
  const show = (slug) => {
    const link = links.find((item) => item.dataset.city === slug);
    if (!link) return;
    window.clearTimeout(closeTimer);
    mark(slug);
    let candidates = [];
    try { candidates = JSON.parse(link.dataset.candidates || '[]'); } catch { /* keep the link usable */ }
    const name = link.querySelector('strong').textContent;
    const rows = candidates.map((candidate) => {
      const number = candidate.number == null ? '號次待公告 · ' : `號次 ${candidate.number} · `;
      const posts = candidate.postCount ? `分析 ${candidate.postCount.toLocaleString()} 則貼文` : '尚無收錄貼文';
      return `<li class="map-preview-candidate"><img class="map-preview-avatar" src="${esc(candidate.avatar)}" alt="" width="34" height="34" loading="lazy"><span><strong>${esc(candidate.name)}</strong><small>${esc(number)}${esc(candidate.party || '政黨資料待確認')} · ${esc(posts)}</small></span></li>`;
    }).join('');
    previewBody.innerHTML = `<h3 class="map-preview-title">${esc(name)}</h3><ul class="map-preview-candidates">${rows}</ul><a class="btn btn-sm btn-primary map-preview-link" href="${esc(link.getAttribute('href'))}">比較${esc(name)}政見</a>`;
    preview.hidden = false;
  };
  const close = () => { window.clearTimeout(closeTimer); preview.hidden = true; mark(null); };
  const hideSoon = () => { if (!tapPreviews()) { window.clearTimeout(closeTimer); closeTimer = window.setTimeout(close, 160); } };

  const bind = (element, slug) => {
    element.addEventListener('mouseenter', () => { if (!tapPreviews()) show(slug); });
    element.addEventListener('mouseleave', hideSoon);
    element.addEventListener('focus', () => { if (!tapPreviews()) show(slug); });
    element.addEventListener('blur', hideSoon);
  };
  links.forEach((link) => bind(link, link.dataset.city));
  regions.forEach((region) => {
    const slug = slugOf(region);
    bind(region, slug);
    region.addEventListener('click', (event) => {
      if (!tapPreviews()) return;
      event.preventDefault();
      show(slug);
    });
  });
  preview.addEventListener('mouseenter', () => window.clearTimeout(closeTimer));
  preview.addEventListener('mouseleave', hideSoon);
  preview.querySelector('.map-preview-close').addEventListener('click', close);
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape' && !preview.hidden) close(); });
})();
