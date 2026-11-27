# Changelog

## 0.16.4 (2026-11-27)

- The desktop app's server reads a request's body before it answers, refusals
  included. It used to refuse some requests (another site, a wrong app key, a
  body that is not JSON) without reading the body, and a connection closed with
  unread data is reset, so the caller could get a broken connection instead of
  the refusal. A Windows test job met this on 2026-11-27 (WinError 10053).

## 0.16.3 (2026-11-27)

- The workflow that publishes the site and its backup collection no longer fails
  at random. From November 21 to 27, 5 of its runs stopped at the publish step
  with "No artifacts named github-pages were found", under a second after the
  upload of the same run had succeeded: GitHub had not listed the new upload
  yet. Publishing now runs as a job of its own after the upload, as in GitHub's
  own Pages workflow, and if the upload is still not listed it waits 30 seconds
  and tries once more. Each of those failures sent the repository owner a
  failure notice; the site itself kept the previous run's copy.
- A browser test no longer fails during Federal Benefits Open Season, when the
  ticked idea's countdown reads "Days left in" instead of "Days to".

## 0.16.2 (2026-11-08)

- Story cards in the brief now fit a phone screen, so every story reads in
  full. 0.16.1 stopped the sideways swipe but left the cards wider than the
  screen, with their right edge cut off. The cause: the single phone column took
  the width of the widest card's narrowest layout, and a "Things to Do" story
  with a photo and a date tag that never wrapped needed more than the screen.
  Every card on the page took that width (353 pixels on a 345-pixel screen with
  a real brief). The column now shrinks to the screen, a card may be narrower
  than its contents' widest word run, and the event date tag wraps.
- Narrower brief margins on a phone: 8 pixels at the page sides (10 before) and
  10 pixels inside cards, the countdown, forecast and summary boxes (12 before).
- Notes in the code and tests no longer name the person who reported a problem.

## 0.16.1 (2026-11-08)

- The app on a phone can no longer be swiped sideways. A reader could scroll
  it from right to left; the cause did not show in phone tests at eight screen
  widths from 240 to 412 pixels with his kind of choices, so the page and the
  brief inside it now hide anything wider than the screen instead of letting it
  be panned to.
- Narrower side margins on a phone: 12 pixels for the page and its header (16
  before), 12 inside cards and notices (14 before); the brief still runs from
  edge to edge.
- Form fields never grow wider than the screen (a settings field reached 284
  pixels on a 280-pixel screen, as with a large page zoom).

## 0.16.0 (2026-11-08)

More feeds, and none the page cannot read.

- Library categories gain `server_feeds`: feeds web pages cannot read. GitHub
  reads them for the backup collection every four hours, and the desktop app
  and a GitHub copy read them directly. The web page never asks for them, even
  when a category saved earlier still lists one, so they no longer show as "not
  readable from a web page" under Sources and filters.
- The 12 library feeds that refused the published page (checked from it in
  Chrome on 2026-11-08: Federal News Network three times, Government Executive
  twice, FedWeek, FedSmith, FedImpact, Nextgov, Defense One, BleepingComputer,
  The Hacker News) move to server feeds.
- 29 new server feeds, each read from a computer on 2026-11-08: Defense News,
  C4ISRNET, Breaking Defense, DefenseScoop, Military Times, Task and Purpose,
  DoD News, Federal Times, FedScoop, MeriTalk, Yahoo Sports NHL, The Hockey
  Writers, The Verge AI, TechCrunch AI, ZDNET AI, MIT Technology Review AI,
  SecurityWeek, The Record, Krebs on Security, Help Net Security, The Register
  security, SANS Internet Storm Center, Network World, CSO Online, Kiplinger,
  CoinDesk, Cointelegraph, Decrypt and The Block.
- 4 new feeds the page reads itself: VA News (Military and Veterans), the
  Google AI blog (AI Tools and Prompting), the Federal Register's OPM documents
  (Federal Workforce Actions and Federal Pay, Leave and Benefits) and
  MarketWatch top stories (Markets and the Economy). Saved categories get them
  through "The library has newer feeds"; adding them also brings the server
  feeds along for an exported GitHub copy.

## 0.15.0 (2026-11-08)

- Saved categories can take the library's newer feeds. A category keeps the
  feeds it had when you chose it, and the library has gained feeds since; a
  reader's AI Tools and Prompting, saved before the library listed its feeds,
  read nothing from feeds. When the library has feeds your saved categories lack,
  Today's brief and Fine-tune categories show a card with the count and, under
  "Which feeds", each category's sites. **Add them** adds those feeds after your
  own (your own stay, in their order, and nothing else changes); **Not now**
  hides the card on Today's brief until the library adds more. A feed already in
  either of a category's lists is never offered.
- The two engines share the rule (`feedUpdates` and `applyFeedUpdates` in
  `app/js/engine.js`, `feed_updates` and `apply_feed_updates` in
  `dailybrief/engine.py`), with a parity test.

## 0.14.1 (2026-11-08)

- A brief no longer fails when the phone's screen goes dark while it is being
  built. On 2026-11-07 and 08 a phone read the publisher feeds, then lost the
  page's connection: the backup collection gave "no answer in time", the local
  stations, the event calendar and the news index all failed, and every desk said
  "Not checked today, because the news search did not answer". Each request now
  waits while the page is out of view or the device is offline, and a request
  broken that way is asked again (twice at most) once the page is back. The time
  spent waiting does not count against the news search's time limit. While the
  page is in view but offline, the progress card says it is waiting for a
  connection.
- The GDELT news index refuses any word or quoted phrase shorter than three
  characters, which failed Defense Enterprise AI's searches every day ("Your
  search contained a keyword that was too short"). The page now spells out the
  short words the library uses for this index (AI, GM, IT and a few others) and
  leaves out any other short word; Google News searches are unchanged.

## 0.14.0 (2026-11-01)

- Softer light theme: the page is #dfe4ea and cards #f3f5f8 instead of pure white.
- A theme switch in the header: Auto follows the device; Light and Dark are saved in this browser (`db.theme.v1`) and applied before the page draws.
- Phones: the switch, chips and step buttons are at least 44 px.
- The offline worker deletes only its own caches (names starting `db-`), so other apps on the same github.io address keep their offline copies.
- Tests: the two build-cache command tests pin the clock to their fixtures' date; with the real clock they began failing four days after the fixtures were written.

## 0.13.0 (2026-10-26)

Federal dates on the way to a federal retirement.

- The federal **Days to retirement** idea now adds the federal dates between
  today and your retirement date, each with its source:
  - the next FEHB and FEDVIP Open Season, when it opens (with the plan year) and
    when it closes (5 CFR 890.301(f): the second Monday of November to the second
    Monday of December);
  - the end of this leave year and the start of the next (OPM's leave-year table:
    a leave year starts on the first day of the first full pay period in January,
    such as January 10, 2027);
  - your final Open Season as an employee, the last one to open before your
    date, when it opens and closes.
  They sit among the other steps in date order.
- A federal retirement countdown saved before this version gets these dates
  once, when the page opens. A date you remove afterwards stays removed. A
  countdown saved without its idea gets them when you follow a federal
  category.
- Two desktop-app tests read recorded stories dated October 23, 2026 and failed
  once those were three days old. Their recorded feeds now move with the clock.

## 0.12.0 (2026-10-26)

Your own town's events first, and a brief that fits a phone.

- Things to Do asks the station calendar for events in your town itself (within
  5 miles of it) before the wider area (within 20 miles). A bigger town nearby
  with a busy calendar no longer pushes your own town's events out: in a test
  around a small Florida city, the 20-mile list held only its neighbors' events
  while the city's chamber, library and market events sat on the same calendar.
  When your town fills the brief, the page asks only once; the same event is
  never listed twice.
- On a phone, today's brief runs from edge to edge of the screen, and the page
  keeps narrower margins (10 pixels at the sides, 12 inside each box), so
  stories, the forecast and countdowns get more of the width.
- Countdown milestone tags stay one line tall and the same width, so the steps
  line up, and several countdowns side by side fit any window, even under 300
  pixels. Very long words or web addresses wrap instead of pushing the page
  sideways.

## 0.11.1 (2026-10-26)

- Countdowns saved before 0.11.0 lose the steps that assumed the reader
  qualifies: "Apply for Social Security if it starts then", "Decide when to
  start Social Security and Medicare" and "Re-enroll in FSAFEDS if you use it".
  Steps you wrote yourself stay. This happens when the page opens, for saved
  choices, unsaved setup changes and restored backups.
- The Federal Benefits Open Season idea no longer adds the FSAFEDS step, for
  the same reason: not every reader uses FSAFEDS.

## 0.11.0 (2026-10-26)

Email this brief.

- Today's brief has an **Email this brief** button. It opens the phone's or
  computer's share menu with the brief attached as a page and its text as the
  message, so you pick Gmail, Outlook, Mail or another app and press Send
  (Android, iPhone, and Edge, Chrome or Safari on a computer). Where a browser
  cannot share files, it saves the page and opens a new email in your mail app
  with the subject and the start of the brief, for you to attach the page.
  Nothing is sent by the page, and no account or address is stored; this is not
  the email sending that 0.2.0 removed.
- Retirement countdown ideas no longer include Social Security or Medicare
  steps. Retiring does not make anyone eligible for either, and their timing
  depends on age, not on the retirement date. A countdown you already saved
  keeps its milestones; remove that one under Your countdowns.

## 0.10.1 (2026-10-26)

No idea or countdown shows twice.

- Only one "Days to retirement" idea shows at a time: the federal one when a
  federal category is chosen, otherwise the general one. Before, More ideas
  could list both. Ideas are now kept apart by name as well as by id, in the
  ideas that fit and in More ideas, for every category, reader and time of
  year (a test checks them all).
- A countdown saved before ideas carried an id (from 0.9.x) now ticks its idea
  by name, so ticking that idea no longer adds a second copy, and unticking
  removes it.
- The same countdown saved twice (same name and date) loads once, and the
  brief draws it once, in the web page, the desktop app and the GitHub copy.

## 0.10.0 (2026-10-26)

Several countdowns.

- The brief can show up to four countdown cards, side by side on a wide screen,
  each with its own milestones. A countdown leaves the brief once its date has
  passed.
- The countdown question, now **Your countdowns**, lists the ideas as tick
  boxes. Tick as many as you like (up to four); each becomes its own countdown,
  and unticking removes it. Personal ideas ask for their date first. The ideas
  that fit your categories come first; every other idea is under More ideas.
- Each countdown has its own fields (label, date, start, milestones) with
  Remove, and **Add your own countdown** adds a blank one. Your choices lists
  every countdown.
- Settings: `countdown` (one, with `enabled`) becomes `countdowns`, a list of
  `{label, date, start, milestones}`. Older settings, saved choices and backups
  carry their countdown over as the first entry, or none when it was off, in
  the web page, the desktop app and the GitHub copy.

## 0.9.2 (2026-10-25)

- Countdown ideas are now one optional list, **Start from an idea**, instead of
  a set of idea cards that always showed. Nothing shows until you pick an idea;
  then only that idea's date and milestones show, with a button to use it.
  "No idea, thanks" hides it again. The list puts the ideas that fit your
  categories first and every other idea after them; Medicare is never in the
  first group.
- "Days to the launch" no longer comes from the AI categories, only from Small
  Business and Open Source.

## 0.9.1 (2026-10-25)

- Medicare Open Enrollment is no longer suggested on its own, because most
  readers are not on Medicare. It waits in a new **More ideas** list, where any
  idea can be picked and shown.
- The federal categories (Federal Retirement, Federal Workforce Actions, Federal
  Pay) suggest **Federal Benefits Open Season** instead: FEHB, PSHB, FEDVIP and
  FSAFEDS, from the second Monday of November to the second Monday of December
  (5 CFR 890.301(f); November 9 to December 14 in 2026). During the season its
  milestones include re-enrolling in FSAFEDS, which does not carry over.
- The hurricane season is suggested only for states on the Atlantic or Gulf
  coast; elsewhere it is in More ideas.

## 0.9.0 (2026-10-25)

Countdown ideas from your categories.

- The countdown question now suggests up to four countdowns that fit the
  categories you picked, in your order. Dates that follow a published rule fill
  in with one tap: Election Day (2 U.S.C. 7), Thanksgiving, Tax Day (April 15,
  or the next business day past a weekend or Emancipation Day), the Atlantic
  hurricane season (June 1 to November 30) and Medicare Open Enrollment
  (October 15 to December 7). Personal countdowns (retirement, federal
  retirement, a trip, a move, a launch, an exam, the first day of school, race
  day, draft day, a season opener) ask for your date and set their milestones
  back from it; milestones already past drop out.
- Each idea names the category it came from. Filling one in says what it set
  and offers Undo, which puts your earlier countdown back.
- New file `app/js/ideas.js` holds the ideas and the date rules, with tests
  against published dates.

## 0.8.1 (2026-10-25)

- On a Windows computer without Python's time zone data (the `tzdata`
  package), the desktop app showed build and story times in UTC. It now uses
  the computer's own clock, which is the reader's zone on a desktop; a US zone
  that does not match the computer's clock still falls back to UTC rather than
  a wrong time. `py -m pip install tzdata` gives exact zone names for any zone.
  The Windows test run now installs `tzdata`.

## 0.8.0 (2026-10-25)

Things to Do lists real events near your town.

- In the US, Things to Do now asks the community calendar of the nearest local
  TV station for the week's events within 20 miles of your town. 145 station
  calendars in 39 states run on CitySpark (`app/data/calendars.js`, rebuilt with
  `python tools/calendars_source.py`). The calendar also carries the events that
  visitor bureaus and venues submit.
- Events lead the desk a day at a time, so the week shows rather than one
  evening, and each has a blue pill with its day and time in your time zone and
  its venue and town. Each opens on the organizer's page, or, for an event listed
  only on a social site, on the station's calendar. A finished event drops out.
- Your browser asks the calendar directly, for you alone, with your town's
  rounded map position, never its name. Nothing is copied to GitHub: CitySpark's
  terms allow personal, non-commercial viewing. The page credits the calendars
  and asks you to check details with the organizer.
- Sources and filters lists the events and the calendar they came from, and a
  town desk whose calendar answered counts as checked.
- Links that differ only after "#/" or "#!/" (one-page sites such as these
  calendars) now count as different stories.

## 0.7.1 (2026-10-25)

See when your brief was built, in your own time.

- The brief shows **Built** with the day and time under its date, for example
  "Built Sunday, October 25, 2026 at 9:56 AM CDT", so a reader can tell a
  fresh brief from an old one. The status line and the brief heading in the
  app say the same, and an old brief reads "Not built yet today. The page
  below was built ...". The plain text and the GitHub issue carry the line too.
- Story times and the forecast's "updated" time now use your time zone
  instead of UTC ("Oct 25, 9:20 AM CDT" instead of "Oct 25, 14:20Z"). The
  zone comes from your choices, or from the browser when none is set. US zones
  use their usual letters, other zones show the offset (UTC+5:30), and an
  unknown zone reads as UTC.
- The footer no longer repeats the UTC build time; the saved brief file still
  stores every time in UTC.

## 0.7.0 (2026-10-24)

Put your categories in order.

- Setup has a new third question, **Put them in order**. It lists the
  categories you picked with buttons to move each one up, down or to the top.
  The brief shows the categories in that order, most important first, and a
  story that fits two categories goes to the one higher on the list. The
  buttons work with touch, mouse and keyboard, keep the page where it is, keep
  the focus on the moved category and announce its new place.
- **Your choices** has an **Order** row with its own Change link.
- Setup now has nine questions. Change links find their question by name, so
  a new question never sends a link to the wrong page.

## 0.6.3 (2026-10-24)

- Choices saved before 0.2.0 no longer show "delivery.channels lists email"
  under "Worth a look" on every review. The retired email channel and email
  settings are dropped quietly when the choices load, when a backup is
  restored and when a settings file is checked, in the web page, the desktop
  app and the GitHub copy. Any other unknown channel is still an error.

## 0.6.2 (2026-10-24)

"Not checked today" only when nothing could check the desk.

- A desk whose news searches failed now counts as checked when the backup
  collection covers its category, because GitHub searched it (Google News and
  its feeds) within the last four hours. Such a desk says "No new items",
  meaning nothing new that you have not already been sent, instead of "Not
  checked today". On 2026-10-24 the Federal Workforce and Federal Pay desks
  said "Not checked today" on a second brief of the day, while the backup
  held their stories, already shown in the first brief.
- Federal Workforce Actions and Federal Pay, Leave and Benefits read more
  federal news feeds on GitHub (FedWeek, FedSmith, Federal News Network). In a
  check on 2026-10-24 they offered up to 4 more on-topic stories for workforce
  actions and up to 9 for pay and benefits from the last four days.

## 0.6.1 (2026-10-24)

A tab left open across a release no longer builds the brief with the old code.

- Before every brief, and when the page comes back into view, the page asks the
  site which version it serves. When the site's version is newer, the page
  reloads once and then builds the brief, so a phone tab opened before a
  release still gets the new sources (such as 0.6.0's local station news). It
  never reloads twice for the same version.
- The status line names the version that built the brief when it is older than
  the page ("Built by version 0.5.1; check again to use 0.6.1").

## 0.6.0 (2026-10-24)

Town news comes from GitHub alone.

- **Local news by state.** The Pages workflow now reads the news feeds of
  about 400 local TV stations every four hours (their sites do not let web
  pages read them) and publishes one file per state beside the app, with the
  newest 30 stories per station from the last four days. Every state and DC
  has at least one station. A station that does not answer keeps its recent
  stories from the file already on the site.
- The page reads only the file for your state (from the State or region
  answer) and keeps the stories that name your town or a nearby place. Your
  town is never sent anywhere. GDELT is asked only for what is still short.
- The station list, `dailybrief/local_stations.json`, comes from the station
  groups' own published lists (Gray, Nexstar with TEGNA, Scripps, Hearst) plus
  stations from other groups; `tools/stations_source.py` rebuilds it and keeps
  only stations whose feed answers with recent stories.
- A town desk whose local stations answered is "checked", even on a day the
  news search refuses; only a desk with no answering source says "Not checked
  today".
- The town categories' topic words are stricter now that they see every local
  story: Local Government no longer counts a story just for saying "county" or
  "city", and crime stories stay out of Local Government, Local Sports, Things
  to Do and Weather and Safety.
- The news search stops starting searches after 90 seconds, so a slow news
  index cannot hold a brief for minutes (a live test on 2026-10-24 waited six
  and a half minutes on it before this change).
- The desktop app and the GitHub copy read the same stations directly for town
  categories. Both stay optional: the web page needs neither.

## 0.5.1 (2026-10-24)

The backup collection survives a run that Google News turns away.

- On 2026-10-24 Google News answered every search from GitHub's servers with
  "Service Unavailable", and the backup run ran out of time after 36 of 62
  categories. Now three refused searches in a row end the searching for that
  run, and every category still reads its feeds: a test run with Google
  refusing finished in 36 seconds with stories for 59 of 62 categories.
- Stories from the file already on the site stay when they are still within
  four days and on topic, so one bad run cannot empty a category. The new
  `build-cache --previous` option names that file; the Pages workflow
  downloads it from the site first.
- The desktop app and the GitHub copy stop asking Google News after three
  refused searches in a row, too, and read the feeds for the rest of the run
  (the web page already does this with its news index).
- Town searches now ask for your town **or** the nearby places you listed (up
  to four names), instead of the town alone. The nearby places already counted
  as local; now they are searched too. A small town's news often names only its
  county: in a test for one small city on 2026-10-24, Google News found 11
  stories for the five town categories this way, against 3 for the town name
  alone.

## 0.5.0 (2026-10-24)

Town categories no longer depend on the news search alone.

- The town question adds **State or region** and fills it, with the county, when
  you pick your town for the forecast. The county joins the nearby places that
  count as local.
- **Your local news feed**: paste up to five feed links (a local TV station or
  paper). Every town category reads them, and their stories still have to name
  your town or a nearby place. A **Check** button reads each feed and says how
  many stories name your area, or that the site does not let web pages read it.
- The desktop app and the GitHub copy add your state to town searches on Google
  News. A `{region}` placeholder is available to any category.
- A desk whose searches all failed now says **Not checked today** (on the card,
  in the summary and in the plain text) instead of "No new items".
- Your choices shows your area with its state, the nearby places and your local
  feeds.

## 0.4.0 (2026-10-24)

A busy news index no longer empties a brief.

- **Backup collection.** The project's GitHub workflow now rebuilds a file of
  stories for every library category every four hours, from Google News and
  every library feed (including feeds web pages cannot read), and publishes it
  beside the app. The page reads it after the publisher feeds and before the
  GDELT news index, so GDELT is asked only for what is still short: mostly the
  categories about your town and topics you typed. Reading the file sends
  nothing about you anywhere. `python -m dailybrief build-cache` builds it.
- **On-topic feeds.** A category can list feeds about its topic and nothing
  else (a tennis feed for tennis). Their stories count as on topic without a
  must-mention word; the leave-out words and every other filter still apply.
  Both engines and both collectors support it, and the category editor has a
  box for it.
- **More feeds a web page can read.** A live check of all 67 categories with
  GDELT switched off found 16 empty; 31 categories gained feeds verified
  readable from the published page (more New York Times and Fox News sections,
  CNBC sections, ESPN fantasy and tennis, Dark Reading, the GitHub blog and ten
  Industry Dive trade sites), 16 of them as on-topic feeds.
- The building panel shows a Backup collection stage, and Sources and filters
  counts the stories it gave.

## 0.3.0 (2026-10-23)

Setting up and reading the brief are now clearly separate.

- Before setup is saved, the app shows only the setup questions, AI
  assistants, Settings and Help. Nothing is collected until **Save and build
  my brief** on the last question. A **See a sample brief** button shows what
  the result looks like.
- Saving shows **Setup complete**, then a **Building today's brief** panel that
  names each stage (your choices, publisher feeds, news search, your page)
  before the brief appears.
- After setup the app opens on **Today's brief**, with a line that says whether
  today's brief is ready, being built, or not built yet.
- The Setup tab becomes **Your choices**: the saved answers, each with a
  Change link. Changes apply only on **Save changes**; **Cancel changes**
  keeps the saved ones, and a reminder shows on other pages while changes are
  unsaved. If the choices change after today's brief was built, the page
  offers to rebuild it.
- The numbered tabs and the Next and Back bar between pages are gone.
- Ticking a category no longer jumps to the top of the page: the tile changes
  in place. Packs, typed topics and other changes on a page keep the scroll
  position, the open groups and the focused box.
- A brief pasted from an AI assistant before setup shows on the AI assistants
  tab.

## 0.2.1 (2026-10-23)

- More categories read publisher feeds that allow web pages (The New York
  Times, Fox News, Wired, CNBC, ESPN and CBS Sports), so most categories fill
  even when the GDELT news search is busy. Only the five categories about
  your own town (local news, local government, local sports, things to do,
  and weather and safety in your town) still depend on the search.
- Each feed address is read once per run and shared by every category that
  lists it.
- The test workflow stops a stalled job after 20 minutes.

## 0.2.0 (2026-10-23)

The web address is now the whole app: it collects the news itself, remembers
your choices in your own browser, and shows the brief as a full web page.

- Collects in the browser, free and with no key: the GDELT news search, the
  publisher feeds that allow web pages to read them, and an Open-Meteo forecast
  for your town. Requests to GDELT are spaced out and retried once.
- The brief is a web page, not an email: category icons, story photos from the
  publishers' own feeds and share images, a forecast panel, and header artwork.
- The category library grows from 22 to 67 categories in 11 groups, adding
  weather, sports (NFL, college football, NBA, college basketball, MLB, NHL,
  soccer, golf, motorsports, tennis, fantasy), top news, entertainment, science
  and space, and life and home, plus five new packs.
- Email sending is removed everywhere (SMTP, mail settings, the `send` command,
  the `.eml` draft). Settings from 0.1.0 that list email still load, with a
  warning. If you saved mail settings, delete `smtp.json` from your data folder.
- `run --mark-read` keeps a scheduled run on your own computer free of repeats.
- Tests no longer fail in a copy that set its own delivery time.
- The app declares its own install identity (`/daily-brief-sitrep/`), so it
  never shares one with another app installed from the same github.io site.

## 0.1.0 (2026-10-23)

First public version.

- Runs entirely on GitHub, free: `.github/workflows/daily-brief.yml` collects
  the news from Google News RSS and publisher feeds, builds the newsletter, and
  delivers it as a GitHub issue (no password) or by email through your own mail
  account, twice-daily UTC runs with a delivery-time gate for daylight saving
  time, and the no-repeat history in the Actions cache. No keys or paid services.
- Web app (GitHub Pages, home screen, or opened from disk): an eight-question
  setup interview, a category editor with a 22-category library and five starter
  packs, your own categories in plain words, newsletter preview, email draft
  (.eml), copy for email, settings file, backup and restore.
- Desktop app (`Start-Windows.bat`, `Start-Mac.command`, `start-linux.sh`):
  live news from Google News RSS and publisher feeds, the permanent no-repeat
  history, SMTP sending, a source health report, and scheduled runs with
  `python -m dailybrief run --send`.
- AI prompt for Claude, ChatGPT, Gemini and Grok: interview, run, update and
  JSON modes, Lead Analysis, SEEN HISTORY, and a compact version for
  size-limited instruction boxes.
- Newsletter theme: masthead, optional countdown with milestones, stat tiles,
  freshness bar, Lead Analysis, colour-coded category cards and freshness pills.
- Browser and Python engines tested against each other for identical results.
- Checked on live feeds and by an adversarial review before release: em dashes
  in feed headlines, a stricter career desk, a refused government feed removed,
  "Mark as read" no longer cancels the scheduled email, safer backup restore
  and mail settings, a once-a-day guard on "Email it now", unreadable dates left
  out, a faster no-repeat check, neutral examples, and prompt fixes for JSON
  mode, dates and settings order. See docs/ROADMAP.md, section 2.
