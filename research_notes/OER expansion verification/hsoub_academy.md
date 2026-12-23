# Hsoub Academy (أكاديمية حسوب) Arabic books in the proposed OER expansion: verification of the 19 `hsoub-*` entries

Scope: the 19 entries in `oer_expansion.json` (`collected_on` 2026-12-23) whose `provider` is "Hsoub Academy (أكاديمية حسوب)". Checked on **24 December 2026**, 00:33 to 00:57 local time (UTC+4), which is 23 December 2026, 20:33 to 20:57 UTC. All requests used the User-Agent `Mozilla/5.0 (compatible; AICareerHelper-OER-check/1.0)`, the same string the project's `scripts/verify_oer.py` sends. No account was created, no login was used and no form was submitted.

Method, per book: fetch the book page and record its status and final URL; download the PDF through the page's own "تنزيل" (Download) link, `<page URL>?do=download`; read the PDF front matter (pages 1 to 30) and list every link in the whole PDF; scan the full PDF text for exercise sections; check the upstream source's licence on the source's own site where possible.

Quotation accuracy: Arabic quoted from book pages is copied exactly from the page HTML. Arabic quoted from PDFs is reconstructed from text extraction. The PDFs store Arabic in visual order, and the 2015 and 2016 files also have glyph artefacts, so PDF quotes may differ slightly in diacritics or spacing. English text in the PDFs extracted cleanly.

PDF links in this file are the page URL plus `?do=download`.

## Do the 19 URLs answer HTTP 200, and can the books be downloaded free without an account?

### Takeaway
Yes, for all 19. Every book page answered HTTP 200 with no redirect, and its final URL is identical to the listed URL. Every book downloaded anonymously as a PDF attachment, with no payment, account or login wall. `cost: "Free"` is correct for all 19.

### Cited Findings
- Every page answered `HTTP 200`, `text/html;charset=UTF-8`, with zero redirects. Each final URL equals the listed `url` (each page is linked in the verdict table below). Example: [hsoub-8 page](https://academy.hsoub.com/files/8-%D8%A7%D9%84%D8%AA%D9%88%D8%B8%D9%8A%D9%81-%D8%B9%D9%86-%D8%A8%D8%B9%D8%AF/)
- Every "تنزيل" (Download) link (`?do=download`) answered `HTTP 200` with `Content-Type: application/pdf` and `Content-Disposition: attachment`. No cookie, account or login was needed. The file names, sizes and page counts were:
  - hsoub-8: Remote-Recruitment-Arabic-Hsoub-Academy-v2.0.pdf, 1,841,929 bytes, 112 pages. [PDF](https://academy.hsoub.com/files/8-%D8%A7%D9%84%D8%AA%D9%88%D8%B8%D9%8A%D9%81-%D8%B9%D9%86-%D8%A8%D8%B9%D8%AF/?do=download)
  - hsoub-25: The-art-of-translation-ar-Hsoub-Academy-v1.0.pdf, 17,705,852 bytes, 226 pages. [PDF](https://academy.hsoub.com/files/25-%D9%81%D9%86-%D8%A7%D9%84%D8%AA%D8%B1%D8%AC%D9%85%D8%A9-%D9%88%D8%A7%D9%84%D8%AA%D8%B9%D8%B1%D9%8A%D8%A8/?do=download)
  - hsoub-44: ريادة-الأعمال-أكاديميةحسوب-v1.0.pdf, 20,972,402 bytes, 825 pages. [PDF](https://academy.hsoub.com/files/44-%D8%B1%D9%8A%D8%A7%D8%AF%D8%A9-%D8%A7%D9%84%D8%A3%D8%B9%D9%85%D8%A7%D9%84/?do=download)
  - hsoub-34: مبادئ-الإدارة-أكاديمية-حسوب-v1.0.pdf, 23,317,160 bytes, 896 pages. [PDF](https://academy.hsoub.com/files/34-%D9%85%D8%A8%D8%A7%D8%AF%D8%A6-%D8%A7%D9%84%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9/?do=download)
  - hsoub-19: Core-Concepts-of-Marketing-ar-v1.0.0.pdf, 5,722,838 bytes, 415 pages. [PDF](https://academy.hsoub.com/files/19-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D8%AA%D8%B3%D9%88%D9%8A%D9%82/?do=download)
  - hsoub-28: The-SEO-guide-ar-Hsoub-Academy-v1.0.pdf, 3,471,493 bytes, 92 pages. [PDF](https://academy.hsoub.com/files/28-%D8%AF%D9%84%D9%8A%D9%84%D9%83-%D8%A5%D9%84%D9%89-%D8%AA%D8%AD%D8%B3%D9%8A%D9%86-%D9%85%D8%AD%D8%B1%D9%83%D8%A7%D8%AA-%D8%A7%D9%84%D8%A8%D8%AD%D8%AB-seo/?do=download)
  - hsoub-9: The-short-guide-for-Landing_v1.2.pdf, 5,354,684 bytes, 128 pages. [PDF](https://academy.hsoub.com/files/9-%D8%A7%D9%84%D8%AF%D9%91%D9%84%D9%8A%D9%84-%D8%A7%D9%84%D9%85%D9%8F%D8%AE%D8%AA%D8%B5%D8%B1-%D9%84%D8%B5%D9%81%D8%AD%D8%A7%D8%AA-%D8%A7%D9%84%D9%87%D8%A8%D9%88%D8%B7-landing-pages/?do=download)
  - hsoub-11: Intro-to-UX-Arabic-v1.0.pdf, 7,840,920 bytes, 138 pages. [PDF](https://academy.hsoub.com/files/11-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%AA%D8%AC%D8%B1%D8%A8%D8%A9-%D8%A7%D9%84%D9%85%D8%B3%D8%AA%D8%AE%D8%AF%D9%85-user-experience-ux/?do=download)
  - hsoub-36: مدخل-إلى-تصميم-واجهات-المستخدم-UI-أكاديمية-حسوب-v1.0.pdf, 5,796,968 bytes, 136 pages. [PDF](https://academy.hsoub.com/files/36-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%AA%D8%B5%D9%85%D9%8A%D9%85-%D9%88%D8%A7%D8%AC%D9%87%D8%A7%D8%AA-%D8%A7%D9%84%D9%85%D8%B3%D8%AA%D8%AE%D8%AF%D9%85-ui/?do=download)
  - hsoub-35: تعلم-البرمجة-للمبتدئين-أكاديمية-حسوب-v1.0.pdf, 5,921,570 bytes, 508 pages. [PDF](https://academy.hsoub.com/files/35-%D8%AA%D8%B9%D9%84%D9%85-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D9%84%D9%84%D9%85%D8%A8%D8%AA%D8%AF%D8%A6%D9%8A%D9%86/?do=download)
  - hsoub-39: علوم-الحاسوب-من-الألف-إلى-الياء-أكاديمية-حسوب-v1.0-1.pdf, 3,779,555 bytes, 269 pages. [PDF](https://academy.hsoub.com/files/39-%D8%B9%D9%84%D9%88%D9%85-%D8%A7%D9%84%D8%AD%D8%A7%D8%B3%D9%88%D8%A8-%D9%85%D9%86-%D8%A7%D9%84%D8%A3%D9%84%D9%81-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D9%8A%D8%A7%D8%A1/?do=download)
  - hsoub-15: code-in-python-3-ar-v1.0.0.pdf, 4,758,979 bytes, 438 pages. [PDF](https://academy.hsoub.com/files/15-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D8%A8%D9%84%D8%BA%D8%A9-%D8%A8%D8%A7%D9%8A%D8%AB%D9%88%D9%86/?do=download)
  - hsoub-43: أتمتة-المهام-المملة-عبر-بايثون.pdf, 9,312,182 bytes, 706 pages. [PDF](https://academy.hsoub.com/files/43-%D8%A3%D8%AA%D9%85%D8%AA%D8%A9-%D8%A7%D9%84%D9%85%D9%87%D8%A7%D9%85-%D8%A7%D9%84%D9%85%D9%85%D9%84%D8%A9-%D8%B9%D8%A8%D8%B1-%D8%A8%D8%A7%D9%8A%D8%AB%D9%88%D9%86/?do=download)
  - hsoub-17: Artificial-Intelligence-and-Machine-Learning-ar-v1.0.0.pdf, 6,760,587 bytes, 133 pages. [PDF](https://academy.hsoub.com/files/17-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D8%B0%D9%83%D8%A7%D8%A1-%D8%A7%D9%84%D8%A7%D8%B5%D8%B7%D9%86%D8%A7%D8%B9%D9%8A-%D9%88%D8%AA%D8%B9%D9%84%D9%85-%D8%A7%D9%84%D8%A2%D9%84%D8%A9/?do=download)
  - hsoub-38: هياكل-البيانات-للمبرمجين-أكاديمية-حسوب-v.1.pdf, 3,455,367 bytes, 187 pages. [PDF](https://academy.hsoub.com/files/38-%D9%87%D9%8A%D8%A7%D9%83%D9%84-%D8%A7%D9%84%D8%A8%D9%8A%D8%A7%D9%86%D8%A7%D8%AA-%D9%84%D9%84%D9%85%D8%A8%D8%B1%D9%85%D8%AC%D9%8A%D9%86/?do=download)
  - hsoub-33: البرمجة-بلغة-جافاسكربت-JavaScript-الجزء-الأول-أكاديمية-حسوب-v1.0.pdf, 9,382,633 bytes, 941 pages. [PDF](https://academy.hsoub.com/files/33-%D8%AF%D9%84%D9%8A%D9%84-javascript-%D8%A7%D9%84%D8%B4%D8%A7%D9%85%D9%84-%D8%A7%D9%84%D8%AC%D8%B2%D8%A1-%D8%A7%D9%84%D8%A3%D9%88%D9%84/?do=download)
  - hsoub-31: ملاحظات-للعاملين-بلغة-CSS-أكاديمية-حسوب-v.1.0.pdf, 5,089,814 bytes, 295 pages. [PDF](https://academy.hsoub.com/files/31-%D9%85%D9%84%D8%A7%D8%AD%D8%B8%D8%A7%D8%AA-%D9%84%D9%84%D8%B9%D8%A7%D9%85%D9%84%D9%8A%D9%86-%D8%A8%D9%84%D8%BA%D8%A9-css/?do=download)
  - hsoub-32: البرمجة-باستخدام-Node.js-أكاديمية-حسوب-v1.0.pdf, 3,742,366 bytes, 257 pages. [PDF](https://academy.hsoub.com/files/32-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D8%A8%D8%A7%D8%B3%D8%AA%D8%AE%D8%AF%D8%A7%D9%85-nodejs/?do=download)
  - hsoub-10: Ubuntu-Server-Guide-Arabic-v1.2.1.pdf, 5,142,335 bytes, 645 pages. [PDF](https://academy.hsoub.com/files/10-%D8%AF%D9%84%D9%8A%D9%84-%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9-%D8%AE%D9%88%D8%A7%D8%AF%D9%8A%D9%85-%D8%A3%D9%88%D8%A8%D9%86%D8%AA%D9%88/?do=download)
- The only condition on the page that mentions downloading concerns reviews, not access. It reads "تستطيع إضافة مراجعة لهذا الكتاب بعد تنزيله فقط" ("You can add a review of this book only after downloading it"). [hsoub-19 page](https://academy.hsoub.com/files/19-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D8%AA%D8%B3%D9%88%D9%8A%D9%82/)
- "تسجيل الدخول" (Sign in) and "حساب جديد" (New account) appear only as site navigation. Neither was needed to read a page or download a PDF. [hsoub-8 page](https://academy.hsoub.com/files/8-%D8%A7%D9%84%D8%AA%D9%88%D8%B8%D9%8A%D9%81-%D8%B9%D9%86-%D8%A8%D8%B9%D8%AF/)
- Each page's details box gives dates and sizes. For currency, the relevant dates are:
  - hsoub-9: added 7 أكتوبر 2015 (7 October 2015). [page](https://academy.hsoub.com/files/9-%D8%A7%D9%84%D8%AF%D9%91%D9%84%D9%8A%D9%84-%D8%A7%D9%84%D9%85%D9%8F%D8%AE%D8%AA%D8%B5%D8%B1-%D9%84%D8%B5%D9%81%D8%AD%D8%A7%D8%AA-%D8%A7%D9%84%D9%87%D8%A8%D9%88%D8%B7-landing-pages/)
  - hsoub-10: added 28 يناير 2016 (28 January 2016). [page](https://academy.hsoub.com/files/10-%D8%AF%D9%84%D9%8A%D9%84-%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9-%D8%AE%D9%88%D8%A7%D8%AF%D9%8A%D9%85-%D8%A3%D9%88%D8%A8%D9%86%D8%AA%D9%88/)
  - hsoub-11: added 12 أبريل 2016 (12 April 2016). [page](https://academy.hsoub.com/files/11-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%AA%D8%AC%D8%B1%D8%A8%D8%A9-%D8%A7%D9%84%D9%85%D8%B3%D8%AA%D8%AE%D8%AF%D9%85-user-experience-ux/)
  - hsoub-8: version 2.0.0, released 22 أغسطس 2023 (22 August 2023). [page](https://academy.hsoub.com/files/8-%D8%A7%D9%84%D8%AA%D9%88%D8%B8%D9%8A%D9%81-%D8%B9%D9%86-%D8%A8%D8%B9%D8%AF/)
  - hsoub-44: added 30 مايو 2025 (30 May 2025), the newest of the 19. [page](https://academy.hsoub.com/files/44-%D8%B1%D9%8A%D8%A7%D8%AF%D8%A9-%D8%A7%D9%84%D8%A3%D8%B9%D9%85%D8%A7%D9%84/)

### Inferences
- `cost: "Free"` is accurate for all 19, and there is no free-account or login wall to record.
- Criterion (a) passes for all 19. The project's checker uses the same User-Agent that received these 200 responses.

### Gaps
- This is a single snapshot from one network. I did not test access from other regions, behaviour under rate limiting, or whether the `?do=download` link changes when Hsoub uploads a new version.

## What licence does Hsoub Academy state, and where (site footer, book page, PDF front matter)?

### Takeaway
Hsoub states licences at three levels:

1. **Site footer, on every page.** A default: CC BY-NC-SA 4.0 "unless mentioned otherwise".
2. **Book page.** 9 of the 19 pages also carry a book-specific CC BY-NC-SA 4.0 statement.
3. **PDF front matter.** 17 of the 19 PDFs carry their own licence notice. Sixteen state CC BY-NC-SA 4.0 International. hsoub-10's PDF instead states **CC BY-SA 3.0 Unported**, which overrides the footer default.

The PDFs of hsoub-9 and hsoub-11 carry no licence notice at all, so for those two the footer is the only evidence. No NoDerivatives clause appears on any page or in any front matter. Hsoub has no separate licence page; its terms, about and FAQ pages show only the same footer.

### Cited Findings
- **Footer, identical on all 19 book pages and on the terms, about and FAQ pages:** "© 2025 Hsoub. Content licensed under CC BY-NC-SA 4.0 unless mentioned otherwise."
  - The words "CC BY-NC-SA 4.0" link to `http://creativecommons.org/licenses/by-nc-sa/4.0/` with `rel="license"`.
  - The HTML also contains `<span id="copyright-all" class='ipsHide'>All rights reserved.</span>`. That text is hidden on these pages, so the visible footer is only the CC statement.
  - Sources: [hsoub-8 page](https://academy.hsoub.com/files/8-%D8%A7%D9%84%D8%AA%D9%88%D8%B8%D9%8A%D9%81-%D8%B9%D9%86-%D8%A8%D8%B9%D8%AF/); [Terms page (إرشادات الاستخدام)](https://academy.hsoub.com/pages/terms/); [About](https://academy.hsoub.com/pages/about/); [FAQ](https://academy.hsoub.com/pages/faq/)
- **The terms page has no other licence wording.** Its served HTML contains no licence wording besides the footer. A search of its body text for رخص, المشاع, حقوق, ترخيص and الملكية found no matches. [Terms page](https://academy.hsoub.com/pages/terms/)
- **Book-specific statement on the book page, 9 books.** The wording is "هذا الكتاب مرخص بموجب رخصة المشاع الإبداعي Creative Commons «نسب المُصنَّف - غير تجاري - الترخيص بالمثل 4.0»." It means "This book is licensed under the Creative Commons licence 'Attribution – NonCommercial – ShareAlike 4.0'." The phrase links to `https://creativecommons.org/licenses/by-nc-sa/4.0`. It appears on:
  - [hsoub-8](https://academy.hsoub.com/files/8-%D8%A7%D9%84%D8%AA%D9%88%D8%B8%D9%8A%D9%81-%D8%B9%D9%86-%D8%A8%D8%B9%D8%AF/)
  - [hsoub-15](https://academy.hsoub.com/files/15-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D8%A8%D9%84%D8%BA%D8%A9-%D8%A8%D8%A7%D9%8A%D8%AB%D9%88%D9%86/)
  - [hsoub-17](https://academy.hsoub.com/files/17-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D8%B0%D9%83%D8%A7%D8%A1-%D8%A7%D9%84%D8%A7%D8%B5%D8%B7%D9%86%D8%A7%D8%B9%D9%8A-%D9%88%D8%AA%D8%B9%D9%84%D9%85-%D8%A7%D9%84%D8%A2%D9%84%D8%A9/)
  - [hsoub-19](https://academy.hsoub.com/files/19-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D8%AA%D8%B3%D9%88%D9%8A%D9%82/)
  - [hsoub-25](https://academy.hsoub.com/files/25-%D9%81%D9%86-%D8%A7%D9%84%D8%AA%D8%B1%D8%AC%D9%85%D8%A9-%D9%88%D8%A7%D9%84%D8%AA%D8%B9%D8%B1%D9%8A%D8%A8/)
  - [hsoub-28](https://academy.hsoub.com/files/28-%D8%AF%D9%84%D9%8A%D9%84%D9%83-%D8%A5%D9%84%D9%89-%D8%AA%D8%AD%D8%B3%D9%8A%D9%86-%D9%85%D8%AD%D8%B1%D9%83%D8%A7%D8%AA-%D8%A7%D9%84%D8%A8%D8%AD%D8%AB-seo/)
  - [hsoub-31](https://academy.hsoub.com/files/31-%D9%85%D9%84%D8%A7%D8%AD%D8%B8%D8%A7%D8%AA-%D9%84%D9%84%D8%B9%D8%A7%D9%85%D9%84%D9%8A%D9%86-%D8%A8%D9%84%D8%BA%D8%A9-css/)
  - [hsoub-39](https://academy.hsoub.com/files/39-%D8%B9%D9%84%D9%88%D9%85-%D8%A7%D9%84%D8%AD%D8%A7%D8%B3%D9%88%D8%A8-%D9%85%D9%86-%D8%A7%D9%84%D8%A3%D9%84%D9%81-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D9%8A%D8%A7%D8%A1/) (here the statement follows "هذا الكتاب هو ترجمة لكتاب Computer Science from the Bottom Up…")
  - [hsoub-32](https://academy.hsoub.com/files/32-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D8%A8%D8%A7%D8%B3%D8%AA%D8%AE%D8%AF%D8%A7%D9%85-nodejs/), worded "هذا الكتاب مُترجم عن كتاب How To Code in Node.js بواسطة موقع DigitalOcean … وهو مرخص بموجب رخصة المشاع الإبداعي Creative Commons «نسب المُصنَّف - غير تجاري - الترخيص بالمثل 4.0»"
- **Footer only on the book page, 10 books:** hsoub-9, 10, 11, 33, 34, 35, 36, 38, 43 and 44. Each of these pages carries only the footer link, with no book-specific licence line. Example: [hsoub-44 page](https://academy.hsoub.com/files/44-%D8%B1%D9%8A%D8%A7%D8%AF%D8%A9-%D8%A7%D9%84%D8%A3%D8%B9%D9%85%D8%A7%D9%84/)
- **PDF copyright notice on page 4, 12 books:** hsoub-8, 28, 31, 32, 33, 34, 35, 36, 38, 39, 43 and 44. Under the heading "Copyright Notice / إشعار حقوق التأليف والنشر", each says:
  - "The author publishes this work under Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0)."
  - "Read the text of the full license on the following link: https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode"
  - "The illustrations used in this book is created by the author and all are licensed with a license compatible with the previously stated license."
  - The page also links to `https://creativecommons.org/licenses/by-nc-sa/4.0/deed.ar`.
  - Examples: [hsoub-8 PDF](https://academy.hsoub.com/files/8-%D8%A7%D9%84%D8%AA%D9%88%D8%B8%D9%8A%D9%81-%D8%B9%D9%86-%D8%A8%D8%B9%D8%AF/?do=download); [hsoub-44 PDF](https://academy.hsoub.com/files/44-%D8%B1%D9%8A%D8%A7%D8%AF%D8%A9-%D8%A7%D9%84%D8%A3%D8%B9%D9%85%D8%A7%D9%84/?do=download)
- **PDF notice in Arabic on page 3, 4 books:** hsoub-15, 17, 19 and 25. Each says "هذا العمل مرخَّص بموجب رخصة المشاع الإبداعي: نَسب المُصنَّف - غير تجاري - الترخيص بالمثل 4.0 دولي" ("This work is licensed under the Creative Commons licence: Attribution – NonCommercial – ShareAlike 4.0 International"), with a link to the `deed.ar` page. hsoub-25's page 3 also prints "© أكاديمية حسوب 2021 … جميع الحقوق محفوظة" ("All rights reserved") next to the CC sentence. Sources: [hsoub-19 PDF](https://academy.hsoub.com/files/19-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D8%AA%D8%B3%D9%88%D9%8A%D9%82/?do=download); [hsoub-25 PDF](https://academy.hsoub.com/files/25-%D9%81%D9%86-%D8%A7%D9%84%D8%AA%D8%B1%D8%AC%D9%85%D8%A9-%D9%88%D8%A7%D9%84%D8%AA%D8%B9%D8%B1%D9%8A%D8%A8/?do=download)
- **hsoub-15 calls itself an OER.** PDF page 16 adds "(Attribution-NonCommercial-ShareAlike 4.0 - CC BY-NC-SA 4.0) وهو متاح لاستخدامه مصدرًا تعليميًّا مفتوحًا" ("… and it is available to use as an open educational resource"). [hsoub-15 PDF](https://academy.hsoub.com/files/15-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D8%A8%D9%84%D8%BA%D8%A9-%D8%A8%D8%A7%D9%8A%D8%AB%D9%88%D9%86/?do=download)
- **hsoub-10 PDF, page 14, states a different licence.**
  - Translator's preface (Arabic): "هذا الكتاب مرخص بموجب رخصة المشاع الإبداعي Creative Commons «نسب المُصنَّف - الترخيص بالمثل 3.0»". English text on the same page: "Attribution-ShareAlike 3.0 Unported - CC BY-SA 3.0", with the link `http://creativecommons.org/licenses/by-sa/3.0`. The preface is signed "عبد اللطيف محمد أديب ايمش … 2016".
  - No link to BY-NC-SA appears anywhere in the 645-page PDF.
  - The raw PDF bytes contain the string `creativecommons.org/licenses/by-sa/3.0` once and `by-nc-sa/4.0` zero times.
  - Source: [hsoub-10 PDF](https://academy.hsoub.com/files/10-%D8%AF%D9%84%D9%8A%D9%84-%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9-%D8%AE%D9%88%D8%A7%D8%AF%D9%8A%D9%85-%D8%A3%D9%88%D8%A8%D9%86%D8%AA%D9%88/?do=download)
- **hsoub-9 and hsoub-11 PDFs have no licence notice.** Neither file has a Creative Commons link anywhere (128 and 138 pages). Pages 1 to 30 contain no licence or copyright text. hsoub-9 page 2 reads "تأليف ماجد عطوي" ("by Majed Atwi"); hsoub-11 page 2 reads "ترجمة محمد فواز عرابي" ("translated by Muhammad Fawaz Orabi"). Sources: [hsoub-9 PDF](https://academy.hsoub.com/files/9-%D8%A7%D9%84%D8%AF%D9%91%D9%84%D9%8A%D9%84-%D8%A7%D9%84%D9%85%D9%8F%D8%AE%D8%AA%D8%B5%D8%B1-%D9%84%D8%B5%D9%81%D8%AD%D8%A7%D8%AA-%D8%A7%D9%84%D9%87%D8%A8%D9%88%D8%B7-landing-pages/?do=download); [hsoub-11 PDF](https://academy.hsoub.com/files/11-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%AA%D8%AC%D8%B1%D8%A8%D8%A9-%D8%A7%D9%84%D9%85%D8%B3%D8%AA%D8%AE%D8%AF%D9%85-user-experience-ux/?do=download)
- **No ND clause anywhere.** None of the 19 pages links to any Creative Commons licence other than by-nc-sa/4.0. None of the 19 PDF front matters (pages 1 to 30) contains "NoDerivatives", "BY-ND" or "BY-NC-ND". This rests on my own searches of the saved pages and PDFs, for example the [hsoub-33 PDF](https://academy.hsoub.com/files/33-%D8%AF%D9%84%D9%8A%D9%84-javascript-%D8%A7%D9%84%D8%B4%D8%A7%D9%85%D9%84-%D8%A7%D9%84%D8%AC%D8%B2%D8%A1-%D8%A7%D9%84%D8%A3%D9%88%D9%84/?do=download).
- **The project's checker cannot tell the footer default from a book-specific statement.**
  - `scripts/verify_oer.py` marks an entry as licensed when a marker regex for its `license` code appears anywhere in the page body or the `license_url` body.
  - The markers for CC-BY-NC-SA-4.0 include `creativecommons\.org/licenses/by-nc-sa/4\.0`, and that string is in every Hsoub page footer.
  - So all 19 entries will pass the automated licence check as CC-BY-NC-SA-4.0, hsoub-10 included.
  - Source: local file `C:\Users\alsaq\Desktop\ملف الجامعة\خريف 26\ILT Project\AI Career Helper\New Project (Github Version)\scripts\verify_oer.py`, lines 27–84 (markers) and 92–126 (check).

### Inferences
- **Evidence strength falls into four tiers:**
  - **A, explicit on the book page and in the PDF:** hsoub-8, 15, 17, 19, 25, 28, 31, 32 and 39.
  - **B, footer on the page plus an explicit PDF notice:** hsoub-33, 34, 35, 36, 38, 43 and 44.
  - **C, footer default only, with a silent PDF:** hsoub-9 and 11.
  - **D, the PDF contradicts the footer:** hsoub-10.
- Rule (b), "licence name and version stated on the page itself", is met for every CC-BY-NC-SA-4.0 entry because the footer is on the page. But the footer is a default with an explicit exception ("unless mentioned otherwise"). hsoub-10 shows the exception is really used, so the footer alone is not proof.
- The hidden "All rights reserved." span and hsoub-25's "جميع الحقوق محفوظة" are boilerplate. Where there is an explicit CC statement with a link to the deed, the CC licence is the operative grant.

### Gaps
- I did not inspect every image credit inside the PDFs. The notices say illustrations are under compatible licences. Some books credit third-party images: hsoub-25's PDF page 24 cites an image "منشورة تحت ترخيص المشاع الإبداعي CC BY-…" ("published under a Creative Commons CC BY-… licence"). [hsoub-25 PDF](https://academy.hsoub.com/files/25-%D9%81%D9%86-%D8%A7%D9%84%D8%AA%D8%B1%D8%AC%D9%85%D8%A9-%D9%88%D8%A7%D9%84%D8%AA%D8%B9%D8%B1%D9%8A%D8%A8/?do=download)
- The body of the terms page as served had no licence text. If content there is loaded by script, I did not see it.

## Is any book under a different licence (BY-SA, inherited, ND), and are the translated books' source licences compatible?

### Takeaway
One book is under a different licence: **hsoub-10 is CC BY-SA 3.0**, so the entry's licence field is wrong.

Fourteen of the 19 books are translations or adaptations of English works. Their upstream licences fall into four groups:
- **Compatible, 9 books:**
  - hsoub-15, 32, 34 and 44 have the identical licence upstream, BY-NC-SA 4.0.
  - hsoub-11's source also states BY-NC-SA 4.0.
  - hsoub-38 and 43 come from BY-NC-SA 3.0 sources, which may move to the later version.
  - hsoub-19's source is CC BY.
  - hsoub-33's source is BY-NC or BY-NC-SA, depending on which upstream page you read.
- **Consistent, 1 book:** hsoub-10 keeps the BY-SA 3.0 of its source.
- **In conflict, 2 books:** hsoub-31 and hsoub-39. The upstream is CC BY-SA, whose ShareAlike clause does not allow Hsoub's CC BY-NC-SA label.
- **Unverified, 2 books:** hsoub-35 (Alan Gauld) and hsoub-36 (Balsamiq). No open licence was found upstream.

Five books are original Hsoub works: hsoub-8, 9, 17, 25 and 28. Two of them, hsoub-8 and hsoub-28, rely on commercial reference works.

### Cited Findings
- **How Creative Commons treats adaptations.** A translation is an adaptation: "such as a translation of a novel from one language to another". For BY-SA and BY-NC-SA material, "your adapter's license must be the same license as the license on the material you are adapting", and "All licenses after version 1.0 also allow you to license your contributions under a later version of the same license". For BY-NC material, the adapter's licence "should also contain the NC restriction". [Creative Commons FAQ](https://creativecommons.org/faq/)

**Translated books with a compatible source**
- **hsoub-15, from DigitalOcean's How To Code in Python 3.**
  - Hsoub: "بني هذا العمل على كتاب «How to code in Python» لصاحبته ليزا تاغليفيري (Lisa Tagliaferri)" ("This work was built on 'How to code in Python' by Lisa Tagliaferri"). [hsoub-15 page](https://academy.hsoub.com/files/15-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D8%A8%D9%84%D8%BA%D8%A9-%D8%A8%D8%A7%D9%8A%D8%AB%D9%88%D9%86/)
  - Upstream: the DigitalOcean page says "licensed under a [Creative Commons Attribution-NonCommercial-ShareAlike 4…", and its JSON-LD has `"license":"https://creativecommons.org/licenses/by-nc-sa/4.0/"`. Identical licence. [DigitalOcean ebook](https://www.digitalocean.com/community/books/digitalocean-ebook-how-to-code-in-python)
- **hsoub-32, from DigitalOcean's How To Code in Node.js.**
  - Hsoub's PDF page 12 says "وهو منشور برخصة CC BY-NC-SA أيضًا" ("and it is also published under CC BY-NC-SA"). [hsoub-32 PDF](https://academy.hsoub.com/files/32-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D8%A8%D8%A7%D8%B3%D8%AA%D8%AE%D8%AF%D8%A7%D9%85-nodejs/?do=download)
  - Upstream JSON-LD: `"license":"https://creativecommons.org/licenses/by-nc-sa/4.0/"`. Identical licence. [DigitalOcean ebook](https://www.digitalocean.com/community/books/how-to-code-in-node-js-ebook)
- **hsoub-34, from OpenStax's Principles of Management.**
  - Hsoub: "هذا الكتاب مترجم عن الكتاب Principle of Management لمجموعة من المؤلفين وهو أحد منشورات OpenStax بإشراف جامعة Rice" ("translated from Principles of Management … an OpenStax publication under Rice University"). [hsoub-34 page](https://academy.hsoub.com/files/34-%D9%85%D8%A8%D8%A7%D8%AF%D8%A6-%D8%A7%D9%84%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9/)
  - Upstream: the OpenStax CMS API record gives `license_name` "Creative Commons Attribution-NonCommercial-ShareAlike License" and `license_version` "4.0". Identical licence. [OpenStax CMS API](https://openstax.org/apps/cms/api/v2/pages/?type=books.Book&fields=title,license_name,license_version,license_url&limit=250)
- **hsoub-44, from OpenStax's Entrepreneurship.**
  - Hsoub's PDF page 30: "هذا الكتاب "ريادة الأعمال"، هو النسخة العربية لكتاب "Entrepreneurship"، … وهو أحد منشورات OpenStax بإشراف جامعة Rice، وقد ترجمته وحررته أكاديمية حسوب" ("… the Arabic edition of Entrepreneurship … translated and edited by Hsoub Academy"). [hsoub-44 PDF](https://academy.hsoub.com/files/44-%D8%B1%D9%8A%D8%A7%D8%AF%D8%A9-%D8%A7%D9%84%D8%A3%D8%B9%D9%85%D8%A7%D9%84/?do=download)
  - Upstream: the OpenStax CMS API record gives CC BY-NC-SA 4.0. Identical licence. [OpenStax CMS API](https://openstax.org/apps/cms/api/v2/pages/?type=books.Book&fields=title,license_name,license_version,license_url&limit=250)
- **hsoub-38, from Allen B. Downey's Think Data Structures.**
  - Hsoub's PDF page 3: "Book Title: Think Data Structures … Author: Allen B. Downey … Translator: Radwa Elaraby". [hsoub-38 PDF](https://academy.hsoub.com/files/38-%D9%87%D9%8A%D8%A7%D9%83%D9%84-%D8%A7%D9%84%D8%A8%D9%8A%D8%A7%D9%86%D8%A7%D8%AA-%D9%84%D9%84%D9%85%D8%A8%D8%B1%D9%85%D8%AC%D9%8A%D9%86/?do=download)
  - Upstream PDF (version 1.1.0): "Permission is granted to copy, distribute, and/or modify this work under the terms of the Creative Commons Attribution-NonCommercial-ShareAlike 3.0 Unported License". [Think Data Structures PDF](https://greenteapress.com/thinkdast/thinkdast.pdf)
  - The book page adds: "available under a Creative Commons license … as long as you attribute the source and don't use it for commercial purposes". [Green Tea Press](https://greenteapress.com/wp/think-data-structures/)
  - Moving from 3.0 to 4.0 is a later version of the same licence, so it is compatible.
- **hsoub-43, from Al Sweigart's Automate the Boring Stuff with Python.**
  - Hsoub's PDF page 3: "Book Title: Automate the boring stuff with Python … Author: Al Sweigart … Translator: Abdullatif Eymash, Ola Abbas". [hsoub-43 PDF](https://academy.hsoub.com/files/43-%D8%A3%D8%AA%D9%85%D8%AA%D8%A9-%D8%A7%D9%84%D9%85%D9%87%D8%A7%D9%85-%D8%A7%D9%84%D9%85%D9%85%D9%84%D8%A9-%D8%B9%D8%A8%D8%B1-%D8%A8%D8%A7%D9%8A%D8%AB%D9%88%D9%86/?do=download)
  - Upstream: "Free to read under a Creative Commons license", linking to `https://creativecommons.org/licenses/by-nc-sa/3.0/`. Compatible as a later version. [automatetheboringstuff.com](https://automatetheboringstuff.com/)
- **hsoub-33, from Ilya Kantor's The JavaScript Language, Part 1 (javascript.info).**
  - Hsoub's PDF page 3: "Book Title: The JavaScript Language - Part 1 … Author: Ilya Kantor". [hsoub-33 PDF](https://academy.hsoub.com/files/33-%D8%AF%D9%84%D9%8A%D9%84-javascript-%D8%A7%D9%84%D8%B4%D8%A7%D9%85%D9%84-%D8%A7%D9%84%D8%AC%D8%B2%D8%A1-%D8%A7%D9%84%D8%A3%D9%88%D9%84/?do=download)
  - The upstream terms page says: "The Modern JavaScript Tutorial text is a notable exception. It is licensed as CC-BY-NC-SA". For the eBook it says "published under CC-BY-NC-SA license, see https://creativecommons.org/licenses/by-nc-sa/3.0/legalcode". [javascript.info terms](https://javascript.info/terms)
  - The upstream LICENSE.md says instead: "The license is based on [CC-BY-NC](https://creativecommons.org/licenses/by-nc/4.0/legalcode)". It also says: "The tutorial is free to read. If you'd like to do something else with it, please get a permission from Ilya Kantor … we license the tutorial to almost everyone for free under the terms of an open license." [LICENSE.md](https://raw.githubusercontent.com/javascript-tutorial/en.javascript.info/master/LICENSE.md)
  - Both readings are NC licences that allow adaptation, so CC BY-NC-SA 4.0 is compatible either way.
- **hsoub-19, built on John Burnett's Introducing Marketing.**
  - Hsoub: "بني هذا الكتاب على كتاب Introducing Marketing لمؤلفه Prof. John Burnett (البروفيسور جون بورنِت) المرخص تحت رخصة CC BY" ("built on Introducing Marketing by Prof. John Burnett, licensed under CC BY"). [hsoub-19 page](https://academy.hsoub.com/files/19-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D8%AA%D8%B3%D9%88%D9%8A%D9%82/)
  - The PDF's page 12 author note says the book was offered "عبر منظمة Global Text" ("through the Global Text organisation"). [hsoub-19 PDF](https://academy.hsoub.com/files/19-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D8%AA%D8%B3%D9%88%D9%8A%D9%82/?do=download)
  - The Open Textbook Library record gives Conditions of Use "Attribution", "CC BY", with no version shown. [Open Textbook Library](https://open.umn.edu/opentextbooks/textbooks/introducing-marketing)
  - CC BY allows the adapter to add NC and SA, so this is compatible.
  - Discrepancy: the PDF file name is "Core-Concepts-of-Marketing-ar-v1.0.0.pdf", which is another Burnett title, while page and PDF text both name "Introducing Marketing".
- **hsoub-11, translated from Joel Marsh's UX Crash Course.**
  - Hsoub's PDF page 6 (reconstructed): "وقد تُرجم هذا الكتاب بشيء من التصرّف عن محتوى UX Crash Course للمؤلف Joel Marsh" ("translated, with some adaptation, from the UX Crash Course by Joel Marsh"). [hsoub-11 PDF](https://academy.hsoub.com/files/11-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%AA%D8%AC%D8%B1%D8%A8%D8%A9-%D8%A7%D9%84%D9%85%D8%B3%D8%AA%D8%AE%D8%AF%D9%85-user-experience-ux/?do=download)
  - Upstream: "© 2012–2026 by Joel Marsh. All content is provided under a Creative Commons license." This links to `http://creativecommons.org/licenses/by-nc-sa/4.0/`. Compatible. [The Hipper Element](https://thehipperelement.com/)

**Translated book that keeps its source's ShareAlike licence**
- **hsoub-10, from the official Ubuntu Server Guide.**
  - Hsoub's PDF page 14: "لذا جاء هذا الكتاب كترجمة للدليل الرسمي لإدارة أوبنتو للخواديم «Ubuntu Server Guide»" ("this book is a translation of the official Ubuntu server administration guide"). The page links to `https://help.ubuntu.com/lts/serverguide/` and states CC BY-SA 3.0. [hsoub-10 PDF](https://academy.hsoub.com/files/10-%D8%AF%D9%84%D9%8A%D9%84-%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9-%D8%AE%D9%88%D8%A7%D8%AF%D9%8A%D9%85-%D8%A3%D9%88%D8%A8%D9%86%D8%AA%D9%88/?do=download)
  - The upstream 14.04 guide returned HTTP 503 when I checked. [help.ubuntu.com](https://help.ubuntu.com/14.04/serverguide/index.html)

**Translated books whose source licence conflicts with Hsoub's label**
- **hsoub-39, from Ian Wienand's Computer Science from the Bottom Up.**
  - Hsoub's PDF page 3: "Book Title: Computer Science from the Bottom Up … Author: Ian Wienand … Translator: Ola Abbas - Zainab Al Zaeem". [hsoub-39 PDF](https://academy.hsoub.com/files/39-%D8%B9%D9%84%D9%88%D9%85-%D8%A7%D9%84%D8%AD%D8%A7%D8%B3%D9%88%D8%A8-%D9%85%D9%86-%D8%A7%D9%84%D8%A3%D9%84%D9%81-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D9%8A%D8%A7%D8%A1/?do=download)
  - Upstream: "This work is licensed under the Creative Commons Attribution-ShareAlike License. To view a copy of this license, visit http://creativecommons.org/licenses/by-sa/3.0/". [bottomupcs.com](https://www.bottomupcs.com/)
  - Hsoub labels the translation CC BY-NC-SA 4.0. That conflicts with the ShareAlike rule.
- **hsoub-31, from CSS Notes for Professionals.**
  - Hsoub's PDF page 3: "Book Title: CSS Notes for Professionals … Author: StackOverflow Contributors … Translator: Ayman Tarig Algadi". Page 19 links to `https://books.goalkicker.com/CSSBook/`. [hsoub-31 PDF](https://academy.hsoub.com/files/31-%D9%85%D9%84%D8%A7%D8%AD%D8%B8%D8%A7%D8%AA-%D9%84%D9%84%D8%B9%D8%A7%D9%85%D9%84%D9%8A%D9%86-%D8%A8%D9%84%D8%BA%D8%A9-css/?do=download)
  - Upstream: "The CSS Notes for Professionals book is compiled from Stack Overflow Documentation, the content is written by the beautiful people at Stack Overflow. Text content is released under Creative Commons BY-SA." No version is given. [GoalKicker](https://books.goalkicker.com/CSSBook/)
  - Hsoub labels the translation CC BY-NC-SA 4.0. That conflicts with the ShareAlike rule.

**Translated books with no open licence found upstream**
- **hsoub-35, from Alan Gauld's Learning to Program.**
  - Hsoub's PDF page 3: "Book Title: Learning to Program … Author: Alan Gauld … Translator: Osama Damarany". [hsoub-35 PDF](https://academy.hsoub.com/files/35-%D8%AA%D8%B9%D9%84%D9%85-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D9%84%D9%84%D9%85%D8%A8%D8%AA%D8%AF%D8%A6%D9%8A%D9%86/?do=download)
  - The author's site gives no licence for the tutorial. It says "several kind folks have translated it into different languages. Currently available are: Czech German Italian Korean Portuguese(Brazillian) Spanish…", and Arabic is not listed. Its only "Creative Commons license" mention concerns the source code of his curses book. [alan-g.me.uk](http://www.alan-g.me.uk/); [tutorial index](http://www.alan-g.me.uk/l2p2/)
- **hsoub-36, from Balsamiq's Introduction to User Interface Design Through Wireframes.**
  - Hsoub's PDF page 15: "هذا الكتاب هو ترجمة لسلسلة Introduction to User Interface Design Through Wireframes من موقع بلساميك balsamiq" ("a translation of Balsamiq's series"). [hsoub-36 PDF](https://academy.hsoub.com/files/36-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%AA%D8%B5%D9%85%D9%8A%D9%85-%D9%88%D8%A7%D8%AC%D9%87%D8%A7%D8%AA-%D8%A7%D9%84%D9%85%D8%B3%D8%AA%D8%AE%D8%AF%D9%85-ui/?do=download)
  - The upstream course page shows only "© 2008- Balsamiq" and no open licence. A lesson page returned HTTP 403. [Balsamiq course](https://balsamiq.com/learn/courses/intro-to-ui-design/)

**Original Hsoub works**
- **hsoub-8.** The PDF metadata names the authors as "فاطمة حيشية، أسامة دمراني". The page says "المصدر الرئيسي الذي ارتكزنا عليه هو كتاب REMOTE: Office Not Required من شركة 37Signals" ("the main source we relied on is REMOTE: Office Not Required by 37Signals"). [hsoub-8 page](https://academy.hsoub.com/files/8-%D8%A7%D9%84%D8%AA%D9%88%D8%B8%D9%8A%D9%81-%D8%B9%D9%86-%D8%A8%D8%B9%D8%AF/)
- **hsoub-28.** "عَمِل على الكتاب متخصص سيو -المؤلف علي القاسم- … كما اعتمدنا على سلسلة The Beginner's Guide to SEO الشهيرة من موقع MOZ" ("written by SEO specialist Ali Al-Qasim … we also relied on Moz's Beginner's Guide to SEO series"). [hsoub-28 page](https://academy.hsoub.com/files/28-%D8%AF%D9%84%D9%8A%D9%84%D9%83-%D8%A5%D9%84%D9%89-%D8%AA%D8%AD%D8%B3%D9%8A%D9%86-%D9%85%D8%AD%D8%B1%D9%83%D8%A7%D8%AA-%D8%A7%D9%84%D8%A8%D8%AD%D8%AB-seo/)
- **hsoub-17.** "ساهم بالعمل على هذا الكتاب، محمد لحلح تأليفًا" ("authored by Mohammad Lahlah"). [hsoub-17 page](https://academy.hsoub.com/files/17-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D8%B0%D9%83%D8%A7%D8%A1-%D8%A7%D9%84%D8%A7%D8%B5%D8%B7%D9%86%D8%A7%D8%B9%D9%8A-%D9%88%D8%AA%D8%B9%D9%84%D9%85-%D8%A7%D9%84%D8%A2%D9%84%D8%A9/)
- **hsoub-25.** The PDF metadata names the author as "عباد ديرانية". [hsoub-25 PDF](https://academy.hsoub.com/files/25-%D9%81%D9%86-%D8%A7%D9%84%D8%AA%D8%B1%D8%AC%D9%85%D8%A9-%D9%88%D8%A7%D9%84%D8%AA%D8%B9%D8%B1%D9%8A%D8%A8/?do=download)
- **hsoub-9.** "تأليف ماجد عطوي" ("by Majed Atwi"). [hsoub-9 PDF](https://academy.hsoub.com/files/9-%D8%A7%D9%84%D8%AF%D9%91%D9%84%D9%8A%D9%84-%D8%A7%D9%84%D9%85%D9%8F%D8%AE%D8%AA%D8%B5%D8%B1-%D9%84%D8%B5%D9%81%D8%AD%D8%A7%D8%AA-%D8%A7%D9%84%D9%87%D8%A8%D9%88%D8%B7-landing-pages/?do=download)

### Inferences
- **hsoub-10:** the entry's `license` must become `CC-BY-SA-3.0`. That licence is in an accepted family, so the book remains eligible.
- **hsoub-31 and hsoub-39:**
  - Under the ShareAlike rule, adaptations of BY-SA works must carry BY-SA (the same or a later version). Hsoub's added NonCommercial condition is therefore not supported by the source licence.
  - Both BY-SA and BY-NC-SA are accepted families, so each book is still OER under the UNESCO 2019 definition. The issue is a doubtful label, not openness.
  - Recommendation: keep `license` as Hsoub states it, since that is what page and PDF show. Record the upstream licence and the conflict in `license_note`. If the library wants only conflict-free licensing, exclude both.
- **hsoub-35 and hsoub-36:** their licence rests only on Hsoub's statement. Neither source shows an open licence, and any permission Hsoub may hold is not published.
- **hsoub-8 and hsoub-28:** they present commercial works (REMOTE; Moz's guide) as references, not as translations. On the evidence available, that is not a licence problem.

### Gaps
- **Introducing Marketing:** I verified only the Open Textbook Library record, which shows "CC BY" with no version. The BCcampus record returned 404 at the address I tried and 403 at the address search gave. A web-search summary said BCcampus lists CC BY 3.0 and a Hong Kong directory lists CC BY-SA 4.0. I did not verify either listing. If the original were BY-SA 4.0, hsoub-19 would have the same conflict as hsoub-31 and hsoub-39. Hsoub itself says "CC BY".
- **Ubuntu Server Guide 14.04:** the upstream page was unreachable (HTTP 503), so its licence is taken from the Arabic edition's own statement.
- **GoalKicker** does not give the BY-SA version for hsoub-31's source. A search summary says Stack Overflow Documentation used the same BY-SA licence as Stack Overflow Q&A (version 3.0 at the time), but I did not verify this against a primary source.
- **The Hipper Element:** I did not check whether its licence was the same in 2014–2016, when hsoub-11 was translated.
- **Permissions:** I could not check whether Hsoub obtained permission from Ilya Kantor (javascript.info asks people to contact him), Alan Gauld or Balsamiq.
- **Reference works:** I did not check the licences of REMOTE (37signals) or Moz's Beginner's Guide to SEO.

## Are the titles, language, level, format, media and skill tags accurate?

### Takeaway
- **Titles:** all 19 are exact.
- **Language and format:** `language: "ar"` and `format: "text"` are correct for all 19.
- **Media is the most common error.** Only 6 books really contain exercises: hsoub-19 (a few), 33, 34, 38, 43 and 44. The other 13 should have `media: ["text"]`.
- **Skill-tag corrections needed:**
  - hsoub-38 is a **Java** book, not Python.
  - hsoub-35 teaches programming mainly through Python but has no Python tags.
  - hsoub-8 is for employers, not job seekers.
  - hsoub-39 covers computer-systems topics, not problem solving.
- **Levels:** I suggest two changes, for hsoub-25 and hsoub-39.
- **Currency:** hsoub-10 is the Ubuntu 14.04 edition.
- **By subject:** 10 books are software or IT, 2 are design and 7 are business or careers.

### Cited Findings
- **Titles.** Every entry `title` equals the page's `og:title` exactly. The page `h1` adds the file version, for example "التوظيف عن بعد 2.0.0". For hsoub-36 only, the site's title has a double space ("مدخل  إلى تصميم واجهات المستخدم UI"); the entry uses a single space. [hsoub-36 page](https://academy.hsoub.com/files/36-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%AA%D8%B5%D9%85%D9%8A%D9%85-%D9%88%D8%A7%D8%AC%D9%87%D8%A7%D8%AA-%D8%A7%D9%84%D9%85%D8%B3%D8%AA%D8%AE%D8%AF%D9%85-ui/)
- **Site categories, from each page `<title>`:**
  - "كتب برمجة" (Programming books): hsoub-15, 17, 31, 32, 33, 35, 38, 39 and 43.
  - "كتب DevOps": hsoub-10.
  - "كتب تصميم" (Design books): hsoub-11 and 36.
  - "كتب ريادة الأعمال" (Entrepreneurship books): hsoub-8, 34 and 44.
  - "كتب تسويق ومبيعات" (Marketing and sales books): hsoub-9, 19 and 28.
  - "كتب العمل الحر" (Freelancing books): hsoub-25.
  - Example: [hsoub-10 page](https://academy.hsoub.com/files/10-%D8%AF%D9%84%D9%8A%D9%84-%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9-%D8%AE%D9%88%D8%A7%D8%AF%D9%8A%D9%85-%D8%A3%D9%88%D8%A8%D9%86%D8%AA%D9%88/)
- **Exercises confirmed by a full-text scan of each PDF:**
  - **hsoub-44:** repeated sections "أسئلة المراجعة" (review questions), "أسئلة المناقشة" (discussion questions) and "أسئلة الحالات المدروسة" (case-study questions). [hsoub-44 PDF](https://academy.hsoub.com/files/44-%D8%B1%D9%8A%D8%A7%D8%AF%D8%A9-%D8%A7%D9%84%D8%A3%D8%B9%D9%85%D8%A7%D9%84/?do=download)
  - **hsoub-34:** "أسئلة مراجعة للفصل" (chapter review questions), "تمارين تطبيقية عن مهارات الإدارة" (applied exercises on management skills) and "تمارين عن القرارات الإدارية" (exercises on managerial decisions). The page also says: "يمكن للقراء أو الطلاب اختبار أنفسهم … عن طريق الإجابة على الأسئلة المتوزعة بعد كل فقرة وفي نهاية الفصل" ("readers can test themselves by answering the questions after each section and at the end of the chapter"). [hsoub-34 page](https://academy.hsoub.com/files/34-%D9%85%D8%A8%D8%A7%D8%AF%D8%A6-%D8%A7%D9%84%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9/)
  - **hsoub-43:** "أسئلة للتدريب" (practice questions) and practice projects such as "تطبيق عملي: إعادة تسمية الملفات إلى تواريخ ذات نمط مختلف" ("Practice project: renaming files to a different date format"). [hsoub-43 PDF](https://academy.hsoub.com/files/43-%D8%A3%D8%AA%D9%85%D8%AA%D8%A9-%D8%A7%D9%84%D9%85%D9%87%D8%A7%D9%85-%D8%A7%D9%84%D9%85%D9%85%D9%84%D8%A9-%D8%B9%D8%A8%D8%B1-%D8%A8%D8%A7%D9%8A%D8%AB%D9%88%D9%86/?do=download)
  - **hsoub-38:** 112 lines headed "تمرين" (exercise). The page says: "تتضمَّن غالبية فصول الكتاب تمرينًا … حيث يُوفِّر كل تمرين اختبارات أوتوماتيكية لفحص الحل" ("most chapters include an exercise … each with automated tests to check the solution"). [hsoub-38 page](https://academy.hsoub.com/files/38-%D9%87%D9%8A%D8%A7%D9%83%D9%84-%D8%A7%D9%84%D8%A8%D9%8A%D8%A7%D9%86%D8%A7%D8%AA-%D9%84%D9%84%D9%85%D8%A8%D8%B1%D9%85%D8%AC%D9%8A%D9%86/)
  - **hsoub-33:** 138 lines headed "تمارين" (exercises). The page says: "تجد في نهاية كل قسم تمارين ننصح بالتدرّب عليها" ("each section ends with exercises we recommend practising"). [hsoub-33 page](https://academy.hsoub.com/files/33-%D8%AF%D9%84%D9%8A%D9%84-javascript-%D8%A7%D9%84%D8%B4%D8%A7%D9%85%D9%84-%D8%A7%D9%84%D8%AC%D8%B2%D8%A1-%D8%A7%D9%84%D8%A3%D9%88%D9%84/)
  - **hsoub-19, limited:** 4 "أسئلة" (questions) sections. Chapter 1's table of contents lists "13.1 أسئلة" and "14.1 مشروع الفصل" (chapter project), and one example question is "ناقش العوامل الخارجية المؤثرة على صناعة المشروبات الغازيّة" ("Discuss the external factors affecting the soft-drink industry"). [hsoub-19 PDF](https://academy.hsoub.com/files/19-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D8%AA%D8%B3%D9%88%D9%8A%D9%82/?do=download)
- **No exercise sections found in 13 books:** hsoub-8, 9, 10, 11, 15, 17, 25, 28, 31, 32, 35, 36 and 39. The only matches were incidental:
  - interview questions in hsoub-8;
  - an FAQ chapter, "أسئلة شائعة حول السيو" (common questions about SEO), in hsoub-28;
  - one suggested activity in hsoub-36;
  - "treat it as an exercise" in hsoub-39;
  - "لتنفيذ التمارين ضمن هذا الفصل" (hands-on steps in this chapter) in hsoub-32;
  - "تمرير" (scrolling or passing) and "اختبار A/B" (A/B testing) in hsoub-9, 10 and 11.
  - Example: [hsoub-15 PDF](https://academy.hsoub.com/files/15-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D8%A8%D9%84%D8%BA%D8%A9-%D8%A8%D8%A7%D9%8A%D8%AB%D9%88%D9%86/?do=download)
- **hsoub-38 is a Java book.** The page says "ينبغي أن تكون على معرفة جيدة بلغة البرمجة جافا قبل أن تبدأ بقراءة هذا الكتاب" ("you should know the Java language well before reading this book"), and the PDF keywords include "جافا, لغة جافا, java". [hsoub-38 page](https://academy.hsoub.com/files/38-%D9%87%D9%8A%D8%A7%D9%83%D9%84-%D8%A7%D9%84%D8%A8%D9%8A%D8%A7%D9%86%D8%A7%D8%AA-%D9%84%D9%84%D9%85%D8%A8%D8%B1%D9%85%D8%AC%D9%8A%D9%86/) The source's subtitle is "Algorithms and Information Retrieval in Java". [Think Data Structures PDF](https://greenteapress.com/thinkdast/thinkdast.pdf)
- **hsoub-35 is centred on Python.** The page says "سبب اختيارنا للغة بايثون والتركيز عليها في شرح هذا الكتاب أنها سهلة التعلم" ("we chose Python and focus on it in this book because it is easy to learn"). [hsoub-35 page](https://academy.hsoub.com/files/35-%D8%AA%D8%B9%D9%84%D9%85-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D9%84%D9%84%D9%85%D8%A8%D8%AA%D8%AF%D8%A6%D9%8A%D9%86/) The author describes the source: "It uses Python v3 along with VBScript and JavaScript, although Python takes centre stage". [alan-g.me.uk](http://www.alan-g.me.uk/)
- **hsoub-8 is for employers.** The page says "هذه النسخة موجَّهة في الأساس إلى رواد الأعمال وأصحاب الشركات … أما إن كنت عاملًا تعمل عن بعد، سواءً موظفًا أو مستقلًا، فنحيلك هنا إلى كتاب دليل المستقل والعامل عن بعد" ("aimed mainly at entrepreneurs and company owners; remote workers are referred to another book"). [hsoub-8 page](https://academy.hsoub.com/files/8-%D8%A7%D9%84%D8%AA%D9%88%D8%B8%D9%8A%D9%81-%D8%B9%D9%86-%D8%A8%D8%B9%D8%AF/)
- **hsoub-39 assumes background knowledge.** The page says "لكنك تحتاج لامتلاك معرفة أساسية بأجهزة الحاسوب ومكوناته ومفهوم نظام التشغيل … ومعرفة بأساسيات البرمجة" ("you need basic knowledge of computers, operating systems and programming basics"). Its chapters cover Unix and C, binary, the CPU and memory, the operating system, processes, virtual memory, the toolchain, ELF and dynamic linking. [hsoub-39 page](https://academy.hsoub.com/files/39-%D8%B9%D9%84%D9%88%D9%85-%D8%A7%D9%84%D8%AD%D8%A7%D8%B3%D9%88%D8%A8-%D9%85%D9%86-%D8%A7%D9%84%D8%A3%D9%84%D9%81-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D9%8A%D8%A7%D8%A1/)
- **hsoub-25's audience goes beyond beginners.** The page says "يُقدِّم هذا الكتاب دليلًا للمترجمين الجدد وأصحاب الخبرة المتوسطة" ("for new and intermediate translators") and "لا يخلو من صعوبة للمستجدِّين في الترجمة" ("not without difficulty for newcomers"). Its last chapter is "العمل في الترجمة" (working in translation). [hsoub-25 page](https://academy.hsoub.com/files/25-%D9%81%D9%86-%D8%A7%D9%84%D8%AA%D8%B1%D8%AC%D9%85%D8%A9-%D9%88%D8%A7%D9%84%D8%AA%D8%B9%D8%B1%D9%8A%D8%A8/)
- **hsoub-10 is the Ubuntu 14.04 edition.** The PDF title metadata is "دليل إدارة خواديم أوبنتو - الإصدار 14.04" ("… edition 14.04"), and the translator's preface is dated 2016. [hsoub-10 PDF](https://academy.hsoub.com/files/10-%D8%AF%D9%84%D9%8A%D9%84-%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9-%D8%AE%D9%88%D8%A7%D8%AF%D9%8A%D9%85-%D8%A3%D9%88%D8%A8%D9%86%D8%AA%D9%88/?do=download)
- **hsoub-31's page has copy-paste slips.** It says "وُجِّه هذا الكتاب لمن لديه معرفة بلغة CSS" ("for readers who already know CSS"), but also "يفضَّل أن تمتلك خبرة بلغة SQL" and "…متعلقة بلغة SQL", which refer to SQL in a CSS book. [hsoub-31 page](https://academy.hsoub.com/files/31-%D9%85%D9%84%D8%A7%D8%AD%D8%B8%D8%A7%D8%AA-%D9%84%D9%84%D8%B9%D8%A7%D9%85%D9%84%D9%8A%D9%86-%D8%A8%D9%84%D8%BA%D8%A9-css/)
- **hsoub-34 covers HR as well as management.** The page says "ويغطي العديد من مجالات الإدارة مثل إدارة الموارد البشرية والإدارة الاستراتيجية" ("covers human-resource management and strategic management"). [hsoub-34 page](https://academy.hsoub.com/files/34-%D9%85%D8%A8%D8%A7%D8%AF%D8%A6-%D8%A7%D9%84%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9/)
- **hsoub-43 has spreadsheet projects:** "تطبيق عملي: قراءة البيانات من جدول بيانات" ("reading data from a spreadsheet") and "تحديث جدول بيانات" ("updating a spreadsheet"). [hsoub-43 PDF](https://academy.hsoub.com/files/43-%D8%A3%D8%AA%D9%85%D8%AA%D8%A9-%D8%A7%D9%84%D9%85%D9%87%D8%A7%D9%85-%D8%A7%D9%84%D9%85%D9%85%D9%84%D8%A9-%D8%B9%D8%A8%D8%B1-%D8%A8%D8%A7%D9%8A%D8%AB%D9%88%D9%86/?do=download)
- **The project taxonomy has no key for Java, C, operating systems or computer-science fundamentals.** Neither its 30 skills nor the 38 `new_skills` in the expansion file include one. `add_oer.py` drops any new skill that has fewer than two passing resources. Source: local files `data\taxonomy.json` and `scripts\add_oer.py` in `C:\Users\alsaq\Desktop\ملف الجامعة\خريف 26\ILT Project\AI Career Helper\New Project (Github Version)\`.

### Inferences
- **Grouping by subject:**
  - **Software, programming and IT (10):** hsoub-10, 15, 17, 31, 32, 33, 35, 38, 39 and 43.
  - **Design (2):** hsoub-11 (UX) and hsoub-36 (UI).
  - **Business and careers (7):** hsoub-8 (remote hiring), 9 (landing pages), 19 (marketing), 25 (translation as a profession), 28 (SEO), 34 (management) and 44 (entrepreneurship).
- **Suggested levels:** hsoub-25 intermediate rather than beginner, and hsoub-39 intermediate rather than beginner. The other 17 levels look right.
- **Suggested skill changes:**
  - hsoub-38: remove `python.data_structures` and keep `soft.problem_solving`. A Java or computer-science key would need adding to `new_skills` with at least two resources.
  - hsoub-35: add `python.syntax` and `python.functions`.
  - hsoub-8: replace `career.job_search` with `business.management`.
  - hsoub-39: add `tools.linux` (it has a Unix and C chapter).
  - Optional: `business.hr` for hsoub-34, `data.excel` for hsoub-43 and `lang.english` for hsoub-25.

### Gaps
- Exercise detection was by keyword. The 2015 and 2016 PDFs (hsoub-9, 10 and 11) have broken Arabic glyph mapping, so a miss there is less certain. Their tables of contents and the chapter lists on their pages show no exercise sections, however.
- The level ratings are my judgement from each book's stated audience. Hsoub assigns no level.

## What is the verdict for each entry?

### Takeaway
No entry has to be rejected. Five can be accepted as they stand: hsoub-19, 33, 34, 43 and 44. Fourteen need corrections first, mostly to `media` and `license_note`:
- one needs its licence field corrected: hsoub-10, which becomes CC-BY-SA-3.0;
- two carry a licence-conflict flag: hsoub-31 and hsoub-39, whose sources are BY-SA;
- two carry an "upstream licence unverified" flag: hsoub-35 and hsoub-36;
- two carry a "footer-only evidence" flag: hsoub-9 and hsoub-11.

Important for the pipeline: `scripts/verify_oer.py` will pass all 19 entries as CC-BY-NC-SA-4.0 because of the site footer. Its result for hsoub-10 would be a false positive.

### Cited Findings
Abbreviations used in the table:
- **Page line** means the book-page sentence «نسب المُصنَّف - غير تجاري - الترخيص بالمثل 4.0» ("Attribution – NonCommercial – ShareAlike 4.0").
- **PDF p4 notice** means "The author publishes this work under Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0)".
- **PDF p3 notice** means "هذا العمل مرخَّص بموجب رخصة المشاع الإبداعي: نَسب المُصنَّف - غير تجاري - الترخيص بالمثل 4.0 دولي" ("This work is licensed under … Attribution – NonCommercial – ShareAlike 4.0 International").
- **Footer** means "Content licensed under CC BY-NC-SA 4.0 unless mentioned otherwise."

Every page answered HTTP 200, and in every row the final URL is the listed URL; each row links the page and its PDF.

| key — title (as on site) | link status + final URL | licence claimed | licence found + quoted marker | metadata corrections | verdict | reason |
|---|---|---|---|---|---|---|
| hsoub-8 — التوظيف عن بعد | 200, no redirect, final = listed URL ([page](https://academy.hsoub.com/files/8-%D8%A7%D9%84%D8%AA%D9%88%D8%B8%D9%8A%D9%81-%D8%B9%D9%86-%D8%A8%D8%B9%D8%AF/)); PDF 200 ([PDF](https://academy.hsoub.com/files/8-%D8%A7%D9%84%D8%AA%D9%88%D8%B8%D9%8A%D9%81-%D8%B9%D9%86-%D8%A8%D8%B9%D8%AF/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: page line, plus PDF p4 notice | skills: replace `career.job_search` with `business.management` (book is for employers and founders); media → ["text"]; license_note → cite page line and PDF p4, not the footer; note version 2.0.0 (2023) and REMOTE (37signals) as its main reference | accept with corrections | Licence explicit on page and PDF; skills and media inaccurate |
| hsoub-25 — فن الترجمة والتعريب | 200, final = listed ([page](https://academy.hsoub.com/files/25-%D9%81%D9%86-%D8%A7%D9%84%D8%AA%D8%B1%D8%AC%D9%85%D8%A9-%D9%88%D8%A7%D9%84%D8%AA%D8%B9%D8%B1%D9%8A%D8%A8/)); PDF 200 ([PDF](https://academy.hsoub.com/files/25-%D9%81%D9%86-%D8%A7%D9%84%D8%AA%D8%B1%D8%AC%D9%85%D8%A9-%D9%88%D8%A7%D9%84%D8%AA%D8%B9%D8%B1%D9%8A%D8%A8/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: page line, plus PDF p3 notice (the same page also prints "جميع الحقوق محفوظة", "All rights reserved") | media → ["text"]; level → intermediate (suggested); optional skill `lang.english`; license_note → page line and PDF p3 | accept with corrections | Original work by عباد ديرانية; licence explicit; no exercises |
| hsoub-44 — ريادة الأعمال | 200, final = listed ([page](https://academy.hsoub.com/files/44-%D8%B1%D9%8A%D8%A7%D8%AF%D8%A9-%D8%A7%D9%84%D8%A3%D8%B9%D9%85%D8%A7%D9%84/)); PDF 200 ([PDF](https://academy.hsoub.com/files/44-%D8%B1%D9%8A%D8%A7%D8%AF%D8%A9-%D8%A7%D9%84%D8%A3%D8%B9%D9%85%D8%A7%D9%84/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: footer on page, plus PDF p4 notice; source is OpenStax Entrepreneurship, also CC BY-NC-SA 4.0 | none required; optionally say "Arabic edition of OpenStax Entrepreneurship" in description and license_note | accept | Licence matches source; exercises confirmed (review, discussion and case questions) |
| hsoub-34 — مبادئ الإدارة | 200, final = listed ([page](https://academy.hsoub.com/files/34-%D9%85%D8%A8%D8%A7%D8%AF%D8%A6-%D8%A7%D9%84%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9/)); PDF 200 ([PDF](https://academy.hsoub.com/files/34-%D9%85%D8%A8%D8%A7%D8%AF%D8%A6-%D8%A7%D9%84%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: footer, plus PDF p4 notice; source is OpenStax Principles of Management, also CC BY-NC-SA 4.0 | none required; optional skill `business.hr`; optionally name OpenStax as the source | accept | Licence matches source; exercises confirmed |
| hsoub-19 — مدخل إلى التسويق | 200, final = listed ([page](https://academy.hsoub.com/files/19-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D8%AA%D8%B3%D9%88%D9%8A%D9%82/)); PDF 200 ([PDF](https://academy.hsoub.com/files/19-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D8%AA%D8%B3%D9%88%D9%8A%D9%82/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: page line, plus PDF p3 notice; source is Burnett's Introducing Marketing, "المرخص تحت رخصة CC BY" ("licensed under CC BY"; the Open Textbook Library also shows CC BY) | none required; media "exercises" is right but limited (4 question sets plus a chapter project); optionally cite the page line in license_note | accept | Compatible (CC BY source); licence explicit |
| hsoub-28 — دليلك إلى تحسين محركات البحث SEO | 200, final = listed ([page](https://academy.hsoub.com/files/28-%D8%AF%D9%84%D9%8A%D9%84%D9%83-%D8%A5%D9%84%D9%89-%D8%AA%D8%AD%D8%B3%D9%8A%D9%86-%D9%85%D8%AD%D8%B1%D9%83%D8%A7%D8%AA-%D8%A7%D9%84%D8%A8%D8%AD%D8%AB-seo/)); PDF 200 ([PDF](https://academy.hsoub.com/files/28-%D8%AF%D9%84%D9%8A%D9%84%D9%83-%D8%A5%D9%84%D9%89-%D8%AA%D8%AD%D8%B3%D9%8A%D9%86-%D9%85%D8%AD%D8%B1%D9%83%D8%A7%D8%AA-%D8%A7%D9%84%D8%A8%D8%AD%D8%AB-seo/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: page line, plus PDF p4 notice | media → ["text"] (the "أسئلة" is an FAQ chapter, not exercises); license_note → page line and PDF p4 | accept with corrections | Original by علي القاسم, drawing on Moz's guide; licence explicit |
| hsoub-9 — الدّليل المُختصر لصفحات الهبوط (Landing Pages) | 200, final = listed ([page](https://academy.hsoub.com/files/9-%D8%A7%D9%84%D8%AF%D9%91%D9%84%D9%8A%D9%84-%D8%A7%D9%84%D9%85%D9%8F%D8%AE%D8%AA%D8%B5%D8%B1-%D9%84%D8%B5%D9%81%D8%AD%D8%A7%D8%AA-%D8%A7%D9%84%D9%87%D8%A8%D9%88%D8%B7-landing-pages/)); PDF 200 ([PDF](https://academy.hsoub.com/files/9-%D8%A7%D9%84%D8%AF%D9%91%D9%84%D9%8A%D9%84-%D8%A7%D9%84%D9%85%D9%8F%D8%AE%D8%AA%D8%B5%D8%B1-%D9%84%D8%B5%D9%81%D8%AD%D8%A7%D8%AA-%D8%A7%D9%84%D9%87%D8%A8%D9%88%D8%B7-landing-pages/?do=download)) | CC-BY-NC-SA-4.0 | Footer default only: "Content licensed under CC BY-NC-SA 4.0 unless mentioned otherwise." The PDF (2015, v1.2) has no licence notice | media → ["text"]; license_note → "site-wide default only; the PDF has no licence statement"; note the content dates from 2015 | accept with corrections | Rule (b) is met only by the site default (weakest evidence); original by ماجد عطوي |
| hsoub-11 — مدخل إلى تجربة المستخدم (User Experience - UX) | 200, final = listed ([page](https://academy.hsoub.com/files/11-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%AA%D8%AC%D8%B1%D8%A8%D8%A9-%D8%A7%D9%84%D9%85%D8%B3%D8%AA%D8%AE%D8%AF%D9%85-user-experience-ux/)); PDF 200 ([PDF](https://academy.hsoub.com/files/11-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%AA%D8%AC%D8%B1%D8%A8%D8%A9-%D8%A7%D9%84%D9%85%D8%B3%D8%AA%D8%AE%D8%AF%D9%85-user-experience-ux/?do=download)) | CC-BY-NC-SA-4.0 | Footer default only; the PDF (2016) has no licence notice; the source (Joel Marsh's UX Crash Course) states "All content is provided under a Creative Commons license." and links to BY-NC-SA 4.0 | media → ["text"]; description → "translated and adapted from Joel Marsh's UX Crash Course"; license_note → footer only, and record the source licence | accept with corrections | Footer-only evidence; source licence compatible |
| hsoub-36 — مدخل إلى تصميم واجهات المستخدم UI | 200, final = listed ([page](https://academy.hsoub.com/files/36-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%AA%D8%B5%D9%85%D9%8A%D9%85-%D9%88%D8%A7%D8%AC%D9%87%D8%A7%D8%AA-%D8%A7%D9%84%D9%85%D8%B3%D8%AA%D8%AE%D8%AF%D9%85-ui/)); PDF 200 ([PDF](https://academy.hsoub.com/files/36-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%AA%D8%B5%D9%85%D9%8A%D9%85-%D9%88%D8%A7%D8%AC%D9%87%D8%A7%D8%AA-%D8%A7%D9%84%D9%85%D8%B3%D8%AA%D8%AE%D8%AF%D9%85-ui/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: footer, plus PDF p4 notice; the source (Balsamiq) shows only "© 2008- Balsamiq" | media → ["text"]; license_note → record the Balsamiq source and that its licence is unverified; title spacing is fine (the site has a double space) | accept with corrections | Hsoub's licence is explicit, but its upstream rights are unverified |
| hsoub-35 — تعلم البرمجة للمبتدئين | 200, final = listed ([page](https://academy.hsoub.com/files/35-%D8%AA%D8%B9%D9%84%D9%85-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D9%84%D9%84%D9%85%D8%A8%D8%AA%D8%AF%D8%A6%D9%8A%D9%86/)); PDF 200 ([PDF](https://academy.hsoub.com/files/35-%D8%AA%D8%B9%D9%84%D9%85-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D9%84%D9%84%D9%85%D8%A8%D8%AA%D8%AF%D8%A6%D9%8A%D9%86/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: footer, plus PDF p4 notice; the source (Alan Gauld's Learning to Program) shows no licence | skills: add `python.syntax` and `python.functions`; media → ["text"]; description → "Python-based; translation of Alan Gauld's Learning to Program"; license_note → upstream unverified | accept with corrections | Hsoub's licence is explicit, but its upstream rights are unverified |
| hsoub-39 — علوم الحاسوب من الألف إلى الياء | 200, final = listed ([page](https://academy.hsoub.com/files/39-%D8%B9%D9%84%D9%88%D9%85-%D8%A7%D9%84%D8%AD%D8%A7%D8%B3%D9%88%D8%A8-%D9%85%D9%86-%D8%A7%D9%84%D8%A3%D9%84%D9%81-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D9%8A%D8%A7%D8%A1/)); PDF 200 ([PDF](https://academy.hsoub.com/files/39-%D8%B9%D9%84%D9%88%D9%85-%D8%A7%D9%84%D8%AD%D8%A7%D8%B3%D9%88%D8%A8-%D9%85%D9%86-%D8%A7%D9%84%D8%A3%D9%84%D9%81-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D9%8A%D8%A7%D8%A1/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: page line, plus PDF p4 notice. The source states "licensed under the Creative Commons Attribution-ShareAlike License … by-sa/3.0" | level → intermediate; skills: add `tools.linux` (keep or replace `soft.problem_solving`); media → ["text"]; license_note → "translation of a CC BY-SA 3.0 work; ShareAlike conflicts with Hsoub's NC label" | accept with corrections (licence conflict flagged) | Openly licensed either way, but Hsoub's label conflicts with the source's ShareAlike; exclude if the library wants only conflict-free licences |
| hsoub-15 — البرمجة بلغة بايثون | 200, final = listed ([page](https://academy.hsoub.com/files/15-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D8%A8%D9%84%D8%BA%D8%A9-%D8%A8%D8%A7%D9%8A%D8%AB%D9%88%D9%86/)); PDF 200 ([PDF](https://academy.hsoub.com/files/15-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D8%A8%D9%84%D8%BA%D8%A9-%D8%A8%D8%A7%D9%8A%D8%AB%D9%88%D9%86/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: page line, plus PDF p3 and p16 ("…متاح لاستخدامه مصدرًا تعليميًّا مفتوحًا", "available as an open educational resource"); the source (DigitalOcean) is CC BY-NC-SA 4.0 | media → ["text"]; license_note → page line and PDF | accept with corrections | Licence identical to source; no exercises |
| hsoub-43 — أتمتة المهام المملة عبر بايثون | 200, final = listed ([page](https://academy.hsoub.com/files/43-%D8%A3%D8%AA%D9%85%D8%AA%D8%A9-%D8%A7%D9%84%D9%85%D9%87%D8%A7%D9%85-%D8%A7%D9%84%D9%85%D9%85%D9%84%D8%A9-%D8%B9%D8%A8%D8%B1-%D8%A8%D8%A7%D9%8A%D8%AB%D9%88%D9%86/)); PDF 200 ([PDF](https://academy.hsoub.com/files/43-%D8%A3%D8%AA%D9%85%D8%AA%D8%A9-%D8%A7%D9%84%D9%85%D9%87%D8%A7%D9%85-%D8%A7%D9%84%D9%85%D9%85%D9%84%D8%A9-%D8%B9%D8%A8%D8%B1-%D8%A8%D8%A7%D9%8A%D8%AB%D9%88%D9%86/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: footer, plus PDF p4 notice; the source (Al Sweigart) links to by-nc-sa/3.0 | none required; optional skill `data.excel` | accept | Compatible (later version of the same licence); exercises confirmed (practice questions and projects) |
| hsoub-17 — مدخل إلى الذكاء الاصطناعي وتعلم الآلة | 200, final = listed ([page](https://academy.hsoub.com/files/17-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D8%B0%D9%83%D8%A7%D8%A1-%D8%A7%D9%84%D8%A7%D8%B5%D8%B7%D9%86%D8%A7%D8%B9%D9%8A-%D9%88%D8%AA%D8%B9%D9%84%D9%85-%D8%A7%D9%84%D8%A2%D9%84%D8%A9/)); PDF 200 ([PDF](https://academy.hsoub.com/files/17-%D9%85%D8%AF%D8%AE%D9%84-%D8%A5%D9%84%D9%89-%D8%A7%D9%84%D8%B0%D9%83%D8%A7%D8%A1-%D8%A7%D9%84%D8%A7%D8%B5%D8%B7%D9%86%D8%A7%D8%B9%D9%8A-%D9%88%D8%AA%D8%B9%D9%84%D9%85-%D8%A7%D9%84%D8%A2%D9%84%D8%A9/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: page line, plus PDF p3 notice | media → ["text"]; license_note → page line and PDF p3 | accept with corrections | Original by محمد لحلح; licence explicit; no exercises |
| hsoub-38 — هياكل البيانات للمبرمجين | 200, final = listed ([page](https://academy.hsoub.com/files/38-%D9%87%D9%8A%D8%A7%D9%83%D9%84-%D8%A7%D9%84%D8%A8%D9%8A%D8%A7%D9%86%D8%A7%D8%AA-%D9%84%D9%84%D9%85%D8%A8%D8%B1%D9%85%D8%AC%D9%8A%D9%86/)); PDF 200 ([PDF](https://academy.hsoub.com/files/38-%D9%87%D9%8A%D8%A7%D9%83%D9%84-%D8%A7%D9%84%D8%A8%D9%8A%D8%A7%D9%86%D8%A7%D8%AA-%D9%84%D9%84%D9%85%D8%A8%D8%B1%D9%85%D8%AC%D9%8A%D9%86/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: footer, plus PDF p4 notice; the source (Downey) is "Creative Commons Attribution-NonCommercial-ShareAlike 3.0 Unported" | skills: **remove `python.data_structures`** (the book is in Java); keep `soft.problem_solving`; description → "Java-based; translation of Allen B. Downey's Think Data Structures" | accept with corrections | Compatible licence; the Python tag is wrong |
| hsoub-33 — دليل JavaScript الشامل - الجزء الأول | 200, final = listed ([page](https://academy.hsoub.com/files/33-%D8%AF%D9%84%D9%8A%D9%84-javascript-%D8%A7%D9%84%D8%B4%D8%A7%D9%85%D9%84-%D8%A7%D9%84%D8%AC%D8%B2%D8%A1-%D8%A7%D9%84%D8%A3%D9%88%D9%84/)); PDF 200 ([PDF](https://academy.hsoub.com/files/33-%D8%AF%D9%84%D9%8A%D9%84-javascript-%D8%A7%D9%84%D8%B4%D8%A7%D9%85%D9%84-%D8%A7%D9%84%D8%AC%D8%B2%D8%A1-%D8%A7%D9%84%D8%A3%D9%88%D9%84/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: footer, plus PDF p4 notice; the source (javascript.info) says "licensed as CC-BY-NC-SA" and, in LICENSE.md, "based on CC-BY-NC" | none required; optionally name the source in description | accept | Compatible NC licence; exercises confirmed |
| hsoub-31 — ملاحظات للعاملين بلغة CSS | 200, final = listed ([page](https://academy.hsoub.com/files/31-%D9%85%D9%84%D8%A7%D8%AD%D8%B8%D8%A7%D8%AA-%D9%84%D9%84%D8%B9%D8%A7%D9%85%D9%84%D9%8A%D9%86-%D8%A8%D9%84%D8%BA%D8%A9-css/)); PDF 200 ([PDF](https://academy.hsoub.com/files/31-%D9%85%D9%84%D8%A7%D8%AD%D8%B8%D8%A7%D8%AA-%D9%84%D9%84%D8%B9%D8%A7%D9%85%D9%84%D9%8A%D9%86-%D8%A8%D9%84%D8%BA%D8%A9-css/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: page line, plus PDF p4 notice. The source states "Text content is released under Creative Commons BY-SA." | media → ["text"]; license_note → "translation of CSS Notes for Professionals (Stack Overflow Documentation, CC BY-SA); ShareAlike conflicts with Hsoub's NC label" | accept with corrections (licence conflict flagged) | Same issue as hsoub-39 |
| hsoub-32 — البرمجة باستخدام Node.js | 200, final = listed ([page](https://academy.hsoub.com/files/32-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D8%A8%D8%A7%D8%B3%D8%AA%D8%AE%D8%AF%D8%A7%D9%85-nodejs/)); PDF 200 ([PDF](https://academy.hsoub.com/files/32-%D8%A7%D9%84%D8%A8%D8%B1%D9%85%D8%AC%D8%A9-%D8%A8%D8%A7%D8%B3%D8%AA%D8%AE%D8%AF%D8%A7%D9%85-nodejs/?do=download)) | CC-BY-NC-SA-4.0 | CC BY-NC-SA 4.0: page line, plus PDF p4 and p12 notices; the source (DigitalOcean) is CC BY-NC-SA 4.0 | media → ["text"]; license_note → page line and PDF | accept with corrections | Licence identical to source; no exercise sets |
| hsoub-10 — دليل إدارة خواديم أوبنتو | 200, final = listed ([page](https://academy.hsoub.com/files/10-%D8%AF%D9%84%D9%8A%D9%84-%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9-%D8%AE%D9%88%D8%A7%D8%AF%D9%8A%D9%85-%D8%A3%D9%88%D8%A8%D9%86%D8%AA%D9%88/)); PDF 200 ([PDF](https://academy.hsoub.com/files/10-%D8%AF%D9%84%D9%8A%D9%84-%D8%A5%D8%AF%D8%A7%D8%B1%D8%A9-%D8%AE%D9%88%D8%A7%D8%AF%D9%8A%D9%85-%D8%A3%D9%88%D8%A8%D9%86%D8%AA%D9%88/?do=download)) | CC-BY-NC-SA-4.0 (**wrong**) | **CC BY-SA 3.0.** PDF p14: "هذا الكتاب مرخص بموجب رخصة المشاع الإبداعي … «نسب المُصنَّف - الترخيص بالمثل 3.0» (Attribution-ShareAlike 3.0 Unported - CC BY-SA 3.0)" ("This book is licensed under … Attribution – ShareAlike 3.0"), with the link http://creativecommons.org/licenses/by-sa/3.0. The page shows only the footer default | license → `CC-BY-SA-3.0`; license_url → the PDF link (`…/?do=download`; its bytes contain `creativecommons.org/licenses/by-sa/3.0`, so `verify_oer.py` would pass on real evidence); license_note → "PDF p.14: translation of the official Ubuntu Server Guide, CC BY-SA 3.0; the footer default does not apply"; media → ["text"]; description → "Ubuntu 14.04 edition (2016)" | accept with corrections | The real licence is in an accepted family, but the entry's licence field is wrong; the content is outdated (Ubuntu 14.04) |

### Inferences
- **Tally:**
  - accept: 5 (hsoub-19, 33, 34, 43, 44);
  - accept with corrections: 14;
  - reject: 0.
- **Most common corrections:**
  - `media` → ["text"]: 13 entries;
  - `license_note` should cite the book page or PDF rather than the footer: most entries;
  - one licence-field error: hsoub-10.
- **Pipeline risk:** with the checker as it is, hsoub-10 would be added as CC-BY-NC-SA-4.0 on the strength of the footer alone. Correct hsoub-10 by hand, or make the checker ignore the Hsoub footer block (`<span id="copyright-cc">`).

### Gaps
- The verdicts for hsoub-31 and hsoub-39 (conflict) and for hsoub-35 and hsoub-36 (unverified) are policy calls for the library owner. The facts are recorded above.
