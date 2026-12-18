# EyeScan — model training guide (five-class DR baseline)

**Milestone 3 documentation.** Code: `ml/eyescan/training/` and `ml/eyescan/evaluation/`. Tests: `tests/test_eyescan_training_eval.py` (23 tests).

> **Status: code implemented and verified with unit tests + a tiny synthetic CPU smoke test only. No dataset has been obtained and no model has been trained on real clinical data — there are no real metrics yet.** This guide is the recipe to run once APTOS 2019 / IDRiD are downloaded and the manifest is built and validated.

## 1. What the baseline is

| Choice | Value (default) | Notes |
|---|---|---|
| Task | 5-class diabetic retinopathy grading | ICDR 0 No DR, 1 Mild NPDR, 2 Moderate NPDR, 3 Severe NPDR, 4 PDR |
| Architecture | `efficientnet_b0` (torchvision, ImageNet transfer learning) | `resnet50` available via `--arch`; compare any new approach to this baseline on the same splits |
| Input | 384×384 RGB (configurable `--image-size`) | Preprocessed by the Milestone 2 pipeline (retinal crop → square → resize); ImageNet normalisation |
| Loss | weighted cross-entropy (`--loss weighted_ce`) | Inverse-frequency class weights from the training labels; `ce` and `focal` (`--focal-gamma 2`) also available |
| Optimiser | AdamW, lr 3e-4, weight decay 1e-4 | cosine schedule over the epochs |
| Augmentation (train only) | horizontal flip (p=0.5), rotation ±10°, contrast 0.9–1.1, brightness ±12 | deterministic per index/epoch from `--seed`; validation has none |
| Early stopping / best model | on validation **macro-F1**, patience 3 | saves `best.pt` with full config metadata |
| Reproducibility | `--seed 42` seeds Python, NumPy and PyTorch; `config.json` records versions, args, preprocessing config + SHA-256 hash, class weights, row counts | deterministic DataLoader generator |

Preprocessing: `--preprocess-preset default` (no enhancement) or `enhanced` (CLAHE + illumination normalisation). The chosen config dictionary and hash are stored in the run config and inside the checkpoint, so an evaluation is always traceable to the exact preprocessing.

## 2. Prerequisites (blocked until datasets exist)

1. Dataset obtained through the official channel (see `DATASET_ACQUISITION.md`; APTOS 2019 and IDRiD first) and raw files placed under `ml/eyescan/datasets/raw/<KEY>/`.
2. Manifest built and validated:
   ```bash
   python ml/eyescan/tools/build_manifest.py --dataset APTOS2019 ...   # see DATASET_ACQUISITION.md
   python ml/eyescan/tools/validate_dataset.py --dataset APTOS2019
   ```
3. Training/validation split CSV (deterministic, patient-grouped when patient ids exist, label-stratified, official test partitions kept untouched):
   ```bash
   python ml/eyescan/training/splits.py \
       --manifest ml/eyescan/datasets/dataset_manifest.csv \
       --dataset APTOS2019 \
       --out ml/eyescan/datasets/manifests/APTOS2019_splits.csv \
       --seed 42 --val-fraction 0.15
   ```
4. Quick sanity check of the manifest:
   ```bash
   python ml/eyescan/training/inspect_dataset.py --dataset APTOS2019
   ```

## 3. Commands

```bash
# Train the baseline (real run — use MPS locally for small runs, a cloud GPU for full training)
python ml/eyescan/training/train_dr.py \
    --manifest ml/eyescan/datasets/dataset_manifest.csv \
    --dataset APTOS2019 \
    --split-csv ml/eyescan/datasets/manifests/APTOS2019_splits.csv \
    --arch efficientnet_b0 --image-size 384 --batch-size 16 --epochs 20 \
    --loss weighted_ce --seed 42 --device auto \
    --output-dir ml/eyescan/runs/aptos2019_efficientnet_b0_v1

# Evaluate the best checkpoint on the held-out split (test/val as named; never tune on it)
python ml/eyescan/training/evaluate.py \
    --checkpoint ml/eyescan/runs/aptos2019_efficientnet_b0_v1/best.pt \
    --manifest ml/eyescan/datasets/dataset_manifest.csv \
    --dataset APTOS2019 --split test \
    --split-csv ml/eyescan/datasets/manifests/APTOS2019_splits.csv \
    --output-dir ml/eyescan/reports/APTOS2019_test_eval

# Export weights + model card into the git-ignored models directory
python ml/eyescan/training/export_model.py \
    --checkpoint ml/eyescan/runs/aptos2019_efficientnet_b0_v1/best.pt --version v1
```

Training outputs (`--output-dir`): `config.json`, `history.json`, `best.pt`, `best_val_metrics.json`.
Evaluation outputs: `metrics.json`, `evaluation_summary.md`, `confusion_matrix.png`.

A tiny offline smoke run (tests only, synthetic fixtures; not real training):
`--max-samples 20 --epochs 1 --image-size 64 --no-pretrained --device cpu`.

## 4. Compute: Apple MPS vs cloud GPU

- **Local small experiments (creator decision):** Apple Silicon Mac with PyTorch MPS — `--device auto` selects `mps` when available (order `cuda` → `mps` → `cpu`). Good for pipeline checks, small-subset runs and the first baseline epochs; keep `--batch-size` modest for MPS memory.
- **Full five-class training:** a **cloud GPU** is recommended (the development sandbox is CPU-only: 4 vCPU, 7.8 GB RAM, no CUDA — suitable only for tests and smoke runs). Install the CUDA build of torch/torchvision on that instance.
- Pretrained ImageNet weights are downloaded by torchvision on first use (≈21 MB for EfficientNet-B0); they are not in Git. In a network-restricted environment use `--no-pretrained` only for smoke tests, not for the real baseline.
- Checkpoints, datasets and `ml/eyescan/runs/` are not committed (see `.gitignore`). Copy final runs to the storage location the creator approves.

## 5. Rules the code enforces (from the master prompt)

- Never reports training-set metrics as test performance: `evaluate.py` evaluates the checkpoint on the named split only; no tuning happens there.
- `splits.py` keeps patient groups together where `patient_id` exists, keeps official test/val partitions, and is seeded/deterministic.
- The manifest is the record of every image (path, label, sha256); the dataset never alters source images.
- No synthetic images are used as training data; test fixtures exist only inside unit tests in temporary folders.
- Every checkpoint carries its architecture, image size, preprocessing config/hash, dataset names, epoch and validation metrics; `config.json` records library versions and seeds.
- No clinical claims: the exported model card states "research prototype — not clinically validated, not a medical device".

## 6. What is still blocked

- **Dataset access:** APTOS 2019 (Kaggle: account + rules acceptance + API token via secure card) and IDRiD (IEEE DataPort, CC BY 4.0) have not been downloaded (Milestone 1 decision 6: no large downloads before storage/access are verified).
- **No real metrics exist.** `MODEL_EVALUATION_REPORT.md` lists the required evaluation experiments with status "pending — dataset not obtained"; nothing is estimated or copied from published papers.
