(function () {
  var root = document.getElementById('doctors');
  if (!root) return;
  var controls = root.querySelector('.dr-controls');
  var slider = root.querySelector('.dr-slider');
  var track = root.querySelector('.dr-track');
  var cards = Array.prototype.slice.call(track.children);
  var chips = root.querySelectorAll('.dr-chip');
  var duty = document.getElementById('dr-on-duty');
  var status = document.getElementById('dr-status');
  var prev = root.querySelector('.dr-prev');
  var next = root.querySelector('.dr-next');
  var empty = root.querySelector('.dr-empty');
  var viewAll = root.querySelector('.dr-viewall');
  var rtl = slider.dataset.rtl === '1';
  var dept = 'all';
  var WAIT = 2500, GLIDE = 900;  // ms resting, ms gliding one card
  var clones = cards.map(function (c) {
    var k = c.cloneNode(true);
    k.removeAttribute('id');
    k.classList.add('dr-clone');
    k.setAttribute('aria-hidden', 'true');
    k.setAttribute('inert', '');
    k.hidden = true;
    track.appendChild(k);
    return k;
  });
  var sign = rtl ? -1 : 1;
  var looping = false, loopWidth = 0, paused = false, inView = true, pos = 0, set = 0, phase = 0, stepPx = 0, last = 0, raf = 0, resumeTimer = 0;

  function inGrid() { return slider.dataset.mode === 'grid'; }


  // Autoplay needs the real cards to overflow; then identical clones follow them so the loop has no jump.
  function setLoop() {
    var shown = cards.filter(function (c) { return !c.hidden; });
    var first = shown[0];
    var gap = 20;
    var total = shown.length && first ? shown.length * (first.getBoundingClientRect().width + gap) - gap : 0;
    looping = !inGrid() && shown.length > 0 && total > track.clientWidth + 2;
    cards.forEach(function (c, i) { clones[i].hidden = !(looping && !c.hidden); });
    slider.classList.toggle('dr-auto', looping);
    if (looping) {
      var firstClone = clones.filter(function (c) { return !c.hidden; })[0];
      loopWidth = Math.abs(firstClone.getBoundingClientRect().left - first.getBoundingClientRect().left);
      pos = set = Math.abs(track.scrollLeft);
      phase = 0;
      stepPx = first.getBoundingClientRect().width + gap;
    }
    start();
  }

  function frame(t) {
    raf = 0;
    if (!looping || paused || !inView || document.hidden) { last = 0; return; }
    if (last) {
      phase += Math.min(t - last, 100);
      var k = Math.min(Math.max((phase - WAIT) / GLIDE, 0), 1);
      var ease = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
      set = pos + stepPx * ease;
      if (phase >= WAIT + GLIDE) { pos = (pos + stepPx) % loopWidth; phase = 0; set = pos; }
      track.scrollLeft = sign * (set % loopWidth);
    }
    last = t;
    raf = requestAnimationFrame(frame);
  }
  function start() { if (!raf && looping) { last = 0; raf = requestAnimationFrame(frame); } }
  function pause() { paused = true; clearTimeout(resumeTimer); }
  function resume() {
    paused = false;
    if (Math.abs(Math.abs(track.scrollLeft) - set) > 2) { pos = set = Math.abs(track.scrollLeft); phase = 0; }  // moved by hand
    start();
  }

  function arrows() {
    if (looping) { prev.hidden = next.hidden = false; prev.disabled = next.disabled = false; return; }
    var max = track.scrollWidth - track.clientWidth;
    var fits = max <= 2 || inGrid();
    prev.hidden = next.hidden = fits;
    if (fits) return;
    var pos = Math.abs(track.scrollLeft);
    prev.disabled = pos <= 2;
    next.disabled = pos >= max - 2;
  }

  function digits(n) {
    return document.documentElement.lang === 'ar' ? String(n).replace(/\d/g, function (d) { return '٠١٢٣٤٥٦٧٨٩'.charAt(d); }) : n;
  }

  function apply() {
    var shown = 0;
    cards.forEach(function (c) {
      var ok = (dept === 'all' || c.dataset.department === dept) &&
               (!duty.checked || c.dataset.onDutyToday === 'true');
      c.hidden = !ok;
      if (ok) { c.removeAttribute('inert'); shown++; } else { c.setAttribute('inert', ''); }
    });
    empty.hidden = shown > 0;
    slider.hidden = shown === 0;
    viewAll.hidden = shown === 0;
    status.textContent = status.dataset.template.replace('{n}', digits(shown));
    track.scrollLeft = 0;
    pos = 0;
    setLoop();
    arrows();
  }

  function setDept(value) {
    dept = value;
    chips.forEach(function (c) { c.setAttribute('aria-pressed', String(c.dataset.department === value)); });
    var active = root.querySelector('.dr-chip[aria-pressed="true"]');
    if (active && active.scrollIntoView) active.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    apply();
  }

  chips.forEach(function (c) { c.addEventListener('click', function () { setDept(c.dataset.department); }); });
  duty.addEventListener('change', apply);
  root.querySelector('.dr-clear').addEventListener('click', function () { duty.checked = false; setDept('all'); });

  function step(dir) {
    var first = cards.filter(function (c) { return !c.hidden; })[0];
    var width = first ? first.getBoundingClientRect().width + 20 : track.clientWidth;
    if (looping && Math.abs(track.scrollLeft) < width) track.scrollLeft = sign * (Math.abs(track.scrollLeft) + loopWidth);
    track.scrollBy({ left: dir * (rtl ? -1 : 1) * width, behavior: 'smooth' });
  }
  prev.addEventListener('click', function () { step(-1); });
  next.addEventListener('click', function () { step(1); });
  track.addEventListener('scroll', function () {
    if (looping && paused && Math.abs(track.scrollLeft) >= loopWidth) track.scrollLeft = sign * (Math.abs(track.scrollLeft) - loopWidth);
    arrows();
  }, { passive: true });
  window.addEventListener('resize', function () { setLoop(); arrows(); });

  // Moves on its own; hovering, focusing or touching the cards holds it still.
  slider.addEventListener('mouseenter', pause);
  slider.addEventListener('mouseleave', resume);
  slider.addEventListener('focusin', pause);
  slider.addEventListener('focusout', resume);
  slider.addEventListener('touchstart', pause, { passive: true });
  slider.addEventListener('touchend', function () { clearTimeout(resumeTimer); resumeTimer = setTimeout(resume, 3000); }, { passive: true });
  document.addEventListener('visibilitychange', start);
  if (window.IntersectionObserver) {
    new IntersectionObserver(function (e) { inView = e[0].isIntersecting; start(); }).observe(slider);
  }

  viewAll.addEventListener('click', function () {
    var open = !inGrid();
    slider.dataset.mode = open ? 'grid' : 'slider';
    viewAll.setAttribute('aria-expanded', String(open));
    viewAll.textContent = open ? viewAll.dataset.less : viewAll.dataset.more;
    track.scrollLeft = 0;
    pos = 0;
    setLoop();
    arrows();
  });

  // Pop in each time the section scrolls into view.
  if (window.IntersectionObserver) {
    cards.forEach(function (c, i) { c.style.setProperty('--i', Math.min(i, 3)); });
    root.classList.add('dr-anim');
    var seen = new IntersectionObserver(function (e) {
      root.classList.toggle('dr-in', e[0].isIntersecting);  // replays every time it scrolls into view
    }, { threshold: 0, rootMargin: '0px 0px -10% 0px' });  // ratio thresholds never fire for sections taller than the screen
    seen.observe(root);
  }

  controls.hidden = false;
  viewAll.hidden = false;
  setLoop();
  arrows();
})();
