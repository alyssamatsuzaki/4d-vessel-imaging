# Part 3: 4D Gaussian Splatting Training

## 3.1 Prepare Dataset

1. Navigate to `C:\Users\elega\Documents\GitHub\4DGaussians\content\` and create a new folder named after your experiment.
2. Copy the following from your NeRF Data output into the new experiment folder:
   - `train/`
   - `transforms_train.json`
3. From any existing experiment folder in `content/`, copy the following into your new experiment folder:
   - `test/`
   - `transforms_test.json`

Your experiment folder should now contain:

```
content/[experiment_name]/
├── train/
├── test/
├── transforms_train.json
└── transforms_test.json
```

## 3.2 Training

Open `train_queue.py` and set the `TRAIN_QUEUE` list with your experiment name:

```python
TRAIN_QUEUE = [
    {"source_path": "content/[experiment_name]"},
]
```

Then run:

```bash
python train_queue.py
```

Wait for training to complete. Output will be saved to `output/[experiment_name]/`.

## 3.3 Export Point Cloud for Analysis

Open `export_numpy_queue.py` and update the following:

1. Add your experiment to the `EXPORT_QUEUE` list (around line 74):

   ```python
   EXPORT_QUEUE = [
       {"model_path": "output/[experiment_name]"},
   ]
   ```

2. Set the `BASE_JOB` base model path (line 111):

   ```python
   "model_path_base": "output/[experiment_name]",
   ```

Then run:

```bash
python export_numpy_queue.py
```

Output will be saved as `points_colored.npy` in the experiment's output folder.

---

**Previous:** [Part 2 — Preprocessing and NeRF Dataset Creation](02-preprocessing-and-nerf-dataset.md)
**Next:** [Part 4 — Biomechanical Analysis](04-biomechanical-analysis.md)
