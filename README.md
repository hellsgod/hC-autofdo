# hC-AutoFDO

Automated Linux kernel AutoFDO profiling, workload-specific profile merging and offline profile analysis.

Use the interactive terminal interface for guided profiling and comparisons, or the command line for direct control and automation. Both modes use the same profiling and analysis engine and produce the same files.

- [Easy Mode – Interactive TUI](#part-i--easy-mode--interactive-tui)
- [Expert Mode – Command-Line Reference](#part-ii--expert-mode--command-line-reference)
- [Requirements and dependencies](#requirements-and-dependencies)
- [Configuration](#configuration)
- [Presets](#presets-both-modes)
- [License](#license)

## Motivation

I originally developed this tool for my own kernel project, [linux-hC](https://github.com/hellsgod/linux-hC). I wanted to simplify the process of creating AutoFDO profiles without having to manually record, convert and merge profiles every time I updated my kernel.

My desktop is regularly used to compile the Linux kernel and LLVM, often while I continue using the system for other tasks. However, I did not want my profiles to reflect compilation workloads alone. I also wanted to capture scheduler activity, everyday desktop usage and the transitions between load and idle.

Rather than relying exclusively on synthetic benchmarks, I prefer workloads that reflect how I actually use my systems. This is why I added a dedicated desktop workload and made the individual profiles independently recordable and configurable. Weighted merging allows me to create profiles for different usage patterns from the same recordings.

I am making the tool available as a standalone project because it may also be useful to others building their own suitably configured Linux kernels. My goal is not to claim that a particular profile is universally faster, but to make workload-specific profiling more practical and repeatable.

## Features

- Automated kernel-only perf recording and LLVM profile conversion.
- Automatic AMD and Intel PMU event selection, with manual overrides.
- Modular kernel build, LLVM build, schbench, desktop and gaming workloads.
- Workload-specific presets and weighted profile merging.
- Multiple final profiles from the same recordings.
- Automatic recording quality analysis and per-profile summaries.
- Build-ID validation, run snapshots and resumable profiling sessions.
- A standalone desktop workload for interactive Linux desktop simulation, with targeted window activation and configurable mouse positioning.
- Automatic sleep, screen-lock and display inhibition during profiling runs.
- Function and source-tree subsystem analysis, pairwise comparisons and multi-run stability analysis.
- Self-contained offline HTML reports and an optional interactive terminal interface (TUI).

## Scope

I develop this tool primarily for my personal use on Arch Linux (x86-64). It should also work on other Arch-based distributions such as CachyOS and EndeavourOS. The desktop workload targets KDE Plasma Wayland. Other distributions and desktop environments have not been validated.

I intend to keep the project focused on my own profiling needs rather than turn it into a universal profiling framework or a general support platform. The supplied presets are starting points based on different usage patterns, not claims of optimal performance for every system.

## Getting started (both modes)

1. Build and boot a suitable non-AutoFDO profiling kernel. See the kernel's [AutoFDO documentation](https://docs.kernel.org/dev-tools/autofdo.html) for configuration requirements, including `CONFIG_AUTOFDO_CLANG` where applicable and DWARF debug information.
2. Install the [dependencies](#requirements-and-dependencies) for your selected workloads.
3. Place the exact matching unstripped kernel ELF, `vmlinux.unstripped`, beside `autofdo.sh` (or configure `VMLINUX`).
4. Copy `config.conf.example` to `config.conf` and adjust your paths and settings. The TUI can also create and edit this file.
5. If using the desktop workload, prepare its synthetic data:

   ```sh
   ./workloads/desktop-workload-v1.1.1.sh prepare-all
   ```

Run as a normal user with sudo access for profiling. Recording commands automatically request [run inhibition](#automatic-run-inhibition). Leave the desktop session unlocked and unattended during desktop recording: the workload controls mouse input and windows. Building the final AutoFDO kernel, installing it and rebooting are not automated.

## Part I – Easy Mode – Interactive TUI

### Launch

```sh
./autofdo.sh
# Or explicitly:
./autofdo.sh tui
```

The no-argument launch requires an interactive terminal. The optional TUI uses Python's standard-library `curses` module. The TUI itself requires no additional Python packages; profiling and targeted desktop input have separate dependencies. Opening reports requires `xdg-open` and a browser; configuration editing uses `$VISUAL`, `$EDITOR` or `nano`.

| Key | Action |
|---|---|
| Up / Down | Navigate |
| Page Up / Page Down | Move by a page |
| Enter | Confirm selection |
| Esc / q | Go back or exit a menu |
| / | Search run lists |
| Space | Mark runs in multi-run selection |
| Ctrl+U | Clear text input |

### Main menu

| Menu entry | Purpose |
|---|---|
| Start new run | Select a preset and execute the complete profiling workflow. |
| Resume run | Continue an existing run using its saved configuration. |
| Manage runs | Inspect metadata, record, convert, analyze, merge and generate statistics or reports. |
| Merge profiles | Create an additional merged profile from existing individual profiles. |
| Compare profiles | Compare two profiles, including different profiles within the same run. |
| Multi-run analysis | Select multiple runs sharing a profile label and analyze stability. |
| HTML reports | Generate, refresh or open normal and redacted reports for runs and comparisons. |
| Configuration | View defaults or view/edit local configuration. |
| System check | Select a preset and check its requirements. |
| Record single workload | Start a new run recording one selected workload enabled by the chosen preset. |
| Exit | Close the TUI. |

### Your first profiling run

1. Open **Configuration** and edit the local configuration if necessary.
2. Select **System check**, then `balanced` (or another suitable preset).
3. Select **Start new run** and choose the desired preset.
4. Review the command preview and confirm execution.
5. After completion, press Enter to return to the menu. Use **HTML reports → Runs** to inspect the results.

The default balanced preset records schbench and desktop activity. The final profile is `hC-balanced.afdo` inside the new run directory. Use it in your final kernel build. See [Presets](#presets-both-modes) for other usage patterns.

### Compare existing runs

For two profiles, select **Compare profiles**, choose the first profile and run, then the second profile and run. Optionally enter a function-name regular expression. You may compare different profiles from the same run.

For several runs:

1. Select **Multi-run analysis**.
2. Choose a common profile, for example `balanced`.
3. Mark at least two distinct runs with Space. Use `/` to filter the list; selections survive changes to the filter.
4. Confirm with Enter and set the minimum mean weight for the TXT CV ranking (default `0.1%`).
5. Enter a comparison name or leave it empty for a unique automatic name.
6. Review the command and confirm. After success, choose whether to open the HTML report.

Run lists are sorted newest first using the directory timestamp, with modification time as fallback. Profiles are discovered from nonempty `analysis/profile-stats-LABEL.tsv` files; the underlying comparison commands validate their contents. Comparison directories under `comparisons/` are never reused. Different hardware and kernel versions are allowed, but differences are descriptive, not performance measurements.

### Manage and inspect results

Use **Manage runs** to inspect metadata, resume, record an individual workload, convert, analyze, generate function or subsystem statistics, merge or access HTML reports. Use **HTML reports → Comparisons** to revisit existing comparisons. Reports are generated offline and the browser is opened only on request.

Every executed command is previewed and requires confirmation. The TUI temporarily returns to the normal terminal while the command runs, shows its exit status and returns to the menu. Existing derived files may be refreshed by the original commands. The TUI does not bypass preflight checks, locking or permission handling. The preset menu reads the current weights from the same trusted configuration files as the CLI. For new single-workload runs the menu lists only workloads with positive weights. Custom presets and arbitrary archive paths can be used through Expert Mode.

## Part II – Expert Mode – Command-Line Reference

All commands remain available independently of the TUI. Run them from the project directory; substitute actual paths for the examples below.

### Command overview

| Command (after `./autofdo.sh`) | Purpose |
|---|---|
| `tui` | Launch interactive mode. |
| `--version` | Show the installed hC-AutoFDO version. |
| `help`, `-h`, `--help` | Show usage. |
| `check [--preset NAME]` | Check configuration, dependencies and prepared data. |
| `all [--preset NAME]` | Record, convert, analyze and merge selected workloads. |
| `record WORKLOAD [RUN]` | Record one workload; optionally append to an existing run. |
| `resume RUN` | Continue an existing run, skipping completed stages. |
| `convert RUN` | Convert recordings to individual LLVM profiles. |
| `analyze RUN` | Generate recording quality and individual profile statistics. |
| `profile-stats RUN` | Analyze available individual and merged profiles. |
| `subsystems RUN` | Attribute profile weights to kernel source subsystems. |
| `merge RUN [--preset NAME]` | Merge existing profiles using saved or selected weights. |
| `compare RUN_A RUN_B --output DIR` | Compare two profiles; supports profile selection and filtering. |
| `multi-compare RUN RUN [RUN ...] --output DIR` | Analyze multiple runs with a common profile. |
| `report RUN_OR_COMPARISON [--redact] [--output FILE]` | Generate a standalone HTML report. |

### Recording, resuming and merging

```sh
./autofdo.sh check --preset balanced
./autofdo.sh all                         # balanced
./autofdo.sh all --preset development
./autofdo.sh all --preset interactive
./autofdo.sh all --preset gaming
./autofdo.sh all --preset development-release
./autofdo.sh record schbench --preset balanced
./autofdo.sh record desktop runs/run-a
./autofdo.sh resume runs/run-a
./autofdo.sh convert runs/run-a
./autofdo.sh analyze runs/run-a
./autofdo.sh merge runs/run-a
./autofdo.sh merge runs/run-a --preset balanced
```

Workload names are `kernel`, `llvm`, `schbench`, `desktop` and `gaming`. New single-workload runs accept `--preset NAME`; existing runs use saved settings. The selected workload must be enabled (positive weight) in the applicable preset. Use a new run to replace a recording. A manual merge with a different preset requires the corresponding individual profiles to exist and writes a separate profile and summary. Use `development` or `balanced` for manual merges rather than explicitly selecting `development-release`.

The privileged branch-stack probe runs before recording, not during `check`. A successful probe does not guarantee useful samples. The script temporarily changes perf sysctls and attempts to restore them on exit. Power loss or SIGKILL may prevent restoration; manual restoration instructions are printed on failure.

### Resuming an interrupted run

Use `./autofdo.sh resume runs/run-a` to finish a run with its saved configuration. Keep the original recordings, workload snapshots and matching `vmlinux.unstripped` in the run directory.

- When recordings are missing, hC-AutoFDO checks the requirements of the remaining workloads and records them on the matching kernel. A zero-byte final recording needs inspection before retrying. The recorder refuses to overwrite it.
- When all recordings are present, resume skips the recording preflight, sudo, the branch-stack probe, sysctl changes and inhibition. Conversion can still take time. Keep the system awake during a long conversion.
- A missing, empty or older individual AFDO file triggers conversion from its recording. Missing or outdated perf statistics are refreshed when possible. Use `convert` to force conversion if you replaced a recording while preserving timestamps.
- Resume checks SHA-256 fingerprints of the individual profiles and their TXT and TSV statistics. It reuses a merged binary when the input fingerprints, target weights, factors and output fingerprint match. Missing summaries are rebuilt. Enabled subsystem and HTML reports are refreshed.

The first resume of a pre-1.3 run rebuilds derived statistics and merges with the configured LLVM tools because it has no verification data yet. Preserve copies of older derived files if you need those exact artifacts. Existing recordings are retained. To view an archived run, use `report`, `compare` or `multi-compare` directly.

### Automatic run inhibition

`all`, `record` and any `resume` that still needs to record automatically acquire a logind sleep/idle inhibitor and request desktop screen-lock and display/power-management inhibition through the session D-Bus. The locks are held through the entire command, including conversion and analysis where applicable, and released on exit. No polling or synthetic input is used. Run as the normal desktop user. `python-dbus` is required. Failure to acquire the logind inhibitor stops the run; unavailable desktop inhibitors produce warnings. Manual/forced sleep, lid policies and desktop-specific behavior may override inhibition. The TUI menu and analysis-only commands do not hold inhibitors.

### Recording quality and reproducibility

I added recording quality analysis because a successfully converted profile alone does not tell me whether the underlying recording was clean. I prefer to review the actual perf statistics before deciding whether a sampling period is appropriate.

Each recording produces raw `logs/perf-stats-WORKLOAD.txt`, stderr and a compact `analysis/perf-stats-WORKLOAD.txt`. Profile summaries include raw perf sample counts, THROTTLE and UNTHROTTLE records, LOST records, LOST_SAMPLES records and per-event reported losses where available.

Throttling events per million samples are a diagnostic ratio, not a missing-sample percentage. A LOST record may represent multiple missing events. LLVM function sample weights are distinct from raw perf sample counts. Warnings do not automatically invalidate a profile.

#### Function-level profile analysis

I use function-level statistics to understand how different workloads and merge weights shape the resulting profiles. Each merge includes the top 20 functions of its selected individual profiles and the actual merged profile in its summary.

The `analysis/` directory contains `profile-stats-WORKLOAD.txt` and `profile-stats-WORKLOAD.tsv` for individual profiles, and corresponding files named after each merged preset (or `merged` for legacy unnamed profiles). The text reports include cumulative shares for the top 5, 10 and 20. The TSV files contain every positive-weight function, ranked by descending LLVM sample weight, with columns `rank`, `function`, `samples` and `share_pct`. Duplicate top-level function names are aggregated; nested inline records are not counted separately. Shares use the sum of top-level LLVM sample weights, not raw perf samples or measured CPU time.

To analyze existing profiles, including older runs, without recording or merging again:

```bash
./autofdo.sh profile-stats runs/<run-directory>
```

The small `analysis/*.state.json` files store verification data for statistics and merges. Deleting them forces regeneration on the next resume. An explicit `merge` always runs the merger and can reuse verified individual statistics. The raw LLVM text dumps are for inspection only. Use `profile-stats` to force a fresh export from the binaries.

The `profile-stats` command regenerates standalone statistics for available profiles without rewriting existing summaries or AFDO files. The complete run directory and a compatible LLVM toolchain are required. A manual merge also produces the new summary and statistics. Differences in function weights are not evidence of a performance improvement by themselves.

#### Sampling period tuning

I chose the default sampling periods based on practical profiling runs across different systems. I prefer a reliable recording over the highest possible sampling density. The defaults are:

```bash
PERIOD_KERNEL=250009
PERIOD_LLVM=120009
PERIOD_SCHBENCH=50009
PERIOD_DESKTOP=100009
PERIOD_GAMING=100009
```

A larger period reduces the nominal sampling frequency. If more than 1000 THROTTLE records are reported for a workload, the tool recommends increasing its corresponding `PERIOD_*` setting in `config.conf`. This is a practical advisory threshold, not an official perf limit or a measure of missing samples. The tool does not automatically change sampling periods. Review sample counts, losses and throttling together after any adjustment. On systems with consistently clean recordings, a lower period may be appropriate. For example, I use `PERIOD_DESKTOP=50009` on my Ryzen 9 9950X, while the more conservative default is better suited to my Ryzen 7 8845HS laptop.

Run snapshots include resolved settings, matching vmlinux and the active desktop and gaming workload scripts. Metadata includes CPU topology, memory, filesystems, PCI devices when available, session type, tool versions and perf sysctl values at run creation. Workload execution output is recorded in logs. Source trees, toolchain binaries and all external desktop environment overrides are not archived. Review metadata before sharing it, as it may contain host, device and path information.

Because recording is system-wide, unrelated background applications can influence the resulting profile. Keep background activity consistent when comparing recordings, or include it deliberately when representative of the intended usage.

To process a run on another machine, copy its entire directory into `runs/` and use `convert`, `analyze` or `merge`. Set `AUTOFDO_CONVERT_LLVM_DIR` to a compatible local LLVM prefix if the original prefix differs. Do not mix kernel build IDs.

### Subsystem analysis

After `all`, `resume`, `merge`, `analyze` or `profile-stats`, the tool attempts
source-tree attribution of all available function-statistics TSVs. Set
`GENERATE_SUBSYSTEM_STATS=false` in config.conf to disable automatic analysis.
Manual analysis remains available:

```bash
./autofdo.sh subsystems runs/<run-directory>
```

Requires the matching unstripped vmlinux, recorded Build ID, readelf, and
`llvm-nm` and `llvm-symbolizer` in the configured LLVM toolchain. No additional
Python packages are required. `AUTOFDO_CONVERT_LLVM_DIR` can override the saved
LLVM directory for manual analysis. Automatic failure is nonfatal.

Exact text symbol names are matched in one batch across all profiles. DWARF
StartFileName is preferred over FileName. Recognized kernel source paths are
classified by directory, with specific prefixes taking priority. All candidate
addresses must resolve to the same subsystem for a duplicate name to be assigned.
Conflicting subsystems are Ambiguous; missing symbols or incomplete source
information are Unclassified. No suffix stripping or name heuristics are used.
Source paths outside recognized versioned Linux trees or relative kernel paths
are conservatively unclassified. Directory categories are not runtime call-stack
attribution, CPU time or performance measurements.

Outputs: `analysis/subsystems-LABEL.{txt,tsv,json}`; JSON includes per-function
status, candidate addresses and paths. All weights, including unresolved ones,
remain in the denominator. `analysis/subsystem-map.json` caches mappings within
one run, keyed by Build ID, mapping schema and symbolizer version; additional
profile names are resolved on demand. Delete this cache to force a fresh mapping.


#### Subsystem comparisons and cache compatibility

Subsystem reports use aligned text columns, descriptive English labels and
more specific source-path categories for kernel core and library code.
Mapping schema 2 invalidates older caches; rerun `subsystems RUN` to refresh.
The command prints cached and newly requested function counts.
`compare` automatically includes an unfiltered subsystem comparison when both
runs have matching schema-2 reports with the correct Build ID, profile label
and exact function weights. Otherwise it reports why subsystem comparison is
unavailable and still produces the original function comparison. No LLVM tools
are needed for comparison. The additional `subsystem-comparison.tsv` and JSON
`subsystem_comparison` field include unresolved categories and percentage-point
changes. Source attribution is not CPU time or measured performance.

### Offline profile comparison

Compare existing v0.6 TSV statistics without perf, LLVM, root privileges or the original binaries. Input runs can be anywhere, including archived runs. No input files are changed. Specify a new output directory outside both runs:

```bash
./autofdo.sh compare runs/run-a runs/run-b --preset balanced --output comparisons/a-b
./autofdo.sh compare runs/run-a runs/run-a --profile-a development --profile-b balanced --output comparisons/presets
./autofdo.sh compare runs/run-a runs/run-b --preset desktop --filter '^nap_' --output comparisons/nap
```

Labels are the exact suffixes of `analysis/profile-stats-LABEL.tsv`: workload names, merged preset names, or `merged` for legacy unnamed profiles. `--profile-a` and `--profile-b` override `--preset` independently. The default label is `balanced`. No automatic legacy preset inference is performed.

Outputs: `comparison.txt` (global metrics, context differences and top changes), `comparison.tsv` (all matching functions), and `comparison.json` (schema version 1, context, metrics and matching rows). Positive rank change means moving towards rank 1. Missing ranks are blank/null. Shares are recalculated from integer sample weights. Jaccard is intersection/union of positive-weight names; weighted overlap is the sum of minimum normalized weights; Top-20 overlap counts shared names. Filters are case-sensitive Python regular expressions and do not renormalize shares or alter global metrics. Context is read as data, not sourced as shell code. Missing metadata is unknown, not evidence of identical conditions. Merge weights are read from the matching summary where available. Differences in relative weights are not performance measurements. JSON includes recording context and run names; review before sharing.

Context output distinguishes unknown information from fields not applicable to the selected profile. Merge weights and recording quality are displayed per workload. JSON schema 1 retains its existing fields and adds `context_status` (per field and side: `known`, `unknown`, `not_applicable`) and `not_applicable_context`; `unknown_context` excludes non-applicable sides. When merge membership cannot be established from a summary, workload applicability remains conservative. `new` and `missing` refer only to positive-weight profile presence, not kernel source availability.

### Multi-run analysis

```bash
./autofdo.sh multi-compare runs/run-1 runs/run-2 runs/run-3 \
    --preset balanced --output comparisons/balanced-reproducibility
```

Select at least two distinct run directories and a common profile label (`balanced`
by default; individual workload labels and legacy `merged` are also supported).
The output directory must be new and outside all input runs. Only exported
statistics and context files are needed; no root, LLVM, perf recordings or vmlinux.
Input runs are not modified. The command is manual and does not change profiling.

Outputs: `multi-comparison.txt`, `multi-comparison.json`, `pairwise.tsv`,
`weighted-overlap-matrix.tsv`, `function-stability.tsv`, and, when available,
`subsystem-stability.tsv`. Run numbers correspond to command-line order. Each run is normalized once and its top 20 are selected once. Pairwise metrics use the same definitions as `compare`. For detailed function changes between two runs, use `compare`. Each run contributes
equally after normalization to 100%; absent functions/categories contribute zero.
Presence means positive profile weight, not source availability. Standard deviation
uses n-1; CV is 100 times SD divided by mean. SD is in percentage points.
Low-weight entries may have large CV. TSV includes each run's individual share.

Subsystem stability requires valid schema-2 reports matching the Build ID, profile
label and complete function weights for every selected run. If any are missing or
stale, function analysis still works and the report explains the omission. Generate
missing reports with `subsystems RUN` on a machine with the matching vmlinux and LLVM.

Context differences and unknown fields are reported, not used to reject runs.
Different kernels, CPUs, sampling periods and workload settings are confounders;
these descriptive statistics do not establish controlled reproducibility or runtime
performance. Select comparable runs for reproducibility studies. Pairwise metrics
are not independent observations. Reports include local paths and recording context;
review before sharing.

#### Reading the multi-run report

The TXT report includes aligned context and workload quality tables, original
recording weights separately from analyzed merge weights, and weighted overlap
and Jaccard matrices. Function rankings show the top 20 by mean, absolute SD
and CV. Subsystems are listed by mean and absolute SD. Use `--min-weight 0.1`
(default) to set the minimum mean percentage for the TXT CV ranking only;
valid range 0–100 inclusive. The threshold does not affect JSON/TSV data or calculations.
Wide tables may require horizontal scrolling for many runs.

### Offline HTML reports

A standalone `report.html` is generated after successful full runs, analysis, merge, resume,
profile-stats, subsystems, compare and multi-compare operations. It uses existing
analysis files only, requires Python 3 and a modern browser, and never opens the
browser automatically. Report failures are nonfatal. TXT/TSV/JSON remain unchanged.
Set `GENERATE_HTML_REPORT=false` in `config.conf` to disable automatic reports.

```bash
./autofdo.sh report runs/<run>
./autofdo.sh report comparisons/<comparison>
./autofdo.sh report runs/<run> --redact
./autofdo.sh report runs/<run> --output /path/to/report.html
```

Manual generation works even when automatic generation is disabled. Reports are
self-contained, with no external scripts or network requests. Select a profile,
change the theme, search and sort tables, or inspect comparison matrices.
Missing or stale subsystem attribution is explicitly marked unavailable.
`--redact` removes run names and recording context (including hardware and build
IDs), writing `report-redacted.html` by default. Function names and profile data
remain visible; review before sharing. Existing HTML at the destination is replaced.

Multi-run pairwise metrics are grouped into similarity,
function coverage, profile weight and top-20 concentration tables. HTML
numbers are formatted for readability; embedded data and TSV/JSON exports
retain their original precision. Wide tables scroll horizontally.

Percentage columns use (%) labels and multi-run stability tables show individual sortable run shares.

### Standalone desktop workload

I developed the desktop workload to capture kernel activity beyond compilation and synthetic scheduler tests. It simulates interactive usage through file operations, compression, application launches, window and input activity, browser and office workloads, local network transfers, media playback and graphics workloads. It can also be run independently of AutoFDO.

Prepare the synthetic datasets:

```sh
./workloads/desktop-workload-v1.1.1.sh prepare-all
```

Complete existing datasets are reused. Interrupted new preparation can be retried; incomplete datasets that cannot be reused must be backed up and moved aside manually. Individual `prepare`, `prepare-heavy` and `prepare-media` commands are available for targeted preparation. Heavy preparation uses git even without SmartGit; media preparation is needed for playback.

For a short standalone run without SmartGit:

```sh
ENABLE_SMARTGIT=false DURATION=300 ./workloads/desktop-workload-v1.1.1.sh run
```

The standalone script enables SmartGit by default, unlike the automation. If using SmartGit, complete its initial setup in the isolated workload home first.

Synthetic data is stored in `~/.local/share/hc-desktop-workload` by default. The local HTTP server binds to loopback, although applications may independently access the internet. Graphics and hardware decoding checks are best-effort. Leave the session unlocked and unattended while the workload is running.

#### Targeted desktop input

Mouse activity targets the workload window by caption, activates it through KWin and uses bounded relative pointer corrections based on the compositor's logical cursor position. Before scrolling, the script checks focus and stacking order at the pointer. If the target cannot be verified, interaction is skipped with a warning rather than scrolling an unrelated window. One embedded Python helper handles KWin actions and input for the duration of the workload. It uses a single session D-Bus connection and blocks on a command pipe between interactions. No additional user service is installed. GPU and video window sizes are unchanged. Do not interact with the desktop during automated input; a window appearing after verification can still intercept input. Existing run snapshots retain their original workload script. No dataset regeneration is needed.

Each complete interaction uses 40 relative moves spaced by 80 ms pauses and 20 wheel steps with 100 ms pauses. The helper checks the target again before scrolling. Pointer correction is limited to eight attempts per check. The helper also waits 400 ms after each KWin action. Removing process startup costs can change the elapsed time and number of completed cycles.

Set `DESKTOP_INPUT_BACKEND` in `config.conf` or in the environment for standalone runs.

| Value | Behaviour |
|---|---|
| `auto` (default) | Check the installed ydotool client with two zero-delta commands sent to a private test socket. Use the daemon socket if the packets match and connection succeeds. Otherwise use the CLI. |
| `socket` | Require a compatible client and a working daemon socket. Fail on startup if either check fails. |
| `cli` | Run ydotool for each move and wheel step. KWin and pauses still use the persistent helper. |

The socket path follows `YDOTOOL_SOCKET`, then `$XDG_RUNTIME_DIR/.ydotool_socket`, then `/tmp/.ydotool_socket` when no runtime directory is set. Both paths use ydotoold. The native event encoding follows the Linux [ydotool client](https://github.com/ReimuNotMoe/ydotool/blob/master/Client/ydotool.c) and [mousemove implementation](https://github.com/ReimuNotMoe/ydotool/blob/master/Client/tool_mousemove.c). A send error during an interaction aborts the workload to prevent duplicate input. Use `cli` for a new run if the installed daemon is incompatible.

#### KWin automation and recording context

When Brave stays open across cycles, the helper checks for its workload window before the first maximize request. If it is missing, the helper checks again every 100 ms for up to three seconds. A ready window incurs no extra sleep. After a timeout the usual focus and pointer checks still apply. Later cycles skip this startup check.

The default `DESKTOP_KWIN_MODE=persistent` reuses a KWin script for window actions and pointer checks. The helper sends each command through a pending D-Bus request. After a gap of 20 seconds or more it reloads the script on demand to avoid an expired request. There is no background KWin polling. A communication timeout stops the run to avoid repeating an uncertain action. If needed, set `DESKTOP_KWIN_MODE=legacy` in `config.conf` to load a script per action. Both modes use the same application sequence, input settings and GPU benchmarks. A single monitor per GPU benchmark checks new log output once per second.

Check `logs/record-desktop.log` for the input backend, KWin mode and final `Desktop input:` line. Compare `loads` (script loads) with `requests` (actions and pointer checks). Check `skips` and the number of moves and scrolls alongside completed cycles. The value `helper_cpu_s` covers only the input helper's CPU time. KWin, GPU monitoring and applications are excluded.

Outside the perf recording, hC-autofdo saves available startup context (uptime, memory, swap, zram and filesystem) in `analysis/desktop-before.json` and extracts completion statistics into `analysis/desktop-after.json`. Both are also appended to `metadata.txt`. Review mount options in the raw files before sharing. Comparison reports include selected context fields when available.

Per-application pointer targets can be overridden in `config.conf` (or via environment for standalone runs). Values are X:Y percentages of window geometry, each from 10 to 90. The original v0.7 mouse movement amplitudes are restored; the pointer is repositioned and verified before scrolling. Targets are geometric estimates, not UI element detection.

```bash
SCROLL_TARGET_BRAVE="55:60"
SCROLL_TARGET_DOLPHIN="65:60"
SCROLL_TARGET_KATE="60:55"
SCROLL_TARGET_WRITER="50:55"
SCROLL_TARGET_DRAW="45:55"
SCROLL_TARGET_SMARTGIT="50:30"
```

### Gaming workload

The gaming workload runs Xonotic SDL in a temporary user directory with local bot matches, automatic spectating and map rotation. It targets basic gaming-related kernel activity, not FPS benchmarking or comprehensive coverage of modern Vulkan/Proton games. No performance gain is guaranteed. It requires hardware-accelerated OpenGL and a working Wayland session. Install Xonotic only if gaming is enabled:

```bash
sudo pacman -S --needed xonotic
./autofdo.sh check --preset gaming
./autofdo.sh all --preset gaming
```

Prepare the desktop dataset first as for balanced. The default recording budget is approximately 64.5 minutes (30 gaming, 30 desktop, 4.5 schbench), excluding setup and analysis. The session must remain unlocked and unattended. Gaming settings are read from the main `config.conf` and snapshotted with the workload script. No separate gaming configuration is needed in integrated mode.

| Setting | Default |
|---|---|
| `GAMING_DURATION` | 1800 seconds |
| `PERIOD_GAMING` | 100009 |
| `XONOTIC_RESOLUTION` | 720p (also 1080p, 1440p, 2160p, native or WIDTHxHEIGHT) |
| `XONOTIC_FULLSCREEN` | 1 (required for native) |
| `XONOTIC_FPS` | 60 |
| `XONOTIC_QUALITY` | normal (omg, low, med, normal, high, ultra, ultimate) |
| `XONOTIC_BOTS` | 8 |
| `XONOTIC_MATCH_MINUTES` | 5 |
| `XONOTIC_SPECTATE_DELAY` | 10 seconds |
| `XONOTIC_MAPS` | afterslime darkzone glowplant stormkeep warfare xoylent |

For a standalone smoke test, use `DURATION=60 XONOTIC_MATCH_MINUTES=1 ./workloads/gaming-workload-v0.2.sh run`. Standalone mode still accepts an optional gaming.conf and environment overrides. Integrated engine logs are stored in the run's logs directory. Actual resolution and renderer are reported by the engine; check the log to confirm hardware acceleration. The workload disables public server and player statistics settings but does not enforce network isolation.

To record only gaming, use `./autofdo.sh record gaming --preset gaming`. The existing run workflow supports recording, conversion, analysis, resume, merging and reports. A full gaming merge requires all three enabled profiles. The individual gaming profile uses the analysis label `gaming-workload` to distinguish it from the merged `gaming` preset; its raw AFDO remains `profiles/gaming.afdo`. Older runs without gaming remain supported.

## Presets (both modes)

I deliberately define presets by usage pattern rather than hardware class. A laptop and a desktop may be used for very similar tasks, while two desktop systems may have entirely different workloads.

| Preset | Kernel build | LLVM build | schbench | Desktop | Gaming |
|---|---:|---:|---:|---:|---:|
| `balanced` (default) | 0% | 0% | 30% | 70% | 0% |
| `development` | 46% | 29% | 10% | 15% | 0% |
| `interactive` | 0% | 0% | 20% | 80% | 0% |
| `gaming` | 0% | 0% | 15% | 25% | 60% |

- **balanced:** General desktop usage with additional emphasis on scheduler activity.
- **development:** Systems regularly compiling large projects, with additional interactive and scheduler workloads.
- **interactive:** Systems primarily used for interactive desktop tasks.
- **gaming:** Gaming-oriented activity complemented by desktop and scheduler workloads. The weights are an experimental starting point, not a measured optimum.
- **development-release:** Records the development workloads once and produces both development and balanced profiles.

Weights are relative integers; zero disables a workload. The default schbench duration is 270 seconds and the desktop workload duration is 1800 seconds.
The desktop duration can be overridden for any preset with `DESKTOP_DURATION=3600` in `config.conf` (seconds). Existing runs retain their saved configuration when resumed.



| Preset | Output |
|---|---|
| `balanced` | `hC-balanced.afdo` |
| `development` | `hC-development.afdo` |
| `interactive` | `hC-interactive.afdo` |
| `gaming` | `hC-gaming.afdo` |
| `development-release` | `hC-development.afdo` and `hC-balanced.afdo` |

I use `development-release` to generate both profiles for linux-hC without repeating the profiling session. Each profile has a separate `summary-<preset>.txt`. The release preset reuses the same converted individual profiles for both merges; it does not repeat the recordings. Its balanced weights are saved at run creation.

## Requirements and dependencies

The running kernel must support the selected PMU event and branch-stack recording. The build ID of `vmlinux.unstripped` must match the running kernel; a matching kernel release name alone is insufficient.

### System requirements

I have chosen the following hardware guidelines as a practical baseline for the project, rather than as enforced hardware limits. Older or less powerful systems may work with individual adjustments, but supporting them is not a primary goal.

| Component | Suggested minimum | Recommended |
|---|---|---|
| CPU | x86-64, 4 cores / 8 threads | 8 cores / 16 threads or more |
| Memory | 16 GiB | 32 GiB or more |
| Storage | SSD | NVMe SSD |
| PMU | Supported hardware branch-stack sampling | Supported AMD or Intel branch-stack sampling |
| Desktop environment | KDE Plasma (Wayland) | KDE Plasma (Wayland) |
| Graphics | Hardware-accelerated OpenGL | Hardware-accelerated OpenGL and Vulkan |

For `development` and `development-release`, at least 32 GiB of RAM is recommended. Actual memory requirements depend on the kernel configuration, debug information, LTO and build parallelism.

The default kernel build location is `/tmp`, commonly mounted as tmpfs on Arch Linux and CachyOS. On systems with 32 GiB of RAM or less, building on a disk-backed filesystem is strongly recommended to avoid excessive memory pressure or out-of-memory conditions. Create a suitable directory first:

```sh
mkdir -p "$HOME/build"
```

Then set the following in `config.conf`:

```bash
BUILD_ROOT="$HOME/build"
```

Ensure the directory is on a disk-backed filesystem and has sufficient free space. Systems with more RAM may benefit from tmpfs if enough memory remains for compilation and profiling. These guidelines do not guarantee recording quality; always inspect the summary.

### Core tools

Example Arch Linux package names:

```sh
sudo pacman -S --needed bash coreutils findutils grep sed gawk util-linux procps-ng python python-dbus python-gobject binutils perf sudo git
```

`python-dbus` is required for automatic run inhibition. `python-gobject` provides Gio and GLib for desktop workload v1.1.1 whenever KWin and application automation are enabled.

Install `schbench` when enabled (check your repositories or the AUR). `pciutils` is optional for hardware metadata.

A compatible LLVM toolchain providing `llvm-profgen` and `llvm-profdata` with kernel profiling and extbinary support is required. Set `LLVM_DIR` to its installation prefix (for example `/usr` if the packaged tools meet these requirements).

Automatic AMD event selection requires perf with libpfm support. Intel selection uses `br_inst_retired.near_taken:k`. Event availability depends on the CPU and perf build; manually configure a verified event if necessary.

### Build workloads

Required only when kernel or LLVM build workloads are enabled:

```sh
sudo pacman -S --needed base-devel time git cmake ninja clang llvm lld python bc bison flex cpio pahole openssl libelf
```

This is a starting list. Install additional dependencies required by your PKGBUILD and tc-build revision, such as Rust, bindgen or signing tools.

The kernel workload expects a clean packaging source directory containing the PKGBUILD, configuration and patches. It copies the directory to a fresh temporary location and runs `makepkg -sfc --skipinteg`. Only use trusted sources.

The LLVM workload requires a [tc-build](https://github.com/ClangBuiltLinux/tc-build) checkout containing `build-llvm.py`. It uses kernel-defconfig PGO, ThinLTO and the X86 target. Ensure that it performs a real build and that its benchmark installation does not overlap your active LLVM toolchain.

### Desktop workload

```sh
sudo pacman -S --needed python python-dbus python-gobject git tar zstd ripgrep dbus qt6-tools dolphin kate konsole ydotool libreoffice-fresh curl ffmpeg mpv vkmark glmark2
```

A working Plasma Wayland session, suitable graphics and video decoding drivers, and ydotoold with access to `/dev/uinput` are required. Check the service provided by your package. For installations providing a user unit:

```sh
systemctl --user enable --now ydotool.service
```

Brave is enabled by default. SmartGit is optional and disabled by default in the AutoFDO automation. Example AUR packages are `brave-bin` and `smartgit`; review their PKGBUILDs before installation. The browser executable may be `brave` or `brave-browser`. The desktop workload launches Brave with `--password-store=basic` and a dedicated test profile to avoid desktop keyring prompts. Do not use this test profile for personal credentials.

LibreOffice provides Writer and Draw, curl is used for network activity, FFmpeg prepares media files, mpv plays them, vkmark provides Vulkan activity and glmark2-wayland provides OpenGL activity. Disable unused components using the `DESKTOP_ENABLE_*` settings in `config.conf`.

Package names are examples and have not been verified against live repositories. Allow sufficient free space for workload data, recordings and builds; preflight space thresholds are estimates.

## Configuration

When upgrading, include the top-level `VERSION` file. The distribution ships desktop workload v1.1.1. If your local `DESKTOP_SCRIPT` still points to an earlier bundled version, remove that override or keep your own copy. Existing runs use the workload scripts saved in their run directories.

Configuration files are trusted Bash code and are loaded in this order:

1. `defaults.conf` — general defaults.
2. `config.conf` — personal paths and settings.
3. `presets/<name>.conf` — workload selection and weights.

Later settings override earlier ones. Workload durations and pointer targets belong in `config.conf`, not in the supplied presets. Existing runs retain their saved configuration when resumed. To customize preset weights, copy an existing preset to a new name and select it explicitly.

Important settings:

| Setting | Purpose |
|---|---|
| `VMLINUX` | Matching unstripped kernel ELF; defaults to `vmlinux.unstripped` beside the script. |
| `LLVM_DIR` | LLVM toolchain prefix. |
| `KERNEL_ROOT`, `KERNEL_VARIANT` | Kernel packaging source location. |
| `BUILD_ROOT` | Temporary kernel build directory parent; defaults to `/tmp`. |
| `TC_BUILD_DIR` | tc-build checkout. |
| `LLVM_BENCH_DIR` | Separate LLVM benchmark installation. |
| `PERF_EVENT`, `PERF_EVENT_OPTION` | Automatic or manual PMU event selection. |
| `SCHBENCH_ARGS` | Automatic or manual schbench arguments. |
| `PERIOD_KERNEL`, `PERIOD_LLVM`, `PERIOD_SCHBENCH`, `PERIOD_DESKTOP`, `PERIOD_GAMING` | Sampling periods for each workload. |
| `GENERATE_SUBSYSTEM_STATS`, `GENERATE_HTML_REPORT` | Enable automatic subsystem analysis and HTML reports (both enabled by default). |
| `DESKTOP_DURATION`, `GAMING_DURATION` | Workload durations in seconds (both default to 1800). |
| `DESKTOP_KWIN_MODE` | Reuse the KWin script (`persistent`, default) or load it per action (`legacy`). |
| `DESKTOP_INPUT_BACKEND` | Choose `auto`, `socket` or `cli` for desktop mouse input. |
| `SCROLL_TARGET_*` | Per-application pointer targets; see [Targeted desktop input](#targeted-desktop-input). |
| `DESKTOP_ENABLE_*` | Optional desktop workload components. |
| `EXPECTED_KERNEL_SUFFIX` | Optional kernel release suffix check. Empty disables only the suffix check, not build-ID validation. |

The default source paths and LLVM prefix reflect my own linux-hC setup and may need adjustment for yours. `PERF_EVENT=auto` selects an AMD or Intel candidate; set both event and option for a manual override. `SCHBENCH_ARGS=auto` uses half the available logical CPUs (minimum one). Sampling periods may need adjustment on different hardware.

## License

I release hC-AutoFDO under the GNU General Public License, version 3 or any later version (GPL-3.0-or-later).

You are free to use, modify and redistribute this project under the terms of the license. This software is provided without warranty.

The license applies to the project source code, configuration files and documentation, including the older desktop workload scripts. External programs remain subject to their respective licenses.

See the [LICENSE](LICENSE) file for the full license terms.
