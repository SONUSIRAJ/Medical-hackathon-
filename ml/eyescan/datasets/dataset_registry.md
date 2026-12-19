# EyeScan dataset registry

**Status as of 19 December 2026:** no dataset has been downloaded. This registry records what is known from the official documentation and peer-reviewed sources, and what still has to be verified at download time. `images_obtained = 0` for every dataset (see `dataset_statistics.json`). Nothing here is an invented count or label.

Summary:

| Key | Dataset | Access channel | Licence | Images (documented) | Priority | Status |
|---|---|---|---|---|---|---|
| `APTOS2019` | APTOS 2019 Blindness Detection | Kaggle competition (account + rules acceptance) | Kaggle competition rules — verify at accept time | 3,662 labelled train images | Start first | **Obtained 19 Dec 2026** — 3,662 images, manifest validated |
| `IDRiD` | Indian Diabetic Retinopathy Image Dataset | IEEE DataPort (open access) / Grand Challenge | **CC BY 4.0** (stated on official site) | 516 images (413 train / 103 test grading) | Start first | Not downloaded |
| `DeepDRiD` | DeepDRiD (ISBI 2020 challenge) | GitHub + Mendeley Data (DOI 10.5281/zenodo.6452623) | **CC BY-SA 4.0** (repo LICENSE) | 2,000 regular + 256 ultra-widefield | Investigate next | Not downloaded |
| `EyePACS` | Diabetic Retinopathy Detection (Kaggle 2015) | Kaggle competition (account + rules acceptance) | Kaggle competition rules — verify at accept time | 35,126 labelled train images | Later (large) | Not downloaded |
| `Messidor2` | Messidor-2 | ADCIS request form (personal access link, 7-day expiry) | Free for research/education; no redistribution or commercial use | 1,748 images / 874 examinations | External evaluation (labels caveat) | Not downloaded |

---

## 1. APTOS 2019 — `APTOS2019`

- **Official name:** APTOS 2019 Blindness Detection (Asia Pacific Tele-Ophthalmology Society).
- **Original source:** Kaggle competition data page — https://www.kaggle.com/competitions/aptos2019-blindness-detection/data (also listed in `docs/eyescan/DATASET_ACQUISITION.md`).
- **Access / download instructions:** requires a Kaggle account and accepting the competition rules on the Kaggle page; download from the browser ("Download All") or with the Kaggle API (`kaggle competitions download -c aptos2019-blindness-detection`) using a Kaggle API token. The token must be requested through the secure input card, never pasted in chat. No credentials exist in the project or sandbox yet.
- **Licence and permitted usage:** governed by the Kaggle competition rules shown when accepting (login required; exact terms not captured in this audit and **must be verified and recorded before use**). Do not redistribute images; research use only.
- **Number of images actually obtained:** **3,662** (`train_images/*.png`, 19 Dec 2026; only the labelled training partition was downloaded — see `docs/eyescan/DATASET_ACQUISITION.md` §6). Class counts and resolutions recomputed by `build_manifest.py`; 123 duplicate-sha256 groups (251 images) recorded by `validate_dataset.py`.
- **Label format:** `train.csv` with `id_code` (image file stem without extension) and `diagnosis` (integer 0–4). Competition test labels are not public.
- **DR grade definitions:** International Clinical Diabetic Retinopathy (ICDR) scale — 0 No DR, 1 Mild NPDR, 2 Moderate NPDR, 3 Severe NPDR, 4 Proliferative DR.
- **Documented class distribution** (3,662 labelled images, from published analyses): 0 = 1,805; 1 = 370; 2 = 999; 3 = 193; 4 = 295 (e.g. [Khalifa et al., 2019, PMC7085308](https://pmc.ncbi.nlm.nih.gov/articles/PMC7085308/); [Bhimavarapu et al., 2023, PMC10416913](https://pmc.ncbi.nlm.nih.gov/articles/PMC10416913/); [arXiv:2507.17121](https://arxiv.org/html/2507.17121v1)). Exact counts will be recomputed from `train.csv` after download.
- **Image resolutions and formats:** PNG fundus images; resolutions vary across the dataset (published works report mixed sizes). Resolution statistics will be computed by `build_manifest.py` from the decoded files (never hardcoded).
- **Dataset partitions:** one labelled training set (3,662 images); competition test set is hidden/unlabelled. There is **no official patient-level split** — our own split must be created and documented (see `manifests/`), with the no-patient-id limitation stated.
- **Patient-level identifiers:** not provided in the public files → patient-level leakage cannot be ruled out from the metadata; documented as a limitation.
- **Known limitations:** strong class imbalance; unknown patient grouping; collection from rural Indian screening camps with mixed acquisition conditions/cameras; single clinician grade per image; competition-specific hidden test set.
- **Missing / inaccessible information:** exact licence wording (Rules page requires login); archive/unpacked size and resolution histogram (compute after download).
- **Why it matters for this project:** the baseline 5-class training dataset (Milestone 3) and the closest to the Indian screening population among the Kaggle options.

## 2. IDRiD — `IDRiD`

- **Official name:** Indian Diabetic Retinopathy Image Dataset (IDRiD), released with the ISBI-2018 "Diabetic Retinopathy: Segmentation and Grading Challenge".
- **Original source:** official site https://idrid.grand-challenge.org/ (data page https://idrid.grand-challenge.org/Data/); complete data hosted at IEEE DataPort (open access) — https://ieee-dataport.org/open-access/indian-diabetic-retinopathy-image-dataset-idrid. Reference: Porwal et al., "Indian Diabetic Retinopathy Image Dataset (IDRiD): A Database for Diabetic Retinopathy Screening Research", *Data* 3(3):25, 2018 — https://www.mdpi.com/2306-5729/3/3/25.
- **Access / download instructions:** download from the IEEE DataPort entry (an IEEE/DataPort account may be required; check current terms on the page); the dataset is listed as open access. No bypass of account controls.
- **Licence and permitted usage:** **Creative Commons Attribution 4.0 International (CC BY 4.0)** — stated on the official Data page (licence badge links to http://creativecommons.org/licenses/by/4.0/). Attribution required (cite Porwal et al. 2018 and the IDRiD challenge).
- **Number of images actually obtained:** **3,662** (`train_images/*.png`, 19 Dec 2026; only the labelled training partition was downloaded — see `docs/eyescan/DATASET_ACQUISITION.md` §6). Class counts and resolutions recomputed by `build_manifest.py`; 123 duplicate-sha256 groups (251 images) recorded by `validate_dataset.py`.
- **Label format:** official CSV files with one row per image: DR grade (0–4) and diabetic macular oedema (DME) severity grade, plus separate CSV files for optic disc and fovea centre coordinates; segmentation masks (TIF) for 81 images. The exact column names in the disease-grading CSV (e.g. "Image name", "Retinopathy grade", "Risk of macular edema") must be confirmed from the downloaded train/test CSVs before building the manifest.
- **DR grade definitions:** ICDR scale 0–4 (per the Data page: "classified into separate groups according to the International Clinical Diabetic Retinopathy Scale"); DME severity per image based on hard exudates near the macula centre.
- **Image resolutions and formats:** **Kowa VX-10 alpha** fundus camera, **50° FOV**, centred near the macula, **4288 × 2848 px**, JPG, ≈800 KB per image (official Data page).
- **Dataset partitions (documented on the Data page / IEEE DataPort):**
  - Disease grading: 516 images — **train 413 / test 103**, with ground-truth DR and DME labels in CSV per partition.
  - Segmentation: 81 colour fundus images with pixel-level lesion masks (microaneurysms 81, hard exudates 81, haemorrhages 80, soft exudates 40) + optic disc masks; split train/test.
  - Localization: 516 images with optic disc and fovea centre locations (train/test CSVs).
- **Patient-level identifiers:** not documented in the public description → treat as not provided; record in manifest as empty and state the limitation.
- **Known limitations:** small (516 grading images, 413 for training); single clinic in Nanded, Maharashtra, India; single camera (Kowa VX-10, 50° FOV); strong class imbalance; official test split is small (103) → not sufficient alone for model selection; no patient IDs.
- **Missing / inaccessible information:** exact CSV column names (after download); whether patient identifiers exist in the annotation files.
- **Why it matters:** Indian-population data with lesion-level and DME annotations; the smallest dataset to prepare first and useful for external/cross-dataset checks.

## 3. DeepDRiD — `DeepDRiD`

- **Official name:** DeepDRiD — Diabetic Retinopathy: Grading and Image Quality Estimation Challenge (ISBI 2020).
- **Original source:** GitHub repository https://github.com/deepdrdoc/DeepDRiD ; dataset also on Mendeley Data **DOI 10.5281/zenodo.6452623**. Reference: Liu R. et al., "DeepDRiD: Diabetic Retinopathy—Grading and Image Quality Estimation Challenge", *Patterns* 2022, 100512 — https://doi.org/10.1016/j.patter.2022.100512 (open-access copy: https://pmc.ncbi.nlm.nih.gov/articles/PMC9214346/).
- **Access / download instructions:** located under the **Investigate next** tier. The repo's README says the training/validation/external-validation data are published on GitHub for further research; the paper also points to Mendeley Data (Zenodo DOI above). Check the repo and Mendeley/DOI pages for the actual download links and size; the 2020 challenge required registration and rule acceptance, but the dataset is now released publicly. Verify the licence statement on the download page before use.
- **Licence and permitted usage:** repository `LICENSE` is **Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)** (read from `https://raw.githubusercontent.com/deepdrdoc/DeepDRiD/master/LICENSE`). Confirm the same applies to the Mendeley Data copy at download time; attribution + share-alike obligations.
- **Number of images actually obtained:** **3,662** (`train_images/*.png`, 19 Dec 2026; only the labelled training partition was downloaded — see `docs/eyescan/DATASET_ACQUISITION.md` §6). Class counts and resolutions recomputed by `build_manifest.py`; 123 duplicate-sha256 groups (251 images) recorded by `validate_dataset.py`.
- **Label format:** CSV/XLSX per split in the repo tree: `regular-fundus-training.csv`, `regular-fundus-validation.csv`, `Challenge1_labels.xlsx` (online evaluation), and UWF CSVs. Fields (per README / paper): image name/id, DR grade, image quality scores (artifact, clarity, field definition, overall quality 0/1) and source study of the image. Exact column names to verify from the files.
- **DR grade definitions:** ICDR scale 0–4 (paper Table 1: 0 no apparent retinopathy, 1 mild NPDR, 2 moderate NPDR, 3 severe NPDR, 4 PDR). Quality annotation criteria: artifact score, clarity score, field-definition score, overall quality (0 = not good enough for diagnosis of retinal diseases, 1 = good enough).
- **Image resolutions and formats:** regular fundus images, **dual view per eye** (macula-centred and optic-disc-centred, 4 images per patient per the paper); 2,000 regular images from 500 patients; 256 ultra-widefield (UWF) images from 128 patients. Resolution/file format to be confirmed on download.
- **Dataset partitions (paper):**
  - Regular: Set-A 300 patients / 1,200 images (training), Set-B 100 patients / 400 images (validation), Set-C 100 patients / 400 images (online validation / test).
  - UWF: Set-A 77 patients / 154 images; Set-B 25 / 50; Set-C 26 / 52.
  - Repo folder naming: `regular_fundus_images/{regular-fundus-training, regular-fundus-validation, Online-Challenge1&2-Evaluation}` and `ultra-widefield_images/{ultra-widefield-training, ultra-widefield-validation, Online-Challenge3-Evaluation}`.
- **Patient-level identifiers:** the dataset is organised by patient (500 patients with 4 images each) — the paper reports patient counts per set, so **patient-level grouping is possible** and must be used (avoid splitting one patient's images across sets). The exact patient id column is to be confirmed in the CSVs.
- **Known limitations:** collected in Shanghai screening projects and a Shanghai hospital (Chinese population); images acquired with the **same camera after pupil dilation** under a consistent protocol → domain gap vs non-mydriatic smartphone-based capture; dual-view and UWF subsets are different modalities (UWF is not compatible with our 5-class regular-image pipeline); quality annotations are inherently subjective (paper's own note).
- **Why it matters:** the only priority dataset with **image-quality labels** — directly relevant to our quality-assessment module — and patient-level structure.

## 4. EyePACS — `EyePACS`

- **Official name:** Diabetic Retinopathy Detection (Kaggle 2015), organised by EyePACS (California HealthCare Foundation).
- **Original source:** Kaggle competition https://www.kaggle.com/c/diabetic-retinopathy-detection/data ; EyePACS data-analysis page https://www.eyepacs.com/data-analysis (larger EyePACS research database via separate request).
- **Access / download instructions:** Kaggle account + accept the 2015 competition rules; download `train.zip` + `trainLabels.csv` (and `retinopathy_solution.csv` for the public leaderboard split) via browser or Kaggle API (`kaggle competitions download -c diabetic-retinopathy-detection`). The test archive is large and unlabelled — not needed for training. Verify archive and unpacked size before downloading (likely tens of GB; the sandbox has 18 GB free → download in a suitable environment after approval). Do not bypass Kaggle rules or redistribute.
- **Licence and permitted usage:** Kaggle competition rules apply (login + accept to read). Terms **must be verified and recorded at accept time**; research use only, no redistribution.
- **Number of images actually obtained:** **3,662** (`train_images/*.png`, 19 Dec 2026; only the labelled training partition was downloaded — see `docs/eyescan/DATASET_ACQUISITION.md` §6). Class counts and resolutions recomputed by `build_manifest.py`; 123 duplicate-sha256 groups (251 images) recorded by `validate_dataset.py`.
- **Label format:** `trainLabels.csv` with columns `image` (image file stem) and `level` (integer 0–4); 35,126 labelled training images (widely reported). `retinopathy_solution.csv` holds the public test split labels used on the 2015 leaderboard.
- **DR grade definitions:** ICDR scale 0–4 (0 No DR, 1 Mild, 2 Moderate, 3 Severe, 4 Proliferative DR).
- **Image resolutions and formats:** JPEG fundus photographs from multiple cameras; resolutions vary widely; heavily class-imbalanced; often with tilted views and variable image quality (published characterisations). Resolution statistics to be computed after download.
- **Dataset partitions:** official labelled training set (35,126); a public leaderboard test split (with `retinopathy_solution.csv`) and a hidden final test set; **no patient identifiers in the public label file** → patient-level split not possible from metadata (a known limitation).
- **Patient-level identifiers:** none in `trainLabels.csv`.
- **Known limitations:** very large; no patient ids; label noise / inter-grader disagreements known; old (2015) multi-device dataset; strong imbalance; test labels not usable for publication claims.
- **Priority:** later (large, largely redundant with APTOS for a baseline, but useful for transfer-learning robustness experiments once storage is available).

## 5. Messidor-2 — `Messidor2`

- **Official name:** Messidor-2 (Messidor-Original + Messidor-Extension).
- **Original source:** ADCIS official page and download form — https://www.adcis.net/en/third-party/messidor2/. Background: Decencière et al., "Feedback on a publicly distributed database: the Messidor database", *Image Analysis & Stereology* 33(3):231–234, 2014 (https://doi.org/10.5566/ias.1155); Abràmoff et al., *JAMA Ophthalmol* 131(3):351–357, 2013 (https://doi.org/10.1001/jamaophthalmol.2013.1743).
- **Access / download instructions:** complete the "Request access to the Messidor-2 database" form on the ADCIS page (first/last name, e-mail, organisation, country, intended use, accept licence) → a personal access link is emailed and is valid for 7 days. No anonymous download; do not share the link. The request must be made by the creator/organisation (ADCIS asks for institution and intended use).
- **Licence and permitted usage:** free of charge for **research and educational purposes**; **copy, redistribution and any unauthorised commercial use are prohibited**; publications must acknowledge the LaTIM laboratory and the Messidor program partners and cite Decencière et al. 2014 and Abràmoff et al. 2013 (exact acknowledgment text on the ADCIS page).
- **Number of images actually obtained:** **3,662** (`train_images/*.png`, 19 Dec 2026; only the labelled training partition was downloaded — see `docs/eyescan/DATASET_ACQUISITION.md` §6). Class counts and resolutions recomputed by `build_manifest.py`; 123 duplicate-sha256 groups (251 images) recorded by `validate_dataset.py`.
- **Label format:** **no official DR ground truth is distributed with Messidor-2.** The official package includes a spreadsheet with image pairing (two images per examination, one per eye). Third-party DR annotations exist (e.g. Abràmoff et al. 2013) but ADCIS explicitly says these are independent and not handled by them — any third-party labels used must be documented with source and treated as such.
- **DR grade definitions:** no official grades in the database; third-party labels follow the scale of the source study (verify before use).
- **Image resolutions and formats:** 874 examinations / 1,748 images: Messidor-Original 529 exams / 1,058 images (PNG); Messidor-Extension 345 exams / 690 images (JPG). Messidor-Extension acquired with a **Topcon TRC NW6 non-mydriatic camera, 45° FOV, macula-centred, without pharmacological dilation** (Brest University Hospital, Oct 2009–Sep 2010). Original resolution variants are described in the official documentation (verify on download).
- **Dataset partitions:** none official — any split must be created by us and documented.
- **Patient-level identifiers:** examination-level pairing is provided; no patient-level identifiers beyond examination grouping.
- **Known limitations:** no official ground truth; small; two acquisition sources; free-for-research terms forbid redistribution/commercial use → must not be used in any commercial or public redistribution.
- **Priority:** external evaluation / domain-generalisation research only after responsible annotations are in place and documented.

---

## Cross-dataset notes

- **Label mapping:** all four labelled datasets (APTOS, IDRiD, DeepDRiD, EyePACS) use the 5-level ICDR scale 0–4; a single label mapping (`0–4 → No DR, Mild NPDR, Moderate NPDR, Severe NPDR, PDR`) is documented in `licence_and_provenance.md` and must be checked against each downloaded CSV before use. Do not merge datasets with mismatched label meanings.
- **Splits:** only IDRiD, DeepDRiD define official train/test partitions (DeepDRiD defines patient-level sets); APTOS and EyePACS have no patient identifiers — any split is ours and must be recorded in `manifests/`.
- **Duplicate content:** the same image can appear in multiple public datasets; `validate_dataset.py` flags identical SHA-256 hashes across partitions and duplicates, and cross-dataset overlap must be checked before combining training sets.
- **No dataset has been downloaded or used yet; nothing here is a performance claim.**
