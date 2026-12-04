# Site comments feature

Status: draft, being written by Richard. Claude will read this and ask questions before building anything.

Build plan: [site-comments-plan.md](site-comments-plan.md).

## Technical considerations 

Must work with Railway and use supported databases, ideally PostgreSQL, and either Railway's implementation of OAuth so I can use various OAuth providers like Google, Microsoft, LinkedIn, and Instagram. I'm not sure how we're going to do that yet. 

## What I want

I want a feature where anybody can post a comment in different categories:
- a site comment
- a technical comment
- a comment about my health
-  health advice
They can do so and only need, at a minimum, to confirm using their email address for security to publish the comment.
I'd also like the ability to register themselves on the site using a range of compatible OAuth providers that I can perhaps connect using the Railway app too, if that's possible. Any other features which would seem good for this.
I would also like an admin feature so I can moderate those comments and the page showing the comments as well.

They can also comment on other people's comments, a bit like a forum. 

## Why

I want the site to be interactive, and I want the ability for people to make comments, good or bad, about the site. Also, I want to show off the technical abilities of allowing this type of feature. 

## How it should behave

Everywhere a visitor goes on the site, they should have the ability to see a prominent link or button saying "Comment on the site" or something similar. This then takes them to a page with its own unique URL, which lets them optionally register, make their comment, and submit that comment. 

The feature should behave just like a forum. 

## Moderation and privacy

Note: Comments made can be posted immediately with no moderation, but in the admin system later, I can go and optionally moderate comments. 

## Must have

It must work with Railway's built-in database as well, so it must use a relational database, not just file reading and writing. 

## Nice to have

More advanced forum features 

## Out of scope

<!-- Anything that shouldn't change. -->

## Open questions

<!-- Anything you haven't decided yet. -->

## Answers from the Q&A with Claude

Decided on 4 Dec 2026.

### Decisions

- **Who can reach it:** the public. The site's password (basic_auth in the Caddyfile) comes off the whole site before or when comments launch.
- **Sign-in:** an email link, plus Google, Microsoft, LinkedIn and Facebook. Railway hosts the app and the PostgreSQL database but has no ready-made sign-in service for visitors, so sign-in is built into the site app. Instagram no longer offers sign-in to other sites, so Facebook (Meta's sign-in) takes its place.
- **Email confirmation:** once. The first email link (or a provider sign-in) keeps someone signed in for about 30 days, and after that their comments post straight away.
- **Moderation:** every category, health advice included, goes live immediately. Richard moderates afterwards in the admin page. The one exception: posts and topic titles matching the publishing exclusion list are held for Richard's approval, and matching display names are refused.
- **Layout:** four boards (Site, Technical, My health, Health advice). People start a topic in a board and others reply underneath, like a classic forum.
- **Extras in the first version:** reply emails (with a one-click way to turn them off), likes, editing and deleting your own posts, and search.
- **Alerts for Richard:** an email for every new comment, linking straight to it in the admin page.
- **Language:** Python, to match build_pages.py and serve.py.
- **Admin:** /admin is the admin system for the whole site, not just comments. It launches with Comments, Users and an admin log. Visitor numbers, site notices, page wording, and data and photos are added after comments launch.

### Assumptions (Richard to correct any that are wrong)

- People choose a display name, which is shown on their posts. Their email address is never shown.
- Every post has a "Report this" button. With almost nothing held for approval, this is how bad posts reach Richard quickly.
- People can delete their own account, which removes their comments (UK GDPR).
- Replies run in order under a topic, with a way to quote the post you're answering, rather than nesting deeper and deeper.
- Posts are plain text with links. No images in the first version.
- Spam protection: limits on how often someone can post, and a hidden form field that catches bots. No CAPTCHA unless spam becomes a problem.
- Admin: at /admin. Richard signs in with his own account, which is marked as the admin. He can hide, delete or edit posts, pin and lock topics, and ban users. Because it controls the whole site, admin sign-in needs 2-step verification (for example Richard's Google account) and lasts 12 hours.
- Addresses: /comments for the boards, /comments/<board> and /comments/<board>/<topic>. A "Comment on the site" link in the side menu and a button on every page.
- Hosting: a second Railway service runs the Python site app, with Railway's PostgreSQL. The /comments and /admin pages are part of the existing site, and Caddy passes the app's API (/api/...) through to it, so it all stays on one address.
- Emails go out through Postmark, which needs its own account.

### Things Richard will need to set up

- Developer apps with Google, Microsoft, LinkedIn and Facebook, so the site can offer their sign-in. Claude can give step-by-step instructions for each.
- An account with an email-sending service, and the site's domain verified with it.
- A PostgreSQL database and a second service in the Railway project.

### Still to decide

- When the site's password comes off, and whether that's done as its own change first.
- Whether forum topics should appear in search results and the sitemap, or stay out of them (Health advice in particular).
- Updates to the Privacy policy, Cookie policy and Terms of use to cover accounts, comments, sign-in cookies and the email service.
- The UK Online Safety Act covers sites where users can post for others to see. Richard should check what it asks of a small personal site (for example a risk assessment, a way to report posts and clear terms). This is not legal advice.
