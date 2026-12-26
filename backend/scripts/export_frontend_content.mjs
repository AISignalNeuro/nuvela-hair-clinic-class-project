// Exports the website's content files (frontend/src/content + frontend/src/locales)
// to one JSON file that the Django seed command reads:
//
//   node backend/scripts/export_frontend_content.mjs
//
// The website and the database therefore start from the same source. Re-run it after
// editing the frontend content, then `python manage.py seed_demo`.
import { writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { SITE } from "../../frontend/src/content/shared/site.js";
import { SERVICES } from "../../frontend/src/content/shared/services.js";
import { CASES, DOCTORS, PACKAGES, POSTS, TESTIMONIALS } from "../../frontend/src/content/shared/catalog.js";
import en from "../../frontend/src/locales/en/index.js";
import tr from "../../frontend/src/locales/tr/index.js";
import ar from "../../frontend/src/locales/ar/index.js";

const here = dirname(fileURLToPath(import.meta.url));
const bundles = { en, tr, ar };

const locales = Object.fromEntries(
  Object.entries(bundles).map(([locale, b]) => [
    locale,
    {
      services: b.services,
      cases: b.cases,
      doctors: b.doctors,
      blog: b.blog,
      packages: { names: b.ui.packages.names, taglines: b.ui.packages.taglines },
      faqs: b.faqs,
      testimonials: b.testimonials,
    },
  ]),
);

const out = resolve(here, "../seed_data/site_content.json");
writeFileSync(out, `${JSON.stringify({ site: SITE, services: SERVICES, cases: CASES, doctors: DOCTORS, packages: PACKAGES, posts: POSTS, testimonials: TESTIMONIALS, locales }, null, 1)}\n`);
console.log(`Wrote ${out}`);
