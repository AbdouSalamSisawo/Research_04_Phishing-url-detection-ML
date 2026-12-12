"""
Hostname lists used by the established-domain reputation provider.

SHARED_HOSTING_SUFFIXES lists hosts where anyone can publish content or
create a redirect: free site builders, cloud hosting, file and form
sharing, and link shorteners. A link on one of these hosts tells us
nothing about who published the page, so the established-domain list must
never vouch for it, even when the parent domain (e.g. google.com) is
well established. Matching is by exact host or by suffix (".github.io"
matches "evil.github.io").

The list is necessarily incomplete. It covers the platforms most often
abused for phishing; anything missing from it is a known limitation.
"""

from __future__ import annotations

SHARED_HOSTING_SUFFIXES: frozenset[str] = frozenset(
    {
        # Google user content, forms, files and proxies
        "sites.google.com", "docs.google.com", "drive.google.com",
        "script.google.com", "forms.gle", "googleusercontent.com",
        "storage.googleapis.com", "firebasestorage.googleapis.com",
        "appspot.com", "firebaseapp.com", "web.app", "page.link",
        "translate.goog", "translate.google.com", "blogspot.com",
        "blogger.com", "g.page",
        # Microsoft user content and forms
        "forms.office.com", "forms.microsoft.com", "sharepoint.com",
        "onedrive.live.com", "1drv.ms", "azurewebsites.net",
        "azureedge.net", "blob.core.windows.net", "web.core.windows.net",
        "azurestaticapps.net", "trafficmanager.net", "sway.office.com",
        "onenote.com",
        # Cloud and static hosting
        "amazonaws.com", "cloudfront.net", "awsapps.com",
        "herokuapp.com", "netlify.app", "netlify.com", "vercel.app",
        "pages.dev", "workers.dev", "r2.dev", "github.io",
        "githubusercontent.com", "gitlab.io", "bitbucket.io",
        "glitch.me", "replit.app", "replit.dev", "repl.co",
        "onrender.com", "fly.dev", "railway.app", "surge.sh",
        "000webhostapp.com", "ngrok.io", "ngrok-free.app",
        "trycloudflare.com", "digitaloceanspaces.com",
        "ondigitalocean.app",
        # Site builders and publishing platforms
        "wixsite.com", "weebly.com", "wordpress.com",
        "squarespace.com", "webflow.io", "webnode.com", "jimdo.com",
        "jimdosite.com", "godaddysites.com", "strikingly.com",
        "carrd.co", "notion.site", "canva.site", "my.canva.site",
        "tumblr.com", "medium.com", "substack.com", "mystrikingly.com",
        "yolasite.com", "site123.me", "framer.website", "framer.app",
        "typedream.app", "linktr.ee", "start.page", "bio.link",
        # Forms, surveys and file transfer
        "typeform.com", "jotform.com", "formstack.com",
        "surveymonkey.com", "wufoo.com", "zohopublic.com", "dropbox.com",
        "dropboxusercontent.com", "box.com", "wetransfer.com",
        "mediafire.com", "ipfs.io", "dweb.link", "cloudflare-ipfs.com",
        "fleek.co", "pinata.cloud",
        # Free personal hosting, blogs, shops and docs hosts
        "jimdofree.com", "tripod.com", "angelfire.com", "webs.com",
        "narod.ru", "fc2.com", "livejournal.com", "over-blog.com",
        "hatenablog.com", "readthedocs.io", "gitbook.io", "ghost.io",
        "myshopify.com", "square.site", "bigcartel.com",
        "hs-sites.com", "hubspotpages.com", "free.fr",
        "pastebin.com", "archive.org", "archive.is", "archive.ph",
        # Email click tracking and link wrappers (redirect anywhere)
        "list-manage.com", "mailchi.mp", "mcusercontent.com",
        "campaign-archive.com", "rs6.net", "sendgrid.net",
        "safelinks.protection.outlook.com", "urldefense.com",
        "urldefense.proofpoint.com", "mimecastprotect.com",
        "exacttarget.com", "createsend.com", "cmail19.com",
        "cmail20.com", "hubspotlinks.com", "lnk.to", "bitly.com",
        # App builders, sandboxes and deep-link services (seen in phishing data)
        "codesandbox.io", "csb.app", "stackblitz.io", "codepen.io",
        "jsfiddle.net", "app.link", "moonfruit.com", "cafe24.com",
        "dothome.co.kr", "webador.com", "e-monsite.com",
        "123formbuilder.com", "storage.cloud.google.com", "neocities.org",
        "lovable.app", "live-website.com", "azurefd.net", "ovh.net",
        "online.fr", "mediaspace.kaltura.com", "my.salesforce.com",
        "my.site.com", "force.com", "salesforce-sites.com",
        "bubbleapps.io", "softr.app", "glide.page", "tilda.ws",
        "ucoz.ru", "ucoz.net", "wixstudio.io", "editorx.io", "weeblysite.com",
        "mozello.com", "wasmer.app", "deno.dev", "plesk.page",
        "firebaseio.com", "backendless.app", "googleapis.com",
        # Link shorteners (the destination is hidden)
        "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd",
        "buff.ly", "rebrand.ly", "cutt.ly", "shorturl.at", "t.ly",
        "rb.gy", "s.id", "tiny.cc", "lnkd.in", "bl.ink", "short.io",
        "v.gd", "qrco.de", "urlz.fr", "shorte.st", "adf.ly", "u.to",
        "bit.do", "goo.su", "clck.ru", "cli.re", "tinyurl.is", "rebrandly.com",
        "j.mp", "reurl.cc", "geni.us", "files.fm", "telegra.ph", "geocities.ws",
        "feedburner.com", "evernote.com",
    }
)


# Subdomain labels that large services use for their own sign-in and
# account pages. A listed domain vouches for these, but not for arbitrary
# subdomains, which on many platforms are chosen by users.
ACCOUNT_LABELS: frozenset[str] = frozenset(
    {
        "www", "login", "logon", "signin", "sign-in", "signup", "auth",
        "account", "accounts", "myaccount", "my", "id", "secure", "online",
        "onlinebanking", "banking", "mail", "webmail", "portal", "sso",
        "passport", "identity", "checkout", "pay", "payments", "billing",
        "support", "help", "app", "m", "mobile",
    }
)

# Second-level labels used under country-code TLDs as public registries
# (e.g. co.uk, gob.mx, or.kr). Anyone eligible can register beneath them.
_PUBLIC_SECOND_LEVEL: frozenset[str] = frozenset(
    {
        "ac", "co", "com", "edu", "gov", "gob", "go", "gv", "mil", "net",
        "ne", "nic", "or", "org", "sch", "ltd", "plc", "nhs", "police",
        "me", "int", "info", "biz", "web", "nom", "res", "in", "lg", "ed",
        "per", "kr", "busan", "seoul",
    }
)

# Privately run suffixes that sell or give away subdomains.
_PRIVATE_SUFFIXES: frozenset[str] = frozenset(
    {
        "uk.com", "us.com", "eu.com", "gb.com", "gb.net", "uk.net",
        "eu.org", "za.com", "cn.com", "de.com", "jpn.com", "ru.com",
        "sa.com", "br.com", "qc.com", "us.org", "co.com", "co.nl",
        "co.no", "co.ua", "pp.ua", "in.net", "nom.za",
        # Regional and community suffixes seen in phishing data
        "my.id", "biz.id", "web.id", "dp.ua", "lviv.ua", "kiev.ua",
        "kyiv.ua", "od.ua", "in.ua", "kh.ua", "zp.ua", "com.ua",
        "org.ua", "net.ua", "com.ru", "msk.ru", "spb.ru",
    }
)


def looks_like_public_suffix(domain: str) -> bool:
    """
    True when `domain` is (very likely) a public suffix rather than a site,
    so being listed must never vouch for names registered beneath it.
    A heuristic stand-in for the Public Suffix List, which is not bundled.
    """
    labels = domain.split(".")
    if len(labels) < 2:
        return True
    if domain in _PRIVATE_SUFFIXES:
        return True
    # e.g. gob.mx, or.kr, co.uk, com.au, ac.id
    if len(labels) == 2 and len(labels[1]) == 2 and labels[0] in _PUBLIC_SECOND_LEVEL:
        return True
    return False


def host_matches(hostname: str, suffix: str) -> bool:
    """True when hostname is `suffix` or a subdomain of it."""
    return hostname == suffix or hostname.endswith("." + suffix)


def is_shared_hosting(hostname: str) -> str | None:
    """Return the matching shared-hosting suffix, or None."""
    labels = hostname.split(".")
    # Blogger runs a country domain per market (blogspot.de, blogspot.com.br ...).
    if "blogspot" in labels:
        return ".".join(labels[labels.index("blogspot"):])
    for suffix in SHARED_HOSTING_SUFFIXES:
        if host_matches(hostname, suffix):
            return suffix
    return None
