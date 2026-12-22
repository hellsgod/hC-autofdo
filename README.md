# hC-AutoFDO

**Your hardware. Your workload. Your kernel.**

hC-AutoFDO records how your Linux kernel handles everyday tasks, games or large software builds. It creates a file that helps LLVM optimise the next kernel you build.

> [!IMPORTANT]
> **Recording with the supplied presets requires a graphical Wayland session.**
> Auto selects Plasma on KDE and Portable on other Wayland desktops. [Choose a desktop backend](#desktop-backends) before checking dependencies. Analysis, merging, comparisons and reports also work without Wayland.

**New to AutoFDO?** Start with [Guided profiling](#your-first-profiling-run) and choose **Balanced** for everyday use. Recording leaves your installed kernel unchanged. To use the result you need to build, install and boot a kernel with the generated profile.

[Requirements](#requirements-and-dependencies) · [First run](#your-first-profiling-run) · [Expert commands](#part-ii--expert-mode--command-line-reference) · [Presets](#presets-both-modes) · [Configuration](#configuration) · [License](#license)

## Choose your next step

| Goal | Interactive menu | Command |
|---|---|---|
| Check readiness | System readiness → Balanced | `./autofdo.sh check --preset balanced` |
| Record a first profile | Guided profiling → Balanced | `./autofdo.sh all --preset balanced` |
| Continue an interrupted session | Resume profiling | `./autofdo.sh resume runs/RUN` |
| Review a run | My profiles → View or generate HTML reports | `./autofdo.sh report runs/RUN` |
| Reopen or refresh a comparison | Compare profiles → Saved comparisons | `./autofdo.sh report comparisons/NAME` |

Replace RUN and NAME with existing directory names. Start the interactive menu with `./autofdo.sh`. See [setup](#getting-started-both-modes) before recording.

### Updating from 1.x

Keep your local `config.conf`, custom presets, `runs/` and `comparisons/`. Back up local changes before replacing program files. Check the installed version with `./autofdo.sh --version`. Existing HTML files keep their original interface until refreshed. Choose **Generate / refresh HTML** for a saved run or comparison. A comparison only needs its saved JSON. Refreshing the HTML does not trigger recording or merging.

Human-readable summaries now use the report terminology. For scripts, use JSON or TSV fields such as `jaccard_pct`, `weighted_overlap_pct` and `common`. Existing profile statistics keep their original headings until regenerated.

## New to AutoFDO? Start here!

### What does AutoFDO do?

A compiler makes choices about where to place code and when to copy a small function into its caller. AutoFDO gives it examples of which parts of the kernel ran frequently during your chosen activities. A **workload** is one such automated activity. A **preset** chooses the activities and their contributions to the final profile.

1. **Prepare.** Boot a kernel suitable for recording and keep its matching debug image.
2. **Record.** Let the tool run the activities you selected. The Linux perf tool collects samples of kernel activity.
3. **Generate.** LLVM converts the recordings into individual profiles. hC-AutoFDO combines them into one or two final files ending in `.afdo`.
4. **Build.** Use the final file when building your kernel. Install and boot that build to try it.

Performance depends on the kernel, hardware and workload. To check whether it helped, compare the kernels on tasks that matter to you.

### Which profile fits me?

| I use my computer for… | Choose | What runs with the supplied settings |
|---|---|---|
| Everyday desktop use and multitasking | **Balanced** | Desktop activity and a scheduler exercise |
| Mostly desktop applications | Interactive | Same activities with more weight on desktop use |
| Games and desktop applications | Gaming | Balanced activities plus Xonotic and optional UE5 |
| Compiling large software projects | Development | Kernel and LLVM builds plus desktop and scheduler activity |
| Building both development and everyday kernels | Development Release | One development recording session producing two profiles |

Balanced and Interactive schedule about 35 minutes of activity by default. Gaming schedules about 55 minutes. Development adds two builds of variable duration. Allow extra time for finishing a desktop cycle and processing the recordings. The [weight table](#presets-both-modes) explains the final mix. A 70% desktop weight does not mean that the desktop runs for 70% of the session.

### Can I use it?

- **Which desktop do I need?** Open a terminal in your Wayland session. Plasma uses KWin and pointer control. Portable opens real applications and scrolls inside them. Resume checks the desktop session only when desktop recording is pending.
- **Do I need linux-hC?** No. You need a compatible profiling kernel, hardware branch sampling and the exact unstripped kernel image with debug information. A distribution kernel is usable only if those requirements are met. Check [requirements](#requirements-and-dependencies) before starting.
- **What is the kernel image for?** `vmlinux.unstripped` connects recorded addresses to kernel code. Its Build ID must match the running build. Even another build with the same version string can differ.
- **Do I need root?** Start as your regular user. Recording requests sudo for temporary profiling permissions and, by default, [CPU idle polling control](#cpu-idle-polling). The [recording safeguards](#automatic-run-inhibition) also request sleep prevention.
- **Can I keep working?** Save your work first. Desktop automation controls windows and the pointer. Keep the session unlocked and leave it unattended. Unrelated activity can affect the profile.
- **How much space?** The supplied presets check for at least 5 GiB in the project filesystem or 15 GiB for development. Development also checks for 20 GiB in the kernel build area. These are minimum checks. Allow additional space for data, debug images, builds and retained runs.
- **Do I need a new profile after every update?** No fixed schedule applies. Consider re-recording after significant kernel, hardware or usage changes. A profile from another machine may represent different tasks. The exact Build ID requirement applies to interpreting recordings with their debug image.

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
- Two desktop backends with shared files and media, automatic selection and a manual override.
- Automatic sleep, screen-lock and display inhibition during profiling runs.
- Function and source-tree subsystem analysis, pairwise comparisons and multi-run stability analysis.
- Self-contained offline HTML reports and an optional interactive terminal interface (TUI).

## Scope

I develop and test hC-AutoFDO primarily on Arch Linux (x86-64) with KDE Plasma on Wayland. Portable avoids compositor-specific automation. Application behaviour and graphics support can vary across Wayland sessions. Contributions and personal adaptations are welcome.

I intend to keep the project focused on my own profiling needs rather than turn it into a universal profiling framework or a general support platform. The supplied presets are starting points based on different usage patterns, not claims of optimal performance for every system.

## Getting started (both modes)

1. Build and boot a suitable non-AutoFDO profiling kernel. See the kernel's [AutoFDO documentation](https://docs.kernel.org/dev-tools/autofdo.html) for configuration requirements, including `CONFIG_AUTOFDO_CLANG` where applicable and DWARF debug information.
2. Choose **Manage dependencies** in the TUI to review the [dependencies](#requirements-and-dependencies) for your preset. This step also works before booting the profiling kernel.
3. Place the exact matching unstripped kernel ELF, `vmlinux.unstripped`, beside `autofdo.sh` (or configure `VMLINUX`).
4. Copy `config.conf.example` to `config.conf` and adjust your paths and settings. The TUI can also create and edit this file.
5. If using the desktop workload, prepare its synthetic data:

   ```sh
   ./autofdo.sh prepare-desktop
   ```

Run as a normal user with sudo access for profiling. Recording commands automatically request [run inhibition](#automatic-run-inhibition). Leave your session unlocked and unattended. Plasma controls the pointer and windows. Both backends open applications. Building the final AutoFDO kernel, installing it and rebooting are manual steps.

### Preparing for comparable runs

For repeatable comparisons, I recommend starting each run from a fresh boot. A reboot is optional.

1. Finish setup, including desktop dataset preparation if needed, then boot the kernel you want to profile.
2. Log in and give background services a few minutes to settle. Try to wait about the same amount of time before each run.
3. Keep unrelated applications closed and pause any downloads or builds.
4. Start profiling from the TUI or command line. When comparing runs, keep the preset and workload settings the same unless you are testing a specific change.

If you run the same workload twice without rebooting, Linux may already have the files it needs in memory. The second profile can then show less filesystem and decompression activity, even with identical settings. hC-AutoFDO records uptime and cached memory before the desktop workload and leaves the system cache intact.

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

### Manage dependencies

Start with **Manage dependencies** in the main menu and choose the preset you intend to record. The same action is available after the system check in **Guided profiling** and **System readiness**. It works even when the profiling kernel or desktop data is missing. The TUI itself needs Bash, Python with curses, coreutils and flock.

1. Read the summary. **Available from configured repositories** lists missing tools with packages offered by your local pacman databases. **Manual checks** covers paths, session requirements, services and software that cannot be installed automatically. Scroll down to see the individual checks.
2. Choose **Review and install all missing packages** or **Select packages to install**. Use Space to mark packages and Enter to review. Optional UE5 tools are labelled when offered. Xonotic is only required for Gaming.
3. Check the exact command. Type `y` to continue to `sudo pacman -S --needed`, then review pacman's own package list and size. Declining the first prompt leaves packages unchanged. Only the package transaction needs sudo.
4. Review the updated list. **Open configuration** lets you correct paths or disable unused applications. **Prepare desktop dataset** is a separate action. Plasma preparation may require Git and FFmpeg even with individual activities disabled. Portable reuses the base dataset and videos and skips the Plasma application dataset.
5. Return to **System readiness** for the full preflight. Guided profiling automatically repeats its check when you return. Recording always requires a separate action.

The manager never updates the repository databases or the system, runs AUR helpers, starts services, changes drivers or downloads UE5. It uses the package sources configured on your machine. If pacman or sudo is unavailable, you can still review the list and install tools manually. Your PKGBUILD or tc-build checkout may have additional requirements. A custom LLVM directory is checked directly. Missing binaries there require checking `LLVM_DIR`. The default is now `LLVM_DIR="/usr"`. If you previously relied on the old default, set `LLVM_DIR="$HOME/clang24"` in `config.conf` before your next recording. Existing run snapshots keep their saved paths.

#### Local schbench build

If schbench is missing and pacman cannot find it in the configured repositories, choose **Build schbench locally (no sudo)** after installing curl and either GCC or Clang. The CLI equivalent is `./autofdo.sh build-schbench`. Review the source and destination, then type `y`. This step is separate from package installation.

The installer downloads [schbench.c from upstream](https://kernel.googlesource.com/pub/scm/linux/kernel/git/mason/schbench/+/6300b8f3a8922c61ea6bb2cdfa1901a42c0cc6fc/schbench.c) (GPLv2), checks its pinned SHA-256 digest before compiling and installs only the executable in `.local/bin/schbench` inside this project. No system files or shell settings change. The TUI checks dependencies again afterwards. A schbench executable on your PATH always takes precedence. Keep the local executable when updating on the same machine or rebuild it in the new project folder.

#### Desktop browser

By default, the desktop workload looks for Brave (`brave`, then `brave-browser`) and falls back to Chromium. If neither is installed, **Manage dependencies** offers `chromium` when it is available in your configured repositories. You can also choose a specific browser in `config.conf`.

| Setting | Browser activity |
|---|---|
| `DESKTOP_BROWSER=auto` | Prefer installed Brave, otherwise use Chromium. |
| `DESKTOP_BROWSER=brave` | Require Brave. |
| `DESKTOP_BROWSER=chromium` | Require Chromium, even when Brave is installed. |
| `DESKTOP_ENABLE_BRAVE=false` | Skip the browser activity entirely, including Chromium. |

Both browsers open the same three test pages with the same launch options and use the same `SCROLL_TARGET_BRAVE` coordinates. Separate test profiles in `heavy/brave-profile` and `heavy/chromium-profile` keep browser data apart. Existing desktop datasets can be reused. An explicit custom `BRAVE_BIN` takes priority in auto mode.

New runs save the selected browser for resume. If it is missing when you resume a pending desktop recording, reinstall that browser. Comparisons include the browser when desktop activity contributes to the profile. For repeatable comparisons, keep the browser consistent.

### Your first profiling run

For comparisons, see [Preparing for comparable runs](#preparing-for-comparable-runs).

1. Complete [Getting started](#getting-started-both-modes). If you prefer, the guided check can launch desktop dataset preparation when the files are missing. Open `./autofdo.sh` as your regular user.
2. Select **Guided profiling → Balanced**. The check runs without recording. It stops at the first blocking problem. Read the suggested fix, then press Enter for options. Use **Open configuration** to adjust paths or **Prepare desktop dataset** to generate test files. The check runs again when you return.
3. Review the results and any warnings. A passed check means the initial requirements were met. The privileged hardware sampling test happens at recording start. Choose **Review and start profiling** to see the active settings, planned times, filenames and command.
4. Save work, close unrelated applications and leave the session unlocked. Choose **Start profiling** when ready. Cancel is the default. Keep the terminal open, answer any sudo prompts and allow the desktop automation to finish.
5. Press Enter after the command finishes. Check the output filenames and recording notes. Choose **Open HTML report**, **Open profile directory**, **How to build with this profile** or **Recording details**. With automatic HTML disabled, generating a report remains optional.

### How long will recording take?

**Review and start profiling** opens the session preview. Recording still requires a separate **Start profiling** confirmation. Desktop, gaming and scheduler durations use the active settings, including the schbench `-r` value. Development Release builds each workload once and reuses those recordings for the second profile.

An estimated build time marked `~` uses the median of up to five recent successful recordings per build in `runs/`. One match is enough. The number in parentheses shows how many builds contributed. With no match, the preview marks that stage as variable and shows the known subtotal. Allow extra time for setup, the final desktop cycle, conversion and merging.

The estimator matches the CPU model. Kernel builds also match `KERNEL_VARIANT`, `KERNEL_ROOT`, `BUILD_ROOT` and `LLVM_DIR`. LLVM builds match `TC_BUILD_DIR` regardless of the output folder. Changed source revisions, local flags, power settings and load can affect timing even when these match. The kernel version can change between runs.

Successful workloads save elapsed seconds in `analysis/workload-durations.json` outside perf sampling. For older runs the preview reads recognised timing lines from the end of the recording logs when a perf completion line and recording or profile evidence are available. Older build-only measurements may omit setup and cleanup. Missing or unreadable history does not block profiling.

### What should I use?

For Balanced, use `runs/<your-run>/hC-balanced.afdo`. Files in the run's `profiles/` directory are intermediate inputs. For Development Release, choose the final file matching the intended use of your kernel.

An existing profile and good recording quality are separate questions. Check workloads marked Review suggested, High throttling or Loss reported before deciding whether to repeat a run. Missing statistics mean the counters are unknown. An optional missing HTML report or subsystem breakdown does not invalidate a completed merge.

For linux-hC, make the profile available to the configurator and select it for the AutoFDO build. For a compatible kernel source tree, follow the [kernel AutoFDO build instructions](https://docs.kernel.org/dev-tools/autofdo.html). Enable `CONFIG_AUTOFDO_CLANG` and pass `CLANG_AUTOFDO_PROFILE` with the absolute file path to your LLVM build. Install using your usual process, keep a working boot entry and reboot.

### Main menu

| Entry | Purpose |
|---|---|
| Guided profiling | Choose a use case, check requirements and review a recording before starting. |
| Advanced profiling | Start a run directly, record a single workload, merge, manage runs, access HTML reports or run the original system check. |
| Resume profiling | Continue an interrupted run using its saved settings. |
| My profiles | Open a directory, view or create reports, see build instructions or manage a run. |
| Compare profiles | Compare two profiles, analyse multiple runs or reopen saved comparisons. |
| System readiness | Check one preset without starting a recording. |
| Manage dependencies | Review preset requirements, install selected repository packages and check setup tasks. |
| Configuration | View defaults or edit local settings. |
| About AutoFDO | Learn how profiling works. |
| Exit | Close the menu. |

### Compare existing runs

For two profiles, select **Compare profiles → Two profiles**, choose the first profile and run, then the second profile and run. Optionally enter a function-name regular expression. You may compare different profiles from the same run.

For several runs, use the following steps.

1. Select **Compare profiles → Multi-run analysis**.
2. Choose a common profile, for example `balanced`.
3. Mark at least two distinct runs with Space. Use `/` to filter the list; selections survive changes to the filter.
4. Confirm with Enter and set the minimum mean weight for the TXT CV ranking (default `0.1%`).
5. Enter a comparison name or leave it empty for a unique automatic name.
6. Review the command and confirm. After success, choose whether to open the HTML report.

Run lists are sorted newest first using the directory timestamp, with modification time as fallback. Profiles are discovered from nonempty `analysis/profile-stats-LABEL.tsv` files; the underlying comparison commands validate their contents. Comparison directories under `comparisons/` are never reused. Different hardware and kernel versions are allowed, but differences are descriptive, not performance measurements.

### Manage and inspect results

Use **Advanced profiling → Manage runs** to inspect metadata, resume, record an individual workload, convert, analyze, generate function or subsystem statistics, merge or access HTML reports. Use **Compare profiles → Saved comparisons** to find a comparison by name with `/`. Choose **Open HTML report** to read it or **Generate / refresh HTML** to update it. **Advanced profiling → HTML reports → Comparisons** opens the same list. Reports are generated offline and the browser is opened only on request.

Readiness checks run on selection. The TUI previews recording and processing commands before execution. The TUI temporarily returns to the normal terminal while the command runs, shows its exit status and returns to the menu. Existing derived files may be refreshed by the original commands. The TUI does not bypass preflight checks, locking or permission handling. The preset menu reads the current weights from the same trusted configuration files as the CLI. For new single-workload runs the menu lists only workloads with positive weights. Custom presets and arbitrary archive paths can be used through Expert Mode.

## Part II – Expert Mode – Command-Line Reference

All commands remain available independently of the TUI. Run them from the project directory; substitute actual paths for the examples below.

### Command overview

| Command (after `./autofdo.sh`) | Purpose |
|---|---|
| `tui` | Launch interactive mode. |
| `--version` | Show the installed hC-AutoFDO version. |
| `help`, `-h`, `--help` | Show usage. |
| `dependencies [--preset NAME]` | Show the local dependency inventory without installing anything. |
| `build-schbench` | Confirm a verified local build for the scheduler workload. |
| `install-deps [--preset NAME] [PACKAGE ...]` | Review all suggested packages or select package names from the current list. Ask before running pacman. |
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

For comparisons, see [Preparing for comparable runs](#preparing-for-comparable-runs).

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

### CPU idle polling

New runs default to `DISABLE_IDLE_POLLING=true`. The CPU can briefly loop while waiting for work. Branch sampling can give this loop (`poll_idle`) substantial profile weight. Temporarily disabling the CPUidle POLL state changes the recording conditions and can affect wake-up behaviour. A smaller share alone does not demonstrate a faster kernel. To profile with your usual settings, put `DISABLE_IDLE_POLLING=false` in `config.conf`.

Before each workload, hC-AutoFDO finds POLL by name on each CPU, saves the enabled entries in `logs/poll-<workload>.txt`, disables them through sysfs with sudo and verifies the change. CPUs without POLL are skipped. Already disabled entries and other idle states are left alone. No cpupower package or extra monitoring process is required. The governor and boot parameters are unchanged. A failed write or verification stops recording and triggers cleanup.

Restoration runs immediately after capture and on errors, Ctrl+C, TERM or HUP. A forced kill, CPU hotplug or lost sudo access can prevent cleanup. If needed, check the affected workload log and confirm each listed state still has the name POLL before restoring its original `disable` value of 0. Avoid changing CPU idle settings during capture.

Resume uses the saved policy for pending recordings. Older runs without this setting leave idle states unchanged. Completed recordings, merges and report generation never change idle states. The run snapshot records the requested policy. `metadata.txt` and the report describe the observed setting at the start of each workload. Missing historical observations remain unknown. Compare profiles recorded under similar conditions.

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

### How to read recording quality

Each workload is rated separately. With complete counters and no reported losses, fewer than 20 THROTTLE events always count as **Normal**. From 20 events onwards, the tool compares the exact rate (THROTTLE events × 1,000,000 divided by perf samples) before rounding for display.

| Events per million samples | Status | What to do |
|---|---|---|
| Up to 100 | Normal | No adjustment suggested. Small counts remain in Recording. |
| Above 100 through 500 | Minor throttling | Informational only. |
| Above 500 through 1,000 | Review suggested | Inspect the affected workload and check whether it recurs. |
| Above 1,000 | High throttling | Consider increasing the corresponding `PERIOD_*` in `config.conf` if repeated. |

Any positive LOST or LOST_SAMPLES record count or explicit per-event loss takes priority as **Loss reported**. Incomplete counters or zero samples otherwise give **Insufficient data**. UNTHROTTLE events indicate resumptions and are not added to THROTTLE. The overview shows the most serious status. Missing data takes precedence over normal or minor activity.

These are project guidelines. A larger sampling period reduces the nominal sample frequency. The tool does not automatically change sampling periods. Review sample counts, losses and throttling together after any adjustment. On systems with consistently clean recordings, a lower period may be appropriate. For example, I use `PERIOD_DESKTOP=50009` on my Ryzen 9 9950X, while the more conservative default is better suited to my Ryzen 7 8845HS laptop.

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

The two-profile HTML Overview treats the first selection as A and the second as B. Read **Profile similarity** for the overlap in weight and leading names. Two profiles can contain nearly the same functions but distribute their weight very differently. These numbers cannot establish a speedup.

| HTML label | Meaning | Export field |
|---|---|---|
| Shared kernel functions (%) | Percentage of all distinct names across both profiles that appear in both (Jaccard similarity) | `jaccard_pct` |
| Shared function count | Number of distinct names found in both profiles | `common` |
| Profile weight overlap (%) | Sum of the smaller share for each function across the two profiles | `weighted_overlap_pct` |

**Recording context** compares the CPU model, kernel, build ID, sampling event, workloads and target weights. A standalone workload contributes 100%. Targets come from the selected merge, independently of the original recording preset. Sampling periods are compared only for shared workloads. Missing values are unknown. The same CPU model can occur on different machines. Check **Recording** for individual workload ratings.

**What changed from A to B?** highlights up to three increases and three decreases per category. Select a name for details. A move from 2% to 5% is +3 percentage points. A saved filter limits function highlights only. The subsystem summary excludes ambiguous and unclassified rows and keeps all profile weight in its denominator.

Refresh a saved comparison with `./autofdo.sh report comparisons/a-b`. No new profiling is needed.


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

In the HTML **Overview**, expand **Identify the runs** to match the run numbers to the inputs. The heatmap starts with the lowest **Profile weight overlap (%)**. Choose any off-diagonal cell for both metrics and the shared leading names. Switch to **Shared kernel functions (%)** to compare names regardless of weight. The selection stays on the same pair. The diagonal represents self-comparisons and is excluded from averages and extremes. **Comparison** includes the heatmap and detailed tables.

**Which profile shares vary?** shows up to three entries per list for functions or subsystems.

- **Lowest relative variation** ranks entries present in every run by increasing CV.
- **Largest absolute variation** ranks nonzero sample standard deviations in percentage points, including zero shares for absent entries.
- Both lists start at 0.1% mean share. Set the minimum to 0% to include small contributions. This display setting is independent of the CLI text ranking. Ambiguous and unclassified categories remain in the full table.
- Select a name to inspect each run’s share. The lists measure different properties and can overlap. A low CV across just two runs gives limited evidence about repeatability.

Regenerate an existing report with `./autofdo.sh report comparisons/my-multi-run`. The original comparison JSON is sufficient.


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
recording weights separately from analyzed merge weights, and matrices for Profile weight overlap (%)
and Shared kernel functions (%). Function rankings show the top 20 by mean, absolute SD
and CV. Subsystems are listed by mean and absolute SD. Use `--min-weight 0.1`
(default) to set the minimum mean percentage for the TXT CV ranking only;
valid range 0–100 inclusive. The threshold does not affect JSON/TSV data or calculations.
Wide tables may require horizontal scrolling for many runs.

### Offline HTML reports

**Start with Overview.** The profile selector opens the recorded preset when present. Development Release opens Development first. Choose an individual workload to see what it contributed before merging. The leading kernel areas, their combined weight and the workload mix are calculated locally from the selected data. The weight percentages do not measure CPU utilisation or predict a performance gain.

- **Recording** distinguishes throttling, reported losses and missing counters. Expand the original perf output for exact counts. A review prompt alone does not invalidate the profile.
- **Workloads** compares actual contributions with targets. Expand the recording snapshot to see the original settings.
- **Functions** and **Subsystems** retain detailed, sortable tables. Filtering rows leaves the original percentages intact. Bar lengths are relative to the largest displayed share.
- **Function explanation coverage** in a run’s Overview shows how much profile weight belongs to names in the offline guide. For example, all 20 leading functions can have explanations while accounting for only half the profile weight. The percentage includes all explained functions and uses the entire selected profile as its denominator. It measures the guide’s scope, independently of subsystem mapping and recording quality.
- In **Functions**, choose **With explanation** or **Without explanation** to filter the chart and table. Ranks and shares stay relative to the full profile. Names must match exactly. The guide uses LRU_CAST v0.2.8 as a reference and cannot identify the installed patch revision.
- **Profile weight** measures how much recorded activity is attributed to code in the resulting LLVM sample profile. The optional **LLVM build** is a separate workload. For example, Balanced combines Desktop and schbench. Check **Workloads** for the actual mix.
- **Learn → Kernel projects** explains NAP, BORE and LRU_CAST. Expand a project to browse its functions, including a separate list of earlier NAP names.
- **Learn** has two searches. Kernel reference covers 39 source categories and 116 function names. The glossary below it explains 23 terms, including recording quality, merge factors and comparison statistics.

#### Explore a kernel function

1. On **Overview**, select a kernel area such as **Scheduler**. You can also select names in **Functions** or **Subsystems**.
2. Read the description and example, then search the list of functions assigned to that area. Rank and percentage refer to the full selected profile. Select a name such as `update_load_avg` for its weight and recorded source location.
3. Use **Back** inside the dialog to return to the filtered list. **Close** or Esc returns to the report. Names are buttons, so Tab and Enter also work.

The reference describes possible uses. A symbol alone cannot identify the program that triggered it. Missing descriptions leave the measured values intact. An unknown symbol can still have a verified source location. The guide uses exact names and does not guess from a prefix.

**Source evidence.** For each run profile, the report checks the subsystem schema, Build ID, profile label and every function weight against the stored analysis. It includes relative source paths for resolved symbols only. Ambiguous and unresolved entries retain their weight. Redacted reports omit recorded paths and all reports omit symbol addresses. The public reference filenames in the guide are independent of the machine that recorded the profile. Pair and multi-run files retain aggregate values and link to explanations. Use the original run to inspect the recorded mapping.

The offline entries in `scripts/knowledge.py` use [Linux source](https://codebrowser.dev/linux/linux/) as a general reference. Implementations can differ across builds. Project entries use [NAP](https://github.com/firelzrd/nap) v0.7.1, BORE v7.0.4 and LRU_CAST v0.2.8 as references. NAP scheduler callbacks can appear even when another idle governor is selected. They do not verify a specific patch revision. The report never fetches a source file.

To refresh an existing run, select **My profiles → your run → View or generate HTML reports → Generate / refresh HTML**. To keep the previous file, choose a different filename with the CLI option `--output`. No new recording is necessary if the analysis files are available.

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

### Desktop backends

In the TUI, choose **Desktop backend** before **Manage dependencies** or **Guided profiling**. This choice lasts for the current TUI session. Set `DESKTOP_BACKEND` in `config.conf` for a persistent choice.

| Setting | Behaviour for new recordings |
|---|---|
| `auto` (default) | Select Plasma when KDE is detected and Portable on other Wayland desktops. Missing Plasma tools trigger a readiness error. |
| `plasma` | Use the original KDE Plasma Wayland workflow with KWin, ydotool and window targeting. |
| `portable` | Run Portable Desktop v0.5.3 on Wayland, including KDE. No KWin, ydotool, synthetic mouse input or scripted focus changes are needed. |

To try Portable on KDE from a terminal, use the following commands in the same shell. Run the last command only when ready to record.

```sh
export HC_DESKTOP_BACKEND=portable
./autofdo.sh prepare-desktop
./autofdo.sh check --preset balanced
./autofdo.sh all --preset balanced
unset HC_DESKTOP_BACKEND
```

The environment override takes precedence over the configuration. A custom `DESKTOP_SCRIPT` keeps its own workflow. Resume uses the backend and workload files saved at recording time. Keep the dataset available at its saved location. Older built-in Plasma runs continue to use Plasma. Comparing different backends can reveal differences in the activity mix. For kernel comparisons, keep the backend, browser, media mode and sampling period consistent.

#### Portable activity and timing

One cycle includes browser scrolling, Writer and Draw page changes through UNO, two text documents in Writer, shell commands in a pseudo-terminal, 1080p and 2160p playback, Vulkan and OpenGL. File copying, compression, extraction, metadata queries, memory mapping and loopback transfers run in the background. Each of the five file rounds includes five navigation passes. The browser pauses while other foreground tasks run.

- `DESKTOP_DURATION` sets planned activity in seconds, rounded up to full 300-second cycles. The default 1800 seconds gives six cycles plus startup and transitions. Use 300 for a single cycle.
- Keep `DESKTOP_ENABLE_BRAVE=true`. Use `DESKTOP_BROWSER=auto`, `brave` or `chromium`. Portable looks for the installed browser on PATH. The other Plasma application switches, KWin settings and pointer targets apply only to Plasma.
- `DESKTOP_PORTABLE_MEDIA=hardware` requires hardware decoding. Use `auto` to allow fallback or `software` for CPU decoding. Both GPU benchmarks still run.
- `PERIOD_DESKTOP` and preset merge weights apply to both backends. Each recording produces one desktop profile.

#### Portable diagnostics

The default `DESKTOP_IO_DIAGNOSTICS=false` skips the additional VM and device reads during file activity. With `true`, the file worker and controller read counters at phase boundaries. This adds some work without a polling loop. Device counters can include unrelated processes. The usual desktop context is collected outside perf.

Look in `runs/<run>/portable-results/<session>/summary.json` for cycles, UNO confirmations, navigation counts, warnings and any enabled I/O measurements. The temporary files live under `~/.local/share/hc-desktop-workload/portable/` by default. Indexing and other background programs can affect the profile. Check paths and logs before sharing a run.

### Standalone desktop workload

The following standalone commands and pointer controls apply to Plasma.

I developed the desktop workload to capture kernel activity beyond compilation and synthetic scheduler tests. It simulates interactive usage through file operations, compression, application launches, window and input activity, browser and office workloads, local network transfers, media playback and graphics workloads. It can also be run independently of AutoFDO.

Prepare the synthetic datasets:

```sh
./workloads/desktop-workload-v1.2.0.sh prepare-all
```

Complete existing datasets are reused. Interrupted new preparation can be retried; incomplete datasets that cannot be reused must be backed up and moved aside manually. Individual `prepare`, `prepare-heavy` and `prepare-media` commands are available for targeted preparation. Heavy preparation uses git even without SmartGit; media preparation is needed for playback.

For a short standalone run without SmartGit:

```sh
ENABLE_SMARTGIT=false DURATION=300 ./workloads/desktop-workload-v1.2.0.sh run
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

When the browser stays open across cycles, the helper checks for its workload window before the first maximize request. If it is missing, the helper checks again every 100 ms for up to three seconds. A ready window incurs no extra sleep. After a timeout the usual focus and pointer checks still apply. Later cycles skip this startup check.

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

The **Gaming** preset includes schbench, the desktop workload and about 20 minutes of gameplay. Prepare the [desktop dataset](#desktop-workload) first. Keep your Wayland session unlocked. Xonotic SDL requires hardware-accelerated OpenGL and runs local bot matches with automatic spectating and map rotation in a temporary user directory.

```bash
./autofdo.sh install-xonotic
./autofdo.sh check --preset gaming
./autofdo.sh all --preset gaming
```

#### Required Xonotic SDL client

Both gaming modes require `xonotic-sdl`. If it is already available in your PATH, skip installation. A manual installation works too.

On Arch Linux and CachyOS, choose **Guided profiling → Gaming → Install Xonotic** on the readiness screen or run `./autofdo.sh install-xonotic`. You can install Xonotic before booting a profiling kernel. Review the command and type `y` to continue. Only the package command runs with elevated privileges.

```bash
sudo pacman -S --needed xonotic
```

Pacman shows the packages, dependencies and sizes for confirmation. The installer checks for `xonotic-sdl` afterwards. The TUI repeats the system check when you return. Starting a recording remains a separate choice. Checks, recording and resume never install packages. If pacman is unavailable, install the SDL client through your distribution and check that `command -v xonotic-sdl` prints its path.

#### Optional UE5 installation and compatibility test

**Xonotic works on its own.** To add [UE5 Benchmark by Morgan Robertson](https://ue5benchmark.musicgen.net/), install `vulkaninfo` (Arch package `vulkan-tools`). In **Guided profiling → Gaming**, continue past the readiness screen and select **Download and install UE5 Benchmark (optional)**. Review the source, size and destination, then type `y` to proceed. A separate prompt offers the compatibility test. You can also run these steps from the terminal.

```bash
./autofdo.sh install-ue5 --plan  # local preview only
./autofdo.sh install-ue5         # asks before contacting the publisher
./autofdo.sh test-ue5
./autofdo.sh check --preset gaming
```

The installer identifies Vulkan hardware before confirmation. If only integrated graphics are visible, it warns that UE5 may run slowly. You can proceed or use Xonotic alone. After confirmation, the installer checks free space and requests the [official Linux ZIP](https://musicgen.net/start/UE5Benchmark-Linux.zip) directly from the publisher. Allow about 1.19 GiB to download, 1.33 GiB installed and 2.65 GiB free during installation. No sudo is needed. Checks and profiling never download the benchmark. hC-AutoFDO does not bundle the binary or its assets. See the [upstream repository](https://github.com/flyingllama87/UE5-Benchmark) and the installed `CREDITS.txt` for attribution and licensing.

The installer verifies the size and SHA256 digest of the ZIP checked for this hC-AutoFDO release. This digest was calculated by the project. If the upstream archive changes, automatic installation stops. Review the upstream release before using a new archive. Download progress shows the average speed of this transfer in MiB/s and an estimated time remaining. If interrupted, repeat the same installation command or menu action. A hidden `.hc-ue5-*.zip.partial` file beside the destination stores progress. If the server ignores the range request, the download restarts. An invalid range stops the transfer. The full archive must pass the checksum check before extraction. Successful installation and checksum failure both remove the partial file.

New installs use `benchmarks/UE5Benchmark-Linux` inside the project. Keep this directory and `ue5-tests/` across upgrades. The previous location `$HOME/gaming-workload/UE5Benchmark-Linux` is detected when it contains `Benchmark.sh` and the new location is absent. Override either location with an absolute `UE5_DIR` in `config.conf`. For an existing installation, point it at the directory containing the trusted executable `Benchmark.sh` and go directly to **Test UE5 compatibility**. For a fresh install, the target directory must not already exist.

The test launches one full Vulkan benchmark as your desktop user without perf or sudo. Allow about two extra minutes. The helper checks the requested resolution, renderer, positive FPS and the per-frame CSV against the reported mean. It stops the benchmark after the first valid result pair to avoid repeated writes. A crash, timeout or invalid output fails the test. Even a slow run can pass the technical check. FPS are evaluated when the results arrive. No live FPS monitor or MangoHud is required. See `ue5-tests/test-*/` for logs and results. Avoid running another copy at the same time.

| GAMING_MODE | What happens on a new Gaming run |
|---|---|
| `auto` (default) | 20 minutes of Xonotic alone if the test is missing, invalid or below 15 FPS. With a valid result of at least 15 FPS, use 10 minutes of Xonotic and five UE5 passes. |
| `xonotic` | Always use Xonotic alone. |
| `mixed` | Require a valid test before recording. Include UE5 even below 15 FPS. |

**Reading the recommendation.** Below 15 FPS, Xonotic is recommended. From 15 to under 30 FPS, expect a limited frame rate. At 30 FPS or more, UE5 is recommended. These thresholds guide workload selection. They do not predict kernel performance or AutoFDO profile quality. Resume preserves the saved workload plan.

**Display mode.** `UE5_RESOLUTION=native` uses the desktop resolution in fullscreen. An explicit size such as `UE5_RESOLUTION=1280x720` uses a window for both the test and profiling. The helper checks the resolution reported by UE5. Earlier tests were fullscreen, so repeat the test when switching to a fixed window size. To resume an older fullscreen recording, use a matching fullscreen test.

**Test once per setup.** Reboots, kernel changes (including a switch to a profiling kernel) and new desktop sessions keep the result valid when the graphics setup stays the same. After upgrading from v2.2.0, run the test once to create the new `ue5-tests/ready.json`. Keep this directory when upgrading in place. You can repeat the test manually at any time.

Before recording, hC-AutoFDO checks the resolved resolution, GPU selection settings and a fingerprint of all visible hardware Vulkan devices and their reported drivers via `vulkaninfo --summary`. Enumeration order is ignored. Changing a secondary GPU or its driver may also require a new test. The benchmark path and the sizes and modification times of the launcher, engine and packaged assets are checked too. If these checks fail, auto mode selects Xonotic alone for new runs. Xonotic alone works without `vulkaninfo`.

A successful test cannot guarantee future stability. If UE5 fails while recording, the session stops and preserves the completed Xonotic recording. Fix the cause, repeat `./autofdo.sh test-ue5` with the saved settings and run `./autofdo.sh resume runs/RUN`. The entire UE5 portion is repeated. To switch to Xonotic alone, start a new run.

The two games have separate perf recordings and quality counters. In mixed mode, `profiles/xonotic.afdo` and `profiles/ue5.afdo` contribute equally by default to `profiles/gaming.afdo`. Check the actual percentages in `analysis/game-mix.txt`. The final profile targets 30% Xonotic, 30% UE5, 25% desktop and 15% schbench. With Xonotic alone, its target is 60%. These are relative profile weights. The preset makes no prediction about FPS improvements.

#### Gaming settings in config.conf

Existing settings override defaults. Review old duration, FPS and match settings when upgrading. The mixed plan uses its own Xonotic duration. Settings are saved with the run.

| Setting | Default |
|---|---|
| `GAMING_DURATION` | 1200 seconds for Xonotic alone |
| `XONOTIC_MIX_SECONDS` | 600 seconds with UE5 |
| `UE5_DIR` | `$BASE/benchmarks/UE5Benchmark-Linux` (also detects previous location) |
| `UE5_RESOLUTION` | native fullscreen via KDE kscreen-doctor or WIDTHxHEIGHT windowed |
| `UE5_TIMEOUT` | 240 seconds per pass |
| `UE5_RUNS` | 5 recorded passes |
| `UE5_WEIGHT` | 50% of gaming in mixed mode (1–99) |
| `PERIOD_GAMING`, `PERIOD_UE5` | 100009 each |
| `XONOTIC_RESOLUTION` | 720p (also 1080p, 1440p, 2160p, native or WIDTHxHEIGHT) |
| `XONOTIC_FULLSCREEN` | 1 (required for native) |
| `XONOTIC_FPS` | 0 (uncapped) |
| `XONOTIC_QUALITY` | normal (omg, low, med, normal, high, ultra, ultimate) |
| `XONOTIC_BOTS` | 8 |
| `XONOTIC_MATCH_MINUTES` | 3 |
| `XONOTIC_SPECTATE_DELAY` | 10 seconds |
| `XONOTIC_MAPS` | afterslime darkzone glowplant stormkeep warfare xoylent |

For a standalone smoke test, use `DURATION=60 XONOTIC_MATCH_MINUTES=1 ./workloads/gaming-workload-v0.2.sh run`. Standalone mode still accepts an optional gaming.conf and environment overrides. Integrated engine logs are stored in the run's logs directory. Actual resolution and renderer are reported by the engine; check the log to confirm hardware acceleration. The workload disables public server and player statistics settings but does not enforce network isolation.

To record only gaming, use `./autofdo.sh record gaming --preset gaming`. The existing run workflow supports recording, conversion, analysis, resume, merging and reports. A full gaming merge requires all three enabled profiles. The individual gaming profile uses the analysis label `gaming-workload` to distinguish it from the merged `gaming` preset; its raw AFDO remains `profiles/gaming.afdo`. Older runs without gaming remain supported.

## Presets (both modes)

I deliberately define presets by usage pattern rather than hardware class. A laptop and a desktop may be used for very similar tasks, while two desktop systems may have entirely different workloads.

### Recording order

Recording starts with **schbench → Desktop → Gaming → Kernel build → LLVM build**. Only enabled workloads run. This keeps scheduler and desktop recordings ahead of large builds, including when Development Release reuses them for Balanced. Guided profiling shows this order before you start.

| Preset | Recording sequence |
|---|---|
| Balanced and Interactive | schbench → Desktop |
| Gaming | schbench → Desktop → Gaming |
| Development and Development Release | schbench → Desktop → Kernel build → LLVM build |

Resume keeps completed recordings and follows the new order for missing ones, including runs started with older versions. The manual `record` command still records just the workload you select.

### Profile weights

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

If an earlier Development Release run produced only `hC-development.afdo`, run `./autofdo.sh merge "$RUN" --preset balanced` to add the missing profile from the converted schbench and desktop profiles. This uses the current Balanced preset. To use the original saved weights for both outputs, run `./autofdo.sh merge "$RUN"` without an override.

## Requirements and dependencies

For a read-only inventory, use `./autofdo.sh dependencies --preset balanced`. To review installation of all suggested packages, use `./autofdo.sh install-deps --preset balanced`. To install a subset, append the listed package names, for example `./autofdo.sh install-deps --preset balanced ripgrep mpv`. The installer rechecks the selection before invoking sudo. Unknown and already satisfied selections are rejected. The default preset is Balanced.

The running kernel must support the selected PMU event and branch-stack recording. The build ID of `vmlinux.unstripped` must match the running kernel; a matching kernel release name alone is insufficient.

### System requirements

I have chosen the following hardware guidelines as a practical baseline for the project, rather than as enforced hardware limits. Older or less powerful systems may work with individual adjustments, but supporting them is not a primary goal.

| Component | Suggested minimum | Recommended |
|---|---|---|
| CPU | x86-64, 4 cores / 8 threads | 8 cores / 16 threads or more |
| Memory | 16 GiB | 32 GiB or more |
| Storage | SSD | NVMe SSD |
| PMU | Supported hardware branch-stack sampling | Supported AMD or Intel branch-stack sampling |
| Desktop environment | Wayland with Plasma or Portable | Wayland with Plasma or Portable |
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
sudo pacman -S --needed bash coreutils findutils grep sed gawk util-linux procps-ng python python-dbus binutils perf sudo git
```

`python-dbus` is required for automatic run inhibition. `python-gobject` provides Gio and GLib for desktop workload v1.2.0 whenever KWin and application automation are enabled.

Install `schbench` from your repositories or use the [local build](#local-schbench-build). `pciutils` is optional for hardware metadata.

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

#### Portable

```sh
sudo pacman -S --needed python tar zstd ripgrep diffutils libreoffice-fresh curl ffmpeg mpv vkmark glmark2
```

Use Python 3.11 or newer with matching LibreOffice UNO bindings and either Brave or Chromium. The dependency manager can offer Chromium when needed. FFmpeg prepares missing videos. Check Wayland and graphics driver support before recording. Optional UE5 native resolution detection still uses KDE tools.

#### Plasma

```sh
sudo pacman -S --needed python python-dbus python-gobject git tar zstd ripgrep dbus qt6-tools dolphin kate konsole ydotool libreoffice-fresh curl ffmpeg mpv vkmark glmark2
```

A working Plasma Wayland session, suitable graphics and video decoding drivers, and ydotoold with access to `/dev/uinput` are required. Check the service provided by your package. For installations providing a user unit:

```sh
systemctl --user enable --now ydotool.service
```

The [desktop browser](#desktop-browser) is enabled by default. Brave and Chromium use `--password-store=basic` with dedicated test profiles to avoid desktop keyring prompts. Do not use these profiles for personal credentials. SmartGit is optional and disabled by default. If you use AUR packages such as `brave-bin` or `smartgit`, review their PKGBUILDs before installation.

LibreOffice provides Writer and Draw, curl is used for network activity, FFmpeg prepares media files, mpv plays them, vkmark provides Vulkan activity and glmark2-wayland provides OpenGL activity. Disable unused components using the `DESKTOP_ENABLE_*` settings in `config.conf`.

Package names are examples and have not been verified against live repositories. Allow sufficient free space for workload data, recordings and builds; preflight space thresholds are estimates.

## Configuration

When upgrading, include the top-level `VERSION` file. The distribution ships desktop workload v1.2.0. If your local `DESKTOP_SCRIPT` still points to an earlier bundled version, remove that override or keep your own copy. Existing runs use the workload scripts saved in their run directories.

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
| `PERIOD_KERNEL`, `PERIOD_LLVM`, `PERIOD_SCHBENCH`, `PERIOD_DESKTOP`, `PERIOD_GAMING`, `PERIOD_UE5` | Sampling periods for each workload. |
| `DISABLE_IDLE_POLLING` | Temporarily disable CPUidle POLL for new recordings (default `true`). Set `false` to preserve your current settings. |
| `GENERATE_SUBSYSTEM_STATS`, `GENERATE_HTML_REPORT` | Enable automatic subsystem analysis and HTML reports (both enabled by default). |
| `DESKTOP_DURATION`, `GAMING_DURATION` | Workload durations in seconds (1800 for desktop, 1200 for Xonotic alone). |
| `DESKTOP_BACKEND` | Select `auto`, `plasma` or `portable` for new recordings. |
| `DESKTOP_IO_DIAGNOSTICS` | Enable extra Portable file activity counters (default `false`). |
| `DESKTOP_PORTABLE_MEDIA` | Choose `hardware` (default), `auto` or `software` for Portable video decoding. |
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
