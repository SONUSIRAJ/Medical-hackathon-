# EyeScan — dataset acquisition guide

**Status:** Milestone 1. **Nothing has been downloaded yet.** This document lists the exact steps for obtaining each dataset legitimately, what the creator must do, how storage is verified before any large download, and how to build and validate the manifest once files are in place.

Per the approved plan (19 Dec 2026):
- Start with **APTOS 2019** and **IDRiD**; investigate **DeepDRiD** next.
- **Do not download large datasets until storage and access requirements are verified.**
- No Kaggle account, API token or dataset is stored in the project or the sandbox yet.

---

## 1. Where datasets live

```
ml/eyescan/datasets/raw/<KEY>/        untouched download (git-ignored)
ml/eyescan/datasets/processed/        derived copies (git-ignored)
ml/eyescan/datasets/manifests/        split files / manifest snapshots
ml/eyescan/datasets/evaluation/       validation and evaluation reports
```

Keys: `APTOS2019`, `IDRiD`, `DeepDRiD`, `EyePACS`, `Messidor2`. Never commit raw data, processed images or archives.

## 2. Storage check before any download (required by decision 6)

Before downloading, record in this file's log:

1. Free disk on the target machine (`df -h`) — the development sandbox has **18 GB free** (Audit, Milestone 0); the creator's Mac has its own free space.
2. The archive size and unpacked size of the dataset as shown on the official page (or on first attempt with the Kaggle API).
3. Working space needed: archive + unpacked images + (later) `processed/` copies. If the total does not fit with a safety margin, use an environment with more disk (e.g. a cloud GPU instance) or delete archives after verified extraction.
4. Approval from the creator before starting a large download (APTOS first; EyePACS only after a separate check).

Suggested order once approved:
1. **APTOS 2019** — 3,662 labelled images, smallest of the two starting datasets.
2. **IDRiD** — 516 images (413 train / 103 test grading) + masks; small.
3. **DeepDRiD** — investigate (2,000 regular + 256 UWF images).
4. **Messidor-2** — external evaluation; requires the ADCIS request form (creator action).
5. **EyePACS** — largest (35,126 labelled images); defer until storage is verified.

---

## 3. Dataset-by-dataset instructions

### 3.1 APTOS 2019 (`APTOS2019`) — start here

**Source:** https://www.kaggle.com/competitions/aptos2019-blindness-detection/data

**What the creator must do:**
1. Sign in to a Kaggle account (and be willing to accept the competition's rules — the rules text is the licence basis; see `DATASET_LICENCES.md`).
2. Open the competition page → **Join the competition / accept the rules**.
3. Option A (recommended for the automated path): create a Kaggle API token — Kaggle → Account → *Settings* → *API* → **Create New Token** (downloads `kaggle.json`). Do **not** paste it in chat: when the download step is approved I will send a secure input card; the token goes into the card and is used only by the command that needs it.
4. Option B (manual): download the competition data zip from the page in a browser and attach it to the task chat (or place it on your machine), and I will unpack it under `ml/eyescan/datasets/raw/APTOS2019/`.

**Commands once the token is available (run by the agent only after approval):**
```bash
pip install kaggle
mkdir -p ~/.kaggle && chmod 700 ~/.kaggle      # token file written with 600 permissions, never committed
kaggle competitions download -c aptos2019-blindness-detection -p ml/eyescan/datasets/raw/APTOS2019/
cd ml/eyescan/datasets/raw/APTOS2019 && unzip -q aptos2019-blindness-detection.zip && rm aptos2019-blindness-detection.zip
```

**Expected layout after unpack:**
```
ml/eyescan/datasets/raw/APTOS2019/train_images/<id_code>.png
ml/eyescan/datasets/raw/APTOS2019/train.csv            (id_code, diagnosis)
ml/eyescan/datasets/raw/APTOS2019/sample_submission.csv
```

**Build the manifest (after download):**
```bash
python ml/eyescan/tools/build_manifest.py \
    --dataset APTOS2019 \
    --images-dir ml/eyescan/datasets/raw/APTOS2019/train_images \
    --labels-csv ml/eyescan/datasets/raw/APTOS2019/train.csv \
    --id-column id_code --label-column diagnosis \
    --partition train \
    --source "Kaggle aptos2019-blindness-detection"

python ml/eyescan/tools/validate_dataset.py --dataset APTOS2019 \
    --scan-dir ml/eyescan/datasets/raw/APTOS2019/train_images \
    --json-out ml/eyescan/datasets/evaluation/APTOS2019_validation.json
```

**Notes:**
- No official patient-level split or patient ids exist — our split (train/val/test) is created in Milestone 3 from this manifest and saved under `manifests/`, with the limitation documented.
- Class counts after download are computed by `build_manifest.py` (published counts: 1,805 / 370 / 999 / 193 / 295 for classes 0–4).
- Test labels are not public; no evaluation claims will be made on the hidden test set.

### 3.2 IDRiD (`IDRiD`) — second

**Source:** https://idrid.grand-challenge.org/ (Data page: https://idrid.grand-challenge.org/Data/) → download link on IEEE DataPort: https://ieee-dataport.org/open-access/indian-diabetic-retinopathy-image-dataset-idrid

**What the creator must do:**
1. Open the IEEE DataPort entry (an IEEE account/DataPort registration may be required — check the page) and accept the dataset's terms; the official site declares the dataset **CC BY 4.0**.
2. Download the Disease Grading files (required first), and optionally Segmentation and Localization archives.
3. Either download in a browser and attach the archive(s) to the task chat, or (if the DataPort provides a direct link/token for your account) share it through the secure card — never in chat.
4. Place unpacked folders under `ml/eyescan/datasets/raw/IDRiD/` preserving the archive's structure (e.g. `1. Original Images/a. Training Set/`, `2. Groundtruths/...`). Do not rename the official train/test images.

**Expected layout (from the official archive naming; confirm after unpack):**
```
ml/eyescan/datasets/raw/IDRiD/1. Original Images/
    a. Training Set/IDRiD_XXX.jpg ...        (413 images)
    b. Testing Set/IDRiD_XXX.jpg ...         (103 images)
ml/eyescan/datasets/raw/IDRiD/2. Groundtruths/
    a. IDRiD Disease Grading/...Training Labels.csv, ...Testing Labels.csv
    (and segmentation masks, localization CSVs)
```

**Build the manifest** (adjust the CSV path and exact column names after reading the official CSV header; the tool accepts any column names):
```bash
python ml/eyescan/tools/build_manifest.py \
    --dataset IDRiD \
    --images-dir "ml/eyescan/datasets/raw/IDRiD/1. Original Images/a. Training Set" \
    --labels-csv "<path to IDRiD_Disease Grading_Training Labels.csv>" \
    --id-column "Image name" --label-column "Retinopathy grade" \
    --partition train \
    --source "IDRiD (IEEE DataPort)"
```
Then the same for the test partition (`--partition test` and the testing labels CSV). Validate with `validate_dataset.py --dataset IDRiD` (add `--scan-dir` per partition folder if needed).

**Notes:**
- 516 images total; 413 train / 103 test for disease grading (official).
- Captured with Kowa VX-10 alpha, 50° FOV, 4288×2848 JPG (~800 KB each).
- DME grades are in the same CSV; not used for the 5-class task but keep the column recorded in the manifest later if needed.
- Patient ids are not documented → record as empty and state the limitation.

### 3.3 DeepDRiD (`DeepDRiD`) — investigate next

**Sources:** https://github.com/deepdrdoc/DeepDRiD and Mendeley Data / Zenodo DOI https://doi.org/10.5281/zenodo.6452623 ; paper https://doi.org/10.1016/j.patter.2022.100512 (https://pmc.ncbi.nlm.nih.gov/articles/PMC9214346/).

**Investigation checklist (before any download):**
- Open the GitHub repo tree (`regular_fundus_images/` and `ultra-widefield_images/`) and the Mendeley Data page; record: total size, file listing, licence text on the dataset page (repo LICENSE is CC BY-SA 4.0), download method (Git LFS? individual links? Mendeley dataset download).
- Confirm the CSV columns in the training/validation CSVs and the `Readme.docx` (labels, quality scores, patient id, view type).
- Confirm whether the dataset should be handled as **dual-view per eye** (4 images per patient: macula + disc centred per eye) — our manifest supports one row per image with a `eye` field, and a `partition` recorded from the official sets; patient id must be captured for patient-level grouping.
- Decide how UWF images (256) fit: they are a different modality and are not part of the 5-class regular-image baseline; keep them documented only.

Official partitions (paper): regular Set-A 1,200 images/300 patients (train), Set-B 400 images/100 patients (val), Set-C 400 images/100 patients (test); UWF Set-A 154 / Set-B 50 / Set-C 52 images.

**Provisional manifest commands** (confirm column names after download):
```bash
python ml/eyescan/tools/build_manifest.py \
    --dataset DeepDRiD \
    --images-dir ml/eyescan/datasets/raw/DeepDRiD/regular_fundus_images/regular-fundus-training/Images \
    --labels-csv ml/eyescan/datasets/raw/DeepDRiD/regular_fundus_images/regular-fundus-training/regular-fundus-training.csv \
    --id-column "<image id column>" --label-column "<DR grade column>" \
    --patient-column "<patient id column>" \
    --partition train --source "DeepDRiD (GitHub / Mendeley Data)"
```
Do the same for validation (`--partition val`) and the labelled evaluation set (`--partition test`). **Do not use unlabelled online-challenge evaluation images as labelled test data.**

**Notes:**
- Contains **image-quality annotations** (artifact, clarity, field definition, overall quality) — valuable for the quality module later; the manifest currently stores the DR grade only; quality labels will be added in a later milestone's manifest extension if needed.
- Acquisition was with pupil dilation + one camera → domain gap vs non-mydriatic smartphone capture.

### 3.4 Messidor-2 (`Messidor2`) — external evaluation, creator action required

**Source:** https://www.adcis.net/en/third-party/messidor2/

**What the creator must do:**
1. Complete the "Request access to the Messidor-2 database" form on the ADCIS page with first/last name, e-mail, organisation/institution, country, intended use (e.g. "research: evaluation of a research-grade diabetic retinopathy screening model"), and accept the licence.
2. The personal access link is emailed and is valid for **7 days** — download promptly after receipt; do not share or commit the link.
3. Download the Messidor-2 archive(s) and place them under `ml/eyescan/datasets/raw/Messidor2/`.

**Important caveats:**
- **No official DR ground truth** is distributed: the official package contains the images plus a pairing spreadsheet (two images per examination, one per eye). Third-party DR annotations exist (e.g. Abràmoff et al. 2013) but ADCIS states they are independent. Do not calculate performance against unofficial labels without recording their source and limitation; this decision belongs to the creator.
- Free for research/education; **no redistribution, no commercial use**; acknowledgment text on the ADCIS page must be used in publications.
- 874 examinations / 1,748 images; no official train/test split; no patient-level ids beyond examination grouping.

### 3.5 EyePACS (`EyePACS`) — later, large

**Source:** https://www.kaggle.com/c/diabetic-retinopathy-detection/data (EyePACS: https://www.eyepacs.com/data-analysis)

**What the creator must do (when we reach it):**
1. Sign in to Kaggle; open the 2015 "Diabetic Retinopathy Detection" competition; accept the competition rules (licence terms apply — record them).
2. Kaggle API token (secure card) or manual download of `train.zip` + `trainLabels.csv`.
3. **Storage check first:** the archive is large; unpacked size plus `processed/` must fit. With the sandbox at 18 GB free this is a cloud/environment task, not a sandbox download, unless it fits after measuring.

**Manifest command (after download):**
```bash
python ml/eyescan/tools/build_manifest.py \
    --dataset EyePACS \
    --images-dir ml/eyescan/datasets/raw/EyePACS/train \
    --labels-csv ml/eyescan/datasets/raw/EyePACS/trainLabels.csv \
    --id-column image --label-column level \
    --partition train --source "Kaggle diabetic-retinopathy-detection (2015)"
```
No patient ids exist in `trainLabels.csv` → state the limitation; no patient-level split possible.

---

## 4. What the creator needs to do (short list)

| Dataset | Creator action | Agent action after approval |
|---|---|---|
| APTOS 2019 | Sign in to Kaggle and accept the competition rules; then either supply a Kaggle API token through the secure card, or upload the downloaded zip to the task chat | Download / unpack, verify storage, build + validate manifest |
| IDRiD | Open the IEEE DataPort entry (account if required), accept terms, download the grading archive(s); upload to task chat or place locally | Unpack, verify licence/CSV columns, build + validate manifest |
| DeepDRiD | No action yet — investigation only | Document sizes/columns/licence; report before download |
| Messidor-2 | Submit the ADCIS access form (needs your institution and intended use) | Download within 7 days of the link; document label caveat |
| EyePACS | Decide if/when to use; Kaggle rules + token when we get there | Storage check first; build manifest |

## 5. After download — checklist

1. Record the download date, archive name/size and `sha256` of the archive in `licence_and_provenance.md`.
2. Build the manifest (`build_manifest.py`) → `dataset_manifest.csv` + `dataset_statistics.json`.
3. Validate (`validate_dataset.py`) — must exit 0; save the JSON report in `evaluation/`.
4. Record actual class counts, resolution range, skipped rows and any duplicates in `dataset_statistics.json` (tool-generated) and in `dataset_registry.md` (images obtained count).
5. Only then move to Milestone 2/3 (preprocessing, splits, training).

---

## 6. Acquisition log (real, append-only)

### 2026-12-19 — APTOS 2019 (`APTOS2019`) obtained

- **Creator action:** chose "Provide Kaggle access for APTOS" on task #2; entered a Kaggle API token through the secure input card (never persisted in the repo or notes); accepted the APTOS 2019 competition rules on Kaggle.
- **Storage check (before download, per decision 6):** `df -h` → 30 GB filesystem, **15 GB free**. Kaggle API reported the full competition archive as **10,215,289,875 bytes (10.2 GB)** — too large to hold beside its unpack. Solution: fetched only the labelled part by HTTP range reads of the remote ZIP central directory: `train_images/` (3,662 PNG, **8.60 GB** uncompressed) + `train.csv` (54,948 bytes). Test images (unlabelled) were not downloaded. Free space afterwards: 6.8 GB.
- **Tooling:** Kaggle CLI 2.2.5 in `/tmp/audit-venv` (not a project dependency); token supplied per command via environment variable.
- **Integrity checks:** every file decoded by `build_manifest.py`; 3,662 rows written, **0 label rows skipped**; class counts 0: 1805, 1: 370, 2: 999, 3: 193, 4: 295 (matches published counts); resolutions min 474×358, max 4288×2848. Manifest sha256 values recorded per image.
- **Validation (`validate_dataset.py`):** `ok: true`, files_checked 3662, missing 0, errors 0, **warnings 123** — `duplicate_hash_within_partition` (251 images share content with another image; known APTOS duplicates). JSON report: `ml/eyescan/datasets/evaluation/APTOS2019_validation.json`.
- **Split (`splits.py`, seed 42, val 0.15, test 0.15):** 2,644 train / 468 val / 550 held-out test; duplicate-hash groups merged (128) so no duplicate spans two splits. No patient ids exist in APTOS — documented limitation. File: `ml/eyescan/datasets/manifests/APTOS2019_splits.csv`.
- **Preprocessing cache:** `build_cache.py` → `ml/eyescan/datasets/processed/APTOS2019_224` (3,662 `.npz`, 530 MB, 334 s with 4 workers) — git-ignored, regenerable, identical to the live pipeline (unit-tested).
- **Archive sha256:** not applicable to a single archive (files were fetched individually from the remote ZIP); per-image sha256 values are in the manifest instead.

