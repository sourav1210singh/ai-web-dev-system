# Design first, for a request that is one line and a link

"Is website ko redevelop karo" and a URL. That is the whole brief, and it is
the usual one. It is also enough: the old site says what the business does, who
it is for, what it is called and what it has photographs of. What it does not
say is what the new one should look like, and that part is yours.

On 26 December 2026 this system was given exactly that request on another
account. The page that came back was correct and ordinary. The person had to
ask whether the rest of the system had been used, and it had not. Two things
went wrong, and this file is about the second:

1. Nothing started the chain. The hooks do that now.
2. **Nothing in the chain made anyone design.** Every rule was about not being
   wrong. A white page with three cards breaks no rule, so it passed.

Work through this in order. Do not write a page file before step 3 is on disk.

## 1. Read the old site as a visitor

- Find every page: the sitemap, then the menu and the footer links.
- Study it, so there is a picture to beat:
  `node <study-reference>/study.js <old-url> --out reference/old --full`
  Open both screenshots.
- Write down, from the pages and not from memory: what they sell, the places
  they serve, phone, email, address, hours, prices if shown, every form and its
  fields, names, real claims with their source, the logo and its colours.
- **Save their photographs.** Their own pictures of their own work are better
  than anything stock, and a rebuild is entitled to them. Note the size of
  each: under 1000px wide cannot fill a hero.

A fact that is not on the old site and was not given is a marked placeholder.
Never an invented review, year, number or name.

## 2. Find three references yourself

Nobody sent one. That does not mean there is none, it means you pick.

- Choose for the **feeling the business needs**, not only the same trade. A
  roofer can learn more from an architect's site than from ten roofers.
- Start from the galleries in `study-reference/ui-sources.md`, or a search for
  the best sites in that field. Open each one and look at its screenshot before
  choosing it. A site you did not open is not a reference.
- Run `study.js` on the one you lean on most. That gives the numbers.
- Take **one named thing from each**: this one's type scale, that one's way of
  showing a process, the third one's footer. Measure, never lift: no markup, no
  pictures, no words, no brand colours of theirs.

If the person named a site they like, that one comes first. If they are there
and undecided, show the direction in two lines and go on unless they object. Do
not stop and wait on a one-line request.

## 3. Write `direction.md` in the project, before any page

```
# Direction: <business>

## What it is
One line: what they do, for whom, where.
What a visitor needs to know in the first ten seconds.
Character, in three words. Not clean, modern, sleek, premium or professional.
The material or place it belongs to: slate, a workshop, a harbour, a ledger.

## References
1. <url>  takes: <one named thing>
2. <url>  takes: <one named thing>
3. <url>  takes: <one named thing>

## System
Ground, ink, one accent, and where the accent is allowed. Hex, mixed for them.
Display face and text face, by name, and why. Sizes at 1440 and at 390.
Radius, base unit, one shadow or none.

## The one thing people will remember
The single moment that could only be this business, and how it is built.

## Front page
| # | Section and its job | Layout | Picture | Ground |

## Passes
Filled in at step 5.
```

**What the front page table has to satisfy.** Check it before building:

- Seven sections or more, each with a job. Cut one that has none.
- **No two neighbours share a layout**, and a row of equal cards appears once
  at most on the whole page.
- A real picture or a real object in the first screen.
- At least half the sections carry a picture, a drawing or a real thing shown:
  a price list, a map, a timetable, a before and after.
- Three different grounds, one of them dark or strongly coloured.
- One section that breaks the container and runs to the edge of the screen.

**Layouts to choose from**, by what the content is:

| When the content is | Set it as |
|---|---|
| A promise and a place | Full-bleed photograph, headline low in one corner, one action |
| A claim that needs room | One sentence at display size across the full width, nothing else |
| Five or more services | An index: large names in rows, a rule between, the picture changing as you move down |
| Two or three services, one main | Uneven split, 7 and 5 columns, the main one twice the size |
| How the job goes | Pinned picture on one side, steps scrolling past on the other |
| Work that was done | Gallery with mixed sizes, captions naming the place and the job |
| A change you can see | Before and after with a handle to drag, and both labelled |
| One strong number with a source | The number at display size, the source under it, beside a photograph |
| What a customer said, truly | The quote at heading size over or beside their job, with the name |
| Things to compare or prices | A real table, set well. Not cards |
| Where they work | A map or a drawn plan of the area, with the towns as text |
| Questions | Two columns: the title held still, the answers opening beside it |
| The last ask | Full-width coloured ground, one line, the phone number large |

**Restraint is not emptiness.** The rules in section 3 of `SKILL.md` say quiet
weights, flat surfaces, one shadow. That is how a page with strong pictures and
real typography stays calm. On a page with neither, the same rules leave
nothing. Earn the quiet first.

## 4. Pictures, when the old site has few

In this order, and write in `direction.md` which source each one came from:

1. Their own, from the old site or their public business profile.
2. **Openverse**, which answers without an account:
   `https://api.openverse.org/v1/images/?q=<words>&license_type=commercial,modification`
   Each result carries its licence and its attribution line. Prefer `cc0` and
   `pdm`; for `by`, print the attribution on the page. Download the file, never
   link to theirs: a borrowed address is slow and can vanish. Look at it before
   using it, because the search is loose. It refuses after about five quick
   searches, so space them out, and it also returns `by-sa`, which asks that an
   edited copy carry the same licence.
3. Generated, only if a tool for it is here, by `ai-image-direction`. Never a
   generated picture of their team, their premises or their finished work.
4. Drawn: a diagram of how the thing works, a section through the roof, a map
   of the area. Often better than a photograph nobody took.

Never ship a grey box, and never an icon standing in for a photograph. Where a
real photograph must come from the client, use the best picture above and list
the swap in the handover.

Every picture: cropped on purpose, `srcset`, `width` and `height`, WebP or
AVIF, lazy below the fold and not in the hero.

## 5. Build it, then improve it twice

`scaffold.py` gives the wiring: the head, structured data, headers, sitemap,
robots, the motion code. **Its three sections are not a design and must not
reach the person.** Take the wiring and replace the body.

Build the whole site, not the front page: every page the old one had, each with
a layout that suits it.

Then, with the site served:

```
node <study-reference>/study.js <url> --out qa/look --full
node <web-build-standards>/look.js qa/look/spec.json --out qa/look
```

1. Fix every MAJOR. "Reads as a skeleton" means go back to step 3, not add a
   picture to the hero.
2. **Open the full-page screenshots at 1440 and 390.** Put them beside the
   reference screenshots. If yours looks emptier, it is.
3. Go section by section and write in `direction.md`, under Passes, the five
   weakest things you can see. Name the section and the fault: "Services: three
   equal boxes again, nothing leads". "Could be more engaging" is not a fault.
4. Fix those five. Run it again. Do a second round. The first version is never
   the one that is handed over.
5. Cover the logo. If the page could belong to another business, the memorable
   moment is missing. Go and build it.

Any folder inside the project will do for `qa/look`. **Run both again after
the fixes for small screens**, because those fixes change the design.

Scroll it with the wheel as well. A still picture does not show a reveal that
never fires and leaves a section blank.

## 6. Then the rest of the chain, without being asked

Words, SEO and launch files, six widths, security, what happens behind the
page, the form. One job runs most of it together:

```
python <fix-job>/job.py new "<name>" --type build --domain <url> --old-url <old-url> --dir <project>
python <fix-job>/job.py diagnose <id> --dir <project>
python <fix-job>/job.py verify <id> --dir <project>
```

Hand over with: the link or how to open it, the direction in two lines, what
was checked and what it found, the placeholders and pictures the client has to
supply, and anything that was not done with the reason. Never "shall I run the
remaining checks?". They were part of the request.
