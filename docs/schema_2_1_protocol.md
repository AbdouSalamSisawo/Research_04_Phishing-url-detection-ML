# Feature schema 2.1.0: protocol fixed before evaluation

Written on 2026-12-15, before the change below was scored on any evaluation data. It records what changes, how it is checked, and the rule that decides whether the application serves it.

## The problem

A user checked `https://elements.envato.com/web-templates/cybersecurity?srsltid=AY6E963G5…`, a link copied from Google Search. The deployed model (5.0.0) rated it high risk (92). The same page without the `srsltid` parameter scores 16. The parameter's random value is split into a 33-character "word", and `longest_path_word` alone added +2.17 log-odds.

A probe on 8 legitimate pages (below) showed the effect is systematic: with no tracking parameter none is flagged; with a Google Search, Google Ads or Facebook click identifier all 8 are flagged (scores 57 to 97). `utm_*` campaign tags flagged none.

The cause is the corpus: 3.3% of its legitimate URLs have a query string against 23.6% of its phishing URLs, and 9 of the 10 corpus URLs that carry a click identifier are phishing.

## What changes, and what does not

| | Schema 2.1.0 |
|---|---|
| Canonical form | Also removes **click-identifier query parameters**: `srsltid`, `gclid`, `gclsrc`, `gbraid`, `wbraid`, `dclid`, `fbclid`, `igshid`, `msclkid`, `yclid`, `ttclid`, `twclid`, `li_fat_id` (name matched case-insensitively; values ignored). The question mark is dropped when no parameter remains. Everything else, including `utm_*`, other parameters, their order and the fragment, is kept verbatim |
| Feature list | Unchanged (57 features, same order) |
| Model weights | Unchanged. The deployed 5.0.0 weights are served on schema 2.1.0 as model version **5.1.0**; the artefacts record that they were trained on 2.0.0 features |
| Threshold, explanation method | Unchanged |

These parameters are appended by search engines, ad platforms and social networks when a link is clicked or shared; they identify the click, not the destination. Removing them never changes which page a link opens. The list is limited to click identifiers on purpose: campaign tags (`utm_*`) did not cause false alarms and are left alone.

Known limitation: an attacker could hide random text inside one of these parameter names so that it is not scored. Only the named parameters are ignored; the host, path and every other parameter are still scored.

## Evaluation

The comparison isolates the canonicalisation change: **one** model, scored with features computed under schema 2.0.0 and under 2.1.0.

- Model: the v5 evaluation model rebuilt exactly as in `notebooks/v5_weighted_signin.ipynb` (same corpus split, seed, v3 configuration, sign-in URLs at weight 0.15), trained on development data under schema 2.0.0. The deployed 5.0.0 was refit on the whole corpus, so it cannot be scored on the test set.
- **Gate:** under schema 2.0.0 the rebuilt model must reproduce v5's committed results (`reports/v5/tables/t37_v5_deployment_rule.csv`: test PR-AUC 0.9388, recall 0.8448, OpenPhish recall 0.9000 and 0.6947, sign-in pool FPR 19.4%). If it does not, the run stops.
- Data: v5's sets, unchanged: corpus test set, v5 sign-in pool, original OpenPhish snapshot (300), fresh OpenPhish set (927), Majestic top 1,000 home pages not in training (reported only).
- Tracking probe, fixed here: these 8 pages, each with `srsltid`, `gclid` and `fbclid` appended (24 URLs), scored by the **deployed** model:
  - `https://www.ikea.com/my/en/p/billy-bookcase-white-00263850/`
  - `https://www.amazon.com/dp/B0BSHF7WHW`
  - `https://www.bbc.com/news/technology`
  - `https://www.etsy.com/listing/1234567890/handmade-ceramic-mug`
  - `https://github.com/pallets/flask`
  - `https://www.nike.com/t/air-force-1-07-mens-shoes-jBrhbr`
  - `https://www.booking.com/hotel/my/the-majestic.html`
  - `https://elements.envato.com/web-templates/cybersecurity`

## Deployment rule

Schema 2.1.0 is served only if **all** of these hold at the 0.5 threshold:

1. Tracking probe: **0 of 24** URLs flagged, and each scores exactly what its page scores without the parameter.
2. Corpus test recall does not fall.
3. Corpus test PR-AUC falls by no more than 0.005.
4. Recall on the original and on the fresh OpenPhish sets does not fall.
5. The false-positive rate on the v5 sign-in pool does not rise.

If any condition fails, schema 2.0.0 stays deployed and the result is reported as it is.

## Outcome (added after the run, 2026-12-15)

The rebuilt evaluation model reproduced v5's committed results exactly, so the gate passed. **Condition 2 failed, so schema 2.1.0 is rejected and schema 2.0.0 stays deployed** (`reports/schema21/tables/t51_schema21_deployment_rule.csv`):

| Condition | Schema 2.0.0 | Schema 2.1.0 | Change | Limit | Met |
|---|---|---|---|---|---|
| 1. Tracking probe flagged | 24 of 24 | 0 of 24, each identical to its page | −24 | 0 of 24 | yes |
| 2. Corpus test recall | 0.8448 | 0.8438 | −0.0011 | ≥ 0 | **no** |
| 3. Corpus test PR-AUC | 0.9388 | 0.9384 | −0.0004 | ≥ −0.005 | yes |
| 4. OpenPhish recall, original / fresh | 0.9000 / 0.6947 | 0.9000 / 0.6947 | 0 / 0 | ≥ 0 | yes |
| 5. Sign-in FPR, v5 pool | 19.4% | 19.4% | 0 | ≤ 0 | yes |

Three evaluation URLs changed score (`t54_schema21_changed_urls.csv`). The failure is a single corpus test URL: a phishing page on telegra.ph shared through Facebook. With its `fbclid` it scored 77.5; without it, 9.8. The model was catching that page by the click identifier, not by the page's own address. Two fresh OpenPhish URLs carrying TikTok's `ttclid` stayed above 90.

What this shows: in this corpus, click identifiers are evidence for phishing (9 of the 10 corpus URLs that carry one are phishing), because phishing is spread through social and ad links while the corpus's legitimate URLs rarely have query strings. Ignoring them at inference time fixes the false alarms on legitimate links but removes a cue the current model leans on. The protocol's "must not fall" limit for recall is not relaxed after the fact. The candidate extractor (`reports/schema21/feature_extractor_2_1_0_candidate.py`) and `scripts/evaluate_schema21.py` reproduce this run.

The underlying problem, legitimate URLs with query strings missing from the training data, is left to a retrained model (v6) with its own protocol, which can learn from legitimate links that carry click identifiers instead of having them hidden.
