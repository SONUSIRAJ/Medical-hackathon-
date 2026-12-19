# EyeScan dataset licences and provenance

**Status:** registry prepared in Milestone 1; **APTOS 2019 obtained 19 Dec 2026** (3,662 labelled images, kept only in the git-ignored `raw/` and `processed/` areas). Other datasets not downloaded yet. This file records the licence and citation obligations known from the official sources and marks what must be re-verified at download time.

## Summary table

| Key | Dataset | Licence (as verified) | Attribution / obligations | Verification status |
|---|---|---|---|---|
| `APTOS2019` | APTOS 2019 Blindness Detection | Kaggle competition rules (accepting the competition rules on Kaggle) | Accept rules; research use; no redistribution; cite the APTOS 2019 Kaggle competition | **To verify on the Kaggle Rules page when accepting (login required)** |
| `IDRiD` | Indian Diabetic Retinopathy Image Dataset | **CC BY 4.0** (official Data page licence badge → http://creativecommons.org/licenses/by/4.0/) | Attribute: cite Porwal et al. 2018 (*Data* 3(3):25, https://doi.org/10.3390/data3030025) and the IDRiD challenge; state changes if any | Stated on official site |
| `DeepDRiD` | DeepDRiD (ISBI 2020 challenge) | **CC BY-SA 4.0** (GitHub repo LICENSE) | Attribute (Liu et al., *Patterns* 2022, https://doi.org/10.1016/j.patter.2022.100512); ShareAlike on adapted material; confirm the Mendeley Data copy's licence at download | Repo LICENSE verified; dataset-page licence to confirm |
| `EyePACS` | Diabetic Retinopathy Detection (Kaggle 2015) | Kaggle competition rules (entry + rules acceptance) | Accept rules; research use; no redistribution; cite the Kaggle 2015 competition / EyePACS | **To verify on the Kaggle Rules page when accepting (login required)** |
| `Messidor2` | Messidor-2 | Free for research and educational purposes; **copy, redistribution and unauthorised commercial use prohibited** | Request via ADCIS form; acknowledge LaTIM and Messidor program partners with the text on the ADCIS page; cite Decencière et al. 2014 and Abràmoff et al. 2013 | Stated on official ADCIS page |

## Detailed notes and citations

### APTOS 2019
- Source: https://www.kaggle.com/competitions/aptos2019-blindness-detection/data
- The exact competition-rules text could not be retrieved without a Kaggle login. On accepting the rules, record a copy of the terms (or the key clauses) in `manifests/` and update this file. Until then: treat as "research use, no redistribution, competition terms apply".
- **Obtained 19 Dec 2026:** 3,662 labelled images (`train_images/` + `train.csv`) downloaded via the Kaggle API after the creator accepted the competition rules; token entered through the secure input card and not stored. SHA-256 per image is in the manifest; 123 duplicate-hash groups (251 images) recorded by validation. Licence basis remains the Kaggle competition rules — the rules text is not reproduced here (login required); treat the data as research use only, no redistribution.

### IDRiD
- Official licence statement (Data page): "This work is licensed under a Creative Commons Attribution 4.0 International License." — https://idrid.grand-challenge.org/Data/
- Reference paper: Porwal, S. et al. "Indian Diabetic Retinopathy Image Dataset (IDRiD): A Database for Diabetic Retinopathy Screening Research." *Data* 2018, 3(3), 25 — https://www.mdpi.com/2306-5729/3/3/25 (DOI 10.3390/data3030025).
- Download location: IEEE DataPort open-access entry — https://ieee-dataport.org/open-access/indian-diabetic-retinopathy-image-dataset-idrid .
- Obligation: credit the authors, provide a link to the licence, indicate if changes were made (e.g. resizing/cropping in `processed/`).

### DeepDRiD
- Repository: https://github.com/deepdrdoc/DeepDRiD — the `LICENSE` file in the repository is the Creative Commons Attribution-ShareAlike 4.0 International licence.
- Paper: Liu, R. et al. "DeepDRiD: Diabetic Retinopathy—Grading and Image Quality Estimation Challenge." *Patterns* 2022, 100512 — https://doi.org/10.1016/j.patter.2022.100512 (PMC copy: https://pmc.ncbi.nlm.nih.gov/articles/PMC9214346/); the paper lists Mendeley Data (Zenodo DOI) https://doi.org/10.5281/zenodo.6452623.
- ShareAlike: if we publish derived/processed versions of the images, the adapted material must be shared under the same licence. Model weights trained on the data are not automatically "adapted material", but this needs care before any redistribution; keep the dataset out of Git and out of any redistribution.
- Ethics/registration note (paper): study approved by the Ethics Committee of Shanghai Sixth People's Hospital; registered ChiCTR2000031184.

### EyePACS (Kaggle 2015)
- Source: https://www.kaggle.com/c/diabetic-retinopathy-detection/data ; EyePACS organisation: https://www.eyepacs.com/data-analysis
- Terms must be read and recorded when accepting the competition rules. Typical Kaggle terms restrict use to the competition purpose and prohibit redistribution; verify before deciding whether it can be used for our model training.
- Reference citation: Kaggle "Diabetic Retinopathy Detection" competition (2015), EyePACS / California HealthCare Foundation.

### Messidor-2
- Source and licence: https://www.adcis.net/en/third-party/messidor2/
- Text from the ADCIS page: "Messidor-2 can be used, free of charge, for research and educational purposes. Copy, redistribution, and any unauthorized commercial use are prohibited. Any publication relying on this dataset must acknowledge the LaTIM laboratory and the Messidor program partners."
- Required acknowledgment: "Kindly provided by the Messidor program partners (see https://www.adcis.net/en/third-party/messidor/)." plus references to Decencière et al. 2014 (https://doi.org/10.5566/ias.1155) and Abràmoff et al. 2013 (https://doi.org/10.1001/jamaophthalmol.2013.1743).
- Access: personal link sent after the request form, valid 7 days — do not share or commit the link.
- **No official DR ground truth**: the official package includes image pairing only. Any third-party labels used must be cited and clearly marked as unofficial.

## Label provenance and mapping

- Datasets used for the 5-class task come from the ICDR severity scale:
  - 0 = No diabetic retinopathy
  - 1 = Mild NPDR
  - 2 = Moderate NPDR
  - 3 = Severe NPDR
  - 4 = Proliferative DR
- This mapping is applied in `ml/eyescan/tools/build_manifest.py` (`--schema icdr5`) only after checking each dataset's official label file. If a dataset uses a different scale (e.g. Messidor-2 third-party annotations), do not merge it without documenting the mapping and verification in this file.

## What is still to verify at download time (record findings here)

1. APTOS 2019 — Kaggle Rules text and any licence clause; archive size.
2. EyePACS — Kaggle Rules text (2015 competition) and whether the terms allow use for model training outside the competition; archive size.
3. DeepDRiD — licence statement on the Mendeley/Zenodo page; exact file list and columns of the CSVs.
4. IDRiD — account requirements on IEEE DataPort; exact CSV column names.
5. Messidor-2 — the request-form fields and the personal access link (kept private, never committed); source of any third-party annotations used.
6. Each dataset: record the `sha256` of the downloaded archive (if available) and the date obtained in this file.

**Rule:** no dataset, processed image, label file or downloaded archive is committed to Git (`ml/eyescan/datasets/raw/` and `processed/` are git-ignored).
