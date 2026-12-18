## v1.5.1 – Desktop workload v1.1.1

- Wait up to three seconds for the persistent Brave workload window before the first maximize action. Both KWin modes use a read-only check, with no additional sleep when the window is ready.
- Preserve existing focus and pointer safeguards, input cadence, application rotation and profile settings.

## v1.5.0 – Desktop workload v1.1

- Reuse one KWin script across actions with on-demand renewal after long gaps. Set `DESKTOP_KWIN_MODE=legacy` for per-action loading.
- Monitor each GPU benchmark with a single controller that reads new log output incrementally.
- Record KWin script loads, requests and input helper CPU time. Collect startup context and extract completion statistics outside perf.
- Preserve the desktop cycle, application and input settings, sampling periods and profile weights. Existing run snapshots keep their original scripts.

## v1.4.0 – Desktop workload v1.0

- Keep one embedded Python helper per workload for KWin window actions, pointer checks, movement and scrolling. Preserve existing application targets, motion, timing settings and focus checks.
- Verify the local ydotool event layout on a private socket before using ydotoold directly. Support automatic CLI fallback at startup and explicit backend selection.
- Build the Dolphin directory in one Python invocation. The default dataset still exposes 4,096 named links.
- Record the actual input backend and interaction counts in the desktop log. Expose the backend and workload version in comparison context.
- Keep existing snapshots self-contained. No dataset regeneration or changes to preset weights and sampling periods are required.

## v1.3.0 – Analysis and resume improvements

- Reuse verified workload statistics across merges, including both development-release outputs. Preserve the weighting formula and output formats.
- Compute multi-run metrics without building and sorting per-function change tables for every pair.
- Check only pending recording workloads on resume. Skip recording setup, sudo and inhibition when all recordings exist. Refresh invalid derived outputs.
- Read TUI preset weights through the CLI configuration path. Filter new single-workload selections by positive weight.
- Share VERSION across metadata, TUI and --version. Correct the desktop log to v0.9 and ship only the current desktop script. Keep existing run snapshots usable.
- Add regression tests for cached merges, recovery, mock recording, preset overrides and comparison metrics.

## v1.2.4 – Application-specific pointer targets

- Desktop workload v0.9: configurable per-application targets and restored v0.7 mouse movement amplitudes.
- Retain target verification before scrolling and snapshot target settings.

## v1.2.3 – Targeted desktop input

- Desktop workload v0.8: activate explicit target windows and verify pointer position before scrolling; skip unverifiable targets.
- Use bounded KWin/ydotool feedback with a short-lived D-Bus helper; requires python-gobject for targeted input.
- Preserve existing datasets, GPU/video settings, presets and run snapshots.

## v1.2.2 – Desktop duration configuration fix

- Remove redundant desktop duration assignments from presets so defaults.conf and config.conf control the duration.
- Existing run snapshots retain their recorded settings.

## v1.2.1 – Automatic run inhibition

- Hold logind sleep/idle and desktop D-Bus inhibitors during all, resume and record.
- Release on exit; no polling or changes to power settings.
- Add python-dbus dependency and document failure behavior.

## v1.2.0 – Gaming workload

- Integrate Xonotic workload v0.2 with a 30-minute default budget and configurable graphics, bots and map rotation.
- Add gaming preset (0/0/15/25/60); retain existing presets and balanced default.
- Snapshot gaming settings and script; integrate recording, conversion, merge, resume, quality analysis, comparison, reports and TUI.
- Require Xonotic only for active gaming recording; retain compatibility with older run snapshots.

## v1.1.1 – Brave desktop workload fix

- Launch Brave with `--password-store=basic` in the current desktop workload to avoid desktop keyring interaction.
- Keep the existing isolated browser profile and all other launch arguments unchanged.
- Restructure the README into Easy Mode (TUI) and Expert Mode (CLI).
- Existing run snapshots and profiling and analysis algorithms unchanged.

## v1.1 – Interactive terminal interface

- Optional keyboard-driven curses frontend for existing profiling, analysis and reporting commands.
- Searchable run selection, multi-run marking, profile discovery and unique comparison names.
- Command confirmation, normal terminal execution, configuration editing and explicit HTML opening.
- Existing profiling and analysis algorithms unchanged.

## v1.0.2 – HTML table polish

- Consistent percentage labels and individual sortable run-share columns.
- Enforce hidden controls in single-page tables.
- Analysis data and calculations unchanged.

## v1.0.1 – HTML report refinements

- Split pairwise metrics into similarity, coverage, weight and concentration tables.
- Improve table labels, number formatting, scrolling and conditional controls.
- No changes to analysis calculations or exports.

## v1.0

- Standalone offline HTML reports for runs, pairwise and multi-run comparisons.
- Automatic generation, manual report command, optional redaction and theme selection.
- Searchable, sortable paginated tables and comparison matrices.
- Existing analysis exports and calculations unchanged.

## v0.9.1

- Align multi-run context, recording quality and merge tables; distinguish recording configuration from analyzed profile.
- Add TXT similarity matrices and absolute/relative stability rankings with `--min-weight` (default 0.1%).
- Preserve statistical calculations and existing JSON/TSV exports.

## v0.9

- Add manual multi-compare with pairwise similarity, weighted overlap matrix and equal-run function/subsystem stability statistics.
- Report recording context differences and missing or stale subsystem data.
- Export TXT, JSON and TSV without changing recording or existing comparisons.

## v0.8.1

- Refine source-path categories and align text reports.
- Invalidate old mapping caches (schema 2) and print cache counts.
- Add optional validated, unfiltered subsystem comparisons to compare.

## v0.8

- Add conservative DWARF source-tree subsystem attribution and per-profile TXT/TSV/JSON reports.
- Batch exact symbol resolution and cache mappings by Build ID within each run.
- Add optional automatic analysis and standalone `subsystems RUN` command.

## v0.7.1

- Format comparison context as per-workload tables; distinguish unknown and not applicable fields.
- Add per-side context status to JSON; clarify profile presence and empty function lists.
- Keep comparison calculations, TSV format, recording, conversion and merging unchanged.

## v0.7

- Add read-only offline profile comparison, global similarity metrics, regex filters, context differences and TXT/TSV/JSON exports.
- Support legacy unnamed profiles through explicit `merged` label. Recording, conversion and merging unchanged.

## v0.6

- Add top-20 function analysis and cumulative top-5/10/20 shares for individual and merged profiles.
- Export complete positive-weight function statistics as TSV.
- Add offline `profile-stats RUN` command for existing runs.
- Preserve local vmlinux archive directory in .gitignore.

## v0.5.2

- Add GPL-3.0-or-later licensing, SPDX identifiers and copyright notices.
- Personalize the public README and document the project license.

- Increase default desktop sampling period to 100009.
- Recommend workload-specific period tuning when THROTTLE exceeds 1000.
- Update public README with hardware guidelines, disk-backed build guidance and sampling tuning.

## v0.5.1

- Rename desktop/laptop presets to development/balanced; remove dirk. Balanced is the default.
- Add development-release with snapshotted balanced weights and two named outputs; resume skips completed merges.
- Name new profiles and summaries by preset. Preserve legacy run naming.
- Desktop workload v0.7 adds repeatable prepare-all and staged dataset creation; recording workload unchanged.

# Changelog

## v0.5

Release preparation: defaults/local config separation, relative vmlinux path, optional suffix, automatic event and worker selection, interactive preset, recording quality diagnostics, expanded preflight and metadata, dependency documentation. Desktop workload v0.6 and merge weights unchanged. License pending.

---

# hC AutoFDO automation v0.3.1

Extract into ~/AutoFDO (archive contains autofdo.sh, config.conf, scripts and workloads). Existing vmlinux.unstripped and old profiles are not replaced. Review config.conf. Run as desktop user, not root. Boot your manually built non-AutoFDO linux-hC-rc-profile kernel and save its matching unstripped vmlinux to ~/AutoFDO/vmlinux.unstripped. Adjust EXPECTED_KERNEL_SUFFIX to match uname -r if necessary.

First run:

    cd ~/AutoFDO
    ./autofdo.sh check
    ./autofdo.sh record schbench

The latter creates a run and prints its path. To continue the same run:

    ./autofdo.sh resume runs/<run-directory>

Or start a fresh full run with ./autofdo.sh all. For individual steps: record WORKLOAD [RUN], convert RUN, analyze RUN, merge RUN. resume skips completed recordings and converted profiles; existing recordings cannot be overwritten. Use a new run for replacement. Do not mix recordings from different kernel build IDs. The final hC.afdo is in the run directory; manually copy it into your packaging workflow after checking summary.txt. No kernel is installed or built for installation by the automation.

The existing desktop v0.4 script is included unchanged; its prepared data and SmartGit setup remain in the original WORKDIR. Keep ydotoold and the desktop session available. The workload controls input. Kernel build uses a fresh temporary copy of packaging files; failed builds remain in /tmp. tc-build is used in place without cleaning, as in your manual workflow; verify that it actually performs a full build. The benchmark LLVM install is separate from the active toolchain. makepkg may prompt for dependencies: install these beforehand. Space thresholds are configurable heuristics, not guarantees. Run from a terminal with sudo access. The script saves/restores perf sysctls and attempts to refresh sudo credentials; if restoration fails it prints the manual command. SIGKILL or power loss can prevent restoration. No automatic reboot or final kernel installation.

Merge uses positive integer multipliers approximating 46:29:10:15 from the sum of top-level function sample weights, not CPU time. The minimum unrounded multiplier is scaled to 32 before rounding and common-factor reduction. summary.txt reports achieved ratios. Config and desktop script are snapshotted; LLVM binaries and source trees are not archived. Do not change the toolchain or sources midway through a run. Inspect perf/profgen logs for lost samples and warnings; successful exit is not a guarantee of profile quality.

Validation: shell syntax and Python compilation tested locally; actual perf/AMD PMU, sudo, makepkg, tc-build and Plasma integration require testing on your system.

## v0.2 presets

Without --preset, config.conf controls the default run (same four workloads and weights as v0.1). A zero weight disables a workload; positive integer weights are relative and need not sum to 100. Presets are trusted Bash configuration files in presets/ and override config.conf. Copy a preset to create your own. Example:

    ./autofdo.sh check --preset laptop
    ./autofdo.sh all --preset laptop
    ./autofdo.sh record schbench --preset laptop
    ./autofdo.sh resume runs/<run-directory>
    ./autofdo.sh merge runs/<run-directory> --preset laptop

The last command requires the selected profiles and their analysis files to exist in that run. It writes hC-laptop.afdo and summary-laptop.txt, leaving the original profile and configuration intact. It changes weights only, not the hardware on which data was collected. Never use a desktop recording as a substitute for profiling a different machine. Resume, convert, analyze and ordinary merge use the run snapshot. Old v0.1 runs are supported with legacy defaults for newly introduced settings.

Presets: desktop 46/29/10/15; laptop 0/0/30/70; dirk 0/0/20/80 (experimental starting points). Laptop and Dirk use 8 and 4 schbench worker threads respectively; adjust to suit. Dirk disables SmartGit. The desktop script is unchanged; its selected heavy applications still require their dependencies and prepared data. Adjust DESKTOP_ENABLE_* as needed. The Dirk preset uses an Intel event alias, which must be verified on his actual CPU and perf version; the AMD event is unchanged for the other presets. The preflight tests event availability, but branch-stack recording and conversion must also be tested. No kernel source or tc-build is required for the two-workload presets. Space thresholds are estimates. The default suffix is now -profile; the exact build ID check remains mandatory.

Upgrade: back up your current config.conf before extracting; the archive contains a new config.conf. Reapply your local path/settings changes. Existing runs and prepared desktop data are not included or overwritten. Config snapshots capture supported settings, not arbitrary external environment variables, tools or source trees.

## v0.3 / desktop workload v0.5

The v0.3 release introduced desktop workload v0.5. v0.4 remains available unchanged.
Back up config.conf and presets before extraction and reapply local settings.
Existing prepared data can be reused. Install curl, ffmpeg and mpv (plus existing dependencies).
Before recording, as desktop user:

    bash workloads/desktop-workload-v0.5.1.sh prepare-media

This creates two 30-second H.264/AAC synthetic clips (1080p60 and 2160p60) once in the existing WORKDIR/media. No downloads. A quiet test tone is included. If starting from scratch, also run prepare and prepare-heavy first.

New config/preset settings: DESKTOP_ENABLE_NETWORK, DESKTOP_ENABLE_MEDIA, DESKTOP_ENABLE_PERSISTENT (all true by default), DESKTOP_MEDIA_SECONDS=20, DESKTOP_MEDIA_HWDEC=auto-safe. Set false to disable a component. The server binds only to IPv4 loopback on an automatically allocated port and serves a dedicated directory. Brave loads local HTTP pages and remains open across cycles when persistent mode is enabled. Every second cycle runs bounded parallel curl transfers and mpv playback (alternating 1080p HTTP and local 4K). mpv logs are checked for hardware decoding; a warning means it was not confirmed, not necessarily that playback failed. Software fallback is possible. Playback may end early at cycle cleanup. Loopback does not exercise physical NICs. The original file and compression workload remains. No gaming, deliberate memory pressure or new block-I/O benchmark.

To use v0.4 for comparison, set DESKTOP_SCRIPT="$BASE/workloads/desktop-workload-v0.4.sh" in a preset. Existing run snapshots continue using their archived script. Weighting unchanged. New settings are snapshotted. Desktop dependencies and media preparation are checked by the desktop script at runtime, not by autofdo.sh check.

Validation for v0.3: shell syntax, embedded Python syntax and archive contents checked. Real Plasma, mpv hardware decoding, perf and end-to-end integration not tested here.

## v0.3.1 / desktop workload v0.5.1

The default desktop script is now v0.5.1. Brave inherits the session XDG_CONFIG_HOME while retaining its dedicated browser profile, separate D-Bus session and other XDG overrides. Application logs use a monotonically increasing ID within each run, including a Brave-specific filename, to prevent overwrites. Logs remain temporary and are removed during cleanup as before. Existing prepared datasets and media can be reused. v0.4 and v0.5 are retained unchanged. Shell syntax and launch behavior with mock commands were checked; a real desktop run is still required.

## v0.4 / desktop workload v0.6

Install `vkmark` and `glmark2` in addition to the existing dependencies. Existing prepared datasets and media are unchanged. Back up config.conf and presets before upgrading. The default script is v0.6; previous versions remain unchanged.

All presets now use 270 seconds of schbench and 1800 seconds of desktop workload. Laptop and Dirk disable SmartGit; weights and sampling periods are unchanged.

New snapshotted options (also configurable per preset):

    DESKTOP_ENABLE_VULKAN=true
    DESKTOP_ENABLE_OPENGL=true
    DESKTOP_VULKAN_SECONDS=40
    DESKTOP_OPENGL_SECONDS=40
    DESKTOP_GPU_RESOLUTION=1280x720

The six-cycle rotation is normal / 1080p media / Vulkan / 4K media / OpenGL / normal. Network transfers continue on even cycles. Both graphics programs use native Wayland, FIFO presentation and five-second scenes, looping for at most the configured duration (plus shutdown grace). Cycle cleanup can stop them sooner. The media cadence is now two out of six cycles rather than every second cycle. Graphics processes inherit the normal session configuration and are tracked in their own process groups. Output is logged separately per cycle and selected lines are printed into the recording log. Known software renderer names in output trigger early termination; this is best-effort, not proof of hardware acceleration. Missing commands fail at desktop startup; unsupported graphics drivers may cause the benchmark to fail with a warning. Disable the relevant workload if necessary. No additional preparation step is needed.

Quick test: `DURATION=300 ./workloads/desktop-workload-v0.6.sh run` (extend if fewer than five cycles complete). Direct script invocations do not inherit preset settings, so pass ENABLE_SMARTGIT=false if needed. Syntax and mock graphics invocation tested; actual GPU/Wayland execution not tested here.
