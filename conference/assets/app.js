(() => {
  'use strict';
  const D = JSON.parse(document.getElementById('data').textContent), $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = s => String(s).replace(/[&<>"]/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[m])), calm = matchMedia('(prefers-reduced-motion: reduce)');

  // One sheet for profiles, workshops and tracks. A portrait that was clicked grows into the profile photo.
  const sheet = $('#sheet'), inn = $('#sheet-in');
  const show = (html, from) => {
    const img = from && !sheet.open && $('img', from), put = () => { inn.innerHTML = html; sheet.scrollTop = 0; if (!sheet.open) { sheet.showModal(); history.pushState({ sheet: 1 }, ''); } $('h2', sheet).focus({ preventScroll: true }); };
    if (!img || !document.startViewTransition || calm.matches) return put();
    sheet.classList.add('vt'); img.style.viewTransitionName = 'face';
    document.startViewTransition(() => { img.style.viewTransitionName = ''; put(); $('.prof > img', sheet).style.viewTransitionName = 'face'; })
      .finished.finally(() => { const i = $('.prof > img', sheet); if (i) i.style.viewTransitionName = ''; sheet.classList.remove('vt'); });
  };
  const dash = s => s.replace(/ \u2014 /g, ', ');
  const profile = (s, el) => { const p = D.people[s];
    show(`<div class="prof"><img src="assets/img/${s}-card.webp" width="560" height="700" alt="${esc(p.n)}"><div><h2 id="sheet-h" tabindex="-1">${esc(p.n)}</h2><p>${esc(p.l)}</p>${p.on.length ? `<ul class="ons">${p.on.map(x => `<li>${D.dates[x.day]}, ${x.time}<b>${esc(dash(x.q || x.t))}</b>${esc(x.r ? `${x.r}, ${x.t}` : x.t)}</li>`).join('')}</ul>` : ''}${p.li ? `<a class="li" href="${esc(p.li)}" target="_blank" rel="noopener">LinkedIn profile</a>` : ''}</div></div>`, el); };
  const workshop = id => { const w = D.ws[id], d = w.d;
    show(`<div class="wsh"><h2 id="sheet-h" tabindex="-1">${esc(w.t)}</h2><p>${D.dates[1]}, ${w.a} to ${w.b}. For ${esc(d.audience.charAt(0).toLowerCase() + d.audience.slice(1))}.</p>${w.who.length ? `<ul class="faces">${w.who.map(k => `<li><button class="face" type="button" data-s="${k}"><img src="assets/img/${k}-head.webp" width="168" height="168" alt=""><span><b>${esc(D.people[k].n)}</b></span></button></li>`).join('')}</ul>` : `<p>${esc(w.by)}</p>`}<p class="lead">${esc(d.question)}</p>${d.overview.map(x => `<p>${esc(x)}</p>`).join('')}<h3>${esc(d.outcomes_lead.replace(/:$/, ''))}</h3><ul>${d.outcomes.map(x => `<li>${esc(x)}</li>`).join('')}</ul><h3>What you take away</h3><p>${esc(d.takeaway)}</p>${w.page ? `<p><a class="li" href="${w.page}/index.html">Open this workshop on its own page</a></p>` : ""}</div>`); };
  const track = id => { const t = D.tr[id]; show(`<div class="wsh"><h2 id="sheet-h" tabindex="-1">${esc(t.t)}</h2><p>${D.dates[0]}, 13:30 to 16:30</p><ul>${t.p.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>`); };

  // The browser's Back button closes a sheet, as people expect
  addEventListener('popstate', () => { if (sheet.open) sheet.close(); });
  sheet.addEventListener('close', () => { if (history.state && history.state.sheet) history.back(); });

  const ics = () => { const now = new Date().toISOString().replace(/[-:]|\.\d+/g, ''), out = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//ACTLC 2027//EN', 'BEGIN:VEVENT', 'UID:conference@ac-tlc.org', `DTSTAMP:${now}`, 'DTSTART;VALUE=DATE:20270202', 'DTEND;VALUE=DATE:20270204', 'SUMMARY:ACTLC 2027: Learning for Impact', 'LOCATION:Abu Dhabi University\\, Abu Dhabi Campus\\, Khalifa City', 'END:VEVENT', 'END:VCALENDAR'].join('\r\n') + '\r\n';
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([out], { type: 'text/calendar' })); a.download = 'actlc-2027.ics'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000); };

  document.addEventListener('click', ev => {
    const q = ev.target.closest('a[href^="#d"]'); if (q) { const s = $(q.hash), d = s && s.closest('.day'); if (d) $(`input[name=day][value="${d.dataset.day}"]`).checked = true; return; }   // on a phone, open the right day first
    const b = ev.target.closest('button'); if (!b) return;
    if (b.dataset.s) profile(b.dataset.s, b); else if (b.dataset.w) workshop(b.dataset.w); else if (b.dataset.t) track(b.dataset.t);
    else if ('close' in b.dataset) sheet.close(); else if (b.id === 'cal') ics(); else if (b.id === 'print') print(); else if (b.id === 'all') { $('#cards').classList.add('all'); $('#cards li:nth-child(9) button').focus({ preventScroll: true }); }
  });
  if (!('closedBy' in HTMLDialogElement.prototype)) sheet.addEventListener('click', ev => { if (ev.target !== sheet) return; const r = sheet.getBoundingClientRect(); if (ev.clientY < r.top || ev.clientY > r.bottom || ev.clientX < r.left || ev.clientX > r.right) sheet.close(); });
  $$('input[name=day]').forEach(r => r.addEventListener('change', () => { if ($('.two').getBoundingClientRect().top < 60) $('.seg').scrollIntoView(); }));

  // Links from the menu, the site search and old addresses: open the right day, or show the speaker's card
  const arrive = () => { const el = location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1))); if (!el) return;
    const day = el.closest('.day'), card = el.closest('#cards > li'); if (day) $(`input[name=day][value="${day.dataset.day}"]`).checked = true; if (card) $('#cards').classList.add('all');
    if (day || card || first) { const behavior = first ? 'instant' : 'auto'; const to = el.closest('.day li[data-a]') || el; requestAnimationFrame(() => to.scrollIntoView({ behavior, block: card ? 'center' : 'start' })); }; };
  let first = true; addEventListener('hashchange', arrive); addEventListener('load', () => { arrive(); first = false; });

  // Dates for presenters: only the ones still to come
  const left = $$('#call-for-papers li').filter(li => { li.hidden = new Date(li.dataset.d + 'T23:59:59+04:00') < new Date(); return !li.hidden; }); if (!left.length) $('#call-for-papers').hidden = true;

  $$('#menu a').forEach(a => a.addEventListener('click', () => $('#menu').hidePopover && $('#menu').hidePopover()));
  const bar = $('#bar'), links = $$('.bar nav a, .tabs a'), secs = [...new Set(links.map(a => a.hash))].map(h => $(h));
  const spy = () => { bar.classList.toggle('on', scrollY > 24); let cur = ''; for (const s of secs) if (s.getBoundingClientRect().top < innerHeight * .35) cur = '#' + s.id; if (innerHeight + scrollY >= document.documentElement.scrollHeight - 4) cur = '#contact'; links.forEach(a => a.hash === cur ? a.setAttribute('aria-current', 'true') : a.removeAttribute('aria-current')); };
  addEventListener('scroll', () => requestAnimationFrame(spy), { passive: true }); spy();
  const regs = new Set(), io = new IntersectionObserver(es => { es.forEach(x => x.isIntersecting ? regs.add(x.target) : regs.delete(x.target)); document.documentElement.classList.toggle('reg-seen', regs.size > 0); }, { rootMargin: '-132px 0px 0px' }); $$('.hero .btn.big, .pass.main .btn, footer .btn.big').forEach(b => io.observe(b));

  // On the conference days: mark the session that is running (try ?at=2027-02-03T09:40+04:00)
  const at = new URLSearchParams(location.search).get('at'), live = () => { const n = at ? new Date(at.replace(' ', '+')) : new Date(); $$('.day li[id]').forEach(s => s.classList.toggle('now', n >= new Date(s.dataset.a) && n < new Date(s.dataset.b))); return n; };
  if (live() >= new Date('2027-02-03T00:00+04:00')) $('input[name=day][value="1"]').checked = true; setInterval(live, 30000);
  arrive();
})();
