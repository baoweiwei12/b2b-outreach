# Platform recipes

Sections marked "verified" come from real runs. The rest is still general knowledge; replace it with what actually
worked (search URLs, where the contact info sits, how the send button behaves, what limits showed up).

The runs were recorded with Claude in Chrome, so the steps name its actions. The Claude desktop app's built-in
browser (`mcp__Claude_Browser__*`) has actions of the same names. With another browser tool use the equivalent
(see "Browser" in SKILL.md): `navigate` = open the URL; `find` = search the page snapshot for the element;
`computer` click / type / key = click / type / press; screenshot or zoom = screenshot; `javascript_tool` = run the
snippet in the page (Chrome DevTools MCP: `evaluate_script`, as a function body). Coordinates differ with the window
size, so locate elements again instead of reusing the numbers below.

## Google Maps (best source for local businesses) — verified 2026-12-01

Works without signing in. One query plus one JS pass gives ~40 listings with website and phone.

1. Navigate to `https://www.google.com/maps/search/<query>+in+<city>+CA`, e.g. `head+spa+in+Irvine+CA`.
   Wait ~3 s. The left panel is `div[role="feed"]`.
2. Load more and list them (one `javascript_tool` call):
   ```js
   const feed = document.querySelector('div[role="feed"]');
   for (let i = 0; i < 6; i++) { feed.scrollTop = feed.scrollHeight; await new Promise(r => setTimeout(r, 1500)); }
   [...document.querySelectorAll('a.hfpxzc')].map(a => ({ name: a.getAttribute('aria-label'),
     info: a.closest('div[jsaction]')?.parentElement?.innerText.replace(/\n+/g,' | ').slice(0,200) }))
   ```
   `info` holds rating, review count, category, street address and one review snippet. Results repeat; dedupe by name.
3. Details for up to ~12 listings per call (put the exact aria-label names in `want`):
   ```js
   const want = ["Name 1", "Name 2"];
   const out = [];
   for (const name of want) {
     const a = [...document.querySelectorAll('a.hfpxzc')].find(x => x.getAttribute('aria-label') === name);
     if (!a) { out.push({ name, err: 'not found' }); continue; }
     a.click(); await new Promise(r => setTimeout(r, 2200));
     const w = document.querySelector('a[data-item-id="authority"]'); let website = '';
     if (w) { let u = new URL(w.href);
       if (u.hostname.includes('google.com') && u.searchParams.get('q')) u = new URL(u.searchParams.get('q'));
       website = u.hostname + u.pathname; }
     out.push({ name, website,
       phone: document.querySelector('button[data-item-id^="phone:tel:"]')?.getAttribute('data-item-id')?.replace('phone:tel:', '') || '',
       address: document.querySelector('button[data-item-id="address"]')?.getAttribute('aria-label')?.replace('Address: ', '') || '' });
   }
   out
   ```
   Return `hostname + pathname` only: the Chrome extension redacts any returned URL that has a query string
   (`[BLOCKED: Cookie/query string data]`). The city is the second-to-last comma part of `address`.
4. Clicking a listing can move the map and reload the list, so names from step 2 may stop matching
   ("not found"). For those, search `https://www.google.com/maps/search/<name>+<street address>` and read the
   same selectors on the place page.

Queries come from the campaign's `campaign.md` 搜索词 section. One broad query per metro (`<category> in <city>`)
already returns listings from the surrounding cities, so start broad and only add city-specific queries when the
list stops producing new names.

What the "website" field really is: about 70% own sites; the rest are an Instagram profile, a booking page
(Vagaro, GlossGenius, heygoldie, bychronos) or empty. Booking-page-only shops usually have no email; keep
them as `status=new` and look for an Instagram once signed in.

## Business websites (contact info and hooks) — verified 2026-12-01

Navigate to the site and run this once per site (works on Wix, Squarespace, WordPress, Google Sites):

```js
(() => { const links=[...document.querySelectorAll('a[href]')].map(a=>a.href);
  const pick = re => [...new Set(links.filter(h=>re.test(h)).map(h=>{try{let u=new URL(h);
    if(u.hostname.includes('google.com')&&u.searchParams.get('q')) u=new URL(u.searchParams.get('q'));
    return u.protocol==='mailto:'?decodeURIComponent(u.pathname):u.hostname+u.pathname}catch(e){return ''}}))];
  const t=(document.body&&document.body.innerText)||'';
  const emails=new Set([...pick(/^mailto:/i),...(t.match(/[\w.+-]+@[\w-]+\.[a-z]{2,}/gi)||[])]);
  return {title:document.title, emails:[...emails], ig:pick(/instagram/), fb:pick(/facebook/),
          text:t.replace(/\s+/g,' ').slice(0,1500)} })()
```

- Most head spa sites list an email (often Gmail) and an Instagram in the footer; about half link Facebook.
- `facebook.com/profile.php` links lose their `?id=` to the redaction; open the site's Facebook icon by hand when
  Facebook is the channel.
- Good hooks sit in the first 1,500 characters: a named signature ritual, a seasonal special, a badge
  ("2026 Google Top 10"), number of locations, a memorable line of copy. Multi-location shops say so in the
  title or a Locations menu, and are the best Headspa Bed targets (they buy beds for each new location).
- If `document.body` is null, wait 2 s and rerun.
- Some sites sit behind Cloudflare and block the browser ("Sorry, you have been blocked"). Don't retry;
  find the Instagram with a Google search: `"<business name>" <city> instagram`.
- Some old domains now redirect to unrelated (gambling) sites. Mark the lead `skipped` with that note and never
  use the domain.

## Instagram (source + DM) — send verified 2026-12-02, sourcing not yet

Send (3 DMs from a personal account on 2026-12-02, no warnings):

1. Navigate to `https://www.instagram.com/<handle>/`. Check the header (name, address) matches the lead.
2. `find` "Message / 发消息 button on profile header" and click it. A small chat popup opens at the bottom right of
   the profile page (not the `/direct` inbox). An empty thread means no earlier contact; if it already holds
   messages, stop and check the tracker before sending anything.
3. Click the popup's composer (placeholder "Message..." / "发消息...", bottom of the popup; at 1316x904 it sat near
   (1090, 857), at 1568x760 near (1405, 722)), then `type` the approved text in one go. Never press Return before the text is complete.
4. Before sending, read the composer back and compare it with the approved text character for character:
   ```js
   [...document.querySelectorAll('div[role="textbox"][contenteditable="true"], textarea')]
     .map(e => (e.innerText || e.value || '').trim()).filter(Boolean)
   ```
5. Press Return. Sent = the text shows as a blue bubble under a timestamp and the composer is empty
   (a full screenshot shows it; `zoom` can fail if the viewport size changed). Then log it.

The UI follows the account language (Chinese here: 关注 = Follow, 发消息 = Message). DMs to accounts that don't
follow the sender land in their message requests. Still to learn: what a limit warning looks like.

Sourcing (not verified yet): hashtag pages from `campaign.md` 搜索词 and location tags; keep business accounts with
an address or booking link in the bio. Hook material: pinned posts, recent reels, services in highlights.

## Facebook (page message) — send verified 2026-12-02, sourcing not yet

Send (1 page message from a personal profile):

1. Navigate to `https://www.facebook.com/<page>/`. Check name and address in the header match the lead.
2. `find` "发消息 / Message button in the page header" and click it. A Messenger popup opens at the bottom right.
   It shows suggested-question chips ("What service do you provide...", "Can I make an appointment?"):
   never click them, each one sends a message at once.
3. `find` the composer textbox (aria-label "发消息给<Page>" / "Message <Page>"), click it by ref, `type` the text.
4. Read it back with the same `div[role="textbox"][contenteditable="true"]` snippet as Instagram (also returns
   `aria-label`, which confirms the recipient), then press Return.
5. Sent = "已发送" / "Sent" under the bubble.

Many pages answer within a minute with an automatic away message ("We're away and can't respond right now...").
That is not a reply: note it in the lead's `notes`, don't log it as `reply`, keep the status `contacted`.

Sourcing (not verified yet): search "<category> <city>" → Pages tab. Many salons keep a page even if inactive.

## LinkedIn (distributors, chains, procurement) — connection request verified 2026-12-02

Only for distributors and chain owners / HQs, never single small salons. InMail needs a paid plan, so the first
touch is a connection request with a note; a normal message works only after they accept.

Finding the person:

- Small chains often have no company page, and LinkedIn's own people / company search by business name turns up
  only staff. Google works better: `site:linkedin.com/in "<business>" (founder OR owner OR CEO)`. Open the
  profile and check that Experience (職歴) lists the business as a current role before using it.
- Distributors (not verified yet): company search (beauty equipment distributor, spa supply, salon group) →
  People → owner, purchasing, operations.

Send (1 request with a note from a free personal account, Japanese UI):

1. Navigate to `https://www.linkedin.com/in/<slug>/`. Check the name and the current role at the lead's business.
2. Click the top-card Connect button (つながる / Connect) **by coordinate from a screenshot**; at 1316x905 it sat
   near (279, 395). The page has several "…さんにつながりを申請する" links, and clicking a `find` ref landed on the
   business-apps menu (ビジネス向け) instead; Escape closed it and nothing was sent.
3. A dialog asks whether to add a note: click メッセージを追加 / Add a note. Never 挨拶なしで送信 / Send without
   a note.
4. The note box allows **200 characters** on a free account (not 300), and personalized invites have a monthly
   quota: the dialog says how many are left ("今月はあと5件…" on 2026-12-02). When the quota runs out, stop
   LinkedIn and ask the user; don't fall back to requests without a note on your own.
5. The dialog lives in a shadow root, so `document.activeElement` is just `DIV#interop-outlet`. Click the
   textarea, then walk into the shadow roots to check focus and, after typing, read the text back:
   ```js
   let a = document.activeElement;
   while (a && a.shadowRoot && a.shadowRoot.activeElement) a = a.shadowRoot.activeElement;
   ({ id: a.id, len: a.value.length, value: a.value })   // expect id "custom-message"
   ```
6. Click 送信 / Send. Sent = a dialog "つながりリクエストが送信されました", a toast "<name>さんに招待が送信されました",
   and the top-card button turns into 承認待ち / Pending. A second prompt pushes identity verification (身元確認):
   click 後で / Later.
7. Log it with channel `linkedin`, and set the lead's `linkedin` (profile URL) and `contact_name`.

Don't send a second request while one is pending. Follow-ups wait until they accept; then use メッセージ.

## YouTube (source only) — not verified yet

- No direct messages exist. Head spa ASMR channels are often the shops themselves: take the channel's linked
  website / Instagram from the About section and contact them there.
- The "view email address" button sits behind a CAPTCHA; leave it alone.

## Email (Gmail web) — send verified 2026-12-02 (one test email to the user's own address)

Send from the mailbox named in `campaign.md` 发件人, plain text, one email per lead, no attachments on the first touch.

1. **Find the mailbox.** Several Google accounts can be signed in; `https://mail.google.com/mail/u/<n>/` opens them by
   position (0, 1, 2...). The right one has the sender address in the tab title ("Inbox ... - <address> - Gmail").
   A Google account without Gmail shows "Add Gmail to your Google Account": never fill that form, try the next `n`.
   On 2026-12-02 the user's mailbox was `u/2`. Never put an address in a URL, and don't read the inbox.
2. **Compose.** `find` "Compose button in the left sidebar", click it. A New Message window opens bottom right.
3. **Check focus before every `type`.** Typing with focus outside a field goes to Gmail's keyboard shortcuts. On this
   account single-key shortcuts were off, so the stray `?` only opened the shortcuts help panel; with shortcuts on,
   letters can archive or delete mail. Check with
   `({tag: document.activeElement?.tagName, aria: document.activeElement?.getAttribute('aria-label')})`.
   If the help panel opens, click its "Close" link (top right), never "Enable".
4. **To.** Click the "Recipients" line by coordinate, confirm focus is the `To recipients` combobox, then type the
   address followed by a comma (`name@shop.com,`). The comma turns exactly that text into a chip; Enter or Tab may
   pick an autocomplete suggestion instead.
5. **Subject.** Click the Subject field and type the subject.
6. **Body.** Clicking the "Message Body" element by `ref` did NOT move focus (it stayed on BODY) and the first attempt
   lost the text. Click by coordinate inside the empty body area instead, confirm focus is `Message Body` with
   `isContentEditable`, then type the body with `\n` line breaks.
7. **Read it back** before sending:
   ```js
   (() => { const s = document.querySelector('input[name="subjectbox"]');
     const d = s.closest('div[role="dialog"]') || s.closest('table') || document;
     return { to: [...new Set([...d.querySelectorAll('[email]')].map(e => e.getAttribute('email')))],
              subject: s.value,
              body: d.querySelector('div[aria-label="Message Body"][contenteditable="true"]')?.innerText }; })()
   ```
   `to` must be exactly the one approved address. A blank line in the body reads back as `\n\n\n`; compare after
   collapsing runs of newlines.
8. **Send.** `find` "Send button of the compose window", click it. Sent = a "Message sent" alert
   (`[role="alert"]`), the compose window gone, and the email at the top of `#sent`. Then log it.

