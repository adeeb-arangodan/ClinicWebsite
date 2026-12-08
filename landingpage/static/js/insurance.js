(function () {
  var strip = document.querySelector('#insurance .ins-strip');
  var button = strip && strip.querySelector('.ins-pause');
  if (!button) return;

  button.hidden = false;
  button.addEventListener('click', function () {
    var paused = strip.classList.toggle('is-paused');
    button.setAttribute('aria-pressed', String(paused));
    button.setAttribute('aria-label', button.getAttribute(paused ? 'data-play' : 'data-pause'));
  });
  document.addEventListener('visibilitychange', function () { strip.classList.toggle('is-hidden', document.hidden); });
})();
