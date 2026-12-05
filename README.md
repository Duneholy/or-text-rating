# OR Rating

A small macOS app for choosing a text model on OpenRouter by cost, usage, and benchmark performance.

Open the app to see the 30 most-used paid text models over the last seven days. Enter an input and output token count once to compare the estimated cost across all models.

![OR Rating comparing input and output costs for a 50,000-input-token and 2,500-output-token workload](docs/weekly-ranking.png)

## From a task to a model

1. **Enter your token budget.** The two shared inputs calculate regular input and output costs for every row. Published rates are in USD per million tokens.
2. **Sort for the task.** Use AutoBench for tool-driven workflows, HLE💎 for difficult knowledge and reasoning questions, and the two AA-Omniscience scores for factual answers.
3. **Check the details.** Hover over a column for its definition. Benchmark cells also show the provider and reasoning setting when available. Click a model to open its OpenRouter card.

![AutoBench tooltip explaining workflow completion and guardrail scoring](docs/benchmark-tooltip.png)

## Download

Get the package for your platform from [GitHub Releases](https://github.com/Duneholy/or-text-rating/releases/latest).

- **macOS 13 or later, Apple Silicon** — Open the DMG, drag **OR Rating** into **Applications**, and launch it. Requires Python 3 and curl. The app opens in a native window and refreshes on launch or with **⌘R**. The build is ad hoc signed and has no Apple notarization.
- **Windows 10 or 11, x64** — Run **OR-Rating-Windows-x64.exe**. It generates a fresh ranking and opens it in your default browser. Python is bundled. The executable has no Authenticode signature.

## Build or run on Linux

Install Python 3 with your package manager. On Debian or Ubuntu:

```sh
sudo apt install python3 python3-venv
git clone https://github.com/Duneholy/or-text-rating.git
cd or-text-rating
python3 launch.py
```

To build a standalone executable on Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install pyinstaller==6.16.0
.venv/bin/python -m PyInstaller --clean --onefile --add-data "benchmark-seed.json:." --name or-rating launch.py
./dist/or-rating
```

Build on the Linux architecture and distribution you want to target. To generate only the HTML on any platform, use `python3 launch.py --no-browser --output ranking.html`.

## Build on macOS

Install Python 3 and Apple's Xcode Command Line Tools. Run `./build.sh` to build the app or `./package-macos.sh` to build the DMG. Outputs are under `dist/`.

## Local by default

The app requests the public OpenRouter catalog and model cards. It stores the last successful ranking and recent benchmark scores in the user application-data directory. If a model card cannot be downloaded, the app uses catalog rates and recent Artificial Analysis scores when available. Cached scores show their date in the column tooltip. Token counts are calculated locally in the app and require no account or API key. The screenshots use public OpenRouter data and example token counts.

Created by [Yury Mikhno](https://github.com/Duneholy).

[MIT license](LICENSE) · [Data and benchmark attribution](NOTICE.md) · [Security policy](SECURITY.md)
