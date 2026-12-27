/* Arizona Police Records: client-side search and filters. The full list is in the page, so it reads without JavaScript. */
(function () {
  var form = document.getElementById('pr-form');
  if (!form) return;
  var q = document.getElementById('pr-q');
  var agency = document.getElementById('pr-agency');
  var action = document.getElementById('pr-action');
  var reset = document.getElementById('pr-reset');
  var status = document.getElementById('pr-status');
  var cards = Array.prototype.slice.call(document.querySelectorAll('.pr-card'));
  var groups = Array.prototype.slice.call(document.querySelectorAll('.pr-group'));
  var total = cards.length;

  function fold(s) {
    s = String(s || '').toLowerCase();
    if (s.normalize) s = s.normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    return s.replace(/[\u2018\u2019]/g, "'").replace(/[\u201c\u201d]/g, '"').replace(/\s+/g, ' ').trim();
  }
  cards.forEach(function (c) { c._t = fold(c.getAttribute('data-text')); });

  function tokens(s) { return fold(s).split(' ').filter(Boolean); }

  function apply(updateUrl) {
    var toks = tokens(q.value);
    var ag = agency.value;
    var ac = action.value;
    var shown = 0;
    cards.forEach(function (c) {
      var ok = (!ag || c.getAttribute('data-agency') === ag) && (!ac || c.getAttribute('data-action') === ac);
      if (ok) for (var i = 0; i < toks.length; i++) if (c._t.indexOf(toks[i]) === -1) { ok = false; break; }
      c.hidden = !ok;
      if (ok) shown++;
    });
    groups.forEach(function (g) {
      var vis = g.querySelectorAll('.pr-card:not([hidden])').length;
      var empty = g.querySelector('.pr-empty');
      var isVol = g.getAttribute('data-group') === 'vol';
      // Hide a whole group only when the action filter selects the other kind.
      var excluded = ac && ((isVol && ac !== 'Voluntary relinquishment') || (!isVol && ac === 'Voluntary relinquishment'));
      g.hidden = !!excluded;
      if (empty) empty.hidden = vis !== 0;
    });
    var filtered = toks.length || ag || ac;
    var msg;
    if (!filtered) {
      var vol = cards.filter(function (c) { return c.getAttribute('data-action') === 'Voluntary relinquishment'; }).length;
      msg = total + ' records: ' + (total - vol) + ' disciplinary actions and ' + vol + ' voluntary relinquishments.';
    } else {
      msg = shown + ' of ' + total + ' records match';
      var bits = [];
      if (toks.length) bits.push('“' + q.value.trim() + '”');
      if (ag) bits.push(ag);
      if (ac) bits.push(ac);
      msg += ' ' + bits.join(', ') + '.';
      if (!shown) msg += ' Try fewer words, or reset the filters.';
    }
    status.textContent = msg;
    if (updateUrl && history.replaceState) {
      var p = [];
      if (q.value.trim()) p.push('q=' + encodeURIComponent(q.value.trim()));
      if (ag) p.push('agency=' + encodeURIComponent(ag));
      if (ac) p.push('action=' + encodeURIComponent(ac));
      history.replaceState(null, '', location.pathname + (p.length ? '?' + p.join('&') : '') + location.hash);
    }
  }

  function setSelect(sel, v) {
    if (!v) return;
    for (var i = 0; i < sel.options.length; i++) if (sel.options[i].value === v) { sel.value = v; return; }
  }
  function readUrl() {
    var p = new URLSearchParams(location.search);
    q.value = p.get('q') || '';
    setSelect(agency, p.get('agency'));
    setSelect(action, p.get('action'));
  }
  function openHash() {
    var id = decodeURIComponent(location.hash.slice(1));
    var el = id && document.getElementById(id);
    if (el && el.classList.contains('pr-card')) {
      if (el.hidden || (el.closest('.pr-group') && el.closest('.pr-group').hidden)) {
        q.value = ''; agency.value = ''; action.value = '';
        apply(true);
      }
      el.scrollIntoView();
    }
  }

  form.addEventListener('submit', function (e) { e.preventDefault(); apply(true); });
  q.addEventListener('input', function () { apply(true); });
  agency.addEventListener('change', function () { apply(true); });
  action.addEventListener('change', function () { apply(true); });
  reset.addEventListener('click', function () {
    q.value = ''; agency.value = ''; action.value = '';
    apply(true);
    q.focus();
  });
  window.addEventListener('hashchange', openHash);
  readUrl();
  apply(false);
  openHash();
})();
