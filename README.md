# MARLENE

**Multi-label transfer learning for non-stationary data streams** · ICDM 2025

[Paper](https://minkull.github.io/publications/DuICDM2025.pdf) · [User guide](docs/USAGE.md)

MARLENE predicts a set of labels for each incoming example. It can learn from the target stream alone or use one or more labelled source streams.

- **BR-MARLENE** trains a binary classifier for each label and transfers information across labels and streams.
- **BRPW-MARLENE** also models how pairs of labels depend on each other. At prediction time it uses the labels predicted by BR as conditions.

## Quick start

Install a **JDK 17 or newer** and **Python 3.10 or newer**. Open a terminal in the repository root and run the bundled example.

```bash
python3 marlene.py demo
```

On Windows, use `py -3` in place of `python3`. The first run downloads three Java libraries from Maven Central and verifies their SHA-256 checksums. No Maven installation or Python packages are required.

The demo runs both methods on 120 examples with three labels. It prints the scores and saves the predictions and settings in a new directory under `results/`. Open `summary.csv` to compare the two methods.

## Run an experiment

Run both methods on the public Yeast dataset.

```bash
python3 marlene.py yeast
```

Use a labelled source stream to train BRPW before processing the target. Both files below are included in the repository.

```bash
python3 marlene.py run examples/target.arff --source examples/source.arff --method brpw
```

For your own data, put the binary labels first in a single ARFF file. Set the label count with `-C` in the relation name or with `--labels`. The runner handles the internal BR and pair inputs. It predicts each target row before reading its labels for training. Automatic drift detection is off by default.

See the [user guide](docs/USAGE.md) for the file format, multiple sources, drift settings, outputs and troubleshooting.

## Verify the installation

```bash
python3 marlene.py test
```

This command tests both learners and checks the three metrics against the Java evaluator.

## Citation

Honghui Du, Leandro L. Minku, Aonghus Lawlor and Huiyu Zhou. [Multi-Label Transfer Learning in Non-Stationary Data Streams](https://minkull.github.io/publications/DuICDM2025.pdf). IEEE International Conference on Data Mining (ICDM), 2025.
