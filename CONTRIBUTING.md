# Contributing to tldrcve.com

Thanks for helping. tldrcve.com tells people whether a vulnerability they're hearing about is something they actually have to act on: how bad it really is, who is affected and what to do. Every claim on it is sourced. We'd rather be right than first.

## The most useful help

1. **Tell us what we're missing.** A vulnerability people are dealing with right now that has no page: open a [Suggest a vulnerability](https://github.com/streichsbaer/tldrcve/issues/new?template=new-vulnerability.yml) issue with the CVE, why it matters and a link or two.
2. **Tell us what's wrong or out of date.** A fix came out, the advice changed, or a page says something its sources don't: open a [Correction](https://github.com/streichsbaer/tldrcve/issues/new?template=correction.yml) issue with a link to the source that shows it.

That's all we need. We have our own process for researching, writing and checking pages, so please suggest first rather than writing a full page. A link and one sentence on why it matters is enough.

## What we cover

**What matters now.** We cover vulnerabilities people are dealing with right now, going forward. We don't backfill: a bug from two months ago that nobody needs to act on any more won't get a page. The rare exception is a well-known bug that most people got wrong.

**When to act.** We cover bugs that people are asking about or that pose a serious risk. We look for attacks, a listing in CISA's Known Exploited Vulnerabilities catalog (KEV), public exploit code and how easily an attacker can reach a widely used product. We also explain when a widely shared warning has little practical impact. Our [OpenSSL page](https://tldrcve.com/openssl-encodeblock/) explains why OpenSSL rated that bug Low.

**When we wait.** When a bug gets attention but too little is known to give a useful answer, we track it in [`watch/`](watch/) with what would change our mind and a date to look again. Bugs in rarely used or abandoned components usually get neither.

## How we write

Readers should be able to decide what to do from the first screen. Explain what could happen, who is affected and how to check. If one setting changes the answer, tell readers what to do in each case. A severity score alone doesn't set the priority.

We link claims to the sources that support them. Keep the difference between a report and a confirmed event clear. Say when the evidence leaves a question open. Label our advice and correct mistakes in the changelog. Sponsors have no say in coverage or verdicts.

Use short sentences and plain English. Avoid hype and em dashes. State the point directly. Skip dramatic reversals. If two updates fix different bugs, name each fix and say whether readers need both. The [editorial checklist](AGENTS.md#before-drafting-and-before-release) covers the page, its preview card and social copy.

## Pull requests

Small fixes by pull request are welcome too: a wrong version, a broken link, an outdated step. Link the source that shows it. [AGENTS.md](AGENTS.md) explains every field and the writing rules, for people and AI agents alike.

Every pull request goes through the same checks:

1. **Build check.** CI renders preview cards and builds the site with `python3 build.py --strict --public`. For first-time and outside contributors, a maintainer approves the run first.
2. **Source-by-source check.** A separate reviewer who didn't write the change (today an AI agent, Claude Opus 5.5) opens every source and checks every data point in the diff. Anything a source doesn't say comes back as a finding.
3. **Maintainer review.** A maintainer reviews and merges. Merged changes go live automatically.

Please tick **Allow edits by maintainers**, so we can fix small things ourselves.

## Credit

If we use your suggestion, correction or research, we credit you by name or GitHub handle: as a co-author on the commit that lands it, or in the watch entry's history. Tell us if you'd rather not be named.

## License

By contributing, you agree that code you contribute is licensed under [MIT](LICENSE) and content under [CC BY 4.0](LICENSE-CONTENT), as the License section of the [README](README.md#license) sets out.
