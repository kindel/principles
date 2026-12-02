#!/usr/bin/env python3
"""The catalog of companies, in manifest order.

A record knows its own company id. This adds the public name, the title of
the set, and where the definitions are transcribed from. `source` is a URL when
the company publishes the set itself, the name of the first-party document
when it does not, and the issue URL when this repository authored the set.
See Sourcing in SCHEMA.md. It lives here so build_index.py and validate.py
cannot disagree about it.

`block` is the company's reserved range of principle ids, a thousand numbers
starting at the block. A principle id is globally unique, so an app that looks
one up by id alone cannot land on another company's record, which is a bug
every consumer of this repository has shipped at least once. The block makes
the company readable off the number, and claiming the next free block is the
whole of adding a company. Numbers are never reused and never renumbered: a
principle keeps the id it was given even if it is renamed or resorted.
"""

import collections

COMPANY_META = collections.OrderedDict([
    # First company is the default set. The id stays `generic` if the
    # display name changes. `name` is the only display name.
    ("generic", {
        "block": 8000,
        "name": "Universal Leadership Principles",
        "set": "Leadership Principles",
        "source": "https://github.com/kindel/principles/issues/71",
        "preamble": (
            "**Everyone is a leader.** These principles apply to every person, "
            "not just people managers. They guide judgment rather than replace it. "
            "They remain open to revision: *unless you know better.*"
        ),
        # Definitions only. Calibration is not written. Empty rows are allowed
        # for this company and nowhere else. Do not invent rows to clear this.
        "calibration": "unpublished",
    }),
    ("amazon", {
        "block": 1000,
        "name": "Amazon",
        "set": "Leadership Principles",
        "source": "https://www.amazon.jobs/content/en/our-workplace/leadership-principles",
    }),
    ("arm", {
        "block": 2000,
        "name": "Arm",
        "set": "10x Mindset",
        "source": "https://careers.arm.com/life-at-arm",
    }),
    ("coupang", {
        "block": 3000,
        "name": "Coupang",
        "set": "Leadership Principles",
        "source": "https://www.coupang.jobs/en/coupang-leadership-principles/",
    }),
    ("delivery-hero", {
        "block": 4000,
        "name": "Delivery Hero",
        "set": "Leadership Principles",
        "source": "https://careers.deliveryhero.com/delivery-hero/2025-4/launching-our-leadership-principles",
    }),
    ("gitlab", {
        "block": 5000,
        "name": "GitLab",
        "set": "CREDIT Values",
        "source": "https://handbook.gitlab.com/handbook/values/",
    }),
    ("dawn", {
        "block": 6000,
        "name": "Dawn Aerospace",
        "set": "Company Tenets",
        # Not on dawnaerospace.com. Dawn's internal wiki, exported to
        # "Dawn Aerospace Company Tenets.docx" and published here with Dawn's
        # permission. See Sourcing in SCHEMA.md.
        "source": "Dawn Aerospace Company Tenets, Dawn's internal wiki, published with Dawn's permission",
    }),
    ("toyota", {
        "block": 7000,
        "name": "Toyota",
        "set": "The Toyota Way",
        # Toyota Way 2001: five keywords under two pillars. Definitions from
        # TMC Annual Report 2018, p. 29, the first-party text that states
        # each keyword. The named historical page is
        # toyota-global.com/.../philosophy/toyotaway2001.html. Toyota Way
        # 2020 is a later set and is not this one.
        "source": "https://www.toyota-global.com/pages/contents/investors/ir_library/annual/pdf/2018/ar18_3_en.pdf",
    }),
    ("blue-origin", {
        "block": 9000,
        "name": "Blue Origin",
        "set": "Leadership Principles",
        "source": "https://www.blueorigin.com/careers/work-culture",
        "preamble": (
            "Blue Origin's 14 Leadership Principles exemplify the company's "
            "culture and unyielding dedication to mission success."
        ),
    }),
    ("usmc", {
        "block": 10000,
        "name": "U.S. Marine Corps",
        "set": "Leadership Principles",
        # Official TECOM / The Basic School handout. MCU's Marine Leader
        # Development page lists the same lesson as RP0103. Definitions are
        # leading excerpts of that handout. The 14 leadership traits are
        # character, not a second principle set; see the preamble.
        "source": "https://www.trngcmd.marines.mil/Portals/207/Site%20Images/TBS/B1X0099XQ%20Officership%20Foundations.pdf",
        "preamble": (
            "Being of good character is not enough to lead. Marine leaders "
            "are guided by 11 leadership principles. The 14 leadership "
            "traits, remembered as JJ DID TIE BUCKLE, are the character "
            "those principles rest on. They are further reading, not a "
            "second set of principles."
        ),
    }),
    ("medtronic", {
        "block": 11000,
        "name": "Medtronic",
        "set": "The Medtronic Mindset",
        # The culture page names the five norms and has no definitions:
        # https://www.medtronic.com/en-us/our-company/careers/culture.html
        # Definitions are transcribed from The Medtronic Mindset in the
        # Internships and Rotation Program brochure (FY23). The culture page
        # stays in Further reading.
        # Two published sentences use an em dash. The definitions keep the
        # full wording, with those dashes folded to ASCII hyphens.
        "source": "https://www.medtronic.com/content/dam/medtronic-wide/public/united-states/employee-support-services/careers/mdt-internships-rotations-overview-brochure-fy23.pdf",
        "calibration": "unpublished",
    }),
])
