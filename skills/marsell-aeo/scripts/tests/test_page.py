"""What a crawler that runs no scripts reads on a page, and what a sitemap says."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from marsell_aeo import page, sitecheck  # noqa: E402


class Pages(unittest.TestCase):
    def test_a_script_shell_is_told_from_a_written_page(self) -> None:
        shell = page.read('<html><head><title>App</title></head><body><div id="root"></div><script>boot()</script></body></html>')
        self.assertTrue(page.is_script_shell(shell))
        written = page.read("<html><body><h1>Pricing</h1><p>Solo is $49 a month. " + "Clear details. " * 80 + "</p></body></html>")
        self.assertFalse(page.is_script_shell(written))
        self.assertTrue(written.has_price())
        self.assertEqual(written.headings["h1"], ["Pricing"])

    def test_a_short_real_page_is_not_a_shell(self) -> None:
        short = page.read("<html><body><h1>Contact</h1><p>Write to us at the address below.</p></body></html>")
        self.assertFalse(page.is_script_shell(short), "few words, but no empty app root")

    def test_scripts_and_styles_are_not_words_and_noscript_is(self) -> None:
        html = "<body><script>var a = 'one two three four five';</script><style>.a{color:red}</style><noscript>Read this without scripts</noscript></body>"
        self.assertEqual(page.read(html).words, 4)

    def test_noindex_in_meta_and_header(self) -> None:
        self.assertTrue(page.read('<meta name="robots" content="noindex, follow">').noindex())
        self.assertTrue(page.read('<meta name="googlebot" content="NOINDEX">').noindex())
        self.assertTrue(page.read("<p>x</p>").noindex("noindex"))
        self.assertTrue(page.read("<p>x</p>").noindex("googlebot: noindex, nofollow"))
        self.assertFalse(page.read("<p>x</p>").noindex("otherbot: noindex"), "a directive for another crawler")
        self.assertFalse(page.read("<p>x</p>").noindex("otherbot: noindex\nmax-snippet: 50"))
        self.assertFalse(page.read('<meta name="robots" content="index, follow">').noindex())

    def test_nosnippet_and_max_snippet_zero(self) -> None:
        self.assertTrue(page.read('<meta name="robots" content="nosnippet">').nosnippet())
        self.assertTrue(page.read('<meta name="robots" content="max-snippet:0">').nosnippet())
        self.assertTrue(page.read("<p>x</p>").nosnippet("max-snippet: 0"))
        self.assertFalse(page.read('<meta name="robots" content="max-snippet:-1, max-image-preview:large">').nosnippet())

    def test_json_ld_is_flattened_and_a_broken_block_is_reported(self) -> None:
        html = (
            '<script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"Organization","name":"Acme","sameAs":["https://x.com/acme"]},'
            '{"@type":["Product","Thing"],"offers":{"@type":"Offer","price":"49"}}]}</script>'
            '<script type="application/ld+json">{"@type": "FAQPage", </script>'
        )
        nodes, errors = page.read(html).jsonld()
        kinds = sorted({kind for node in nodes for kind in page.types_of(node)})
        self.assertEqual(kinds, ["Offer", "Organization", "Product", "Thing"])
        self.assertEqual(len(errors), 1)
        self.assertEqual(page.find_nodes(nodes, ("organization",))[0]["name"], "Acme")

    def test_canonical_title_description_and_links(self) -> None:
        read = page.read(
            '<html lang="en"><head><title> Acme  Tools </title><meta name="description" content="Tools for teams.">'
            '<link rel="canonical" href="https://acme.test/"><meta property="og:site_name" content="Acme"></head>'
            '<body><a href="/pricing">Pricing</a><h2>How much does it cost?</h2><h2>Our story</h2></body></html>'
        )
        self.assertEqual(read.title, "Acme Tools")
        self.assertEqual(read.meta["description"], "Tools for teams.")
        self.assertEqual(read.canonical, "https://acme.test/")
        self.assertEqual(read.lang, "en")
        self.assertIn(("/pricing", "Pricing"), read.anchors)
        self.assertEqual(page.question_headings(read), ["How much does it cost?"])


class Sitemaps(unittest.TestCase):
    def test_a_urlset_and_an_index(self) -> None:
        urls = "".join(f"<url><loc>https://example.com/p{i}</loc><lastmod>2026-11-26T10:00:00Z</lastmod></url>" for i in range(25))
        kind, locs, lastmods, children = sitecheck.parse_sitemap(f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>')
        self.assertEqual((kind, len(locs), children), ("urlset", 25, []))
        self.assertEqual(set(lastmods), {"2026-11-26"})
        kind, locs, _, children = sitecheck.parse_sitemap('<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap><loc>https://example.com/a.xml</loc></sitemap></sitemapindex>')
        self.assertEqual((kind, locs, children), ("index", [], ["https://example.com/a.xml"]))

    def test_a_plain_list_of_addresses_is_a_sitemap(self) -> None:
        kind, locs, _, _ = sitecheck.parse_sitemap("https://example.com/\nhttps://example.com/about\n")
        self.assertEqual((kind, len(locs)), ("text", 2))

    def test_a_sitemap_that_declares_entities_is_not_parsed(self) -> None:
        bomb = '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;">]><urlset><url><loc>&lol2;</loc></url></urlset>'
        self.assertEqual(sitecheck.parse_sitemap(bomb)[0], "invalid")
        self.assertEqual(sitecheck.parse_sitemap("<urlset><url><loc>broken")[0], "invalid")

    def test_a_sitemap_is_read_entry_by_entry_whatever_its_size_and_however_it_starts(self) -> None:
        # Larger than one piece handed to the parser, with a byte-order mark, a comment, and addresses nested deeper than an entry.
        urls = "".join(
            f'<url><loc> https://example.com/p{i} </loc><xhtml:link rel="alternate" hreflang="de" href="https://example.com/de/p{i}"/>'
            f"<image:image><image:loc>https://example.com/p{i}.jpg</image:loc></image:image></url>"
            for i in range(9000)
        )
        text = (
            sitecheck._BOM + '<?xml version="1.0" encoding="UTF-8"?><!-- made nightly -->'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml" '
            f'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">{urls}</urlset>'
        )
        self.assertGreater(len(text), sitecheck._XML_FEED)
        kind, locs, lastmods, children = sitecheck.parse_sitemap(text)
        self.assertEqual((kind, len(locs), children), ("urlset", 9000, []))
        self.assertEqual((locs[0], locs[-1]), ("https://example.com/p0", "https://example.com/p8999"))
        self.assertEqual(set(lastmods), {None})
        self.assertEqual(sitecheck.parse_sitemap(sitecheck._BOM + "https://example.com/\nhttps://example.com/about\n")[0], "text")
        self.assertEqual(sitecheck.parse_sitemap("<feed><url><loc>https://example.com/</loc></url></feed>")[0], "invalid", "not a sitemap's root")
        self.assertEqual(sitecheck.parse_sitemap("")[0], "invalid")

    def test_one_date_on_most_pages_is_noticed_only_on_a_site_big_enough_to_tell(self) -> None:
        self.assertTrue(sitecheck.lastmod_pattern(["2026-11-26"] * 25)["sameDay"])
        self.assertFalse(sitecheck.lastmod_pattern([f"2026-11-{day:02d}" for day in range(1, 26)])["sameDay"])
        self.assertFalse(sitecheck.lastmod_pattern(["2026-11-26"] * 5)["sameDay"], "a five-page site launched in one day")
        self.assertEqual(sitecheck.lastmod_pattern([None, None])["dated"], 0)

    def test_key_pages_are_found_by_their_address(self) -> None:
        found = sitecheck.find_key_pages(
            "https://acme.test/",
            ["https://acme.test/pricing", "https://acme.test/blog/hello", "https://acme.test/blog", "https://other.test/pricing", "https://acme.test/about-us", "https://acme.test/compare/acme-vs-rival"],
        )
        self.assertEqual(found.get("pricing"), "https://acme.test/pricing")
        self.assertEqual(found.get("blog"), "https://acme.test/blog")
        self.assertIn("about", found)
        self.assertNotIn("https://other.test/pricing", found.values())


if __name__ == "__main__":
    unittest.main()
