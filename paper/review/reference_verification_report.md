# Reference verification

Checked 2026-12-16 against Crossref, publisher or proceedings pages, arXiv and OpenAlex.

## Needs the authors' attention

| Key | Problem | Action taken |
|---|---|---|
| `romano2006` | Not found in Crossref, OpenAlex or any proceedings page | **Removed from the new manuscript.** The new text does not use the effect-size labels it supported |
| `sabir2024` (TDSC) | Crossref lists pages 1-18 and no volume | Cited as early access. Check for a final volume before submission |
| `hussain2027` | The journal issue is dated January 2027 | Cited with that year |
| `karthikeyan2026`, `dalton2025`, `tsai2022`, `kulkarni2024`, `sahoo2017`, `le2018urlnet`, `lundberg2018` | Preprints | Cited as arXiv preprints |

## Existing entries

All other entries in the old `references.bib` match a record for authors, title, venue, volume, pages and year. DOIs were added where one exists. Entries without a DOI are USENIX, JMLR, PMLR and NeurIPS papers, which were confirmed on the proceedings pages or in OpenAlex.

Entries the new text no longer cites were taken out of the file: `whittaker2010`, `davis2006`, `dietterich1998`, `efron1993`, `mann1947`, `cliff1993`, `zadrozny2002`, `niculescu2005`, `guo2017`, `rudin2019`, `ribeiro2016`, `fisher2019`. They remain in `paper/backup_2026-12-16/references.bib`.

## Added entries

| Key | Identifier | Confirmed in |
|---|---|---|
| `butt2026` | 10.14569/ijacsa.2026.0171197 | Crossref; pages 1170-1181 read from the PDF |
| `hussain2027` | 10.1016/j.eswa.2026.134089 | Crossref |
| `zhang2026` | 10.1016/j.eswa.2026.133324 | Crossref |
| `jiang2025` | 10.1016/j.comnet.2025.111648 | Crossref |
| `sruthi2025` | 10.1016/j.knosys.2025.114271 | Crossref |
| `anitha2026` | 10.1016/j.sasc.2026.200546 | Crossref |
| `bhanuprasad2026` | 10.1016/j.procs.2026.06.541 | Crossref |
| `dam2026` | 10.1016/j.simpa.2026.100858 | Crossref |
| `mia2024` | 10.1145/3704522.3704532 | Crossref |
| `sabir2024` | 10.1109/tdsc.2022.3218043 | Crossref |
| `rashid2024` | 10.1016/j.comnet.2024.110398 | Crossref |
| `sanchez2022` | 10.1109/ACCESS.2022.3168681 | Crossref |
| `prasad2024` | 10.1016/j.cose.2023.103545 | Crossref |
| `geirhos2020` | 10.1038/s42256-020-00257-z | Crossref |
| `torralba2011` | 10.1109/CVPR.2011.5995347 | Crossref |
| `pendlebury2019` | USENIX Security 2019, pp. 729-746 | Proceedings page |
| `holm1979` | *Scand. J. Statist.* 6:65-70 | Standard record, no DOI |
| `karthikeyan2026`, `dalton2025`, `tsai2022`, `kulkarni2024`, `lundberg2018` | arXiv 2612.17509, 2507.10854, 2202.10027, 2401.08363, 1802.03888 | arXiv |

Two of the seven supplied papers need care. `bhanuprasad2026` has text and figures that disagree, so its scores are not quoted. `dam2026` is a software description and is cited only as such, if at all.
