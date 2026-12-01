(function () {
  var btn = document.getElementById('backToTop');
  if (btn) {
    var toggle = function () {
      btn.hidden = window.scrollY < 600;
    };
    window.addEventListener('scroll', toggle, { passive: true });
    btn.addEventListener('click', function () {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
    toggle();
  }

  // Carousel progress line: restarts on every slide change, and whenever Bootstrap
  // restarts its timer after the pointer or focus leaves the carousel.
  var carousel = document.getElementById('heroCarousel');
  var bar = carousel && carousel.querySelector('.carousel-progress span');
  if (bar) {
    carousel.style.setProperty('--slide-ms', (carousel.getAttribute('data-bs-interval') || 5000) + 'ms');

    var restart = function () {
      bar.classList.remove('run');
      void bar.offsetWidth; // force reflow so the animation starts again
      bar.style.animationPlayState = 'running';
      bar.classList.add('run');
    };
    var hold = function () {
      bar.style.animationPlayState = 'paused'; // Bootstrap pauses sliding too
    };

    carousel.addEventListener('slide.bs.carousel', restart);
    carousel.addEventListener('mouseenter', hold);
    carousel.addEventListener('mouseleave', restart);
    carousel.addEventListener('focusin', hold);
    carousel.addEventListener('focusout', restart);
    restart();
  }
})();

(function () {
  // Info strip: slides one slot at a time when the slots do not all fit. Without JS it is a native scroll row.
  var strip = document.querySelector('.info-strip');
  if (!strip) return;
  var track = strip.querySelector('.info-strip-track');
  var slots = [].slice.call(track.children);
  var toggle = strip.querySelector('.info-toggle');
  var bar = strip.querySelector('.info-progress span');
  var STEP_MS = 5000;
  var rtl = document.documentElement.dir === 'rtl';
  var timer = null;
  var userPaused = false;
  var holding = false;

  var visible = function () { return Math.max(1, Math.round(track.clientWidth / slots[0].offsetWidth)); };
  var overflowing = function () { return track.scrollWidth > track.clientWidth + 2; };
  var edge = function (r) { return rtl ? r.right : r.left; };
  var current = function () {
    var t = edge(track.getBoundingClientRect()), best = 0, bestD = Infinity;
    slots.forEach(function (s, i) {
      var d = Math.abs(edge(s.getBoundingClientRect()) - t);
      if (d < bestD) { bestD = d; best = i; }
    });
    return best;
  };
  var goTo = function (i) {
    // scrollBy on the track only: scrollIntoView could also scroll the page.
    var delta = edge(slots[i].getBoundingClientRect()) - edge(track.getBoundingClientRect());
    track.scrollBy({ left: delta, behavior: 'smooth' });
  };
  var next = function () {
    var last = slots.length - visible();
    var i = current() + 1;
    goTo(i > last ? 0 : i);
  };
  var runBar = function () {
    if (!bar) return;
    bar.classList.remove('run');
    void bar.offsetWidth;
    bar.style.animationPlayState = 'running';
    bar.classList.add('run');
  };
  var stop = function () {
    clearTimeout(timer);
    timer = null;
    if (bar) bar.style.animationPlayState = 'paused';
  };
  var schedule = function () {
    clearTimeout(timer);
    runBar();
    timer = setTimeout(function () { next(); schedule(); }, STEP_MS);
  };
  var maybePlay = function () {
    if (!userPaused && !holding && !document.hidden) schedule();
  };

  if (!overflowing()) return;
  strip.style.setProperty('--strip-ms', STEP_MS + 'ms');
  toggle.hidden = false;
  toggle.addEventListener('click', function () {
    userPaused = !userPaused;
    toggle.classList.toggle('is-paused', userPaused);
    toggle.setAttribute('aria-label', toggle.getAttribute(userPaused ? 'data-label-play' : 'data-label-pause'));
    if (userPaused) stop(); else maybePlay();
  });
  strip.addEventListener('mouseenter', function () { holding = true; stop(); });
  strip.addEventListener('mouseleave', function () { holding = false; maybePlay(); });
  strip.addEventListener('focusin', function () { holding = true; stop(); });
  strip.addEventListener('focusout', function () { holding = false; maybePlay(); });
  document.addEventListener('visibilitychange', function () { if (document.hidden) stop(); else maybePlay(); });
  track.addEventListener('keydown', function (e) {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    var forward = (e.key === 'ArrowRight') !== rtl;
    var i = current() + (forward ? 1 : -1);
    if (i >= 0 && i < slots.length) { goTo(i); e.preventDefault(); }
  });
  maybePlay();
})();
