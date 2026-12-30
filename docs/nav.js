document.addEventListener('DOMContentLoaded', function() {
  var btn = document.querySelector('.hamburger');
  var menu = document.querySelector('nav ul');
  if (btn && menu) {
    btn.setAttribute('aria-expanded', 'false');
    btn.setAttribute('aria-controls', menu.id || (menu.id = 'primary-nav'));
    function setOpen(open) {
      menu.classList.toggle('open', open);
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    }
    btn.addEventListener('click', function(e) { e.stopPropagation(); setOpen(!menu.classList.contains('open')); });
    // Close after following a link, so the menu never traps focus.
    menu.addEventListener('click', function(e) { if (e.target.closest('a')) setOpen(false); });
    // Close on Escape (returning focus to the toggle) or on a click outside the menu.
    document.addEventListener('keydown', function(e) {
      if (e.key === 'Escape' && menu.classList.contains('open')) { setOpen(false); btn.focus(); }
    });
    document.addEventListener('click', function(e) {
      if (menu.classList.contains('open') && !menu.contains(e.target) && e.target !== btn) setOpen(false);
    });
  }

  // The heading an element sits under, to tell one scrolling box from another.
  function headingFor(el) {
    for (; el && el !== document.body; el = el.parentElement) {
      for (var s = el.previousElementSibling; s; s = s.previousElementSibling) {
        if (s.matches('h1, h2, h3, h4')) return s.textContent.trim();
        var inner = s.querySelectorAll('h1, h2, h3, h4');
        if (inner.length) return inner[inner.length - 1].textContent.trim();
      }
    }
    return '';
  }

  // Make each sideways-scrolling table or code block keyboard-reachable, and fade a
  // table's clipped edge as a cue. Only boxes that actually overflow become focusable,
  // so we don't add empty tab stops on desktop where everything fits.
  document.querySelectorAll('.table-scroll, pre, .formula').forEach(function(el) {
    var kind = el.matches('.table-scroll') ? 'Table' : el.matches('pre') ? 'Code' : 'Formula';
    function update() {
      var overflow = el.scrollWidth - el.clientWidth > 1;
      if (overflow && !el.hasAttribute('tabindex')) {
        var heading = headingFor(el);
        el.setAttribute('tabindex', '0');
        el.setAttribute('role', 'group');
        if (!el.hasAttribute('aria-label')) {
          el.setAttribute('aria-label', kind + (heading ? ' under \u201c' + heading + '\u201d' : '') + ', scroll sideways to see more');
        }
      } else if (!overflow && el.getAttribute('tabindex') === '0') {
        el.removeAttribute('tabindex'); el.removeAttribute('role'); el.removeAttribute('aria-label');
      }
      el.classList.toggle('can-scroll-left', overflow && el.scrollLeft > 1);
      el.classList.toggle('can-scroll-right', overflow && el.scrollLeft < el.scrollWidth - el.clientWidth - 1);
    }
    el.addEventListener('scroll', update, { passive: true });
    // Also fires when a closed section or tab holding the box is opened.
    new ResizeObserver(update).observe(el);
  });
});
