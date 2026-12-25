# Running MARLENE

[README](../README.md)

## 1. Check your installation

Run these commands from the directory that contains `marlene.py`. On Windows replace `python3` with `py -3`.

```bash
java -version
javac -version
python3 --version
python3 marlene.py demo
```

Both Java commands should report version 17 or later. Python must be 3.10 or later. A JDK includes the compiler `javac`. A runtime alone will not compile the learners.

The runner downloads MOA 2018.6.0, Weka-dev 3.9.2 and Apache Commons Lang 3.12.0 on first use. It checks their SHA-256 digests and caches them in `.marlene/`. The demo and tests can then run offline. Each run compiles the current learner sources.

The bundled [target](../examples/target.arff) contains 120 ordered rows. The first two labels indicate the position of a point. From row 61, the third label switches from the upper-left to the lower-left region. The [source](../examples/source.arff) has 96 different points and keeps the original rule.

## 2. Choose a method and a stream

Run BR alone on the bundled target.

```bash
python3 marlene.py demo --method br
```

Train BRPW on the source, then predict the target. The source rows only train the model. The target rows determine the scores.

```bash
python3 marlene.py run examples/target.arff --source examples/source.arff --method brpw
```

Repeat `--source` to add more streams. Each receives a separate domain ID. Every source must use the same label names, feature names, order and types as the target. Keep the sources independent of the evaluation rows. The runner rejects identical files, but it cannot detect all overlaps.

## 3. Use your own data

Prepare a single UTF-8 ARFF file with **labels first**. The following complete example has two labels and two numeric features. Save it as `my-stream.arff`.

```text
@relation 'example: -C 2'

@attribute red {0,1}
@attribute round {0,1}
@attribute width numeric
@attribute height numeric

@data
1,0,2.1,4.8
0,1,3.2,3.1
1,1,2.0,2.1
0,0,1.2,3.5
```

```bash
python3 marlene.py run my-stream.arff --labels 2 --warmup 0 --window 4
```

- `-C 2` in the relation name means the first two columns contain the labels. You can omit `--labels` when the header declares this count. If both are present they must agree.
- Use 0 or 1 for each label. Features may be numeric or declared as `{0,1}`. The runner accepts dense and sparse ARFF records. In sparse ARFF, omitted entries are zero.
- Fill in missing values before running. Remove identifiers, future information and any copies of labels from the feature columns. Verify the label count carefully when the header lacks `-C`.
- Keep rows in time order. The runner does not shuffle them. A target row contributes to training only after its prediction. You do not need separate label, BR and pair files.

## 4. Set drift handling

| Goal | Option | Behaviour |
| --- | --- | --- |
| Run without automatic resets | Default | Process the stream continuously |
| Use a known change point | `--reset 61:3` | Predict row 61, then reset the models involving label 3 before training on that row |
| Detect changes from errors | `--drift ddm` | Use the standard DDM detector supplied by MOA |

Rows and labels are **one-based**. Separate simultaneous labels with commas, for example `--reset 61:1,3`. Repeat the option for other rows. A scheduled reset must start at row 2 or later and cannot be combined with automatic detection.

```bash
python3 marlene.py demo --source examples/source.arff --reset 61:3 --warmup 0
python3 marlene.py demo --drift ddm
```

The original experiment scripts refer to a custom DDM_OCI detector that is absent from stock MOA. The command-line runner explicitly selects continuous training or standard DDM. It does not reproduce the custom detector. The Java learners retain support for installations that supply the original two-argument DDM_OCI class. The legacy scripts in `experiments/` also use machine-specific data paths.

## 5. Read the results

The runner prints the output directory. By default it creates a fresh timestamped directory under `results/`. An explicit `--out` must point to a new directory. Paths you supply are relative to the current working directory unless absolute.

| File | Contents |
| --- | --- |
| `summary.csv` | Mean of each metric over completed seeds, one row per method |
| `runs.csv` | Each method and seed, row counts, scoring settings, scores, elapsed seconds and prediction file |
| `br-1.csv`, `brpw-1.csv` | Target row, prediction and truth for seed 1, including warmup rows |
| `config.json` | Input names and hashes, source order and command options |

Read prediction and truth columns as text to preserve leading zeros. For example, `010` means only the second label is positive. Prediction files contain ground truth. Check the data permissions before sharing them.

For a target of N rows the default warmup is `floor(N/20) + 1`. These rows train the learner and are excluded from scoring. The sliding window starts empty after warmup and grows to `max(1, floor(N/10))`. Use `--warmup 0` to score the first row and `--window W` to set a different window size.

Each G-Mean is the square root of sensitivity times specificity. If a required class is absent, that G-Mean is zero. Macro averages the per-label scores. Micro pools the counts across labels. LS computes a score across the labels of each example and averages these scores in the window. Each run averages the window values over time.

## 6. Troubleshooting

| Symptom | What to check |
| --- | --- |
| Java compiler missing or release 17 unsupported | Install a recent JDK and check both Java commands on your PATH |
| Download or hash check fails | Check access to Maven Central or GitHub and remove only the affected cache file before retrying |
| Wrong number of labels | Check the leading label columns and the relation's positive `-C` value |
| All scores are zero on a tiny stream | Inspect the class balance and increase the window size |
| Output folder exists | Omit `--out` or choose a new path |

Run the local checks and list all options with the following commands.

```bash
python3 marlene.py test
python3 marlene.py run --help
```
