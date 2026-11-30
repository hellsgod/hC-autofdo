# hC AutoFDO

Automated Linux kernel AutoFDO profiling with modular workloads, weighted profile merging, recording quality analysis and reproducible desktop workload simulation.

## Motivation

I originally developed this tool for my own kernel project, [linux-hC](https://github.com/hellsgod/linux-hC). I wanted to simplify the process of creating AutoFDO profiles without having to manually record, convert and merge profiles every time I updated my kernel.

My desktop is regularly used to compile the Linux kernel and LLVM, often while I continue using the system for other tasks. However, I did not want my profiles to reflect compilation workloads alone. I also wanted to capture scheduler activity, everyday desktop usage and the transitions between load and idle.

Rather than relying exclusively on synthetic benchmarks, I prefer workloads that reflect how I actually use my systems. This is why I added a dedicated desktop workload and made the individual profiles independently recordable and configurable. Weighted merging allows me to create profiles for different usage patterns from the same recordings.

I am making the tool available as a standalone project because it may also be useful to others building their own suitably configured Linux kernels. My goal is not to claim that a particular profile is universally faster, but to make workload-specific profiling more practical and repeatable.

## Features

- Automated kernel-only perf recording and LLVM profile conversion.
- Automatic AMD and Intel PMU event selection, with manual overrides.
- Modular kernel build, LLVM build, schbench and desktop workloads.
- Workload-specific presets and weighted profile merging.
- Multiple final profiles from the same recordings.
- Automatic recording quality analysis and per-profile summaries.
- Build-ID validation, run snapshots and resumable profiling sessions.
- A standalone desktop workload for interactive Linux desktop simulation.

## Scope

I develop this tool primarily for my personal use on Arch Linux (x86-64). It should also work on other Arch-based distributions such as CachyOS and EndeavourOS. The desktop workload targets KDE Plasma Wayland. Other distributions and desktop environments have not been validated.

I intend to keep the project focused on my own profiling needs rather than turn it into a universal profiling framework or a general support platform. The supplied presets are starting points based on different usage patterns, not claims of optimal performance for every system.

## Quick start

1. Build and boot a suitable non-AutoFDO profiling kernel. Consult the Linux kernel's [AutoFDO documentation](https://docs.kernel.org/dev-tools/autofdo.html) for configuration requirements, including `CONFIG_AUTOFDO_CLANG` where applicable and DWARF debug information.
2. Install the dependencies for your selected workloads (see below).
3. Place the exact matching unstripped kernel ELF, named `vmlinux.unstripped`, beside `autofdo.sh`.
4. Copy the example configuration and adjust the paths and options for your system:

   ```sh
   cp config.conf.example config.conf
   ```

5. Prepare the desktop workload data:

   ```sh
   ./workloads/desktop-workload-v0.7.sh prepare-all
   ```

6. Check the configuration and start profiling as a normal user with sudo access:

   ```sh
   ./autofdo.sh check
   ./autofdo.sh all
   ```

By default, the `balanced` preset records schbench and the desktop workload. Leave the desktop session unlocked and unattended during recording, as the workload controls mouse input and windows.

After completion, inspect the summary and logs in the generated `runs/` directory. Use `hC-balanced.afdo` in your final kernel build. Kernel building for installation, installation and rebooting are not automated.

## Presets

I deliberately define presets by usage pattern rather than hardware class. A laptop and a desktop may be used for very similar tasks, while two desktop systems may have entirely different workloads.

| Preset | Kernel build | LLVM build | schbench | Desktop |
|---|---:|---:|---:|---:|
| `balanced` (default) | 0% | 0% | 30% | 70% |
| `development` | 46% | 29% | 10% | 15% |
| `interactive` | 0% | 0% | 20% | 80% |

- **balanced:** General desktop usage with additional emphasis on scheduler activity.
- **development:** Systems regularly compiling large projects, with additional interactive and scheduler workloads.
- **interactive:** Systems primarily used for interactive desktop tasks.
- **development-release:** Records the development workloads once and produces both development and balanced profiles.

Weights are relative integers; zero disables a workload. The default schbench duration is 270 seconds and the desktop workload duration is 1800 seconds.

```sh
./autofdo.sh all --preset development
./autofdo.sh all --preset interactive
./autofdo.sh all --preset development-release
```

| Preset | Output |
|---|---|
| `balanced` | `hC-balanced.afdo` |
| `development` | `hC-development.afdo` |
| `interactive` | `hC-interactive.afdo` |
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
sudo pacman -S --needed bash coreutils findutils grep sed gawk util-linux procps-ng python binutils perf sudo git
```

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
sudo pacman -S --needed python git tar zstd ripgrep dbus qt6-tools dolphin kate konsole ydotool libreoffice-fresh curl ffmpeg mpv vkmark glmark2
```

A working Plasma Wayland session, suitable graphics and video decoding drivers, and ydotoold with access to `/dev/uinput` are required. Check the service provided by your package. For installations providing a user unit:

```sh
systemctl --user enable --now ydotool.service
```

Brave is enabled by default. SmartGit is optional and disabled by default in the AutoFDO automation. Example AUR packages are `brave-bin` and `smartgit`; review their PKGBUILDs before installation. The browser executable may be `brave` or `brave-browser`.

LibreOffice provides Writer and Draw, curl is used for network activity, FFmpeg prepares media files, mpv plays them, vkmark provides Vulkan activity and glmark2-wayland provides OpenGL activity. Disable unused components using the `DESKTOP_ENABLE_*` settings in `config.conf`.

Package names are examples and have not been verified against live repositories. Allow sufficient free space for workload data, recordings and builds; preflight space thresholds are estimates.

## Configuration

Configuration files are trusted Bash code and are loaded in this order:

1. `defaults.conf` — general defaults.
2. `config.conf` — personal paths and settings.
3. `presets/<name>.conf` — workload-specific settings and weights.

Later settings override earlier ones. To customize preset weights, copy an existing preset to a new name and select it explicitly.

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
| `PERIOD_KERNEL`, `PERIOD_LLVM`, `PERIOD_SCHBENCH`, `PERIOD_DESKTOP` | Sampling periods for each workload. |
| `DESKTOP_ENABLE_*` | Optional desktop workload components. |
| `EXPECTED_KERNEL_SUFFIX` | Optional kernel release suffix check. Empty disables only the suffix check, not build-ID validation. |

The default source paths and LLVM prefix reflect my own linux-hC setup and may need adjustment for yours. `PERF_EVENT=auto` selects an AMD or Intel candidate; set both event and option for a manual override. `SCHBENCH_ARGS=auto` uses half the available logical CPUs (minimum one). Sampling periods may need adjustment on different hardware.

## Desktop workload

I developed the desktop workload to capture kernel activity beyond compilation and synthetic scheduler tests. It simulates interactive usage through file operations, compression, application launches, window and input activity, browser and office workloads, local network transfers, media playback and graphics workloads. It can also be run independently of AutoFDO.

Prepare the synthetic datasets:

```sh
./workloads/desktop-workload-v0.7.sh prepare-all
```

Complete existing datasets are reused. Interrupted new preparation can be retried; incomplete datasets that cannot be reused must be backed up and moved aside manually. Individual `prepare`, `prepare-heavy` and `prepare-media` commands are available for targeted preparation. Heavy preparation uses git even without SmartGit; media preparation is needed for playback.

For a short standalone run without SmartGit:

```sh
ENABLE_SMARTGIT=false DURATION=300 ./workloads/desktop-workload-v0.7.sh run
```

The standalone script enables SmartGit by default, unlike the automation. If using SmartGit, complete its initial setup in the isolated workload home first.

Synthetic data is stored in `~/.local/share/hc-desktop-workload` by default. The local HTTP server binds to loopback, although applications may independently access the internet. Graphics and hardware decoding checks are best-effort. Leave the session unlocked and unattended while the workload is running.

## Commands and advanced usage

| Command | Purpose |
|---|---|
| `check` | Check configuration, selected dependencies and prepared workload data. |
| `all` | Record, analyze, convert and merge the selected workloads. |
| `record WORKLOAD [RUN]` | Record an individual workload. |
| `resume RUN` | Continue an existing run, skipping completed recordings, conversions and merges. |
| `convert RUN` | Convert recordings into individual LLVM profiles. |
| `analyze RUN` | Generate recording quality and individual profile statistics. |
| `profile-stats RUN` | Analyze existing individual and merged profiles without recording or merging. |
| `merge RUN [--preset NAME]` | Merge existing individual profiles using the saved or explicitly selected weights. |

New runs and `check` accept `--preset NAME`. Use a new run to replace a recording. For example, to create an additional balanced profile from an existing development run:

```sh
./autofdo.sh merge runs/<run-directory> --preset balanced
```

Replace `<run-directory>` with the actual directory name. A manual merge with a different preset requires the corresponding individual profiles to exist. It writes a separate profile and summary. Use `development` or `balanced` for manual merges rather than explicitly selecting `development-release`.

The privileged branch-stack probe runs before recording, not during `check`. A successful probe does not guarantee useful samples. The script temporarily changes perf sysctls and attempts to restore them on exit. Power loss or SIGKILL may prevent restoration; manual restoration instructions are printed on failure.

## Recording quality and reproducibility

I added recording quality analysis because a successfully converted profile alone does not tell me whether the underlying recording was clean. I prefer to review the actual perf statistics before deciding whether a sampling period is appropriate.

Each recording produces raw `logs/perf-stats-WORKLOAD.txt`, stderr and a compact `analysis/perf-stats-WORKLOAD.txt`. Profile summaries include raw perf sample counts, THROTTLE and UNTHROTTLE records, LOST records, LOST_SAMPLES records and per-event reported losses where available.

Throttling events per million samples are a diagnostic ratio, not a missing-sample percentage. A LOST record may represent multiple missing events. LLVM function sample weights are distinct from raw perf sample counts. Warnings do not automatically invalidate a profile.

### Function-level profile analysis

I use function-level statistics to understand how different workloads and merge weights shape the resulting profiles. Each merge includes the top 20 functions of its selected individual profiles and the actual merged profile in its summary.

The `analysis/` directory contains `profile-stats-WORKLOAD.txt` and `profile-stats-WORKLOAD.tsv` for individual profiles, and corresponding files named after each merged preset (or `merged` for legacy unnamed profiles). The text reports include cumulative shares for the top 5, 10 and 20. The TSV files contain every positive-weight function, ranked by descending LLVM sample weight, with columns `rank`, `function`, `samples` and `share_pct`. Duplicate top-level function names are aggregated; nested inline records are not counted separately. Shares use the sum of top-level LLVM sample weights, not raw perf samples or measured CPU time.

To analyze existing profiles, including older runs, without recording or merging again:

```bash
./autofdo.sh profile-stats runs/<run-directory>
```

This regenerates standalone statistics for available profiles without rewriting existing summaries or AFDO files. The complete run directory and a compatible LLVM toolchain are required. A manual merge also produces the new summary and statistics. Differences in function weights are not evidence of a performance improvement by themselves.

### Sampling period tuning

I chose the default sampling periods based on practical profiling runs across different systems. I prefer a reliable recording over the highest possible sampling density. The defaults are:

```bash
PERIOD_KERNEL=250009
PERIOD_LLVM=120009
PERIOD_SCHBENCH=50009
PERIOD_DESKTOP=100009
```

A larger period reduces the nominal sampling frequency. If more than 1000 THROTTLE records are reported for a workload, the tool recommends increasing its corresponding `PERIOD_*` setting in `config.conf`. This is a practical advisory threshold, not an official perf limit or a measure of missing samples. The tool does not automatically change sampling periods. Review sample counts, losses and throttling together after any adjustment. On systems with consistently clean recordings, a lower period may be appropriate. For example, I use `PERIOD_DESKTOP=50009` on my Ryzen 9 9950X, while the more conservative default is better suited to my Ryzen 7 8845HS laptop.

Run snapshots include resolved settings, matching vmlinux and the desktop workload script. Metadata includes CPU topology, memory, filesystems, PCI devices when available, session type, tool versions and perf sysctl values at run creation. Workload execution output is recorded in logs. Source trees, toolchain binaries and all external desktop environment overrides are not archived. Review metadata before sharing it, as it may contain host, device and path information.

Because recording is system-wide, unrelated background applications can influence the resulting profile. Keep background activity consistent when comparing recordings, or include it deliberately when representative of the intended usage.

To process a run on another machine, copy its entire directory into `runs/` and use `convert`, `analyze` or `merge`. Set `AUTOFDO_CONVERT_LLVM_DIR` to a compatible local LLVM prefix if the original prefix differs. Do not mix kernel build IDs.

## License

I release hC-AutoFDO under the GNU General Public License, version 3 or any later version (GPL-3.0-or-later).

You are free to use, modify and redistribute this project under the terms of the license. This software is provided without warranty.

The license applies to the project source code, configuration files and documentation, including the older desktop workload scripts. External programs remain subject to their respective licenses.

See the [LICENSE](LICENSE) file for the full license terms.

### Offline profile comparison (v0.7.1)

Compare existing v0.6 TSV statistics without perf, LLVM, root privileges or the original binaries. Input runs can be anywhere, including archived runs. No input files are changed. Specify a new output directory outside both runs:

```bash
./autofdo.sh compare runs/run-a runs/run-b --preset balanced --output comparisons/a-b
./autofdo.sh compare runs/run-a runs/run-a --profile-a development --profile-b balanced --output comparisons/presets
./autofdo.sh compare runs/run-a runs/run-b --preset desktop --filter '^nap_' --output comparisons/nap
```

Labels are the exact suffixes of `analysis/profile-stats-LABEL.tsv`: workload names, merged preset names, or `merged` for legacy unnamed profiles. `--profile-a` and `--profile-b` override `--preset` independently. The default label is `balanced`. No automatic legacy preset inference is performed.

Outputs: `comparison.txt` (global metrics, context differences and top changes), `comparison.tsv` (all matching functions), and `comparison.json` (schema version 1, context, metrics and matching rows). Positive rank change means moving towards rank 1. Missing ranks are blank/null. Shares are recalculated from integer sample weights. Jaccard is intersection/union of positive-weight names; weighted overlap is the sum of minimum normalized weights; Top-20 overlap counts shared names. Filters are case-sensitive Python regular expressions and do not renormalize shares or alter global metrics. Context is read as data, not sourced as shell code. Missing metadata is unknown, not evidence of identical conditions. Merge weights are read from the matching summary where available. Differences in relative weights are not performance measurements. JSON includes recording context and run names; review before sharing.

Since v0.7.1, context output distinguishes unknown information from fields not applicable to the selected profile. Merge weights and recording quality are displayed per workload. JSON schema 1 retains its existing fields and adds `context_status` (per field and side: `known`, `unknown`, `not_applicable`) and `not_applicable_context`; `unknown_context` excludes non-applicable sides. When merge membership cannot be established from a summary, workload applicability remains conservative. `new` and `missing` refer only to positive-weight profile presence, not kernel source availability.

### Subsystem analysis (v0.8)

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
Existing profile comparisons are unchanged; subsystem comparison is not yet
integrated into the compare command.

### Subsystem refinements (v0.8.1)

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

### Multi-run analysis (v0.9)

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
`subsystem-stability.tsv`. Run numbers correspond to command-line order. All
pairwise metrics use the existing comparison algorithm. Each run contributes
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

### Multi-run report refinements (v0.9.1)

The TXT report includes aligned context and workload quality tables, original
recording weights separately from analyzed merge weights, and weighted overlap
and Jaccard matrices. Function rankings show the top 20 by mean, absolute SD
and CV. Subsystems are listed by mean and absolute SD. Use `--min-weight 0.1`
(default) to set the minimum mean percentage for the TXT CV ranking only;
valid range 0–100 inclusive. All JSON/TSV data and calculations are unchanged.
Wide tables may require horizontal scrolling for many runs.

## Offline HTML reports (v1.0)

A standalone `report.html` is generated after successful analysis, merge, resume,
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

Since v1.0.1, multi-run pairwise metrics are grouped into similarity,
function coverage, profile weight and top-20 concentration tables. HTML
numbers are formatted for readability; embedded data and TSV/JSON exports
retain their original precision. Wide tables scroll horizontally.

Since v1.0.2, percentage columns use (%) labels and multi-run stability tables show individual sortable run shares.
