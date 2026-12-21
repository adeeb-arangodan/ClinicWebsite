// Hook for the chat-with-agent button (hidden until enabled in Contact settings): a chat integration listens for 'chat-agent:open'.
document.addEventListener('click', function (e) {
  if (e.target.closest('[data-chat-agent]')) document.dispatchEvent(new CustomEvent('chat-agent:open'));
});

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
  // Info strip: Swiper slides one way, forever, and pauses while the pointer or focus is on it.
  var el = document.querySelector('.info-swiper');
  if (!el || typeof Swiper === 'undefined') return;
  var toggle = document.querySelector('.info-toggle');
  var paused = false;

  var swiper = new Swiper(el, {
    loop: el.querySelectorAll('.swiper-slide').length > 3,   // endless, one direction
    speed: 600,                                              // slide animation length (ms)
    slidesPerView: 1,
    breakpoints: { 576: { slidesPerView: 2 }, 992: { slidesPerView: 3 } },
    autoplay: { delay: 5000, pauseOnMouseEnter: true, disableOnInteraction: false },
    keyboard: true,
    a11y: true,
  });

  // The Pause button only matters when slots actually move (hidden when they all fit).
  var syncToggle = function () { toggle.hidden = swiper.isLocked; };
  syncToggle();
  swiper.on('lock unlock breakpoint', syncToggle);

  toggle.addEventListener('click', function () {
    paused = !paused;
    toggle.classList.toggle('is-paused', paused);
    toggle.setAttribute('aria-label', toggle.getAttribute(paused ? 'data-label-play' : 'data-label-pause'));
    if (paused) swiper.autoplay.stop(); else swiper.autoplay.start();
  });

  // Keyboard users: stop while focus is inside, carry on afterwards (unless paused with the button).
  el.addEventListener('focusin', function () { swiper.autoplay.stop(); });
  el.addEventListener('focusout', function () { if (!paused) swiper.autoplay.start(); });
})();

// Slide-up: every section below the carousel animates each time it scrolls into view (the doctors
// section has its own card-by-card version in doctors.js).
(function () {
  if (!window.IntersectionObserver) return;
  var blocks = document.querySelectorAll('#main section[id]:not(#doctors) > .container');
  if (!blocks.length) return;
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) { e.target.classList.toggle('pop-in', e.isIntersecting); });
  }, { threshold: 0, rootMargin: '0px 0px -10% 0px' });
  blocks.forEach(function (b) { b.classList.add('pop'); io.observe(b); });
})();
