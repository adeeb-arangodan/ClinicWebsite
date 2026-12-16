(function () {
  var root = document.getElementById('packages');
  if (!root) return;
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
  if (modal) {
    // Pause the slider autoplay while the dialog is open.
    modal.addEventListener('show.bs.modal', function () { root.dispatchEvent(new Event('slider:hold')); });
    modal.addEventListener('hidden.bs.modal', function () { root.dispatchEvent(new Event('slider:release')); });
  }
})();
