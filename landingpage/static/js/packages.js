(function () {
  var root = document.getElementById('packages');
  if (!root) return;
  var slider = root.querySelector('.pk-slider');
  var track = root.querySelector('.pk-track');
  var prev = root.querySelector('.pk-prev');
  var next = root.querySelector('.pk-next');
  var more = root.querySelector('.pk-viewall');
  var status = root.querySelector('.pk-status, #pk-status');
  var cards = Array.prototype.slice.call(track.querySelectorAll('.pk-card'));
  if (!cards.length) return;

  var WAIT = 4000;                    // pause between automatic glides (ms)
  var DURATION = 550;                 // glide length (ms), keep in step with --pk-glide in packages.css
  var rtl = getComputedStyle(track).direction === 'rtl';
  var arabic = (root.getAttribute('lang') || '') === 'ar';
  var raf = 0, uiRaf = 0, timer = 0, lead = 0;

  var ease = function (t) { return 1 - Math.pow(1 - t, 3); };
  var isGrid = function () { return slider.getAttribute('data-mode') === 'grid'; };
  var pos = function () { return Math.abs(track.scrollLeft); };
  var maxPos = function () { return Math.max(0, track.scrollWidth - track.clientWidth); };
  var step = function () {
    if (cards.length < 2) return cards[0].getBoundingClientRect().width;
    return Math.abs(cards[1].getBoundingClientRect().left - cards[0].getBoundingClientRect().left);
  };
  var digits = function (n) {
    n = String(n);
    return arabic ? n.replace(/\d/g, function (d) { return '٠١٢٣٤٥٦٧٨٩'.charAt(d); }) : n;
  };

  function glideTo(target) {
    target = Math.max(0, Math.min(maxPos(), target));
    var from = pos(), t0 = null;
    cancelAnimationFrame(raf);
    track.style.scrollSnapType = 'none';
    var frame = function (now) {
      if (t0 === null) t0 = now;
      var p = Math.min(1, (now - t0) / DURATION);
      track.scrollLeft = (rtl ? -1 : 1) * (from + (target - from) * ease(p));
      if (p < 1) { raf = requestAnimationFrame(frame); return; }
      track.style.scrollSnapType = '';
      refresh(true);
    };
    raf = requestAnimationFrame(frame);
  }

  // The leading visible card is the one whose start edge is closest to the start edge of the track.
  function leading() {
    var tr = track.getBoundingClientRect(), edge = rtl ? tr.right : tr.left, best = 0, bestD = Infinity;
    cards.forEach(function (c, i) {
      var r = c.getBoundingClientRect(), d = Math.abs((rtl ? r.right : r.left) - edge);
      if (d < bestD) { bestD = d; best = i; }
    });
    return best;
  }

  function refresh(announce) {
    if (isGrid()) return;
    lead = leading();
    cards.forEach(function (c, i) { c.classList.toggle('is-active', i === lead); });
    var overflow = maxPos() > 2;
    prev.hidden = next.hidden = !overflow;
    prev.disabled = pos() <= 1;
    next.disabled = pos() >= maxPos() - 1;
    more.hidden = !overflow;
    if (announce && status) {
      var s = step(), visible = Math.max(1, Math.round(track.clientWidth / s));
      status.textContent = slider.getAttribute('data-position')
        .replace('{from}', digits(lead + 1))
        .replace('{to}', digits(Math.min(cards.length, lead + visible)))
        .replace('{total}', digits(cards.length));
    }
  }

  function move(dir) {
    var s = step(), idx = Math.round(pos() / s);
    glideTo((idx + dir) * s);
  }

  prev.addEventListener('click', function () { move(-1); });
  next.addEventListener('click', function () { move(1); });
  track.addEventListener('keydown', function (e) {
    var forward = rtl ? 'ArrowLeft' : 'ArrowRight', back = rtl ? 'ArrowRight' : 'ArrowLeft';
    if (isGrid()) return;
    if (e.key === forward) { e.preventDefault(); move(1); }
    else if (e.key === back) { e.preventDefault(); move(-1); }
    else if (e.key === 'Home') { e.preventDefault(); glideTo(0); }
    else if (e.key === 'End') { e.preventDefault(); glideTo(maxPos()); }
  });
  track.addEventListener('scroll', function () {
    if (isGrid()) return;
    cancelAnimationFrame(uiRaf);
    uiRaf = requestAnimationFrame(function () { refresh(false); });
    clearTimeout(timer);
    timer = setTimeout(function () { refresh(true); }, 160);   // after a swipe has settled
  }, { passive: true });
  // A user touch or wheel gesture takes over from a running glide.
  ['touchstart', 'wheel', 'pointerdown'].forEach(function (name) {
    track.addEventListener(name, function () {
      cancelAnimationFrame(raf);
      track.style.scrollSnapType = '';
    }, { passive: true });
  });

  more.addEventListener('click', function () {
    var open = !isGrid();
    slider.setAttribute('data-mode', open ? 'grid' : 'slider');
    more.setAttribute('aria-expanded', String(open));
    more.querySelector('.pk-viewall-label').textContent = more.getAttribute(open ? 'data-less' : 'data-more');
    if (open) {
      cards.forEach(function (c) { c.classList.remove('is-active'); });
      prev.hidden = next.hidden = true;
    } else {
      track.scrollLeft = 0;
      refresh(false);
      var top = root.getBoundingClientRect().top;
      if (top < 0) root.scrollIntoView({ block: 'start' });
    }
  });

  window.addEventListener('resize', function () {
    if (isGrid()) return;
    refresh(false);
  });

  // Flyer modal: one shared dialog, filled from the card that opened it.
  var modal = document.getElementById('pk-modal');
  if (modal) {
    var img = modal.querySelector('.pk-modal-img');
    var title = modal.querySelector('.modal-title');
    var enquire = modal.querySelector('.pk-modal-enquire');
    var frame = modal.querySelector('.pk-modal-frame');
    var list = modal.querySelector('.pk-modal-tests');
    modal.addEventListener('show.bs.modal', function (e) {
      var card = e.relatedTarget && e.relatedTarget.closest('.pk-card');
      if (!card) return;
      title.textContent = card.getAttribute('data-title');
      var src = card.getAttribute('data-ad-src');
      frame.hidden = !src;
      img.alt = card.getAttribute('data-ad-alt') || '';
      if (src) img.src = src; else img.removeAttribute('src');
      // No flyer: show the tests and the price instead
      list.hidden = !!src;
      list.innerHTML = '';
      if (!src) {
        card.querySelectorAll('.pk-tests li').forEach(function (li) { list.appendChild(li.cloneNode(true)); });
        var price = card.querySelector('.pk-price');
        if (price) { var li = document.createElement('li'); li.className = 'pk-modal-price'; li.innerHTML = price.innerHTML; list.appendChild(li); }
      }
      var wa = card.querySelector('.pk-enquire');
      enquire.hidden = !wa;
      if (wa) enquire.href = wa.href;
    });
    modal.addEventListener('hidden.bs.modal', function () { img.removeAttribute('src'); });
  }

  // Autoplay: one card every WAIT ms, back to the first card after the last. Stops while the pointer,
  // focus or a touch is on the slider, while the modal is open, in grid mode and in a hidden tab.
  var holds = { hover: false, focus: false, touch: false, modal: false };
  var autoTimer = 0;
  var held = function () { return holds.hover || holds.focus || holds.touch || holds.modal || document.hidden || isGrid(); };
  function tick() {
    clearTimeout(autoTimer);
    autoTimer = setTimeout(function () {
      if (!held() && maxPos() > 2) {
        if (pos() >= maxPos() - 2) glideTo(0); else move(1);
      }
      tick();
    }, WAIT);
  }
  var hold = function (name, on) { return function () { holds[name] = on; tick(); }; };
  slider.addEventListener('mouseenter', hold('hover', true));
  slider.addEventListener('mouseleave', hold('hover', false));
  slider.addEventListener('focusin', hold('focus', true));
  slider.addEventListener('focusout', hold('focus', false));
  slider.addEventListener('touchstart', hold('touch', true), { passive: true });
  slider.addEventListener('touchend', function () { setTimeout(hold('touch', false), 2000); }, { passive: true });
  if (modal) {
    modal.addEventListener('show.bs.modal', hold('modal', true));
    modal.addEventListener('hidden.bs.modal', hold('modal', false));
  }

  refresh(false);
  tick();
})();
