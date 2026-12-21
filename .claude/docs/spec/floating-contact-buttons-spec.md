# Floating contact buttons (Call, WhatsApp, Chat with agent): spec

Status: spec only, no implementation. Visual reference: `Capture.PNG` (Desktop): a vertical stack of round buttons in the bottom corner: a **green** circle with a chat-bubble icon (WhatsApp) above a **blue** circle with a phone icon (Call), with a small outlined chat badge on the phone button.

Three fixed round buttons at the bottom corner of every page, staying in place while the page scrolls:

1. **WhatsApp** (green): opens a WhatsApp chat with the clinic.
2. **Call** (blue): dials the clinic.
3. **Chat with agent** (hidden for now): built and wired but switched off; staff enable it later from the admin.

## 0. Findings and decisions

| Item | Decision |
|---|---|
| Numbers | Taken from the **Info strip** only, the same source the Contact section uses: phone = first number of the Info strip phone slot (`get_info_slots`, already normalised, `tel:+966...`); WhatsApp = `serviceenquiry.default_whatsapp()` (WhatsApp slot, else the first phone). No new number fields. Editing the Info strip updates the buttons (caches are already cleared by its save). |
| Existing "back to top" button | It sits at the bottom `inset-inline-end` today and would collide. **Move it to the opposite bottom corner** (`inset-inline-start`), unchanged otherwise. Decision for the owner to confirm (Q2). |
| Corner | Bottom **inline-end**: bottom right in English, bottom left in Arabic (RTL mirrors, like the rest of the site). The request says "bottom right"; in Arabic the mirrored side is the norm on this site. Confirm (Q3). |
| Placement in code | One partial `partials/floating_contact.html` included from `base.html` next to the back-to-top button, so it appears on every page. Not part of `<main>`. |
| Chat with agent | A `ContactSettings` boolean `chat_agent_enabled` (default **False**) edited in the admin. When off, the button is **not rendered at all** (not just hidden with CSS), so it cannot be found by crawlers or assistive tech. When on, it renders a button that dispatches a `chat-agent:open` event; the chat product itself is out of scope (Q1). |
| Third-party widgets | None. No chat script is loaded in this task. |
| Sample numbers | None invented. If the phone or WhatsApp number is missing, that button is simply not shown (no dead link). |

## 1. Placement and wiring

- `partials/floating_contact.html`, included in `base.html` after the footer and before the back-to-top button.
- Data comes from a small builder `get_floating_contacts(lang, ui)` in `contact.py`, reusing `get_contact_section` (so no new queries and the same 3600 s cache): `{phone_href, wa_href, chat_enabled}` or `None` when there is nothing to show.
- Base CSS `static/css/floating.css` (prefix `fc-`), linked from `base.html` only when the builder returns data. No JS file is needed for Call and WhatsApp (plain links). A few lines in `site.js` (or a tiny `floating.js`) only for the chat event.

## 2. Hard-coded strings (`UI[lang]`; Arabic to be reviewed by a native speaker)

| Key | English | Arabic (draft) |
|---|---|---|
| `fc_label` | Quick contact | تواصل سريع |
| `fc_whatsapp` | Chat on WhatsApp | تواصل عبر واتساب |
| `fc_call` | Call the clinic | اتصل بالعيادة |
| `fc_chat` | Chat with an agent | تحدث مع موظف |
| `fc_wa_text` | Hello, I would like to ask about an appointment. | مرحباً، أود الاستفسار عن موعد. |
| `fc_new_tab` | (opens in a new tab) | (يفتح في علامة تبويب جديدة) |

## 3. Data model

Add to the existing singleton `ContactSettings` (one migration, default off):

| Field | Type | Notes |
|---|---|---|
| `chat_agent_enabled` | BooleanField, default `False` | "Show the Chat with agent button". Help text: "Leave off until the chat service is ready." |

The receiver that already clears `CONTACT_CACHE_KEYS` on `ContactSettings` save covers this flag.

## 4. Admin

`ContactSettingsAdmin` gets a fieldset "Floating buttons" with `chat_agent_enabled` and a note: "The Call and WhatsApp buttons use the numbers in the Info strip."

## 5. Behaviour

- **WhatsApp**: `<a href="https://wa.me/<digits>?text=<encoded fc_wa_text>" target="_blank" rel="noopener noreferrer">`, `aria-label` = `fc_whatsapp` + `fc_new_tab`.
- **Call**: `<a href="tel:+966...">`, `aria-label` = `fc_call`. On desktop without a phone app the link may do nothing; acceptable.
- **Chat with agent** (only when enabled): `<button type="button" data-chat-agent aria-label="Chat with an agent">`; on click it dispatches `document.dispatchEvent(new CustomEvent('chat-agent:open'))`. Until a chat product listens to the event, the click does nothing (documented in the design as the hook for the later integration).
- Order top to bottom, as in the reference: (Chat when enabled), WhatsApp, Call. The chat button is added above the other two, so enabling it later does not move them.
- Stays fixed while scrolling (`position: fixed`), above page content, below the Bootstrap navbar toggle and modals (`z-index` 1030, same layer as back-to-top; Bootstrap modals at 1055 cover it).
- Hover: lift 2 px with a soft shadow; always plays (the site ignores the OS reduced-motion setting).
- No analytics or tracking.

## 6. Visual design

- Buttons 56 px circles (48 px under 576 px), 12 px gap, stacked vertically, 16 px from the edges (plus `env(safe-area-inset-bottom)` on iPhones).
- WhatsApp `#1f8f5f`-family green gradient, Call `#0a6f8a`-family blue, Chat (when on) navy `#0e3550`; white 24 px line icons (inline SVG, same style as `ct_icon.html`).
- Soft shadow `0 8px 20px rgba(14,53,80,.25)`. Focus ring 3 px, offset 3 px, visible against the page.
- The reference's small outlined chat badge on the phone button is the visual cue for the (future) chat button; the hidden chat button takes its own slot instead of a badge, so nothing is left half drawn while it is off. Confirm (Q4).
- The stack must not cover the form submit buttons in the Contact section at 375 px: the section keeps bottom padding of at least the stack height (about 140 px) on small screens.

## 7. Empty states

| State | Result |
|---|---|
| No phone and no WhatsApp number | no stack rendered |
| Phone only / WhatsApp only | only that button |
| Chat flag on, no numbers | only the chat button |
| Database error | no stack (the page still renders) |

## 8. SEO and accessibility

- The stack is a `<div class="fc-stack" role="group" aria-label="Quick contact">`; each control has an accessible name and a 44 px or larger target.
- Icons are `aria-hidden`; no text is added to the page body, so no SEO impact. Not included in JSON-LD (the same numbers are already there).
- The link text for the new-tab WhatsApp link includes a visually hidden "(opens in a new tab)".
- Does not trap focus and is last in tab order after the footer, before back-to-top.

## 9. Privacy and policy notes

- WhatsApp and phone links are plain links; no data is sent from the site. The prefilled WhatsApp text contains no personal data.
- The chat integration (Q1) will need its own privacy review (who stores conversations, consent notice) before it is turned on.

## 10. Tests (when implemented)

- Builder: numbers from the Info strip; WhatsApp falls back to the first phone; both missing returns `None`; chat flag respected; cache cleared when the Info strip or `ContactSettings` changes.
- Page: the stack appears on `/` and `/ar/`; `tel:` and `wa.me` hrefs equal the Info strip values; the chat button is absent by default and present when the flag is on; no hidden-but-rendered chat markup; back-to-top has moved to the other corner.
- Admin: the checkbox saves and toggles the button.

## 11. Acceptance criteria

1. Two round buttons (green WhatsApp above blue Call) are fixed at the bottom corner on every page and stay while scrolling.
2. Their numbers always equal the Info strip values.
3. The Chat with agent button does not exist in the page until the admin checkbox is turned on.
4. Arabic mirrors the corner and uses Arabic labels; no horizontal scroll at 375 px.
5. Back-to-top and the stack never overlap.
6. Existing tests keep passing.

## 12. Open questions (defaults used if unanswered)

| # | Question | Default |
|---|---|---|
| Q1 | What will "Chat with agent" open (own chat widget, a Tawk/Crisp-style service, or a live-agent page)? | Only a hook event now; no script loaded |
| Q2 | OK to move the back-to-top button to the opposite corner? | Yes |
| Q3 | In Arabic, mirror the stack to the bottom left? | Yes (matches the rest of the site) |
| Q4 | Show the chat as its own button in the stack (as designed) rather than a badge on the phone button as in the reference? | Own button |
| Q5 | Should WhatsApp use the Info strip WhatsApp slot even when it is disabled (current `default_whatsapp()` behaviour)? | Yes, same as the service buttons |
