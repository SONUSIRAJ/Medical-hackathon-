# EyeScan — dataset licences (summary)

Mirror of the operational record in `ml/eyescan/datasets/licence_and_provenance.md`. **No dataset has been downloaded yet.** Licences below are taken from the official sources; items marked *verify* must be re-checked on the source page when accepting/downloading and recorded in `licence_and_provenance.md`.

| Dataset | Source | Licence | What it requires of us | Verification |
|---|---|---|---|---|
| APTOS 2019 Blindness Detection | https://www.kaggle.com/competitions/aptos2019-blindness-detection/data | Kaggle competition rules | Accept competition rules; research use; no redistribution; cite the competition | *Verify* on Kaggle Rules page at accept time |
| IDRiD | https://idrid.grand-challenge.org/ (Data: https://idrid.grand-challenge.org/Data/) — download via https://ieee-dataport.org/open-access/indian-diabetic-retinopathy-image-dataset-idrid | **CC BY 4.0** | Attribute authors (Porwal et al., *Data* 2018, 3(3):25; https://doi.org/10.3390/data3030025), link licence, indicate changes | Stated on official site |
| DeepDRiD | https://github.com/deepdrdoc/DeepDRiD ; https://doi.org/10.5281/zenodo.6452623 | **CC BY-SA 4.0** (repo LICENSE) | Attribute (Liu et al., *Patterns* 2022, https://doi.org/10.1016/j.patter.2022.100512); ShareAlike for adapted material | Repo LICENSE verified; confirm on dataset download page |
| EyePACS / Kaggle 2015 | https://www.kaggle.com/c/diabetic-retinopathy-detection/data | Kaggle competition rules | Accept rules; research use; no redistribution; cite the 2015 Kaggle competition / EyePACS | *Verify* on Kaggle Rules page at accept time |
| Messidor-2 | https://www.adcis.net/en/third-party/messidor2/ | Free for research/education; **no copy, redistribution or commercial use** | Request access via ADCIS form; use acknowledgment text (LaTIM + Messidor partners); cite Decencière et al. 2014 and Abràmoff et al. 2013 | Stated on official ADCIS page |

## Practical rules for this project

1. **Never commit** raw data, processed images, archives or label files — `ml/eyescan/datasets/raw/` and `processed/` are git-ignored.
2. **Never redistribute** any of these datasets (all five restrict redistribution in some form; Messidor-2 forbids it explicitly).
3. **Messidor-2 is off-limits for any commercial use** and has **no official DR ground truth**; treat as external-evaluation only, with any third-party labels documented.
4. **DeepDRiD ShareAlike:** if we publish derived/processed versions of its images, apply CC BY-SA 4.0 to the adapted material. Model weights are not automatically adapted material, but check before publishing anything derived from the images.
5. **IDRiD:** CC BY 4.0 attribution must appear in any report or publication using it.
6. **Kaggle datasets (APTOS, EyePACS):** terms depend on the Rules page shown after login. Verify before using the data for training and before publishing results, and record the finding in `licence_and_provenance.md`.
7. When a dataset is downloaded, record date, archive name/size, archive `sha256`, and actual licence text/screenshot reference in `licence_and_provenance.md`.

## Grade scale used

All four labelled datasets (APTOS 2019, IDRiD, DeepDRiD, EyePACS) use the ICDR 0–4 scale:
0 No DR · 1 Mild NPDR · 2 Moderate NPDR · 3 Severe NPDR · 4 Proliferative DR.
Any other annotation scheme (e.g. Messidor-2 third-party labels) must not be merged without a documented mapping.
