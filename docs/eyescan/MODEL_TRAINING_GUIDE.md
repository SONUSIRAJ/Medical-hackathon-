# EyeScan — model training guide (five-class DR baseline)

**Milestone 3 documentation.** Code: `ml/eyescan/training/` and `ml/eyescan/evaluation/`. Tests: `tests/test_eyescan_training_eval.py` (23 tests).

> **Status (19 Dec 2026): APTOS 2019 is obtained and the first baseline has been trained and evaluated on real data** — see `MODEL_EVALUATION_REPORT.md` for the results and this file's section 7 for the exact run. A cross-dataset evaluation (IDRiD / Messidor-2) is still pending those datasets.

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
3. Training/validation split CSV (deterministic, patient-grouped when patient ids exist, label-stratified, official test partitions kept untouched; exact duplicate images by sha256 are kept in the same split; an optional held-out test split can be carved from the pool with `--test-fraction`):
   ```bash
   python ml/eyescan/training/splits.py \
       --manifest ml/eyescan/datasets/dataset_manifest.csv \
       --dataset APTOS2019 \
       --out ml/eyescan/datasets/manifests/APTOS2019_splits.csv \
       --seed 42 --val-fraction 0.15 --test-fraction 0.15
   ```
4. Quick sanity check of the manifest:
   ```bash
   python ml/eyescan/training/inspect_dataset.py --dataset APTOS2019
   ```
5. Optional but strongly recommended on CPU: precompute the deterministic preprocessing output once into a cache (git-ignored, `ml/eyescan/datasets/processed/<KEY>_<size>/`), then pass `--cache-dir` to `train_dr.py` / `evaluate.py`. That removes ~1.2 s/image of full-resolution decoding/quality/crop work from every epoch (3662 APTOS images: 334 s with 4 workers, 530 MB):
   ```bash
   python ml/eyescan/training/build_cache.py \
       --manifest ml/eyescan/datasets/dataset_manifest.csv \
       --dataset APTOS2019 \
       --out ml/eyescan/datasets/processed/APTOS2019_224 \
       --image-size 224 --workers 4
   ```
   The cache is only a speed-up: the dataset falls back to the live pipeline for any missing entry and a unit test verifies cached and uncached tensors are identical.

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

- **Resolved 19 Dec 2026:** APTOS 2019 is obtained (3,662 labelled images via the Kaggle API with the creator's competition access; only the 3,662-image `train_images/` subset was fetched because the full 10.2 GB archive did not fit beside an unpack on the 15 GB sandbox disk), the manifest is validated, a 2,644 / 468 / 550 train/val/test split exists, and the first EfficientNet-B0 baseline is trained and evaluated (see section 7).
- **Still blocked:** IDRiD (IEEE DataPort, CC BY 4.0) and Messidor-2 (ADCIS form) for cross-dataset evaluation, and a GPU run at the documented 384 px / 20 epochs.

## 7. Actual run — first APTOS 2019 baseline (19 Dec 2026)

- Manifest: `ml/eyescan/datasets/dataset_manifest.csv` (3,662 rows, validated — `APTOS2019_validation.json`; 123 duplicate-sha256 warnings).
- Split: `ml/eyescan/datasets/manifests/APTOS2019_splits.csv` — seed 42, val 0.15, **test 0.15** → 2,644 train / 468 val / 550 held-out test; 128 duplicate-hash groups merged into one split.
- Preprocessing cache: `ml/eyescan/datasets/processed/APTOS2019_224` (`build_cache.py`, 224 px default preset).
- Training command (see `config.json` for the full recorded metadata):
  ```bash
  python ml/eyescan/training/train_dr.py \
      --manifest ml/eyescan/datasets/dataset_manifest.csv --dataset APTOS2019 \
      --split-csv ml/eyescan/datasets/manifests/APTOS2019_splits.csv \
      --arch efficientnet_b0 --image-size 224 --batch-size 32 --epochs 10 \
      --early-stopping-patience 3 --loss weighted_ce --seed 42 --device cpu \
      --num-workers 2 --cache-dir ml/eyescan/datasets/processed/APTOS2019_224 \
      --output-dir ml/eyescan/runs/aptos2019_efficientnet_b0_cpu_v1
  ```
- Duration: ~141 s per epoch on 4 vCPU (CPU-only sandbox), 10 epochs, best epoch 9 on validation macro-F1 (0.719).
- Evaluation command (test split, run once):
  ```bash
  python ml/eyescan/training/evaluate.py \
      --checkpoint ml/eyescan/runs/aptos2019_efficientnet_b0_cpu_v1/best.pt \
      --manifest ml/eyescan/datasets/dataset_manifest.csv --dataset APTOS2019 \
      --split test --split-csv ml/eyescan/datasets/manifests/APTOS2019_splits.csv \
      --cache-dir ml/eyescan/datasets/processed/APTOS2019_224 --device cpu \
      --output-dir ml/eyescan/reports/aptos2019_efficientnet_b0_cpu_v1_test
  ```
- Result: test accuracy 0.804, macro F1 0.659, QWK 0.879 — details and limitations in `MODEL_EVALUATION_REPORT.md`.
- Deviation from the default recipe: **224 px / 10 epochs** instead of 384 px / 20 epochs because the sandbox has no GPU; a GPU (MPS or cloud) run at 384 px is the next training-side step.
- Evidence committed to git: runtime config contains only relative paths and small JSON/Markdown tables — the checkpoint (`ml/eyescan/runs/`), image cache (`ml/eyescan/datasets/processed/`) and model weights stay git-ignored.
