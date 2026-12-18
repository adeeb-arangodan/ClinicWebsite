/* Contact form: prepares a WhatsApp message or an email in the visitor's own app.
   Nothing is sent to or stored by this website (no request, no cookies, no storage). */
(function () {
  'use strict';

  var ARABIC_DIGITS = { '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4', '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9' };

  // Digits with country code, or '' when the number is not usable (same rule as the server-side normalize_whatsapp).
  function normalizeMobile(raw) {
    raw = String(raw || '').replace(/[٠-٩]/g, function (d) { return ARABIC_DIGITS[d]; }).trim();
    if (!raw || !/^[\d+\s\-()]*$/.test(raw)) return '';
    var digits = raw.replace(/\D/g, '');
    if (digits.indexOf('00') === 0) digits = digits.slice(2);
    else if (digits.indexOf('05') === 0 && digits.length === 10) digits = '966' + digits.slice(1);
    if (digits.charAt(0) === '0') return '';
    return digits.length >= 8 && digits.length <= 15 ? digits : '';
  }

  function formatDate(iso) {                       // 2026-12-24 -> 24/12/2026 (Latin digits in both languages)
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
    return m ? m[3] + '/' + m[2] + '/' + m[1] : '';
  }

  function formatTime(value, am, pm) {             // 17:30 -> 5:30 PM
    var m = /^(\d{1,2}):(\d{2})/.exec(value || '');
    if (!m) return '';
    var h = parseInt(m[1], 10);
    return (h % 12 || 12) + ':' + m[2] + ' ' + (h < 12 ? am : pm);
  }

  // Lines with an empty value are left out.
  function compose(intro, lines) {
    var out = [intro];
    lines.forEach(function (line) { if (line[1]) out.push(line[0] + ': ' + line[1]); });
    return out.join('\n');
  }

  function init(form) {
    var d = form.dataset;
    var f = function (id) { return form.querySelector(id); };
    var name = f('#ct-name'), mobile = f('#ct-mobile'), about = f('#ct-about'), day = f('#ct-day'), time = f('#ct-time'), msg = f('#ct-message');
    var wa = f('[data-wa]'), mail = f('[data-mail]'), status = f('[data-status]');

    function flag(input, bad) {
      var err = form.querySelector('#' + input.getAttribute('aria-describedby'));
      input.setAttribute('aria-invalid', bad ? 'true' : 'false');
      if (err) err.hidden = !bad;
      return bad;
    }

    // Returns the message text when the form is valid, else null (and focuses the first invalid field).
    function check() {
      var nameBad = flag(name, name.value.trim().length < 2);
      var mobileBad = flag(mobile, !normalizeMobile(mobile.value));
      if (nameBad || mobileBad) { (nameBad ? name : mobile).focus(); return null; }
      return compose(d.intro, [
        [d.lName, name.value.trim()],
        [d.lMobile, mobile.value.trim()],
        [d.lAbout, about.value],
        [d.lDay, formatDate(day.value)],
        [d.lTime, formatTime(time.value, d.am, d.pm)],
        [d.lMessage, msg.value.trim()]
      ]);
    }

    name.addEventListener('input', function () { if (name.getAttribute('aria-invalid') === 'true') flag(name, name.value.trim().length < 2); });
    mobile.addEventListener('input', function () { if (mobile.getAttribute('aria-invalid') === 'true') flag(mobile, !normalizeMobile(mobile.value)); });

    if (wa) wa.addEventListener('click', function (e) {
      var text = check();
      if (text === null) { e.preventDefault(); return; }
      var number = about.options[about.selectedIndex].getAttribute('data-number') || d.waDefault;
      wa.href = 'https://wa.me/' + number + '?text=' + encodeURIComponent(text);
      if (status) status.textContent = d.statusWa;
    });
    if (mail) mail.addEventListener('click', function (e) {
      var text = check();
      if (text === null) { e.preventDefault(); return; }
      mail.href = 'mailto:' + d.mailTo + '?subject=' + encodeURIComponent(d.subject) + '&body=' + encodeURIComponent(text);
      if (status) status.textContent = d.statusMail;
    });
    form.addEventListener('submit', function (e) { e.preventDefault(); });   // Enter in a field must not post anywhere
  }

  Array.prototype.forEach.call(document.querySelectorAll('[data-contact]'), init);
  window.__contactForm = { normalizeMobile: normalizeMobile, formatDate: formatDate, formatTime: formatTime, compose: compose };
})();
