# OR Rating

A small macOS app for choosing a text model on OpenRouter by cost, usage, and benchmark performance.

Open the app to see the 30 most-used paid text models over the last seven days. Enter an input and output token count once to compare the estimated cost across all models.

![OR Rating comparing input and output costs for a 50,000-input-token and 2,500-output-token workload](docs/weekly-ranking.png)

## From a task to a model

1. **Enter your token budget.** The two shared inputs calculate regular input and output costs for every row. Published rates are in USD per million tokens.
2. **Sort for the task.** Use AutoBench for tool-driven workflows, HLE💎 for difficult knowledge and reasoning questions, and the two AA-Omniscience scores for factual answers.
3. **Check the details.** Hover over a column for its definition. Benchmark cells also show the provider and reasoning setting when available. Click a model to open its OpenRouter card.

![AutoBench tooltip explaining workflow completion and guardrail scoring](docs/benchmark-tooltip.png)

## Install on macOS

You need Python 3, curl, and Apple's Xcode Command Line Tools.

```sh
./build.sh
```

Open the project's `dist` folder, drag **OR Rating.app** into **Applications**, and launch it. The app updates the ranking at startup. Click **Refresh** or press **⌘R** to fetch it again.

To generate a standalone browser snapshot, run `python3 rating.py --output ranking.html` and open the resulting file.

## Local by default

The app requests the public OpenRouter catalog and model cards. It stores the most recent ranking under `~/Library/Application Support/OR Rating/`. Token counts are calculated locally in the app and require no account or API key. The screenshots use public OpenRouter data and example token counts.

[MIT license](LICENSE) · [Data and benchmark attribution](NOTICE.md) · [Security policy](SECURITY.md)
