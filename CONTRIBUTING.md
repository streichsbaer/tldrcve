# Contributing to tldrcve.com

Thanks for helping. tldrcve.com explains the vulnerabilities people are talking about in plain English, and every claim on it is sourced. We'd rather be right than first, so this page says what we cover and what happens to your contribution.

## What gets a page

A vulnerability gets a page when **people are talking about it** and it has **real impact**, which means at least one of these:

- it's being exploited, or it's on CISA's list of exploited vulnerabilities (KEV)
- working exploit code is public
- the product is widely deployed and the bug is easy to reach

When people are talking about a bug but it doesn't meet that bar yet, it becomes a watch entry in [`watch/`](watch/): the facts, the sources, what would change our mind and a date to look again. That includes KEV listings in niche or rarely used products. Bugs in rare or abandoned components get neither a page nor a watch entry.

## Suggest first, write second

Writing a full page takes hours. Before you start, open a [Suggest a vulnerability](https://github.com/streichsbaer/tldrcve/issues/new?template=new-vulnerability.yml) issue with the CVE, why it matters and your sources. We'll say whether it gets a page, a watch entry or nothing, so your time goes where it counts.

Spotted a mistake? Open a [Correction](https://github.com/streichsbaer/tldrcve/issues/new?template=correction.yml) issue, or send a pull request that fixes it, with a link to the source that shows it.

## Writing a page or a fix

[AGENTS.md](AGENTS.md) explains every field and the writing rules. They apply to people and AI agents alike. In short:

- Every claim links to a source that actually says it; vendor advisories, CISA, the CVE record and the researcher's write-up come first.
- Never invent versions, commands or dates. When sources disagree, say so on the page.
- Use plain English and absolute dates ("19 Nov 2026").
- Run `python3 build.py --strict` if you can. The pull request check runs it either way.

## What happens to your pull request

1. **Build check.** CI builds the site with `--strict` and draws any missing link-preview images. For first-time and outside contributors, a maintainer has to approve the run first.
2. **Source-by-source check.** A separate reviewer who didn't write the change (today an AI agent, Claude Opus 5.5, as [AGENTS.md](AGENTS.md) describes) opens every source and checks every data point in the diff: versions, dates, CVE IDs, exploit and attack status, commands and quotes. Anything a source doesn't say comes back as a finding.
3. **Maintainer review.** A maintainer reviews, asks for fixes and merges. Merged changes go live automatically.

Expect a round or two of fix requests; that's normal here, not a judgment of your work. Please tick **Allow edits by maintainers** when you open the pull request, so we can fix small things ourselves instead of sending them back.

Sometimes the answer is "not a page yet". Then we may turn your research into a watch entry, and credit you for it.

## Credit

If we use your work, we credit you by name or GitHub handle: as a co-author on the commit that lands it and, when it becomes a watch entry, in that entry's history. Tell us in the pull request if you'd rather not be named.

## License

By contributing, you agree that code you contribute is licensed under [MIT](LICENSE) and content under [CC BY 4.0](LICENSE-CONTENT), as the License section of the [README](README.md#license) sets out.
