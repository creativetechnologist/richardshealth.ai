# Online safety: running the comments

Richard's working notes for the Online Safety Act duties on the comments. Written 5 Dec 2026, with the risk assessment and children's access assessment (a Claude doc: https://claude.ai/artifact/EJzmzbxzjJHqdk4e1KkSzN), which Richard signed off on 6 Dec 2026. The comments opened to the public on 5 Dec 2026, when the site's password came off. Not legal advice.

The assessment finds the comments low risk for most kinds of illegal content, including encouraging or assisting suicide and serious self-harm, and medium risk for fraud. That makes them a "single-risk" service under Ofcom's codes, so the measures for all services apply, plus acknowledging complaints with a timeframe (ICU D4) and letting complainants opt out of further messages (ICU D6). The measure numbers below are from Ofcom's Illegal content Codes of Practice for user-to-user services.

## Targets

Confirmed at sign-off on 6 Dec 2026. Wherever a number changes, change it in all three places: here, the Terms of use (`terms-reports` in index.html) and the message after a report (`report()` in site-app/app/forum.py).

| What | Target | Where it's promised |
| --- | --- | --- |
| Reports (the Report link) | Look at each one within 2 days | The message after a report, and the Terms of use |
| Illegal content | Hide it as soon as it's seen | The Terms of use ("Illegal content") |
| New posts | Read the alert emails at least once a day | Not promised publicly |
| Complaints by email | Acknowledge on receipt, reply within 14 days | The Terms of use |

## When Richard is away

The 2-day promise for reports still stands. For a break of more than 2 days:

- Lock the busiest topics in the site admin, so they take no new replies.
- Check the alert emails on a phone once a day if possible: hiding a post is one click in the admin.
- There is no switch yet to pause all new posts. If breaks without any checking become common, that is worth building.

## Illegal content: what to do

Hide, don't delete: a hidden post stays in the database, so its details are there for a report. Never follow, open or save a link that may lead to child sexual abuse material.

| Content | What to do | Report it to |
| --- | --- | --- |
| Child sexual abuse material, links to it, or anything that sexually exploits children | Hide the post and ban the account | The National Crime Agency, through its [CSEA Industry Reporting Portal](https://www.uk-child-sexual-abuse-industry-reporting.gov.uk/home). The law has required every UK user-to-user service to report it since 7 April 2026, whatever its size ([Ofcom](https://www.ofcom.org.uk/online-safety/illegal-and-harmful-content/duty-to-report-child-sexual-exploitation-and-abuse-csea-content-know-the-rules-and-how-to-comply)). Registration was applied for on 6 Dec 2026 and is waiting for the NCA's approval; the reference is in the risk assessment and Richard's confirmation email. |
| Terrorist content | Hide the post and ban the account | Counter Terrorism Policing, through [gov.uk/report-terrorism](https://www.gov.uk/report-terrorism). If someone's life is in danger, 999. |
| An account that appears to be run by or for a proscribed organisation (ICU H1), for example a display name matching a group on the Home Office's list of proscribed terrorist organisations | Ban the account and hide its posts, even if they look harmless | Counter Terrorism Policing, as above |
| Threats to someone's life or safety | Hide the post and ban the account | The police: 999 if the danger is immediate, otherwise 101 |
| Encouraging suicide or serious self-harm | Hide the post | If a post suggests someone is at risk themselves, reply in the topic or by email with the Samaritans' number (116 123), and call 999 if the danger is immediate |
| Scams, fake or unlicensed medicines, offers to sell drugs or weapons, spam | Hide the post, and ban the account if it is there to sell or scam | Nobody, unless someone has lost money or been put in danger |
| Hate, harassment, other illegal content | Hide the post; suspend the account if it keeps happening | The police, if someone may be in danger |

The Terms of use ("Illegal content") tell readers all this, as Ofcom's code ICU G1 asks.

## Standard replies

Change the wording to suit, but keep what each one must say.

### Acknowledging a complaint by email (ICU D4 and D6)

Send as soon as a complaint arrives, unless the full reply goes the same day. An auto-reply on hello@richardshealth.ai would also do, if it only goes to complaints.

> Thanks for your email. I've got your complaint, and I'll reply within 14 days. If you'd rather not hear back from me about it, just say so.

### A complaint about a held post (ICU D11)

The automatic keyword check counts as "proactive technology" under the Act, so a complaint about it must be told what Richard may do and that the person can go to court.

> Thanks for getting in touch about your post in "[topic]". The site checks every post automatically for a few subjects I don't publish anything about, and holds any post that mentions one until I've read it. That's what happened here.
>
> When someone complains about a held post, I read it again and either approve it, so it appears, or keep it off the site. I've [approved it, and it's now live / kept it off the site, because it mentions one of those subjects. You're welcome to post again without that part].
>
> If you think I haven't kept to the site's terms of use, you also have the right to take it to court for breach of contract.
>
> Richard

### Deciding an appeal against a removed post or a suspended account (ICU D9 and D10)

Decide promptly, and within the 14 days the terms promise.

> Thanks for asking me to look again at [your post in "topic" / your account being suspended]. I've [put it back, because I got it wrong. Sorry about that / kept my decision, because the post broke the rule about (rule) in the terms of use].
>
> Richard

When an appeal succeeds, restore the post or unban the account in the site admin, and think about whether anything else was removed in the same way.

## Records

- The site admin logs every moderation action, and keeps each report with its outcome.
- Keep each NCA or Counter Terrorism Policing report reference with the email alert for that post.
- Keep complaints and replies in the hello@richardshealth.ai mailbox.

## Review

Review the risk assessment and the children's access assessment by 5 December 2027, and sooner before any big change to the comments (images, messages, profile pages or selling), if Ofcom changes its Risk Profiles or codes, if a kind of harm turns up more than expected, or if there are signs children use the comments.

Two earlier checks, decided at sign-off:

- **Fraud, March 2027:** after three months of reports, look again at the medium rating. If scams have been rare and caught quickly, it can come down to low, which would also make ICU D4 and D6 optional.
- **Suicide and serious self-harm, any time:** if a post encouraging or assisting suicide or serious self-harm ever appears, rate it medium. That makes the comments multi-risk and brings in more measures (ICU A3 to A7, C3 to C8, D8), so update the assessment straight away.
