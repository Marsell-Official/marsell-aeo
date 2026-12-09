# A site beside its rivals

None of these three coffee roasters exists. They are small sites in [`tests/demo_site.py`](../../skills/marsell-aeo/scripts/tests/demo_site.py), built so that `compare` has something to show on every part of its page.

- **northsidecoffee.example** is "you". It is the failing site from [`examples/demo-site`](../demo-site): it blocks two answer crawlers, turns Claude away at the firewall and hides its prices behind JavaScript.
- **harborroasters.example** gets nearly everything right. Its one problem is a sitemap that dates every page on the same day.
- **tincupcoffee.example** has no sitemap and no structured data, and its firewall refuses PerplexityBot.

**[Open the page](https://marsell-official.github.io/marsell-aeo/rivals/)**, or read [`compare.md`](compare.md) here. The same page is in this folder as [`compare.html`](compare.html), and each site's own check is beside it as a JSON file.

## Make it again

```bash
python examples/rivals/make.py
```

It starts the three sites on your computer, checks each, and writes the checks, `compare.md` and `compare.html` here. The check reaches each site at a local address such as `http://127.0.0.1:52114`. Because this page is published, each address is written as a name nobody can register. Every finding is the check's own.

On real sites it is one command, and the first address is yours:

```bash
marsell-aeo compare yoursite.com rival-one.com rival-two.com --html compare.html
```
