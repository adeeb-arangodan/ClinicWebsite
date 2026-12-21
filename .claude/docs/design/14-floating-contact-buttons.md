# Design 14: Floating contact buttons (Call, WhatsApp, Chat with agent)

Status: plan, nothing implemented. Spec: `.claude/docs/spec/floating-contact-buttons-spec.md`. One commit when done. Do not push unless asked.

## 0. Findings that shape the design

1. The data already exists. `contact.get_contact_section(lang, ui)` (cached 3600 s as `contact_raw:<lang>`, never `None`) returns `phone` (parts with `href` like `tel:+966...`, from the Info strip), `wa_default` (digits from `serviceenquiry.default_whatsapp()`) and the `ContactSettings` values. The buttons reuse it: no new queries, no new number fields, and the existing receiver (`_clear_contact_cache` on `ContactSettings`, `InfoSlot`, `ServiceEnquiryItem`) already invalidates it.
2. The page already has a fixed button: `#backToTop` (`partials` markup in `base.html` after the footer; `.back-to-top` in `static/css/site.css`, `inset-inline-end: 1rem; bottom: 1rem; z-index: 1030`; behaviour in `static/js/site.js`). It collides with the new stack, so it moves to `inset-inline-start`. Only the CSS changes; `site.js` is untouched.
3. `base.html` already has the pattern `{% if contact_section %}<link ... contact.css?v=2>{% endif %}`; the new stylesheet follows it. Static files have no hashing, so the new link carries `?v=1` (bump on change).
4. The `contact_section` template variable is built in `views.index()`. `base.html` is also used by other views (grep before coding: if any view other than `index` extends it, the stack must tolerate the variable being missing, as the existing `{% if %}` guards do).
5. Chat with agent has no product behind it yet. It is a flag plus a rendered button that dispatches `chat-agent:open`; nothing is loaded.
6. Arabic: the site is RTL by `dir` on `<html>`, so logical properties mirror the stack with no extra CSS.

## A. Model (`models.py`, migration `0025_contact_chat_flag`)

- `ContactSettings.chat_agent_enabled = BooleanField('show the Chat with agent button', default=False, help_text='Leave off until the chat service is ready.')`.
- Schema-only migration (default `False` covers the existing row, so no data migration).

## B. Builder (`landingpage/contact.py`)

- `_raw()` adds `'chat_enabled': s.chat_agent_enabled` (the minimal dict used on `DatabaseError` gets `'chat_enabled': False`).
- New `get_floating_contacts(lang, ui)`:

```python
def get_floating_contacts(lang, ui):
    data = get_contact_section(lang, ui)
    phone = (data['phone'] or [{}])[0].get('href') or ''
    wa = data['wa_default'] or ''
    wa_href = f"https://wa.me/{wa}?text={quote(ui['fc_wa_text'])}" if wa else ''
    if not (phone or wa_href or data['chat_enabled']):
        return None
    return {'phone_href': phone, 'wa_href': wa_href, 'chat': data['chat_enabled']}
```

  (`quote` from `urllib.parse`, `safe=''`.) The text is encoded in the builder, not the template, so the URL is always valid.
- `index()` passes `'floating': get_floating_contacts(lang, UI[lang])`.

## C. Strings (`views.py`, `UI['en']` and `UI['ar']`)

Add `fc_label`, `fc_whatsapp`, `fc_call`, `fc_chat`, `fc_wa_text`, `fc_new_tab` exactly as in spec section 2.

## D. Template and static

- `partials/floating_contact.html`, included from `base.html` between the footer and `#backToTop`, wrapped in `{% if floating %}`:

```html
<div class="fc-stack" role="group" aria-label="{{ ui.fc_label }}">
  {% if floating.chat %}<button type="button" class="fc-btn fc-chat" data-chat-agent aria-label="{{ ui.fc_chat }}">{icon}</button>{% endif %}
  {% if floating.wa_href %}<a class="fc-btn fc-wa" href="{{ floating.wa_href }}" target="_blank" rel="noopener noreferrer" aria-label="{{ ui.fc_whatsapp }} {{ ui.fc_new_tab }}">{icon}</a>{% endif %}
  {% if floating.phone_href %}<a class="fc-btn fc-call" href="{{ floating.phone_href }}" aria-label="{{ ui.fc_call }}">{icon}</a>{% endif %}
</div>
```

  Icons: inline SVG in `partials/fc_icon.html` (names `whatsapp`, `phone`, `chat`), same stroke style as `ct_icon.html`, `aria-hidden`, `focusable="false"`. WhatsApp icon is the chat-bubble from the reference.
- `static/css/floating.css` (prefix `fc-`, variables on `.fc-stack`):
  - `.fc-stack { position: fixed; inset-inline-end: 16px; bottom: calc(16px + env(safe-area-inset-bottom)); display: flex; flex-direction: column; gap: 12px; z-index: 1030; }`
  - `.fc-btn`: 56 px circle (48 px under 576 px), `display: grid; place-items: center`, white icon, shadow `0 8px 20px rgba(14,53,80,.25)`, `transition: transform 200ms ease-out`; hover `translateY(-2px)`; `:focus-visible` 3 px outline, offset 3 px.
  - Colours: `.fc-wa` green gradient, `.fc-call` blue gradient, `.fc-chat` navy `#0e3550`.
  - No `prefers-reduced-motion` override (site decision).
- `site.css`: `.back-to-top { inset-inline-end: auto; inset-inline-start: 1rem; }` (replace the existing `inset-inline-end`). Add `?v=3` to the `site.css` link (it changes).
- `contact.css`: `.ct-section { padding-block-end: max(var(--ct-pad-b, 56px), 140px) }` only below 576 px, so the stack never covers the form buttons (spec section 6). The contact section is the last block above the footer, so verify visually.
- `base.html`: link `css/floating.css?v=1` `{% if floating %}`.
- JS: none for Call and WhatsApp. For the chat hook add five lines to `site.js` (guarded, no error when absent):

```js
document.addEventListener('click', function (e) {
  if (e.target.closest('[data-chat-agent]')) document.dispatchEvent(new CustomEvent('chat-agent:open'));
});
```

  Documented here as the hook: a future chat integration listens for `chat-agent:open`.

## E. Admin (`admin_contact.py`)

Add fieldset `('Floating buttons', {'fields': ('chat_agent_enabled',), 'description': 'The Call and WhatsApp buttons use the numbers in the Info strip.'})`.

## F. Tests (`tests.py`, new `FloatingContactTests`)

- Builder: phone href and `wa.me` href equal the Info strip values (set via `set_slot`); WhatsApp falls back to the first phone; no phone, no WhatsApp and chat off returns `None`; chat on with no numbers returns a dict with only `chat`; the WhatsApp text is percent-encoded; AR text differs.
- Cache: saving `InfoSlot` and `ContactSettings` changes the result (no stale numbers).
- Page: the stack is on `/` and `/ar/`; `tel:` and `wa.me` hrefs match; `data-chat-agent` absent by default and present after enabling the flag in the admin; `fc-stack` absent when no numbers; `floating.css` linked only when the stack renders; `.back-to-top` rule uses `inset-inline-start` (string check on the CSS file).
- Admin: the checkbox is on the change form and saves.
- Existing 228 tests must still pass.

## G. Order of work

1. Model, migration, builder, strings, builder tests.
2. Template, icons, CSS, `base.html` wiring, back-to-top move, chat hook, page tests.
3. Admin field and test.
4. Verification (below), "As built" notes appended here, one commit "Add floating call/WhatsApp buttons and hidden chat-agent button".

## H. Verification

- `py manage.py check`, `makemigrations --check`, `py manage.py test landingpage`.
- Headless Chrome (puppeteer-core with a scratch folder outside the repo, a fresh dev-server restart because the cache is per process): EN and AR at 1400, 800 and 375 px. Check the stack is `position: fixed` at the bottom corner and stays in place after scrolling to the footer; mirrored in AR; WhatsApp above Call; back-to-top at the opposite corner and never overlapping; no horizontal overflow; no console errors; the two hrefs equal the Info strip; contact form buttons are not covered at 375 px; focus ring visible. Then turn the chat flag on in the dev DB: the chat button appears on top without moving the others, clicking it fires `chat-agent:open` (listener added in the page), then turn the flag back off.
- Regression: back-to-top still shows after scrolling and works; Departments, Packages, Reviews and Gallery sliders unaffected.

## I. Risks

- **Back-to-top move** changes an existing control's position (spec Q2); easy to revert (one CSS line).
- **Covering content** on small screens: stack is about 124 px tall with the chat on; mitigated by contact section padding; check the footer links and cookie-free pages at 375 px.
- **Stale CSS in browsers**: handled with `?v=` on the changed and new stylesheets (see the earlier contact map issue).
- **Phone link on desktop** may do nothing without a calling app; acceptable (spec section 5).
- **Chat later**: turning the flag on without a listener shows a button that does nothing. The admin help text says to leave it off until ready; the integration must add its own privacy notice (spec section 9).
- **Dead numbers**: the buttons show whatever the Info strip holds; real numbers are still pending from the owner.

## As built (notes)

- Built as designed: `ContactSettings.chat_agent_enabled` (migration `0025`), `contact.get_floating_contacts`, `partials/floating_contact.html` + `fc_icon.html`, `static/css/floating.css`, `UI` keys `fc_*`, the admin fieldset, the `chat-agent:open` hook in `site.js`, back-to-top moved to `inset-inline-start`.
- Extras found in the browser check: on phones the footer's copyright line sat behind the buttons, so `.site-footer` gets `padding-block-end: 150px` under 576 px; the Contact section gets the same kind of bottom padding. `site.css` is now `?v=5`, `contact.css` `?v=3`, `floating.css` `?v=1`.
- Checked in headless Chrome (EN/AR at 1400 and 375): stack is `position: fixed`, stays put after scrolling to the footer, mirrors in Arabic (bottom left), WhatsApp above Call, back-to-top at the opposite corner, hrefs equal the Info strip values, no overflow. With the flag on, the chat button appears on top (tops 592 / 660 / 728) without moving the others and clicking it fires `chat-agent:open`. The flag was turned back off in the development database.
- Tests: 237 pass (9 new). The only console errors are a missing local doctor photo (`media/doctors/mohammed-kamal-480.avif`), unrelated.
