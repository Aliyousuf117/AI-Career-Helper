# Fix the checker before merging 169 resources

**169 of the 183 resources proposed in `oer_expansion.json` are genuine open educational resources under the UNESCO 2019 definition. Of these, 48 can be added exactly as written and 121 after corrections; another 11 should be rejected and 3 held.** Only one rejection turns on a NoDerivatives licence: OpenLearn's *MSE's Academy of Money*, which is CC BY-NC-ND 4.0. The other ten fail for one of four reasons. The page is gone; the real material sits off-site on a host that is All Rights Reserved or unlicensed (six MIT OpenCourseWare courses); the licence is the UK Open Government Licence or missing (*Everyday English 1* and *2*); or the entry is an advert, not a lesson. Every Arabic URL exists: all 19 Hsoub books download free without an account, and all eight Microsoft `translations/ar` files are live machine translations, complete for six of the courses. The weak point is the gate, not the data. Re-applying the project's checker rules to what the researchers fetched, it gets **61 of 183 verdicts wrong**. It would admit eight entries that should not go in as written, including the six off-site MIT courses, and refuse 53 valid ones: every OpenLearn course (Cloudflare answers HTTP 403), eight OpenStax books and both Security-101 courses. It would then silently drop at least five of the 38 new skills. `add_oer.py` writes the right schemas but has seven defects. Merging as written also fails two tests, crashes the PDF report on the first Arabic provider name, and lets new aliases misread ordinary IT vocabulary, which cuts a junior Python job's match score from 87.9 to 70.7. Corrected code and data restore the full test suite in scratch copies. What remains are eight owner decisions. The most urgent are how to verify the OpenLearn pages Cloudflare blocks, and how to honour OpenStax's and Conestoga College's bans on feeding their books to an LLM such as the site's Llama 3.1 coach.

## 169 of 183 entries meet the OER test, and only one fails on NoDerivatives

Each entry was judged against three rules:

1. The link answers HTTP 200.
2. The licence name and version are stated on the page or on its `license_url`.
3. The licence belongs to an accepted open family, with no NoDerivatives term and no "free to read" access. The accepted families are CC BY, BY-SA, BY-NC, BY-NC-SA, public domain or CC0, and open-source licences that cover documentation.

The third rule is UNESCO's. OER are materials "released under an open license, that permit no-cost access, re-use, re-purpose, adaptation and redistribution by others" ([UNESCO](https://www.unesco.org/en/legal-affairs/recommendation-open-educational-resources-oer)), so a licence that forbids adaptation cannot qualify. Six provider checks ran on 23 and 24 December 2026, scripted with the project's own User-Agent where possible. Alongside them, a code review ran the full test suite on scratch copies of the repository at commit `0904f10`. The totals:

| Provider | Entries | Accept (verified as written) | Accept with corrections | Reject | Hold | Would pass the uploaded checker |
|---|---|---|---|---|---|---|
| OpenStax (Rice University) | 36 | 28 | 8 | 0 | 0 | 28 |
| OpenLearn (The Open University) | 50 | 1 | 42 | 4 | 3 | 0 |
| MIT OpenCourseWare | 37 | 3 | 28 | 6 | 0 | 37 |
| Hsoub Academy (Arabic books) | 19 | 5 | 14 | 0 | 0 | 19 |
| GitHub and community lessons | 27 | 6 | 21 | 0 | 0 | 25 |
| Pressbooks, Lumen and BCcampus | 14 | 5 | 8 | 1 | 0 | 13 |
| **Total** | **183** | **48** | **121** | **11** | **3** | **122** |

"Accept" means the entry's own fields are right, but one such entry, OpenLearn's *How to write a CV*, still cannot pass today's link check. The last column applies the rules of `verify_oer.check()` to the pages the researchers downloaded. It is a reconstruction, not a live run of the script ([verify_oer.py](../scripts/verify_oer.py)).

**Every OpenStax licence claim is correct, including the version, though many public descriptions of these books are now wrong.** Thirty-five books are CC BY-NC-SA 4.0 and *Introduction to Intellectual Property* is CC BY 4.0. Both match the source XML, the CMS API and the reader pages ([CMS](https://openstax.org/apps/cms/api/v2/pages/?type=books.Book&fields=title,slug,book_state,license_name,license_version,license_url,publish_date&limit=250)). On **23 April 2026** OpenStax changed most live titles in its source repositories from CC BY 4.0 to CC BY-NC-SA 4.0, *Biology 2e* among them ([before](https://raw.githubusercontent.com/openstax/osbooks-biology-bundle/6a02bc26a2/collections/biology-2e.collection.xml); [after](https://raw.githubusercontent.com/openstax/osbooks-biology-bundle/db5f4a56b3/collections/biology-2e.collection.xml)). Any list that still calls *Biology 2e*, *Chemistry 2e* or *University Physics* CC BY describes the state before April. All 36 books are live and on their newest published edition. The eight corrections share one cause: their `license_url` is the openstax.org details page, a JavaScript shell with no licence text. Seven should point to the book's reader page, which names the licence in a book-specific sentence. The eighth, *Additive Manufacturing Essentials*, should point to its GitHub collection XML ([XML](https://raw.githubusercontent.com/openstax/osbooks-additive-manufacturing/main/collections/additive-manufacturing-essentials.collection.xml)).

**No OpenLearn course page states its licence version, and the badge it shows instead is wrong for three courses.** All 50 OpenLearn pages are live, free and readable without an account. All 47 course landing pages carry only a version-less badge whose alt text reads "by-nc", with no creativecommons.org link even in the raw HTML ([landing page](https://www.open.edu/openlearn/education-development/succeed-the-workplace/content-section-overview); [raw capture](https://web.archive.org/web/20261221115230id_/https://www.open.edu/openlearn/education-development/succeed-the-workplace/content-section-overview)). The version is on each course's Acknowledgements page, which confirms CC BY-NC-SA 4.0 for 41 courses ([example](https://www.open.edu/openlearn/mod/oucontent/view.php?id=20018&section=__acknowledgements)). The three articles state it on the page itself. Three courses show the same badge but carry other terms. *MSE's Academy of Money* is CC BY-NC-ND 4.0 ([Acknowledgements](https://www.open.edu/openlearn/money-business/mses-academy-money/content-section---acknowledgements)). *Everyday English 1* and *2* put their teaching sessions under the Open Government Licence v3.0, or under no licence at all ([EE1 Session 3](https://www.open.edu/openlearn/mod/oucontent/view.php?id=80927&section=__acknowledgements); [EE2 Session 1](https://www.open.edu/openlearn/mod/oucontent/view.php?id=85813&section=__acknowledgements)). Several accepted courses embed third-party videos under ND licences, such as a TED talk under CC BY-NC-ND 4.0 in *Digital thinking tools* ([Acknowledgements](https://www.open.edu/openlearn/digital-computing/digital-thinking-tools-better-decision-making/content-section---acknowledgements)). OpenLearn carves such items out of the course licence ([FAQ](https://www.open.edu/openlearn/about-openlearn/frequently-asked-questions-on-openlearn)), so the courses remain OER, but those items cannot be adapted or reused on their own.

**Every MIT page displays CC BY-NC-SA 4.0, which is exactly why six of them are dangerous.** All 37 course pages answer 200 and declare by-nc-sa/4.0, in a footer link and in JSON-LD ([example](https://ocw.mit.edu/courses/15-071-the-analytics-edge-spring-2017/)). Nine of them send learners off OCW for their main material, and OCW warns that "external sites may have terms and conditions, including license rights, that differ from ours" ([OCW terms](https://ocw.mit.edu/pages/privacy-and-terms-of-use/)). *Healthcare Finance* (RES.15-005) leads to an Open Learning Library (OLL) course where "all content is © All Rights Reserved by the course instructor(s)" ([OLL](https://openlearninglibrary.mit.edu/courses/course-v1:MITx+15.482x+1T2019/about)). Three more OLL courses, 15.481x, 15.053x and 12.340x, mark no licence. That leaves OLL's default terms, which allow only "personal, noncommercial use" ([OLL terms](https://openlearninglibrary.mit.edu/tos)). 2.782J's lectures and chapters are Dropbox links with no licence statement. 15.392's own `data.json` declares CC0 while its footer says BY-NC-SA ([data.json](https://ocw.mit.edu/courses/15-392-scaling-entrepreneurial-ventures-spring-2026/data.json)). Two other off-site courses survive because their real hosts are open, so both should be re-pointed and relabelled. RES.CMS-502's OLL course is CC BY 4.0 ([OLL](https://openlearninglibrary.mit.edu/courses/course-v1:MITx+0.502x+1T2019/about)). 18.S191's site is CC BY-SA 4.0 for text and MIT for code ([LICENSE.md](https://raw.githubusercontent.com/mitmath/computational-thinking/Fall22/LICENSE.md)). The ninth, RES.16-002, stays, with a note that its YouTube recordings state no licence.

**All Hsoub books download freely; one carries the wrong licence and four rest on doubtful upstream rights.** All 19 pages answer 200, and each PDF downloads without payment, account or login ([example](https://academy.hsoub.com/files/8-%D8%A7%D9%84%D8%AA%D9%88%D8%B8%D9%8A%D9%81-%D8%B9%D9%86-%D8%A8%D8%B9%D8%AF/)). Hsoub states licences at three levels:

1. A site footer reading "Content licensed under CC BY-NC-SA 4.0 unless mentioned otherwise".
2. A book-specific line on nine book pages.
3. A notice inside 17 of the 19 PDFs.

No NoDerivatives clause appears anywhere. The footer's exception is real: *دليل إدارة خواديم أوبنتو* (hsoub-10), a 2016 translation of the Ubuntu 14.04 Server Guide, is **CC BY-SA 3.0** by its own PDF. The entry's licence field is therefore wrong ([PDF](https://academy.hsoub.com/files/10-%D8%AF%D9%84%D9%8A%D9%84-%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9-%D8%AE%D9%88%D8%A7%D8%AF%D9%8A%D9%85-%D8%A3%D9%88%D8%A8%D9%86%D8%AA%D9%88/?do=download)). Fourteen of the books are translations:

- **Nine** have compatible sources.
- **One** (hsoub-10) keeps its source's BY-SA licence.
- **Two conflict** with their sources: hsoub-31 (from Stack Overflow Documentation, CC BY-SA) and hsoub-39 (from a CC BY-SA 3.0 book). Hsoub labels both NonCommercial, which a ShareAlike source does not allow ([CC FAQ](https://creativecommons.org/faq/); [bottomupcs.com](https://www.bottomupcs.com/)).
- **Two** (hsoub-35 and hsoub-36) have no open licence findable upstream at all.

**The GitHub and community group is accurate apart from one licence code.** The seven Microsoft "for Beginners" repositories each ship one MIT licence, whose grant covers "this software and associated documentation files" ([ML-For-Beginners LICENSE](https://raw.githubusercontent.com/microsoft/ML-For-Beginners/main/LICENSE)). Security-101 is CC0 1.0 ([LICENSE](https://raw.githubusercontent.com/microsoft/Security-101/main/LICENSE)). The Carpentries lessons and The Turing Way are CC BY 4.0, Happy Git is CC BY-NC 4.0 and Data Science in a Box is CC BY-SA 4.0. The 18F guides are public domain plus CC0 ([18F LICENSE.md](https://raw.githubusercontent.com/18F/guides/main/LICENSE.md)). Two Data Carpentry geospatial lessons were retired and their repositories archived in 2026 ([banner](https://datacarpentry.github.io/organization-geospatial/)). The 18F repository has been frozen since January 2025 and its original site no longer resolves. A live copy run by former staff sits at guides.18f.org ([guides.18f.org](https://guides.18f.org/)).

**Thirteen of the 14 Pressbooks, Lumen and BCcampus entries are live, and their licence claims are right.** *Introduction to Supply Chain Management* (uark-scm) returns 404 at every address variant and has left the publisher's catalogue ([catalogue](https://uark.pressbooks.pub/catalog/)). LibreTexts labels its copy of Lumen's business slides "shared under a not declared license". Lumen's original page links the same 17 decks under CC BY 4.0 ([LibreTexts](<https://biz.libretexts.org/Courses/Lumen_Learning/Introduction_to_Business_(Lumen)/03%3A_Faculty_Resources/3.04%3A_PowerPoints>); [Lumen](https://courses.lumenlearning.com/wm-introductiontobusiness/chapter/powerpoints/)). *Talking Business* is CC BY-NC-SA 4.0 except for section 13.7, which Pressbooks marks as having no licence ([TOC API](https://ecampusontario.pressbooks.pub/talkingbusiness/wp-json/pressbooks/v2/toc)).

These 14 entries should stay out of this merge:

| Entry | Verdict | Evidence |
|---|---|---|
| `uark-scm` | Reject | 404 at the URL, without the slash, with `?p=164` and at the metadata API. Absent from the publisher catalogue ([catalogue](https://uark.pressbooks.pub/catalog/)) |
| `ocw-res-15-005-…` Healthcare Finance | Reject | Material on OLL: "all content is © All Rights Reserved" ([OLL](https://openlearninglibrary.mit.edu/courses/course-v1:MITx+15.482x+1T2019/about)). Its `health.informatics` tag is also wrong |
| `ocw-15-481x-…` Adaptive Markets | Reject | OLL course marks no licence, so OLL's personal, non-commercial default applies ([OLL](https://openlearninglibrary.mit.edu/courses/course-v1:MITx+15.481x+1T2021/about); [terms](https://openlearninglibrary.mit.edu/tos)) |
| `ocw-15-053x-…` Optimization Methods | Reject | Same OLL problem ([OLL](https://openlearninglibrary.mit.edu/courses/course-v1:MITx+15.053x+3T2016/about)). It teaches Julia/JuMP, so its `data.excel` tag is wrong |
| `ocw-12-340x-…` Global Warming Science | Reject | Same OLL problem ([OLL](https://openlearninglibrary.mit.edu/courses/course-v1:MITx+12.340x+1T2020/about)) |
| `ocw-2-782j-…` Medical Devices | Reject until its licence is confirmed | Lectures and chapters are Dropbox links with no licence statement ([page](https://ocw.mit.edu/courses/2-782j-design-of-medical-devices-and-implants-spring-2025/pages/lecture-videos/)) |
| `ocw-15-392-…` Scaling Ventures | Reject until its licence is resolved | `data.json` says CC0 and the footer says BY-NC-SA. All material is on scalingventures.ai, which shows no licence ([data.json](https://ocw.mit.edu/courses/15-392-scaling-entrepreneurial-ventures-spring-2026/data.json)) |
| `openlearn-mses-academy-money` | Reject | CC BY-NC-ND 4.0 on its Acknowledgements page ([Acknowledgements](https://www.open.edu/openlearn/money-business/mses-academy-money/content-section---acknowledgements)) |
| `openlearn-everyday-english-1` | Reject | Session 3 is under OGL v3.0; Sessions 1 and 2 state no licence ([Session 3](https://www.open.edu/openlearn/mod/oucontent/view.php?id=80927&section=__acknowledgements); [Session 1](https://www.open.edu/openlearn/mod/oucontent/view.php?id=80387&section=__acknowledgements)) |
| `openlearn-everyday-english-2` | Reject as submitted | Sessions 1 and 3 are under OGL v3.0; only the intro unit is BY-NC-SA 4.0 ([Session 1](https://www.open.edu/openlearn/mod/oucontent/view.php?id=85813&section=__acknowledgements)) |
| `openlearn-your-next-career-move-cyber-security` | Reject | A 250-word promotional notice for GICAST, which is itself in the expansion ([page](https://www.open.edu/openlearn/education-development/employability-hub/your-next-career-move-cyber-security)) |
| `openlearn-introduction-bookkeeping-and-accounting` | Hold | No Acknowledgements section, and no versioned licence on any course page ([course](https://www.open.edu/openlearn/money-business/introduction-bookkeeping-and-accounting/content-section-0)) |
| `openlearn-environment-treading-lightly-on-the-earth` | Hold | Its Acknowledgements section has no licence sentence ([Acknowledgements](https://www.open.edu/openlearn/nature-environment/environmental-studies/environment-treading-lightly-on-the-earth/content-section-10)) |
| `openlearn-essay-and-report-writing-skills` | Hold | Points to weekly Acknowledgements sections that do not exist ([course](https://www.open.edu/openlearn/education-development/essay-and-report-writing-skills/content-section-0)) |

## The automated gate is wrong on 61 of 183 entries

`verify_oer.check()` treats a link as live when it answers 200. It treats a licence as proven when a regex for the claimed code matches anywhere in the HTML of the `url` or the `license_url` ([verify_oer.py](../scripts/verify_oer.py)). On this expansion those two shortcuts reach the evidence-based verdict for 115 entries:

- They **wrongly admit 8**.
- They **wrongly refuse 53**.
- They **refuse 7 OpenLearn rejects for the wrong reason**: an HTTP 403, not their licences.

Many of the correct passes are lucky too. They rest on site-wide licence strings that happen to be true for the resource.

### Site-wide boilerplate waves the wrong entries through

Several providers print a licence on every page, whatever the resource's own terms, and the regex cannot tell such a default from a real grant:

- **MIT:** the footer passes all six off-site courses.
- **Hsoub:** the footer passes hsoub-10 as BY-NC-SA 4.0, although its PDF says BY-SA 3.0 ([Hsoub notes](../research_notes/OER%20expansion%20verification/hsoub_academy.md)).
- **LibreTexts:** the page passes on an embedded Lumen attribution that its own host disowns.
- **OpenStax:** the reader-page footer says "textbooks on this site are licensed under a Creative Commons Attribution-NonCommercial-ShareAlike 4.0 (CC BY NC-SA) license". It matches on every reader page, even on the CC BY book. A reader page is therefore valid evidence only where a book-specific sentence also names the licence, as it does for the seven books concerned ([reader page](https://openstax.org/books/introduction-intellectual-property/pages/1-introduction)).
- **OpenLearn:** the FAQ links by-nc-sa/4.0. Used as a `license_url`, it would pass the three held courses on a default that has already proved wrong three times.

Once the Cloudflare block is solved, the cyber-security promotion will pass as well, because its page states CC BY-NC-SA 4.0. A licence check cannot see that an entry is not learning material.

**One field that the merge script discards predicted most of these problems.** The expansion records where each licence claim came from (`evidence`: "catalogue" 110 times, "source" 55, "page" 18), and `add_oer.py` throws the field away ([code review](../research_notes/OER%20expansion%20verification/add_oer_code_review.md)). It was traced in three providers:

| Evidence value | Entries | Needed no change |
|---|---|---|
| "catalogue" | 92 | 3 |
| "page" or "source" | 31 | 29 |

The provider confounds this comparison, because every OpenLearn course shares the same landing-page flaw. Still, the direction is clear. It argues for keeping the field as `verification.licence_source`, a key that neither `sync_catalog` nor the report reads.

### Regex gaps and bot walls turn away 53 valid entries

Wrong refusals outnumber wrong admissions more than six to one. They come from three gaps:

- **Security-101 (2 entries):** CC0's legal code never says "public domain". The checker's public-domain markers are only "dedicated to the public domain" and "in the public domain". Neither `MARKERS` nor `LICENSE_LABELS` has a CC0 key ([oer.py](../app/services/oer.py)). Both courses fail despite a genuinely open licence.
- **OpenStax "catalogue" entries (8):** they fail on the JavaScript shell.
- **OpenLearn (all 50): every URL returns HTTP 403 with a Cloudflare "Just a moment..." challenge.** This happened with python-requests, with curl, and with the project's own httpx client and User-Agent. A browser-type fetcher received every page normally, and the Wayback Machine holds status-200 captures of them from this month ([CDX](https://web.archive.org/cdx/search/cdx?url=open.edu/openlearn/education-development/succeed-the-workplace/content-section-overview&output=json&limit=-3&filter=statuscode:200)). The Acknowledgements pages that must become the new `license_url` values sit behind the same wall, so correcting the evidence alone does not get OpenLearn in.

OpenStax has the opposite weakness. Its details URLs answer 200 for any slug, including an invented one, and serve a byte-identical 12,071-byte shell ([control](https://openstax.org/details/books/this-book-does-not-exist-xyz123)). A 200 there proves nothing, and every OpenStax entry would store "OpenStax" as its page title. The reader URL returns a real 404 for a missing book ([control](https://openstax.org/books/this-book-does-not-exist-xyz123/pages/1-introduction)), and the CMS exposes `book_state`. Either is a sound liveness check.

### The remote-check design targets resets that did not recur

The pipeline's escape hatch for blocked sites is `link_method: "remote"`. For an entry marked that way, `verify_oer.py` prints a note instead of failing it when it is unreachable, whatever the HTTP status ([verify_oer.py](../scripts/verify_oer.py)). The uploaded `add_oer.py` never writes that value; it stamps every entry "direct". The committed catalogue has never held a remote entry either. Yet the PDF report states that "openstax.org resets connections from the project's network, so its five pages were confirmed by a fetch from a second network (link_method = remote)" ([oer_report.py](../scripts/oer_report.py)). The OpenStax check saw no resets: all 36 URLs answered 200 directly on 23 December ([OpenStax notes](../research_notes/OER%20expansion%20verification/openstax.md)).

The corrected script from the code review accepts remote evidence only when three conditions hold:

- It comes from a saved run of the same `check()` on another network.
- The URL is the same.
- The local failure was a connection error (status 0).

That is a sound rule for connection resets. OpenLearn's failure, though, is a 403, not a status 0, so **the corrected script, as written, cannot admit a single OpenLearn entry**. Whether Cloudflare also challenges httpx from other networks, such as CI or Vercel, is untested ([OpenLearn notes](../research_notes/OER%20expansion%20verification/openlearn.md)).

### Silent skill loss compounds every false refusal

`add_oer.py` keeps a new skill only when at least two passing entries teach it. It strips under-supported skills from entries, skips any entry left with none, and exits 0 throughout. Applying the notes' skill counts to the observed failures, at least five new skills would vanish:

- **`digital.literacy` and `social.services`:** taught only by OpenLearn entries.
- **`finance.personal`:** two OpenLearn entries, one of them the rejected MSE course.
- **`lang.english`:** only one resource outside OpenLearn.
- **`security.cyber`:** only OpenStax's *Foundations of Information Systems* would remain ([OpenLearn notes](../research_notes/OER%20expansion%20verification/openlearn.md); [GitHub notes](../research_notes/OER%20expansion%20verification/github_community_lessons.md)).

`health.nursing` would survive at exactly two. All seven of its entries are OpenStax books, and only *Pharmacology* and *Nutrition* pass without the `license_url` fix. Even with every fix, rejecting MSE leaves `finance.personal` with one resource. *Managing my money* will then be skipped silently unless a second personal-finance resource is added. Even when every link passes, a second run of the uploaded script leaves two entries permanently missing a skill (398 skill links instead of 400). The script never recounts entries that are already in the catalogue ([code review](../research_notes/OER%20expansion%20verification/add_oer_code_review.md)).

## Media and level labels are wrong far more often than licences

The corrections beyond licence evidence fall into six kinds, and each provider has its own pattern (number of entries affected):

| Correction | OpenStax (36) | OpenLearn (50) | MIT OCW (37) | Hsoub (19) | GitHub (27) | Pressbooks (14) |
|---|---|---|---|---|---|---|
| Licence evidence or licence code | 8 `license_url` | 41 `license_url` | 2 re-hosted, new licences | 1 (hsoub-10) | 2 (CC0) | 1 (LibreTexts to Lumen) |
| Format, media or resource type | 0 | 26 (add video) | 26 | 13 (media to text) | 16 | 1, plus 5 optional |
| Level | 0, plus 2 optional | 5 | 7 | 2 | 0 | 0 |
| Skill tags | 1 | 1 | 0 among accepted | 4 | 0 | 0 |
| Title or description | 1 | 4 | 2 | 4 | 10 | 1 |
| URL, edition or provider | 0 | 0 | 2 | 0 | 2 | 8 |

### Format and media

Format and media errors cluster where the metadata came from catalogue listings:

- **MIT:** all 37 entries say `format: video`, but only 8 are video-first. Fourteen are full courses with lecture video, notes and problem sets, which the catalogue's OCW convention calls "mixed". Six have between one and six videos ("text"), and nine host no video on OCW at all ([MIT notes](../research_notes/OER%20expansion%20verification/mit_ocw.md)). The staging field `kind` also says "video" on all 37, but `add_oer.py` discards `kind`. The fields that reach learners are `format` and `media`.
- **Hsoub:** `media: [text, exercises]` is right for only six books. The other 13 contain no exercise sections ([Hsoub notes](../research_notes/OER%20expansion%20verification/hsoub_academy.md)).
- **OpenLearn:** 26 accepted courses contain video that their entries omit. One also has audio, a value missing from the catalogue's media vocabulary.
- **GitHub:** four Microsoft courses and their Arabic twins promise per-lesson videos that their entries leave out. Four Carpentries lessons with one code block or none, and Security-101, claim `code` they do not have ([GitHub notes](../research_notes/OER%20expansion%20verification/github_community_lessons.md)).

These labels matter more once onboarding asks learners whether they prefer video or text. A learner who picks video would be sent to six MIT text courses labelled as video.

### Levels and skill tags

Levels contradict the publisher's own labels in 12 entries, and 2 more changes are suggested:

- **OpenLearn (5):** every course carries "Level 1: Introductory", "Level 2: Intermediate" or "Level 3: Advanced". Four accepted entries are really Level 3: *Digital communications*, *Developing your skills as an HR professional*, *Project governance and PMO* and *Introducing public health*. A fifth, *Understanding your customers*, is Level 2 ([Digital communications](https://www.open.edu/openlearn/digital-computing/digital-communications/content-section-0)).
- **MIT (7):** mapping OCW's Graduate and Undergraduate labels gives seven changes. Two are arguable: 15.071 and RES.11-004.
- **Hsoub (2):** Hsoub assigns no levels. hsoub-25 and hsoub-39 address readers with prior knowledge, so "intermediate" fits them.

Six skill tags on accepted entries are wrong:

| Entry | Problem |
|---|---|
| hsoub-38 | A Java book ("you should know the Java language well before reading this book") tagged `python.data_structures` ([page](https://academy.hsoub.com/files/38-%D9%87%D9%8A%D8%A7%D9%83%D9%84-%D8%A7%D9%84%D8%A8%D9%8A%D8%A7%D9%86%D8%A7%D8%AA-%D9%84%D9%84%D9%85%D8%A8%D8%B1%D9%85%D8%AC%D9%8A%D9%86/)) |
| hsoub-35 | Teaches programming through Python but has no Python tag |
| hsoub-8 | Written for employers hiring remote staff, not for job seekers |
| hsoub-39 | Covers Unix, C and operating systems, but is tagged only `soft.problem_solving` |
| OpenStax *Introduction to Computer Science* | Tagged `python.syntax`, but none of its 237 contents entries mentions Python ([reader page](https://openstax.org/books/introduction-computer-science/pages/1-introduction)) |
| OpenLearn *Digital communications* | An advanced optical-fibre course filed under `digital.literacy` |

The taxonomy has no key for Java, C or operating systems. Until one is added with two resources, hsoub-38's honest tag set is just `soft.problem_solving`.

### Titles, editions and providers

Titles are almost all exact. The real errors are editions and attribution:

- **bc-digital-age** links the 2015 first edition of a book whose 2022 third edition is live under the same CC BY-NC 4.0 licence ([third edition](https://pressbooks.bccampus.ca/teachinginadigitalagev3m/)).
- **r-raster-vector** teaches retired R code. A maintained CC BY 4.0 successor exists: *Geospatial Data Carpentry for Urbanism* ([successor](https://carpentries-incubator.github.io/r-geospatial-urban/)).
- **ux-guides** points at a frozen source repository, not the live archive.
- **Seven Pressbooks and Lumen entries** need a corrected provider. Four of them credit eCampusOntario, which only runs the Pressbooks network, instead of their Fanshawe College authors ([metadata API](https://ecampusontario.pressbooks.pub/essentialsofprojectmanagement/wp-json/pressbooks/v2/metadata)).

### All 27 Arabic resources exist, and eight are machine translations

Each Microsoft `-ar` entry resolves at the stated `translations/ar/README.md` path on `main`. Each file holds 20,921 to 30,775 characters of real Arabic under a title that matches the entry ([ML-For-Beginners](https://raw.githubusercontent.com/microsoft/ML-For-Beginners/main/translations/ar/README.md)). All eight are machine translations by Microsoft's Co-op Translator. The Data Science file itself warns "الترجمات الآلية قد تحتوي على أخطاء أو عدم دقة" ("machine translations may contain errors or inaccuracies") ([Data Science](https://raw.githubusercontent.com/microsoft/Data-Science-For-Beginners/main/translations/ar/README.md)).

| Course group | Arabic coverage |
|---|---|
| Six courses | Complete |
| AI-For-Beginners | 71 of 77 lesson links |
| Security-101 | Modules 1 to 8 of 9 ([tree](https://api.github.com/repos/microsoft/Security-101/git/trees/main:translations/ar?recursive=1)) |

Videos and much of the code stay in English. Each `-ar` description should say it is a machine translation and that the English original is authoritative. The 19 Hsoub books are Arabic-first PDFs of 92 to 941 pages, and their titles match the site exactly.

## Merging as written breaks tests, CV matching, the PDF and production

### The merge core is sound; seven defects surround it

`add_oer.py` reads the six keys that `check()` returns. It writes catalogue entries in the same 16-key schema as the existing 103, and it adds the 38 new skills in the taxonomy's four-field form with no key collisions. Every value fits its database column, though two MIT keys sit exactly at the 100-character limit ([code review](../research_notes/OER%20expansion%20verification/add_oer_code_review.md)). The seven defects:

1. **It always exits 0,** even with 36 failures.
2. **It rewrites the hand-laid `taxonomy.json`,** producing +657/−83 lines instead of +55/−1.
3. **It hard-codes `link_method: "direct"`.**
4. **It never checks for duplicates inside the expansion.** A repeated key would break the unique constraint on `oer_resources.key` at the first `/library` load.
5. **Its two-resource rule does not converge** across runs.
6. **It writes both files even when nothing changed.**
7. **It leaves `verified_on`, `inclusion_criteria` and `review_notes` stale.** The library page would keep promising that every link and licence "was checked on 2026-12-23" ([library template](../app/templates/library/index.html)).

A corrected script fixes all seven and passes `ruff`, `ruff format` and `mypy`. In mocked runs it produces 286 resources, 68 skills and 400 skill links, and a third run changes nothing. Its full text is in the code-review note.

### Generic aliases misread IT vocabulary as business skills

The alias matcher is the largest functional risk. The same function reads CVs, defines what a job asks for, and checks AI-written text against the skills a user holds ([taxonomy_service.py](../app/services/taxonomy_service.py)). With the expansion's aliases, 20 ordinary sentences from an IT graduate's CV produced **27 new-skill detections, about 22 of them false**:

| CV wording | Detected as |
|---|---|
| "data structures" | Mechanical engineering |
| "development environment" | Sustainability |
| "CRUD operations" | Operations and logistics |
| "Power BI" | Electrical engineering |

The damage spreads to job matching and to the check on AI-written text:

- **Job matching:** a junior Python job post went from 4 detected skills and a score of 87.9 to 9 skills and 70.7, gaining five irrelevant "missing" skills ([job_matching.py](../app/services/job_matching.py)).
- **AI-text check:** the alias "saving" makes the check reject a correct AI-written CV bullet. This is one of the two failing tests ([test_career.py](../tests/test_career.py)).

The fix has two parts. First, give 20 skills domain phrases in place of generic words: "business management" rather than "management", "structural engineering" rather than "structures", "power systems" rather than "power". Second, add four soft-skill words to `GENERIC_ALIASES`: "leadership", "team lead", "supervising" and "critical thinking". With both, the same probes return 4 detections, all true, and the job scores 87.9 again ([career_profile.py](../app/services/career_profile.py)). Separately, the bare alias "r" never matches, because aliases shorter than two characters are skipped. `data.r` therefore needs "r programming" or "tidyverse". The probe sentences were synthetic, so the false-positive rate on real CVs is unknown, but the direction is clear.

The larger taxonomy also lengthens every LLM call:

| Prompt part | Before | After | Extra |
|---|---|---|---|
| Chatbot skill list | 1,087 characters | 2,617 characters | about 380 tokens |
| CV-extraction taxonomy | 2,590 characters | 6,187 characters | about 900 tokens |

Both prompts must fit within the 8,192-token context set for Ollama.

### Arabic crashes the PDF report and stays unlabelled in the app

`python -m scripts.oer_report` fails on the merged data with `FPDFUnicodeEncodingException` at the "Providers (top 12)" chart. The built-in Helvetica font cannot encode the "أ" in "Hsoub Academy (أكاديمية حسوب)". By then the script has already rewritten the SQLite and CSV exports with 286 entries, while the PDF still describes 103 ([oer_report.py](../scripts/oer_report.py)). The fix is a Latin TTF, with the repo's IBM Plex Sans Arabic as fallback and `set_text_shaping(True)`; uharfbuzz is already pinned. With it, the report builds at 28 pages instead of 16. Seven hard-coded sentences then need to be computed from the data, among them "30 skills in 7 categories", "144 rows", "all resources are in English" and the false OpenStax remote claim.

The app has three Arabic gaps:

- **Test:** `tests/test_oer.py` asserts that every entry is in English ([test_oer.py](../tests/test_oer.py)).
- **Library card:** it shows no language, and it takes text direction only from the interface language.
- **Roadmap:** `oer_candidates` applies no language filter. 14 Arabic entries that teach role-required skills would appear on roadmap stages for every learner, for example hsoub-15 for Python and the Arabic Web-Dev course for HTML and JavaScript ([resources.py](../app/services/resources.py)).

### Production and onboarding will not see the library the way the JSON does

Three behaviours keep a deployed site on the old data:

- `skill_catalog()` and `load_catalog()` are cached.
- `ensure_catalog` loads only into an empty table.
- The Vercel entry point never runs the seed script ([api/index.py](../api/index.py); [app/main.py](../app/main.py)).

A persistent production database will keep its 103 rows, while the skill dropdown, which reads the JSON, lists 68 skills. Choosing a new skill will show "No open resources match these filters" until `python -m scripts.seed` runs against that database.

The uncommitted setup wizard raises the stakes. It offers every taxonomy skill as a checkbox and turns the skills a person picks into a custom roadmap target ([setup.py](../app/services/setup.py)). None of the 38 new skills has assessment questions or stage checks, though. Without an LLM configured, a nursing student would be quizzed on Python, SQL, Git and HTTP, and could hit a 409 "no automatic check" error ([assessment.py](../app/services/assessment.py); [stage_check.py](../app/services/stage_check.py)). That path was traced through the code, not run.

## Eight owner decisions gate the merge

| # | Decision | Entries | Options | Recommendation |
|---|---|---|---|---|
| 1 | How to verify OpenLearn pages that Cloudflare blocks | 43 accepted OpenLearn entries | Run the same check from a second network; do a human or browser check with archived snapshots, recorded under a new `link_method`; ask OpenLearn to allowlist the checker | Try the second network first. Fall back to "manual" with snapshots. Never imitate a browser |
| 2 | Whether OpenLearn's site-wide default can stand in for a course licence | 3 held courses | Accept on the FAQ's "unless otherwise stated" default; check the Word, PDF and EPUB downloads; keep holding | Keep holding and check the downloads. The default proved wrong for three courses |
| 3 | Whether the Open Government Licence counts as open | *Everyday English 1* and *2* | Add `OGL-UK-3.0` with label, marker and per-session evidence; keep rejecting | Keep rejecting for now. EE1 has two unlicensed sessions, and `lang.english` keeps three resources without either course |
| 4 | Hsoub translations with doubtful upstream rights | hsoub-31 and 39 (ShareAlike conflict); 35 and 36 (no upstream licence found); 9 and 11 (footer only) | Keep Hsoub's label with notes; relabel; exclude | Keep 31 and 39 with conflict notes. Ask Hsoub for its permissions for 35 and 36, and drop them if none exist. Accept 9 and 11 with a note: site default only |
| 5 | Bans on LLM ingestion | 36 new and 5 existing OpenStax books; intro-logistics | Link only, with an ingestion flag; seek written permission; reject | Link only. Flag them in this merge. Seek permission before building any retrieval or summary feature |
| 6 | Who sees Arabic resources | 27 Arabic entries | Everyone; Arabic-preferring learners only; the library page only | Label the language everywhere. Offer them on roadmap stages to learners whose preferred or interface language is Arabic |
| 7 | Whether onboarding offers skills with no assessment yet | 38 new skills in the setup wizard | Offer all; offer only skills with stage checks; write question banks first | List all 68 in the library. Limit the wizard to assessable skills until question banks exist |
| 8 | Catalogue conventions | Retired lessons; orphaned `finance.personal`; OCW level mapping; new `article`, `slides` and `audio` values | Case by case | Keep organization-geospatial, marked retired, and swap r-raster-vector for its successor. Find a second personal-finance resource or drop the skill. Map OCW levels as: Graduate to advanced, Undergraduate to intermediate, Non-credit judged from the page. Add labels for article and slides, and record audio as video |

### AI-use notices

These deserve the closest reading, because the site now runs an LLM coach.

**What the publishers say:**

- **OpenStax:** every reader page says the book "may not be used in the training of large language models or otherwise be ingested into large language models or generative AI offerings without OpenStax's prior written permission" ([reader page](https://openstax.org/books/fundamentals-nursing/pages/1-introduction)). Its help centre allows AI-tool use for non-commercial purposes, but reserves "the incorporation of OpenStax content into a generative AI product" ([OpenStax help](https://help.openstax.org/s/article/Using-OpenStax-Content-with-AI-Tools)).
- **Conestoga College:** attaches a near-identical sentence to *Introduction to Logistics* ([book](https://ecampusontario.pressbooks.pub/logistics001oerfc/)).
- **MIT:** takes the opposite line. It permits non-commercial AI training, as long as derived models carry CC BY-NC-SA 4.0 ([OCW terms](https://ocw.mit.edu/pages/privacy-and-terms-of-use/)).

**Why the books stay OER:** neither notice is part of the CC licence. The legal code calls any terms "not stated herein" "separate from and independent of" it ([legal code](https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode.en)). Creative Commons also says a restrictive licence "is not an effective approach" to preventing AI training ([CC primer](https://creativecommons.org/2025/05/15/understanding-cc-licenses-and-ai-training-a-legal-primer/)). The books therefore remain OER, and linking to them is plainly fine.

**What this means for the site:**

- Today the app only links, and the checker reads HTML without passing it to any model, so the site complies.
- If the Llama 3.1 coach ever retrieves, summarises or indexes book text, the OpenStax and Conestoga books must be excluded or licensed.
- OpenStax's help article describes the restriction as covering its books in general, so the five OpenStax books already in the catalogue need the same treatment.
- Whether the notice follows the text into Hsoub's Arabic translations of two OpenStax books (hsoub-34 and hsoub-44) was not examined.

An ingestion flag therefore belongs in this merge, not a later one. The existing Conestoga note, "do not send its text to Claude", must name every model.

### Verifying OpenLearn

The cleanest evidence for OpenLearn is a second-network run of the same check, saved with `--dump`. If Cloudflare challenges httpx there too, the only honest fallback is a human or browser check. It would be recorded under its own `link_method` value, such as "manual", with archived snapshots as evidence. That fallback needs three code changes:

- `add_oer.py` must treat a 403 titled "Just a moment..." as a block, not a dead link.
- `verify_oer.py` must excuse "manual" entries the way it excuses "remote" ones.
- The test that allows only "direct" or "remote" must accept the new value ([test_oer.py](../tests/test_oer.py)).

An untested sketch of the admission rule, using keys that `check()` already returns:

```python
CHALLENGE_TITLE = "Just a moment..."  # Cloudflare's bot-check page


def blocked(r: dict[str, Any]) -> bool:
    """No connection, or a Cloudflare challenge rather than a real refusal."""
    title = (r["title"] or "").strip()
    return r["status"] == 0 or (r["status"] == 403 and title == CHALLENGE_TITLE)
```

Imitating a browser User-Agent to slip past the challenge would break the project's polite-client rule. It should stay off the table.

### Hsoub's licence conflicts

These carry less risk than they appear to:

- **hsoub-31 and hsoub-39** are OER under either label. The NonCommercial term that Hsoub added errs toward restriction, so a learner who follows the label never breaches the upstream licence. The conflict matters only to someone who adapts and republishes the Arabic text.
- **hsoub-35 and hsoub-36** are the harder case. No open licence was found upstream at all, so their CC grant rests entirely on permissions that Hsoub has not published.

## Fix the data and the gate first, polish second

P0 items block a correct merge. P1 items belong in the same release, because learners see them. P2 items harden the pipeline for the next expansion.

| Priority | Fix | Where | Entries or effect |
|---|---|---|---|
| P0 | Remove the 11 rejected and 3 held entries, and record each with its reason in `review_notes.excluded` | `oer_expansion.json`; `data/oer_catalog.json` | Stops six off-site MIT courses that pass the checker; keeps the PDF's exclusions table true |
| P0 | Repoint licence evidence: 7 OpenStax books to their reader pages and *Additive Manufacturing* to its GitHub XML; 41 OpenLearn courses to their Acknowledgements pages (Appendix A); hsoub-10 to `CC-BY-SA-3.0` with its PDF as `license_url`; RES.CMS-502 to its OLL course as `CC-BY-4.0`; 18.S191 to its course site as `CC-BY-SA-4.0` | `oer_expansion.json` | 52 entries become verifiable on their real terms |
| P0 | Add `CC0-1.0` to `LICENSE_LABELS` and `MARKERS` (`CC0 1\.0 Universal`, `creativecommons\.org/publicdomain/zero/1\.0`), and relabel both Security-101 entries | `app/services/oer.py`; `scripts/verify_oer.py` | 2 entries; 18F's CC0 can also be recorded precisely |
| P0 | Replace `add_oer.py` with the corrected version | `scripts/add_oer.py` | Ends silent skill loss, exit-0 failures and taxonomy churn |
| P0 | Implement decision 1: a Cloudflare-aware admission rule, a non-direct method that `verify_oer.py` excuses, and a test that accepts it | `scripts/add_oer.py`; `scripts/verify_oer.py`; `tests/test_oer.py` | 43 OpenLearn entries |
| P0 | Rewrite the 20 ambiguous aliases, and add four soft-skill words to `GENERIC_ALIASES` | `new_skills` in `oer_expansion.json`; `app/services/career_profile.py` | Restores `test_career`, CV parsing and job scores |
| P0 | Let the catalogue test accept Arabic: `e["language"] in ("en", "ar")` | `tests/test_oer.py` | 27 entries |
| P0 | Make the PDF report Unicode-safe (OFL Latin TTF, Plex Arabic fallback, text shaping, `brotli` pinned), and build the PDF before the SQLite and CSV exports | `scripts/oer_report.py`; `requirements.txt` | No crash, no half-written exports |
| P1 | Correct format, media and resource type | `oer_expansion.json` | MIT 26, OpenLearn 26, GitHub 16, Hsoub 13, Pressbooks 1 |
| P1 | Correct levels and skill tags | `oer_expansion.json` | 14 levels; 6 tags (hsoub-8, 35, 38 and 39; *Introduction to Computer Science*; *Digital communications*) |
| P1 | Correct URLs, editions, titles and providers | `oer_expansion.json` | bc-digital-age, both Lumen slide sets, ux-guides, r-raster-vector, the RES.ENV-001 title, 7 provider names |
| P1 | Rewrite licence notes: OpenLearn wording, OpenStax "catalogue" notes, Hsoub sources and conflicts, *Talking Business* section 13.7 and its ND image, RES.16-002's YouTube recordings, a Conestoga note that names every model | `oer_expansion.json` | Most OpenLearn, OpenStax-catalogue and Hsoub entries |
| P1 | Add an LLM-ingestion flag, and honour it wherever OER text could reach a model | catalogue schema; `app/services/oer.py` | OpenStax books; intro-logistics |
| P1 | Show language badges with `dir="auto"`, filter stage resources by preferred language, and say "machine translation" in the eight `-ar` descriptions | `app/templates/library/index.html`; `app/services/resources.py` | 27 Arabic entries |
| P1 | Set `verified_on` to the earliest `checked_at` and say "on or after"; add a sentence on non-direct checks to `inclusion_criteria` | `data/oer_catalog.json`; library template | Keeps the page's promise true |
| P1 | Re-seed and restart production after the merge | deployment | Otherwise new skills show no resources |
| P2 | Make licence evidence provider-aware: ignore Hsoub's footer, flag OCW pages with an empty `/download/` page and off-site navigation, check OpenStax liveness through reader URLs or CMS `book_state` | `scripts/verify_oer.py` | Closes the false-pass classes |
| P2 | Keep `evidence` as `verification.licence_source` | `scripts/add_oer.py` | Provenance for later audits |
| P2 | Compute the PDF's seven stale sentences, fix the category order, summarise section 8 | `scripts/oer_report.py` | The report stays true as the library grows |
| P2 | Merge single-skill categories (21 groups, six with one skill) and paginate the 286-card library | `data/taxonomy.json`; library template | Usability |
| P2 | Add `tests/test_add_oer.py` and an alias-guard test | `tests/` | Regression protection |
| P2 | Write assessment and stage-check items for the new skills before opening them in onboarding | question banks | Decision 7 |
| P2 | Re-check on each refresh: Lumen's move of `wmopen-*` courses off its domain, *College Success 2e*, RES.16-002's term drift | — | Link rot |

## Conclusion

The expansion's content is better than its paperwork. Where a licence claim is wrong, the cause is almost always where the evidence was read: a catalogue listing, a site-wide footer or a pointer page. It is rarely what the publisher actually granted. That changes what verification has to do. A regex that treats any licence string as proof is fooled by strings printed on every page of a site, and it fails pages that keep the real grant one click deeper. Durable checking needs evidence specific to each resource, plus a record of where it came from: the `evidence` field that the merge script discards, and saved snapshots for sites that block scripts. A longer marker list will not get there. The link check makes the same point. The remote-confirmation design was built for OpenStax connection resets that did not recur, while the block that matters, OpenLearn's Cloudflare challenge, falls outside it.

The second lesson is that this merge is a product change, not a data load. Thirty-eight non-technical skills enter a taxonomy shared by the CV parser, the job matcher, the check on AI-written text, the chatbot prompt and the new onboarding wizard. Nothing downstream yet knows how to assess them, display Arabic, or keep restricted books away from the Llama 3.1 coach. The safe order follows from that:

1. Fix the gate and the aliases first.
2. Settle how OpenLearn is verified before anything is written.
3. Record AI-ingestion limits in the catalogue now.

The next licensing problem this project meets will come from what the coach reads, not from what the library links.

## Appendix A: entry-by-entry verdicts

### OpenStax (36 entries, keys `openstax-<slug>`)

| Verdict | Entries | Change required |
|---|---|---|
| Accept (28) | principles-financial-accounting, principles-managerial-accounting, principles-finance-2e, principles-economics-3e, principles-microeconomics-3e, principles-macroeconomics-3e, introductory-business-statistics-2e, principles-data-science, introduction-business-2e, principles-marketing, entrepreneurship, business-ethics, business-law-i-essentials-2e, introduction-intellectual-property, foundations-information-systems, pharmacology, nutrition, population-health, anatomy-and-physiology-2e, microbiology, biology-2e, psychology-2e, lifespan-development, introduction-sociology-3e, university-physics-volume-1, university-physics-volume-2, chemistry-2e, writing-guide | None. Optional: a note on introduction-intellectual-property, whose notice text describes NC-SA terms under a CC BY name; `health.nursing` on population-health; `eng.process` on university-physics-volume-2; intermediate level for university-physics-volume-1 and beginner for microbiology |
| Accept with corrections (7) | fundamentals-nursing, clinical-nursing-skills, medical-surgical-nursing, maternal-newborn-nursing, psychiatric-mental-health, college-success, introduction-computer-science | `license_url` becomes `https://openstax.org/books/<slug>/pages/1-introduction`, `evidence` becomes "page", rewrite `license_note`. introduction-computer-science also drops `python.syntax` and the AI claim in its description |
| Accept with corrections (1) | additive-manufacturing-essentials | `license_url` becomes the [collection XML](https://raw.githubusercontent.com/openstax/osbooks-additive-manufacturing/main/collections/additive-manufacturing-essentials.collection.xml), `evidence` becomes "source", drop `license_note` |

### OpenLearn (50 entries, keys `openlearn-<slug>`)

| Verdict | Entries | Change required |
|---|---|---|
| Accept (1) | how-write-cv | None, though "article" needs a resource-type label |
| Accept with corrections (42) | 41 courses below, plus the article success-interviews-how-use-psychology-gain-job | Every course: point `license_url` at its Acknowledgements page. Every entry: replace `license_note` with "CC BY-NC-SA 4.0 is stated on the course's Acknowledgements page. Third-party images, video and audio are excluded and may carry other licences (some ND)." The article also gets a cosmetic title fix |
| Standard Acknowledgements URL (31): replace the last path segment with `content-section---acknowledgements` | personal-branding-career-success, developing-career-resilience, understanding-your-sector, internships-and-other-work-experiences, using-voluntary-work-get-ahead-the-job-market, planning-better-future, effective-communication-the-workplace, talk-the-talk, facilitating-group-discussions, the-importance-interpersonal-skills, diversity-and-inclusion-the-workplace, developing-high-trust-work-relationships, step-leadership, digital-skills-succeeding-digital-world, presenting-information, digital-thinking-tools-better-decision-making, introducing-ict-systems, gamified-intelligent-cyber-aptitude-and-skills-training-gicast, digital-communications, developing-your-skills-hr-professional, marketing-communications-the-digital-age, understanding-your-customers, business-communication-writing-swot-analysis, introducing-the-voluntary-sector, working-the-voluntary-sector, introducing-public-health, understanding-depression-and-anxiety, grammar-matters, english-skills-learning, diagrams-charts-and-graphs, succeed-maths-part-2 | |
| Non-standard Acknowledgements URL (10) | succeed-the-workplace ([Week 1](https://www.open.edu/openlearn/mod/oucontent/view.php?id=20018&section=__acknowledgements)), managing-my-money-young-adults ([section 4](https://www.open.edu/openlearn/mod/oucontent/view.php?id=69124&section=4)), project-governance-and-project-management-office-pmo ([section 7](https://www.open.edu/openlearn/money-business/project-governance-and-project-management-office-pmo/content-section-7)), a-freelance-career-the-creative-arts ([Week 1](https://www.open.edu/openlearn/mod/oucontent/view.php?id=113313&section=__acknowledgements)), getting-started-jamovi ([section 13](https://www.open.edu/openlearn/health-sports-psychology/getting-started-jamovi/content-section-13)), childrens-wellbeing-and-creativity ([section 12](https://www.open.edu/openlearn/health-sports-psychology/childrens-wellbeing-and-creativity/content-section-12)), how-do-children-learn-language ([Session 1](https://www.open.edu/openlearn/mod/oucontent/view.php?id=180361&section=12)), can-tourism-be-both-responsible-and-sustainable ([section 12](https://www.open.edu/openlearn/nature-environment/can-tourism-be-both-responsible-and-sustainable/content-section-12)), sustainable-chemistry ([section 9](https://www.open.edu/openlearn/science-maths-technology/sustainable-chemistry/content-section-9)), succeed-maths-part-1 ([Week 1](https://www.open.edu/openlearn/mod/oucontent/view.php?id=115944&section=__acknowledgements)) | |
| Level fixes (5) | digital-communications, developing-your-skills-hr-professional, project-governance-and-project-management-office-pmo, introducing-public-health become advanced; understanding-your-customers becomes intermediate | |
| Skill and description fixes (4) | digital-communications (`digital.literacy` becomes `eng.electrical_energy`; describe it as optical-fibre systems); step-leadership (mention its policing context); presenting-information (tables, charts and the Windows calculator); succeed-maths-part-2 (measurement, scientific notation, roots, shapes and data) | |
| Add `video` to media (26) | personal-branding-career-success, developing-career-resilience, understanding-your-sector, internships-and-other-work-experiences, planning-better-future, effective-communication-the-workplace, talk-the-talk, facilitating-group-discussions, diversity-and-inclusion-the-workplace, developing-high-trust-work-relationships, digital-skills-succeeding-digital-world, digital-thinking-tools-better-decision-making, gamified-intelligent-cyber-aptitude-and-skills-training-gicast, managing-my-money-young-adults, marketing-communications-the-digital-age, a-freelance-career-the-creative-arts, introducing-the-voluntary-sector, getting-started-jamovi, childrens-wellbeing-and-creativity (also has audio), how-do-children-learn-language, can-tourism-be-both-responsible-and-sustainable, sustainable-chemistry, grammar-matters, english-skills-learning, succeed-maths-part-1, succeed-maths-part-2 | |
| Reject (4) | your-next-career-move-cyber-security, mses-academy-money, everyday-english-1, everyday-english-2 | See the reject table in the first section |
| Hold (3) | introduction-bookkeeping-and-accounting, environment-treading-lightly-on-the-earth, essay-and-report-writing-skills | See the reject table in the first section |

### MIT OpenCourseWare (37 entries, keys `ocw-<course slug>`)

| Verdict | Courses | Change required |
|---|---|---|
| Accept (3) | RES.2-002 Finite Element Procedures, RES.ENV-007 Geothermal Energy Networks, RES.EC-001 Fairness in Machine Learning | None |
| Format becomes mixed (14) | 18.642 (+exercises; level becomes intermediate), 15.071 (+exercises; level becomes advanced, arguable), 15.773 (+code, +exercises), 6.S897, HST.S14 (+slides), 7.016 (+exercises), 15.879 (+exercises), 2.003SC (+exercises), 2.43 (media: video, slides, exercises), 6.622 (+exercises), 11.165J (+slides), 11.350 (+exercises), 5.95J (+exercises), CMS.595 (+slides) | As listed |
| Format becomes text (6) | 15.566 (media: text, exercises), 15.356 (level becomes advanced), 15.969 (level becomes advanced), 2.087 (description should add Prof. Daniel Frey), 16.01, 22.091 (level becomes intermediate) | As listed |
| Video-first, smaller fixes (5) | RES.11-004 (media: video; level becomes advanced, arguable), RES.15-004 (media: video, slides), RES.21G-001 (+exercises; keep beginner as a documented exception), RES.ENV-001 (title becomes "Climate Action Hands-On: Harnessing Science with Communities to Cut Carbon"), 20.219 (level becomes intermediate) | As listed |
| Off-site but open (3) | RES.CMS-502 (`url` and `license_url` become the OLL course; licence becomes `CC-BY-4.0`); 18.S191 (`url` becomes computationalthinking.mit.edu/Fall22/; licence becomes `CC-BY-SA-4.0`; `license_url` becomes the repo's LICENSE.md; format becomes interactive; note that code is MIT and videos are not covered); RES.16-002 (format becomes mixed; note that its recordings are YouTube playlists with no stated licence and its tutorial repo is MIT) | As listed |
| Reject (6) | 15.481x, RES.15-005, 15.053x, 12.340x, 2.782J, 15.392 | See the reject table in the first section |

### Hsoub Academy (19 entries, keys `hsoub-<n>`)

| Verdict | Entries | Change required |
|---|---|---|
| Accept (5) | 19, 33, 34, 43, 44 | None. Optional: name the source books; `business.hr` on 34; `data.excel` on 43 |
| Accept with corrections (14) | 8 | Replace `career.job_search` with `business.management`; media becomes text; note should cite the page and PDF |
| | 9, 11 | Media becomes text; note "site default only, the PDF has no licence"; 11's description should credit Joel Marsh's *UX Crash Course* |
| | 10 | Licence becomes `CC-BY-SA-3.0`; `license_url` becomes the PDF link (`?do=download`); media becomes text; description should say "Ubuntu 14.04 edition (2016)" |
| | 15, 17, 28, 32 | Media becomes text; note should cite the book page and PDF |
| | 25 | Media becomes text; level becomes intermediate |
| | 31 | Media becomes text; note should record the CC BY-SA source and the ShareAlike conflict |
| | 35 | Add `python.syntax` and `python.functions`; media becomes text; description should credit Alan Gauld's *Learning to Program*; note that the upstream licence is unverified |
| | 36 | Media becomes text; note should record the Balsamiq source and its unverified licence |
| | 38 | Remove `python.data_structures`; description should say it is a Java-based translation of *Think Data Structures* |
| | 39 | Level becomes intermediate; add `tools.linux`; media becomes text; note should record the CC BY-SA 3.0 source and the conflict |

### GitHub and community lessons (27 entries)

| Verdict | Entries | Change required |
|---|---|---|
| Accept (6) | ms-ai-for-beginners, ms-web-dev-for-beginners, ms-iot-for-beginners, r-socialsci, r-gapminder, happy-git | None |
| Accept with corrections, blocking (2) | ms-security-101, ms-security-101-ar | Licence becomes `CC0-1.0`, which needs the new marker; media becomes text and exercises; description should say nine modules and drop "vendor-neutral"; the `-ar` entry should note that module 9 is untranslated |
| Accept with corrections (8) | ms-ml-for-beginners, ms-data-science-for-beginners, ms-generative-ai-for-beginners, ms-ai-agents-for-beginners, and their four `-ar` twins | Add `video`; the `-ar` descriptions should say "AI (machine) translation" |
| Accept with corrections (3) | ms-ai-for-beginners-ar, ms-web-dev-for-beginners-ar, ms-iot-for-beginners-ar | Descriptions should say "machine translation"; ms-ai-for-beginners-ar should note that its newest extras are untranslated |
| Accept with corrections (8) | datascience-box (resource type becomes course; media: slides, video, code, exercises); spreadsheets-socialsci, openrefine-socialsci and instructor-training (drop `code`); organization-geospatial (drop `code`; label it retired); r-raster-vector (retired; swap for r-geospatial-urban); turing-way (media becomes text); ux-guides (`url` becomes https://guides.18f.org/; note that it is a frozen archive run by former staff) | As listed |

### Pressbooks, Lumen and BCcampus (14 entries)

| Verdict | Entries | Change required |
|---|---|---|
| Accept (5) | lumen-bcomm-slides, tcc-hrm, hrm-tourism, bc-food-safety, bc-workplace-safety | None. Optional: rename the hrm-tourism key before first import; drop "employment law" from the tcc-hrm description |
| Accept with corrections (8) | essentials-pm, essentials-pm-slides | Provider becomes "Adam Farag (Fanshawe College)" |
| | talking-business | Provider becomes "Laura Radtke, ed. Shauna Roch (Fanshawe College)"; add `video`; note that section 13.7 has no open licence, section 7.6 is BY-SA and section 15.1 is BY-NC |
| | talking-business-slides | Same provider; note the CC BY-NC-ND image in the chapter 13 deck |
| | lumen-management-slides | `url` and `license_url` become https://courses.lumenlearning.com/wmopen-principlesofmanagement/chapter/powerpoints/ |
| | lumen-business-slides | `url` and `license_url` become https://courses.lumenlearning.com/wm-introductiontobusiness/chapter/powerpoints/; provider becomes "Lumen Learning" |
| | intro-logistics | Provider becomes "Robert Adzija and a co-author whose name was removed at their request (Conestoga College)"; the AI note should cover every model |
| | bc-digital-age | `url` and `license_url` become https://pressbooks.bccampus.ca/teachinginadigitalagev3m/; title becomes "Teaching in a Digital Age: Third Edition"; provider becomes Tony Bates Associates Ltd.; drop the edition remark from the description |
| Reject (1) | uark-scm | HTTP 404 |

## Appendix B: sources behind this report

Seven research notes hold the full per-entry evidence and the scratch-run logs. They are in `research_notes/OER expansion verification/`:

- [openstax.md](../research_notes/OER%20expansion%20verification/openstax.md)
- [openlearn.md](../research_notes/OER%20expansion%20verification/openlearn.md)
- [mit_ocw.md](../research_notes/OER%20expansion%20verification/mit_ocw.md)
- [hsoub_academy.md](../research_notes/OER%20expansion%20verification/hsoub_academy.md)
- [github_community_lessons.md](../research_notes/OER%20expansion%20verification/github_community_lessons.md)
- [pressbooks_lumen_bccampus.md](../research_notes/OER%20expansion%20verification/pressbooks_lumen_bccampus.md)
- [add_oer_code_review.md](../research_notes/OER%20expansion%20verification/add_oer_code_review.md)

The code-review note reproduces the corrected `add_oer.py` in full. A scratch copy is at `C:\Users\alsaq\AppData\Local\Temp\claude\s\395784387698\scratchpad\research\codecheck\tools\add_oer_fixed.py`, but temporary-file cleanup can remove it. The reviewed inputs are the uploaded files `C:\Users\alsaq\.claude\uploads\11a4650c-3952-4b1f-84ba-9e8cc4f65fcf\608ac285-oer_expansion.json` and `C:\Users\alsaq\.claude\uploads\11a4650c-3952-4b1f-84ba-9e8cc4f65fcf\07f94e7e-add_oer.py`.
