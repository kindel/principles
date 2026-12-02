#!/usr/bin/env python3
"""The validator enforces what SCHEMA.md says.

`validate.py` is the only thing standing between the schema and a corpus that
quietly stops obeying it. A rule that stops being enforced does not announce
itself: the corpus keeps passing, and the drift shows up months later in an
app. That has happened once already. The Arm-only `group` rule was written
down, believed, and unenforced, and a record with an invented lens passed.

So each test here plants one violation and asserts it is caught. One test per
rule that has a consequence. Rules whose only consequence is tidiness are left
to review.
"""

import copy
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "scripts"))

from companies import COMPANY_META
import essay_links
import validate
from validate import (expected_index, load_facets, load_records, validate_company,
                      validate_calibration_coverage, validate_derivation_maps,
                      validate_facets, validate_record, validate_teaching,
                      require_teaching_coverage)


def row(i, **kw):
    r = {
        "id": "row-%d" % i,
        "situation": "A situation",
        "under": "Does not do it.",
        "justRight": "Does it well.",
        "over": "Does far too much of it.",
    }
    r.update(kw)
    return r


def record(company="amazon", rows=None, **kw):
    rec = {
        "id": 1001,
        "slug": "a-principle",
        "company": company,
        "name": "A Principle",
        "sort": 1,
        "definition": "The company's own short statement.",
        "terms": [],
        "rows": rows if rows is not None else [row(i) for i in range(5)],
    }
    rec.update(kw)
    return rec


class ValidatorTest(unittest.TestCase):

    def check(self, rec, company=None, filename="a-principle.json"):
        errs = []
        validate_record(company or rec["company"], filename, rec, errs)
        return errs

    def assertCaught(self, rec, fragment, **kw):
        errs = self.check(rec, **kw)
        self.assertTrue(
            any(fragment in e for e in errs),
            "expected an error mentioning %r, got %r" % (fragment, errs),
        )

    def assertClean(self, rec, **kw):
        self.assertEqual([], self.check(rec, **kw))

    # A record that obeys every rule must pass, or every test below is
    # meaningless.
    def test_a_good_record_passes(self):
        self.assertClean(record())

    def test_slug_must_match_the_filename(self):
        self.assertCaught(record(), "does not match the filename",
                          filename="something-else.json")

    def test_index_is_reserved_for_the_catalog(self):
        self.assertCaught(record(slug="index"), "index is reserved",
                          filename="index.json")

    def test_company_must_match_the_directory(self):
        rec = record(company="amazon")
        self.assertCaught(rec, "does not match the directory", company="coupang")

    # The id carries identity, so it is the one field that has to be a number
    # and has to sit in its owner's block. A string id is what version 2 had,
    # and a record still carrying one should say so plainly.
    def test_a_string_id_is_rejected(self):
        rec = record()
        rec["id"] = "a-principle"
        self.assertCaught(rec, "is not a number")

    def test_an_id_outside_the_company_block_is_rejected(self):
        rec = record(company="amazon")
        rec["id"] = 6004
        self.assertCaught(rec, "outside amazon's block")

    def test_the_block_boundaries_themselves_are_not_valid_ids(self):
        for pid in (1000, 2000):
            rec = record(company="amazon")
            rec["id"] = pid
            self.assertCaught(rec, "outside amazon's block")

    # A bool is an int in Python, and `id: true` should not pass for it.
    def test_a_boolean_id_is_rejected(self):
        rec = record()
        rec["id"] = True
        self.assertCaught(rec, "is not a number")

    # The rule that was written down and unenforced. Only companies that
    # publish their set under lenses carry `group`.
    def test_group_is_rejected_where_the_company_has_no_lenses(self):
        self.assertCaught(record(group="invented-lens"),
                          "do not carry group")

    def test_group_is_required_where_the_company_has_lenses(self):
        rec = record(company="arm")
        rec["id"] = 2001
        self.assertCaught(rec, "require group")

    def test_group_must_match_the_lens_the_sort_falls_in(self):
        rec = record(company="arm", sort=1, group="accelerate-impact")
        rec["id"] = 2001
        self.assertCaught(rec, "does not match sort")

    # The schema's one real claim is that a principle decomposes into behavior
    # you can observe. A record with no rows makes that claim and does not keep
    # it. How many rows past one is judgment, not a rule.
    def test_a_record_with_no_rows_is_rejected(self):
        self.assertCaught(record(rows=[]), "has no rows")

    # Definitions can ship before calibration. Only a company marked
    # unpublished gets that pass. Amazon still fails above.
    def test_unpublished_calibration_may_have_no_rows(self):
        rec = record(company="generic", rows=[])
        rec["id"] = 8001
        self.assertClean(rec)

    def test_unpublished_calibration_may_not_invent_rows(self):
        rec = record(company="generic")
        rec["id"] = 8001
        self.assertCaught(rec, "calibration is unpublished, so rows must be empty")

    def test_a_string_preamble_is_projected(self):
        errs = []
        index = expected_index({cid: [] for cid in COMPANY_META}, {}, errs)
        self.assertEqual([], errs)
        generic = next(c for c in index["companies"] if c["id"] == "generic")
        self.assertTrue(generic["preamble"].startswith("**Everyone is a leader.**"))
        amazon = next(c for c in index["companies"] if c["id"] == "amazon")
        self.assertNotIn("preamble", amazon)

    def test_a_non_string_preamble_is_rejected_and_not_projected(self):
        saved = COMPANY_META["generic"].get("preamble")
        COMPANY_META["generic"]["preamble"] = ["not", "a", "paragraph"]
        try:
            errs = []
            index = expected_index({cid: [] for cid in COMPANY_META}, {}, errs)
            self.assertTrue(
                any("preamble must be a non-empty string" in e for e in errs),
                errs)
            generic = next(c for c in index["companies"] if c["id"] == "generic")
            self.assertNotIn("preamble", generic)
        finally:
            COMPANY_META["generic"]["preamble"] = saved

    def test_one_row_is_enough(self):
        self.assertClean(record(rows=[row(0)]))

    def test_many_rows_are_fine(self):
        self.assertClean(record(rows=[row(i) for i in range(20)]))

    def test_an_authored_row_may_not_run_long(self):
        rows = [row(i) for i in range(5)]
        rows[0]["justRight"] = "One. Two. Three. Four."
        self.assertCaught(record(rows=rows), "expected one to three")

    # Terminal punctuation inside a closing quote still ends a sentence. This
    # regression cost a rescan of the whole corpus.
    def test_a_sentence_break_after_a_closing_quote_counts(self):
        rows = [row(i) for i in range(5)]
        rows[0]["under"] = 'Is not "always." Seeks input. Then decides. And moves.'
        self.assertCaught(record(rows=rows), "expected one to three")

    # A quotation is the company's writing. The sentence rule is ours.
    def test_a_quoted_row_may_run_long(self):
        rows = [row(i, words="authored") for i in range(5)]
        rows[0]["words"] = "quoted"
        rows[0]["justRight"] = "One. Two. Three. Four. Five. Six. Seven. Eight."
        self.assertClean(record(rows=rows))

    def test_words_is_all_or_nothing_within_a_record(self):
        rows = [row(i) for i in range(5)]
        rows[0]["words"] = "quoted"
        self.assertCaught(record(rows=rows), "mark all of them or none")

    def test_words_must_be_a_known_value(self):
        self.assertCaught(record(rows=[row(i, words="borrowed") for i in range(5)]),
                          "expected one of")

    def test_generated_is_a_known_value(self):
        self.assertClean(record(rows=[row(i, words="generated") for i in range(5)]))

    # The em dash check is about what the file may contain, so it runs even on
    # a quotation, exactly as it does on `definition`.
    def test_an_em_dash_is_rejected_inside_a_quoted_row(self):
        rows = [row(i, words="authored") for i in range(5)]
        rows[0]["words"] = "quoted"
        rows[0]["over"] = "Far too much — always."
        self.assertCaught(record(rows=rows), "em dash")

    def test_a_facet_must_carry_rows(self):
        rec = record(terms=[{"id": "a-slice", "label": "a slice", "kind": "facet"}])
        self.assertCaught(rec, "carries no rows")

    def test_a_facet_may_not_point_at_a_row_that_does_not_exist(self):
        rec = record(terms=[{"id": "a-slice", "label": "a slice", "kind": "facet",
                             "rows": ["row-99"]}])
        self.assertCaught(rec, "unknown row")

    def test_a_term_id_must_be_the_slug_of_its_label(self):
        rec = record(terms=[{"id": "wrong", "label": "a slice", "kind": "equivalent"}])
        self.assertCaught(rec, "is not the slug of label")

    def test_duplicate_row_ids(self):
        rows = [row(i) for i in range(5)]
        rows[1]["id"] = rows[0]["id"]
        self.assertCaught(record(rows=rows), "duplicate row id")

    def test_a_row_may_not_be_missing_its_calibration(self):
        rows = [row(i) for i in range(5)]
        del rows[0]["over"]
        self.assertCaught(record(rows=rows), "missing 'over'")


class CompanyChecksTest(unittest.TestCase):
    """Checks that span a company's directory rather than one record.

    A malformed record has already been reported by validate_record. The
    company-level pass must still report its own rule readably instead of
    dying on the malformed value, or the contributor sees a traceback where
    the queued errors should have been.
    """

    def check(self, items, company="amazon"):
        errs = []
        validate_company(company, items, errs)
        return errs

    def test_a_complete_sequence_passes(self):
        items = [("a.json", record(sort=1)), ("b.json", record(sort=2))]
        self.assertEqual([], self.check(items))

    def test_a_gap_in_the_sorts_is_rejected(self):
        items = [("a.json", record(sort=1)), ("b.json", record(sort=3))]
        errs = self.check(items)
        self.assertTrue(any("sort must be one through 2" in e for e in errs),
                        errs)

    def test_a_missing_sort_is_an_error_not_a_traceback(self):
        rec = record()
        del rec["sort"]
        items = [("a.json", record(sort=1)), ("b.json", rec)]
        errs = self.check(items)
        self.assertTrue(any("sort must be one through" in e for e in errs),
                        errs)

    def test_a_non_numeric_sort_is_an_error_not_a_traceback(self):
        items = [("a.json", record(sort=1)), ("b.json", record(sort="2"))]
        errs = self.check(items)
        self.assertTrue(any("sort must be one through" in e for e in errs),
                        errs)

    def test_a_term_id_reused_across_records_is_rejected(self):
        terms = [{"id": "a-slice", "label": "a slice", "kind": "equivalent"}]
        items = [("a.json", record(sort=1, terms=copy.deepcopy(terms))),
                 ("b.json", record(sort=2, terms=copy.deepcopy(terms)))]
        errs = self.check(items)
        self.assertTrue(any("used by both" in e for e in errs), errs)


class ExpectedIndexTest(unittest.TestCase):
    """The stale-index comparison must survive a malformed record.

    validate_record has already queued the schema error for it; the index
    builder skipping the record keeps the run alive so those errors print.
    """

    def build(self, items):
        by_company = {cid: [] for cid in COMPANY_META}
        by_company["amazon"] = items
        return expected_index(by_company, {})

    def amazon(self, idx):
        return next(c for c in idx["companies"] if c["id"] == "amazon")

    def test_a_good_record_lands_in_the_index(self):
        idx = self.build([("a-principle.json", record())])
        self.assertEqual(["a-principle"],
                         [p["slug"] for p in self.amazon(idx)["principles"]])

    def test_a_record_missing_name_is_skipped_not_a_traceback(self):
        rec = record()
        del rec["name"]
        idx = self.build([("a-principle.json", rec)])
        self.assertEqual([], self.amazon(idx)["principles"])

    def test_a_record_missing_sort_is_skipped_not_a_traceback(self):
        rec = record()
        del rec["sort"]
        idx = self.build([("a-principle.json", rec)])
        self.assertEqual([], self.amazon(idx)["principles"])

    def test_a_non_numeric_sort_is_skipped_not_a_traceback(self):
        idx = self.build([("a-principle.json", record(sort="1")),
                          ("b-principle.json", record(sort=2, slug="b-principle",
                                                      name="B Principle", id=1002))])
        self.assertEqual(["b-principle"],
                         [p["slug"] for p in self.amazon(idx)["principles"]])

    def test_the_index_is_version_5(self):
        # Version 4 resolved {principle, id} refs into the display table.
        # Version 5 displays only inline generated rows. A silent reuse of 4
        # would leave consumers with no signal to stop showing human rows.
        idx = self.build([("a-principle.json", record())])
        self.assertEqual(5, idx["version"])


def facet(**kw):
    f = {
        "id": "a-facet",
        "label": "a facet",
        "principles": [1001],
        "rows": [{"principle": 1001, "id": "row-0"}],
    }
    f.update(kw)
    return f


class FacetMapTest(unittest.TestCase):
    """facets.json rows must come from principles the facet itself lists.

    A row from an unlisted principle renders on every member of the facet
    while its own principle never gets the facet in the index.
    """

    ROWS = {1001: {"row-0"}, 2001: {"row-x"}}

    def check(self, *facets):
        errs = []
        validate_facets({"version": 1, "facets": list(facets)}, self.ROWS, errs)
        return errs

    def test_a_good_facet_passes(self):
        self.assertEqual([], self.check(facet()))

    def test_a_row_from_an_unlisted_principle_is_rejected(self):
        f = facet(rows=[{"principle": 1001, "id": "row-0"},
                        {"principle": 2001, "id": "row-x"}])
        errs = self.check(f)
        self.assertTrue(
            any("not in this facet's principles" in e for e in errs), errs)

    def test_listing_the_principle_makes_the_same_row_legal(self):
        f = facet(principles=[1001, 2001],
                  rows=[{"principle": 1001, "id": "row-0"},
                        {"principle": 2001, "id": "row-x"}])
        self.assertEqual([], self.check(f))

    def test_two_principles_may_share_a_row_id(self):
        # Row ids are unique within a principle, not across the facet.
        # Coupang 3007 mirrors Amazon 1013's row ids on purpose.
        rows_by_principle = {1001: {"row-0"}, 2001: {"row-0"}}
        f = facet(principles=[1001, 2001],
                  rows=[{"principle": 1001, "id": "row-0"},
                        {"principle": 2001, "id": "row-0"}])
        errs = []
        validate_facets({"version": 1, "facets": [f]}, rows_by_principle, errs)
        self.assertEqual([], errs)

    def test_the_same_ref_twice_is_rejected(self):
        f = facet(rows=[{"principle": 1001, "id": "row-0"},
                        {"principle": 1001, "id": "row-0"}])
        errs = self.check(f)
        self.assertTrue(any("duplicate row ref" in e for e in errs), errs)

    def test_duplicate_generated_row_ids_are_rejected(self):
        inline = {
            "id": "a-new-situation",
            "situation": "A new situation",
            "under": "Does not own it.",
            "justRight": "Owns it and finishes it.",
            "over": "Takes over everyone else's work.",
            "words": "generated",
        }
        f = facet(rows=[{"principle": 1001, "id": "row-0"},
                        dict(inline), dict(inline)])
        errs = self.check(f)
        self.assertTrue(any("duplicate row id" in e for e in errs), errs)

    def test_a_generated_row_may_not_reuse_a_ref_id(self):
        # The generator reserves human ref ids; the check is the contract.
        inline = {
            "id": "row-0",
            "situation": "A shadowing situation",
            "under": "Does not own it.",
            "justRight": "Owns it and finishes it.",
            "over": "Takes over everyone else's work.",
            "words": "generated",
        }
        f = facet(rows=[{"principle": 1001, "id": "row-0"}, dict(inline)])
        errs = self.check(f)
        self.assertTrue(any("reuses a source ref id" in e for e in errs), errs)
        # Order must not matter: a ref after the inline row is the same clash.
        f = facet(rows=[dict(inline), {"principle": 1001, "id": "row-0"}])
        errs = self.check(f)
        self.assertTrue(any("reuses a generated row id" in e for e in errs),
                        errs)

    def test_an_inline_generated_row_passes(self):
        f = facet(rows=[
            {"principle": 1001, "id": "row-0"},
            {
                "id": "a-new-situation",
                "situation": "A new situation",
                "under": "Does not own it.",
                "justRight": "Owns it and finishes it.",
                "over": "Takes over everyone else's work.",
                "words": "generated",
            },
        ])
        self.assertEqual([], self.check(f))

    def test_a_generated_only_facet_is_rejected(self):
        # Generated rows are the app table. Source refs are what the
        # generator reads. A facet with only generated rows has lost its
        # source, so it cannot be regenerated.
        f = facet(rows=[{
            "id": "a-new-situation",
            "situation": "A new situation",
            "under": "Does not own it.",
            "justRight": "Owns it and finishes it.",
            "over": "Takes over everyone else's work.",
            "words": "generated",
        }])
        errs = self.check(f)
        self.assertTrue(any("at least one source ref" in e for e in errs), errs)

    def test_a_generated_only_facet_passes_when_no_record_rows_exist(self):
        # Unpublished calibration keeps rows: []. There is no human row to
        # reference, so the generated table is the whole facet.
        f = facet(principles=[8015], rows=[{
            "id": "a-new-situation",
            "situation": "A new situation",
            "under": "Does not own it.",
            "justRight": "Owns it and finishes it.",
            "over": "Takes over everyone else's work.",
            "words": "generated",
        }])
        errs = []
        validate_facets({"version": 1, "facets": [f]}, {8015: set()}, errs)
        self.assertEqual([], errs)

    def test_coverage_rejects_a_principle_with_no_generated_rows(self):
        bare = facet()
        errs = []
        principle_to_facets = validate_facets(
            {"version": 1, "facets": [bare]}, self.ROWS, errs)
        self.assertEqual([], errs)
        validate_calibration_coverage(
            {"version": 1, "facets": [bare]},
            {1001: {"row-0"}, 1002: set()},
            principle_to_facets,
            {1001: "amazon/one (1001 One)", 1002: "amazon/two (1002 Two)"},
            errs)
        self.assertTrue(any("1002" in e and "no calibration table" in e for e in errs), errs)
        self.assertTrue(any("1001" in e and "no calibration table" in e for e in errs), errs)

    def test_an_inline_row_must_be_marked_generated(self):
        f = facet(rows=[{
            "id": "a-new-situation",
            "situation": "A new situation",
            "under": "Does not own it.",
            "justRight": "Owns it and finishes it.",
            "over": "Takes over everyone else's work.",
            "words": "authored",
        }])
        errs = self.check(f)
        self.assertTrue(any("words must be generated" in e for e in errs), errs)

    def test_an_inline_row_must_not_name_a_principle(self):
        f = facet(rows=[{
            "id": "a-new-situation",
            "principle": 1001,
            "situation": "A new situation",
            "under": "Does not own it.",
            "justRight": "Owns it and finishes it.",
            "over": "Takes over everyone else's work.",
            "words": "generated",
        }])
        errs = self.check(f)
        self.assertTrue(any("must not name a principle" in e for e in errs), errs)

    def test_an_inline_row_still_needs_one_to_three_sentences(self):
        f = facet(rows=[{
            "id": "a-new-situation",
            "situation": "A new situation",
            "under": "One. Two. Three. Four.",
            "justRight": "Owns it.",
            "over": "Takes over.",
            "words": "generated",
        }])
        errs = self.check(f)
        self.assertTrue(any("one to three" in e for e in errs), errs)


class TeachingValidatorTest(unittest.TestCase):
    """Teaching files have to point at principles that exist."""

    def bank(self):
        return {
            "amazon": [
                ("customer-obsession.json", {"id": 1001, "slug": "customer-obsession"}),
                ("ownership.json", {"id": 1002, "slug": "ownership"}),
            ]
        }

    def write(self, root, name, doc, company="amazon"):
        d = os.path.join(root, "teaching", company)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, name), "w", encoding="utf-8") as f:
            json.dump(doc, f)

    def check(self, root, bank=None):
        errs = []
        validate_teaching(bank if bank is not None else self.bank(), errs, root=root)
        return errs

    def good(self):
        return {
            "id": 1001,
            "slug": "customer-obsession",
            "why": ["One paragraph.", "Another paragraph.", "See {lp:ownership}."],
            "calibrationIntro": "How to use the rows.",
            "examples": [
                {"title": "One case", "body": "What happened."},
                {"title": "Another case", "body": "What happened next."},
            ],
            "looksLike": {
                "individual": "What an IC does.",
                "manager": "What a manager does.",
            },
            "deepen": ["One?", "Two?", "Three?", "Four?", "Five?", "Six?"],
            "related": [
                {"id": "ownership", "note": "They connect."},
                {"id": "customer-obsession", "note": "The set includes this one."},
            ],
            "blog": [{
                "title": "Do Your Job \u2013 Don't Use Placeholder Text",
                "url": "https://example.com/job",
                "note": "The published heading.",
            }],
        }

    def test_a_good_teaching_file_passes(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "customer-obsession.json", self.good())
            self.assertEqual([], self.check(root))

    def test_a_reading_only_teaching_file_passes(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "customer-obsession.json", {
                "id": 1001,
                "slug": "customer-obsession",
                "blog": self.reading(),
            })
            self.assertEqual([], self.check(root))

    def test_a_reading_only_file_still_needs_blog(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "customer-obsession.json", {
                "id": 1001,
                "slug": "customer-obsession",
            })
            errs = self.check(root)
            self.assertTrue(any("blog must be a non-empty list" in e for e in errs), errs)

    def test_a_partial_prose_file_is_not_reading_only(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "customer-obsession.json", {
                "id": 1001,
                "slug": "customer-obsession",
                "why": ["One paragraph.", "Another paragraph.", "A third."],
                "blog": self.reading(),
            })
            errs = self.check(root)
            self.assertTrue(any("calibrationIntro" in e for e in errs), errs)

    def test_live_coverage_requires_a_catalog(self):
        with tempfile.TemporaryDirectory() as root:
            errs = []
            require_teaching_coverage(self.bank(), os.path.join(root, "teaching"), errs)
            self.assertTrue(
                any("data/teaching/amazon/index.json: missing" in e for e in errs),
                errs)

    def test_live_coverage_requires_every_principle_file(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "index.json", {
                "principles": [],
                "blog": self.reading(),
            })
            self.write(root, "customer-obsession.json", {
                "id": 1001,
                "slug": "customer-obsession",
                "blog": self.reading(),
            })
            errs = []
            require_teaching_coverage(self.bank(), os.path.join(root, "teaching"), errs)
            self.assertTrue(
                any("data/teaching/amazon/ownership.json: missing" in e for e in errs),
                errs)
            self.assertFalse(
                any("customer-obsession.json: missing" in e for e in errs),
                errs)

    def test_live_coverage_runs_when_the_teaching_root_is_absent(self):
        with tempfile.TemporaryDirectory() as empty:
            old = validate.DATA
            validate.DATA = empty
            try:
                errs = []
                validate_teaching(self.bank(), errs)
            finally:
                validate.DATA = old
            self.assertTrue(any("data/teaching: missing" in e for e in errs), errs)
            self.assertTrue(
                any("data/teaching/amazon/index.json: missing" in e for e in errs),
                errs)

    def test_a_blog_essay_url_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = "https://blog.kindel.com/2018/05/27/ownership/"
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(
                any("https://kindel.com/essays/ownership/" in e for e in errs),
                errs)

    def test_a_blog_post_id_essay_url_is_rejected(self):
        catalog, err = essay_links.load_catalog()
        self.assertIsNone(err, err)
        pid = next(i for i, slug in catalog["by_id"].items() if slug == "ownership")
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = "https://blog.kindel.com/?p=%s" % pid
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(
                any("https://kindel.com/essays/ownership/" in e for e in errs),
                errs)

    def test_a_canonical_essay_url_passes(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = "https://kindel.com/essays/ownership/"
            self.write(root, "customer-obsession.json", doc)
            self.assertEqual([], self.check(root))

    def test_an_apex_essay_url_needs_the_trailing_slash(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = "https://kindel.com/essays/ownership"
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(
                any("https://kindel.com/essays/ownership/" in e for e in errs),
                errs)

    def test_an_unknown_apex_slug_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = "https://kindel.com/essays/owneship/"
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(
                any("not in scripts/essay_catalog.json" in e for e in errs),
                errs)

    def test_a_percent_encoded_essay_url_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = "https://kindel.com/%65ssays/ownership/"
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(
                any("https://kindel.com/essays/ownership/" in e for e in errs),
                errs)

    def test_a_document_relative_essay_url_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = "essays/ownership/"
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(
                any("https://kindel.com/essays/ownership/" in e for e in errs),
                errs)

    def test_a_root_relative_essay_url_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = "/essays/ownership/"
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(
                any("https://kindel.com/essays/ownership/" in e for e in errs),
                errs)

    def test_an_extra_essay_path_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = "https://kindel.com/essays/ownership/extra/"
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(
                any("https://kindel.com/essays/ownership/" in e for e in errs),
                errs)

    def test_a_stored_url_keeps_trailing_punctuation(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = "https://kindel.com/essays/ownership/."
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(any("ownership/." in e for e in errs), errs)
            self.assertTrue(
                any("https://kindel.com/essays/ownership/" in e for e in errs),
                errs)
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = "https://kindel.com/essays/ownership/)"
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(any("ownership/)" in e for e in errs), errs)

    def test_a_url_with_extra_text_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = "https://kindel.com/essays/ownership/ extra"
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(
                any("ownership/ extra" in e for e in errs), errs)
            self.assertTrue(
                any("https://kindel.com/essays/ownership/" in e for e in errs),
                errs)

    def test_an_encoded_blog_permalink_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = (
                "https://blog.kindel.com/%32%30%31%38/05/27/ownership/"
            )
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(
                any("https://kindel.com/essays/ownership/" in e for e in errs),
                errs)

    def test_a_dot_segment_essay_url_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = "https://kindel.com/foo/../essays/ownership/"
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(
                any("https://kindel.com/essays/ownership/" in e for e in errs),
                errs)

    def test_a_non_essay_blog_url_is_allowed(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = (
                "https://blog.kindel.com/2026/08/20/"
                "if-every-tool-invents-amazon/"
            )
            self.write(root, "customer-obsession.json", doc)
            self.assertEqual([], self.check(root))

    def test_the_interview_blog_url_is_an_essay(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["url"] = (
                "https://blog.kindel.com/2026/08/18/"
                "interviews-are-better-with-behavioral-questions/"
            )
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(
                any(
                    "https://kindel.com/essays/"
                    "interviews-are-better-with-behavioral-questions/" in e
                    for e in errs),
                errs)

    def test_an_en_dash_in_a_published_title_is_allowed(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["title"] = "Do Your Job \u2013 Don't Use Placeholder Text"
            self.write(root, "customer-obsession.json", doc)
            self.assertEqual([], self.check(root))

    def test_slug_must_be_a_principle(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["slug"] = "not-a-principle"
            self.write(root, "not-a-principle.json", doc)
            errs = self.check(root)
            self.assertTrue(any("is not a principle of amazon" in e for e in errs), errs)

    def test_slug_must_match_the_filename(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "ownership.json", self.good())
            errs = self.check(root)
            self.assertTrue(any("does not match the filename" in e for e in errs), errs)

    def test_id_must_match_the_record(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["id"] = 9999
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(any("does not match the principle record" in e for e in errs), errs)

    def test_related_id_must_exist(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["related"] = [{"id": "nope", "note": "Missing."}]
            doc["why"] = ["No token here."]
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(any("related id 'nope' does not exist" in e for e in errs), errs)

    def test_token_must_resolve(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["why"] = ["See {lp:nope}."]
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(any("{lp:nope} does not resolve" in e for e in errs), errs)

    def test_token_must_be_listed_in_related(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["related"] = []
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(any("{lp:ownership} is missing from related" in e for e in errs), errs)

    def bank_with_deliver_results(self):
        bank = self.bank()
        bank["amazon"].append(
            ("deliver-results.json", {"id": 1003, "slug": "deliver-results"}))
        return bank

    def test_a_token_in_a_related_note_must_be_listed_in_related(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["related"][0]["note"] = "See {lp:deliver-results}."
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root, self.bank_with_deliver_results())
            self.assertTrue(
                any("{lp:deliver-results} is missing from related" in e for e in errs),
                errs)

    def test_a_listed_token_in_a_related_note_passes(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["related"][0]["note"] = "See {lp:ownership}."
            self.write(root, "customer-obsession.json", doc)
            self.assertEqual([], self.check(root))

    def test_a_token_in_a_reading_note_must_be_listed_in_related(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"][0]["note"] = "See {lp:deliver-results}."
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root, self.bank_with_deliver_results())
            self.assertTrue(
                any("{lp:deliver-results} is missing from related" in e for e in errs),
                errs)

    def test_an_em_dash_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["why"] = ["A clause \u2014 and another."]
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(any("em dash" in e for e in errs), errs)

    def test_a_triple_hyphen_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["why"] = ["A clause --- and another."]
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(any("---" in e for e in errs), errs)

    def test_catalog_slug_must_exist(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "index.json", {
                "principles": [{"slug": "nope", "id": 1}],
                "howTo": ["Cross-refs look like {lp:ownership}."],
            })
            errs = self.check(root)
            self.assertTrue(any("catalog slug 'nope' does not exist" in e for e in errs), errs)

    def test_catalog_id_must_match(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "index.json", {
                "principles": [{"slug": "customer-obsession", "id": 1}],
            })
            errs = self.check(root)
            self.assertTrue(any("catalog id for customer-obsession" in e for e in errs), errs)

    def test_catalog_token_must_resolve(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "index.json", {
                "principles": [{"slug": "customer-obsession", "id": 1001}],
                "howTo": ["See {lp:nope}."],
            })
            errs = self.check(root)
            self.assertTrue(any("{lp:nope} does not resolve" in e for e in errs), errs)

    def reading(self):
        return [{
            "title": "A source",
            "url": "https://example.com/source",
            "note": "Why it belongs.",
        }]

    def test_a_catalog_may_list_no_principles(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "index.json", {
                "principles": [],
                "blog": self.reading(),
            })
            self.assertEqual([], self.check(root))

    def test_a_teaching_file_must_be_listed_in_the_catalog(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "index.json", {
                "principles": [],
                "blog": self.reading(),
            })
            self.write(root, "customer-obsession.json", self.good())
            errs = self.check(root)
            self.assertTrue(
                any("not listed in the catalog" in e for e in errs),
                errs)

    def test_a_catalog_file_must_exist(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "index.json", {
                "principles": [{
                    "slug": "customer-obsession",
                    "id": 1001,
                    "file": "customer-obsession.json",
                }],
                "blog": self.reading(),
            })
            errs = self.check(root)
            self.assertTrue(
                any("catalog file customer-obsession.json does not exist" in e for e in errs),
                errs)
            self.write(root, "customer-obsession.json", self.good())
            self.assertEqual([], self.check(root))

    def test_a_catalog_slug_is_listed_once(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "customer-obsession.json", self.good())
            entry = {
                "slug": "customer-obsession",
                "id": 1001,
                "file": "customer-obsession.json",
            }
            self.write(root, "index.json", {
                "principles": [entry, dict(entry)],
                "blog": self.reading(),
            })
            errs = self.check(root)
            self.assertTrue(
                any("listed more than once" in e for e in errs),
                errs)

    def test_a_catalog_cannot_list_the_catalog_file(self):
        with tempfile.TemporaryDirectory() as root:
            bank = {
                "amazon": [
                    ("customer-obsession.json",
                     {"id": 1001, "slug": "customer-obsession"}),
                    ("index.json", {"id": 1099, "slug": "index"}),
                ]
            }
            self.write(root, "index.json", {
                "principles": [{
                    "slug": "index",
                    "id": 1099,
                    "file": "index.json",
                }],
                "blog": self.reading(),
            })
            errs = self.check(root, bank=bank)
            self.assertTrue(
                any("index is reserved for the catalog" in e for e in errs),
                errs)

    def test_a_catalog_file_must_match_the_slug(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "index.json", {
                "principles": [{
                    "slug": "customer-obsession",
                    "id": 1001,
                    "file": "other.json",
                }],
                "blog": self.reading(),
            })
            errs = self.check(root)
            self.assertTrue(
                any("catalog file for customer-obsession must be customer-obsession.json" in e
                    for e in errs),
                errs)

    def test_unknown_company_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "x.json", {"slug": "x"}, company="nope")
            errs = self.check(root)
            self.assertTrue(any("unknown company" in e for e in errs), errs)

    def test_why_must_be_three_to_six_paragraphs(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["why"] = ["Only one."]
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(any("why must be 3 to 6" in e for e in errs), errs)

    def test_deepen_questions_must_end_with_a_question_mark(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["deepen"] = ["One?", "Two?", "Three?", "Four?", "Five?", "Not a question."]
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(any("end with ?" in e for e in errs), errs)

    def test_blog_must_have_title_url_and_note(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["blog"] = [{"title": "A title", "url": "https://example.com"}]
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(any("blog[0].note" in e for e in errs), errs)

    def test_an_en_dash_in_prose_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.good()
            doc["why"] = [
                "One paragraph.",
                "Another paragraph.",
                "A clause \u2013 and another. See {lp:ownership}.",
            ]
            self.write(root, "customer-obsession.json", doc)
            errs = self.check(root)
            self.assertTrue(any("en dash" in e for e in errs), errs)

    def test_a_json_array_is_rejected_without_crashing(self):
        with tempfile.TemporaryDirectory() as root:
            d = os.path.join(root, "teaching", "amazon")
            os.makedirs(d)
            with open(os.path.join(d, "customer-obsession.json"), "w", encoding="utf-8") as f:
                f.write("[1, 2, 3]")
            errs = self.check(root)
            self.assertTrue(any("must be a JSON object" in e for e in errs), errs)

    def test_null_is_rejected_without_crashing(self):
        with tempfile.TemporaryDirectory() as root:
            self.write(root, "customer-obsession.json", None)
            errs = self.check(root)
            self.assertTrue(any("must be a JSON object" in e for e in errs), errs)


class DerivationMapTest(unittest.TestCase):
    """A reuse map names its companies and allowlists copied teaching."""

    def bank(self):
        return {
            "acme": [("one.json", {"id": 11, "slug": "one", "name": "One"})],
            "other": [("one.json", {"id": 21, "slug": "one", "name": "Other One"})],
        }

    def facets(self):
        return {11: ["shared"], 21: ["shared"]}

    def teach(self, pid, slug="one", why="Same prose."):
        return {
            "id": pid,
            "slug": slug,
            "why": [why],
            "blog": [{
                "title": "A source",
                "url": "https://example.com/a",
                "note": "The note.",
            }],
        }

    def index(self, pid, slug="one"):
        return {
            "source": "The manual.",
            "blog": [{
                "title": "A source",
                "url": "https://example.com/a",
                "note": "The note.",
            }],
            "principles": [{"id": pid, "slug": slug, "file": slug + ".json"}],
        }

    def mapping(self, **kw):
        pair = {
            "sourceId": 11,
            "sourceSlug": "one",
            "sourceName": "One",
            "targetIds": [21],
            "facets": ["shared"],
            "rowFlags": [],
            "note": "Same behavior.",
        }
        pair.update(kw.pop("pair", {}))
        doc = {
            "version": 1,
            "source": "acme",
            "target": "other",
            "leftOut": [{"name": "Not Reused", "reason": "No counterpart."}],
            "edits": [],
            "pairs": [pair],
        }
        doc.update(kw)
        return doc

    def plant(self, root, doc=None, source_why="Same prose.", target_why="Same prose.",
              source_slug="one", target_slug="one", skip_source=False):
        doc = self.mapping() if doc is None else doc
        maps = os.path.join(root, "maps")
        os.makedirs(maps)
        with open(os.path.join(maps, "acme-other.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f)
        for company, pid, slug, why in (
                ("acme", 11, source_slug, source_why),
                ("other", 21, target_slug, target_why)):
            d = os.path.join(root, "teaching", company)
            os.makedirs(d)
            with open(os.path.join(d, "index.json"), "w", encoding="utf-8") as f:
                json.dump(self.index(pid, slug), f)
            if company == "acme" and skip_source:
                continue
            with open(os.path.join(d, slug + ".json"), "w", encoding="utf-8") as f:
                json.dump(self.teach(pid, slug, why), f)

    def check(self, root, bank=None, facets=None):
        errs = []
        validate_derivation_maps(
            self.bank() if bank is None else bank,
            self.facets() if facets is None else facets,
            errs, root=root)
        return errs

    def test_a_reused_pair_passes(self):
        with tempfile.TemporaryDirectory() as root:
            self.plant(root)
            self.assertEqual([], self.check(root))

    def test_a_pair_must_be_an_object(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.mapping()
            doc["pairs"] = ["not-an-object"]
            self.plant(root, doc=doc)
            errs = self.check(root)
            self.assertTrue(any("must be an object" in e for e in errs), errs)

    def test_facets_must_match_the_facet_map(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.mapping(pair={"facets": ["nope"]})
            self.plant(root, doc=doc)
            errs = self.check(root)
            self.assertTrue(any("do not match the facet map" in e for e in errs), errs)

    def test_facets_must_match_the_target(self):
        with tempfile.TemporaryDirectory() as root:
            self.plant(root)
            errs = self.check(root, facets={11: ["shared"], 21: ["other"]})
            self.assertTrue(any("not the target's facets" in e for e in errs), errs)

    def test_missing_reused_teaching_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            self.plant(root, skip_source=True)
            errs = self.check(root)
            self.assertTrue(any("missing reused teaching" in e for e in errs), errs)

    def test_source_copy_drift_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            self.plant(root, source_why="Changed without an allowlist entry.")
            errs = self.check(root)
            self.assertTrue(any("reused teaching differs" in e for e in errs), errs)

    def test_appended_further_reading_on_the_source_passes(self):
        extra = {
            "title": "Extra",
            "url": "https://example.com/extra",
            "note": "Source-only reading.",
        }
        with tempfile.TemporaryDirectory() as root:
            self.plant(root)
            for slug in ("index", "one"):
                path = os.path.join(root, "teaching", "acme", slug + ".json")
                with open(path, encoding="utf-8") as f:
                    doc = json.load(f)
                doc["blog"].append(extra)
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(doc, f)
            self.assertEqual([], self.check(root))

    def test_an_empty_target_reading_list_is_not_a_copied_prefix(self):
        with tempfile.TemporaryDirectory() as root:
            self.plant(root)
            path = os.path.join(root, "teaching", "other", "one.json")
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
            doc["blog"] = []
            with open(path, "w", encoding="utf-8") as f:
                json.dump(doc, f)
            errs = self.check(root)
            self.assertTrue(any("reused teaching differs" in e for e in errs), errs)

    def test_a_missing_copied_reading_item_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            self.plant(root)
            path = os.path.join(root, "teaching", "acme", "one.json")
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
            doc["blog"] = [{
                "title": "Not the copied source",
                "url": "https://example.com/other",
                "note": "Replaced the copied list.",
            }]
            with open(path, "w", encoding="utf-8") as f:
                json.dump(doc, f)
            errs = self.check(root)
            self.assertTrue(any("reused teaching differs" in e for e in errs), errs)

    def test_an_allowlisted_sentence_edit_passes(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.mapping(edits=[["Old sentence.", "New sentence."]])
            self.plant(root, doc=doc, source_why="New sentence.", target_why="Old sentence.")
            self.assertEqual([], self.check(root))

    def test_an_unused_allowlisted_edit_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.mapping(edits=[["Not in the target.", "Not in the source."]])
            self.plant(root, doc=doc)
            errs = self.check(root)
            self.assertTrue(any("not in the target teaching" in e for e in errs), errs)

    def test_a_slug_rename_needs_no_edit(self):
        with tempfile.TemporaryDirectory() as root:
            bank = {
                "acme": [("short-name.json", {"id": 11, "slug": "short-name", "name": "One"})],
                "other": [("long-name.json", {"id": 21, "slug": "long-name", "name": "Other One"})],
            }
            doc = self.mapping(pair={"sourceSlug": "short-name"})
            # Plant writes acme-other.json and teaching from the slugs below.
            self.plant(root, doc=doc, source_slug="short-name", target_slug="long-name",
                       source_why="See {lp:short-name}.", target_why="See {lp:long-name}.")
            self.assertEqual([], self.check(root, bank=bank))

    def test_a_pair_with_no_target_needs_a_public_counterpart(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.mapping(pair={"targetIds": []})
            self.plant(root, doc=doc, skip_source=True)
            errs = self.check(root)
            self.assertTrue(any("publicCounterpart" in e for e in errs), errs)

    def test_duplicate_source_id_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            doc = self.mapping()
            doc["pairs"] = [doc["pairs"][0], dict(doc["pairs"][0])]
            self.plant(root, doc=doc)
            errs = self.check(root)
            self.assertTrue(any("duplicate sourceId" in e for e in errs), errs)

    def test_version_must_be_1(self):
        with tempfile.TemporaryDirectory() as root:
            self.plant(root, doc=self.mapping(version=2))
            errs = self.check(root)
            self.assertTrue(any("version must be 1" in e for e in errs), errs)

    def test_a_target_id_must_be_in_the_corpus(self):
        with tempfile.TemporaryDirectory() as root:
            self.plant(root, doc=self.mapping(pair={"targetIds": [999]}))
            errs = self.check(root)
            self.assertTrue(any("not in this corpus" in e for e in errs), errs)

    def test_the_corpus_map_matches_its_teaching(self):
        load_errs = []
        by_company = load_records(load_errs)
        facets = load_facets(load_errs)
        rows = {}
        for items in by_company.values():
            for _, rec in items:
                rows[rec["id"]] = {r["id"] for r in rec["rows"]}
        principle_to_facets = validate_facets(facets, rows, load_errs)
        self.assertEqual([], load_errs)
        errs = []
        validate_derivation_maps(by_company, principle_to_facets, errs)
        self.assertEqual([], errs)

    def test_success_and_scale_is_left_out(self):
        path = os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "data", "maps", "generic-amazon.json")
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        names = [item["name"] for item in doc["leftOut"]]
        self.assertIn("Success and Scale Bring Broad Responsibility", names)


if __name__ == "__main__":
    unittest.main()
