# My changes to pi-Stomp (branch `My_Changes`)

Fork: `maarthome/pi-stomp` of `TreeFallSound/pi-stomp`. The pi-Stomp itself has no git checkout; the source is
copied from the dev Pi with `./deploy.sh`. Companion repo: `maarthome/surge` (see its `MY_ADAPTIONS.md`), which
exposes Surge XT's controls as LV2 patch properties, which this display edits directly.

## 1. What is changed

| Change | File | Effect |
|---|---|---|
| Tweak 2 press = back | `plugins/base.py` (`PluginPanel.on_event`, `_BACK_TWEAK_ID`) | In any plugin screen (parameter window and the bespoke panels), pressing the Tweak 2 encoder closes it and returns to the pedal block overview. Not active outside plugin screens. NAM capture handles its own events and is not covered. |
| Horizontal sliders by default | `plugins/parameter_window.py` (`ParameterWindow.build_slots`) | A plugin without its own panel and without a hand-set `pinned_params` shows every parameter as a horizontal slider (upstream pinned the first 4 continuous parameters as arc rings). Plugins with a `panel_cls` or a `pinned_params` registration (see the list in section 3) keep their own screens. Taking upstream's `parameter_window.py` whole in the file-picker merge brought the heuristic back; restored. Upstream's layout test `test_dials_and_three_rows_fit_without_scrolling` (`tests/v3/test_generic_parameter_behavior.py`) monkeypatches `build_slots` to `_heuristic_slots`, so it still covers upstream's one-row-of-dials-plus-three-rows rule while the fork default stays sliders. The snapshots in `tests/v3/test_caps_noisegate_menu.py` are this fork's: every parameter a slider, scrolling on overflow. |
| Full-width parameter window | `plugins/parameter_window.py` (`_window_size`) | A window without rings uses the full display width. |
| Ring/slider choice per plugin | `tools/plugin_rings.py` | Writes a marked block in `plugins/pinned_params.py`: `off` = every parameter a horizontal slider (the default), `first4` = first 4 as rings, `all` = every parameter an arc ring (scrolls), `on` = remove the override. |
| Wider value column | `plugins/parameter_window.py` (`_VALUE_W`, `_window_size`) | The value readout on a list row is 62 px, not upstream's 42, so a 5-digit frequency (`20000 Hz`, 61 px) and a signed dB (`-12.5dB`, 50 px) are no longer cut off. The slider bar keeps its 72 px, the window grows by the same 20 px and is still capped at `WIN_W` 304, so labels only lose room once the widest is over 133 px. `_window_size` now builds the width from `_BAR_LEN`/`_VALUE_GAP`/`_VALUE_W` instead of repeating them as literals, so the two cannot drift apart. |
| Test | `tests/v3/test_value_column_width.py` | Real values (frequency, signed dB, percentage) survive the column uncut. |
| Active preset on the display | `modalapi/ws_protocol.py` (`PluginPresetMessage`), `Plugin.preset_uri` (`modalapi/plugin.py`), `modalapi/modhandler.py`, `plugins/parameter_window.py` (`chosen_preset_label`) | The Presets row names the preset mod-ui reports as loaded, so it is right after a reboot, follows a preset chosen in the web GUI, and follows a pedalboard snapshot (a snapshot stores a preset per plugin, and mod-ui announces the change with `preset`). mod-ui sends `null` once the plugin's state no longer matches, and the row then reads None. Picking on the device paints optimistically; the echo decides. |
| Test | `tests/v3/test_plugin_presets_row.py` | Preset reported by mod-ui, snapshot change, `null`, and a preset saved after the list was read. |
| Test | `tests/v3/test_tweak2_back.py` | Tweak 2 press closes the open parameter window. |
| Shortcircuit XT macro names | `plugins/shortcircuit_xt/window.py` (`_scxt_param_label`), `PluginCustomization.param_label_fn` (`modalapi/plugin_customization.py`), `Plugin.param_label` (`modalapi/plugin.py`), `plugins/parameter_window.py`, `pistomp/lcd320x240.py` | Shortcircuit XT (`maarthome/shortcircuit-xt`) reports its 16 macro names as the patch property `#lv2-macro_names`. The parameter window, knob labels and footswitch labels show those names (e.g. "Cutoff") for the macro ports `p0`–`p15` instead of "Macro 1"; a macro without its own name keeps the port name. The name follows a rename in the panel live. Needs the Shortcircuit XT build from 27 Nov or later (`macro_names` made writable, so mod-ui caches it and replays it when pi-Stomp connects). |
| Shortcircuit XT: select part | `plugins/shortcircuit_xt/window.py` (`ScxtWindow`), `plugins/shortcircuit_xt/data.py`, `PluginExtraData.merged_with` (`modalapi/plugin_customization.py`), `AsyncWebSocketBridge.send_patch_string`, `modalapi/pedalboard.py` (patch parameters lead the list) | The Shortcircuit XT window starts with a **Select part** row, then the macros. Clicking it offers Part (default) or Wave; the folder menu then opens on the plugin's current folder (shared with its MOD panel) with only that kind of file. A folder opens the next menu, `.. (up)` the parent; a file is loaded with the panel's load mode. Uses the plugin's `browse`, `listing` (assembled from its chunks) and `load_path` properties. A plugin fed by several patch properties keeps the others through `merged_with`. |
| Test | `tests/test_shortcircuit_xt.py` | Macro labels before and after the names arrive. |
| Patch properties as parameters | `PatchParam` and `PluginCustomization.patch_params` (`modalapi/plugin_customization.py`), `Parameter.patch_uri` (`common/parameter.py`), `_patch_parameters` (`modalapi/pedalboard.py`), `Plugin.apply_patch_value` (`modalapi/plugin.py`), `send_patch_param` (`modalapi/websocket_bridge.py`), `_apply_patch` / `_publish_plugin_param` (`modalapi/modhandler.py`) | A plugin can declare LV2 patch properties (not control ports) as editable parameters. Values come from mod-ui's `patch_set` messages, edits go back as `patch_set`, and they are left out of Reset. Surge XT (JUCE) needs this: it has no control ports. |
| Surge XT screen | `plugins/surge_xt/__init__.py`, `PluginCustomization.window_cls`, `pistomp/lcd320x240.py` | Top row = patch: press Tweak 1 / NAV to open a file-style browser like Shortcircuit XT's (`.. (up)`, `/folder` rows, patches; `/My presets`, factory categories, `/3rd party` > author > patch) and a "Loading ..." box after picking. If the list is missing a message says to run `build-lv2-pi.sh --deploy`; the other 48 rows follow in playing order and always show the loaded patch's values. Needs `surge-patches.json` in the `Surge XT.lv2` bundle (written by `build-lv2-pi.sh`). |
| Plugin presets | `Handler.plugin_user_presets` / `load_plugin_preset` (`pistomp/handler.py`, `modalapi/modhandler.py`) | Lists a plugin's saved mod-ui presets and loads one through mod-ui's REST API. Used by the Surge "My presets" menu. |
| Presets button | `Handler.plugin_presets`, `ParameterWindow._open_presets` (`plugins/parameter_window.py`) | Every ToobAmp plugin screen (URI starts with `http://two-play.com/plugins/toob`) that has presets (factory bundle presets and saved ones) gets a full-width Presets button above Back / Bypass / Reset. It opens a list; picking a row loads the preset through mod-ui. The list is read from mod-ui's `effect/get_non_cached` and cached per plugin type; opening the menu refreshes it. |
| Test | `tests/test_surge_xt.py` | Row order, `patch_set` reconcile, junk ignored, patch enum, menu tree. |
| Deployed version on screen | `deploy.sh`, `modalapi/modhandler.py` (`_deployed_version`, `system_info_load`) | System Info shows the version of the source actually deployed (`git describe --tags --always --dirty=*`, e.g. `v3+-140-g68bb1757`) instead of the image's package version. Upstream's newest tag on this line of history is named `v3+` (at "Cut v3.3.0"); there is no `v3.3.x` or `v3.4.0` tag, so the string anchors there. **The dev Pi needs upstream's tags fetched** (`git fetch upstream --tags`) — without them `--tags` finds nothing, `--always` takes over and the display degrades to a bare short sha. `deploy.sh` stamps it into `.deployed-version` in the device's source directory; `system_info_load` reads that ahead of the `dpkg-query` fallback. The `*` means the dev Pi's tree was dirty at deploy time. `DpkgDriftCheck` does not run on this path — its `*` only means "files differ from the .deb", which is true of every rsync deploy. The stamp is staged through `mktemp`, never written into the work tree, so the test suite cannot mistake a dev machine for a deployed install. Its second line records the device's `pi-stomp` package version (`pkg=3.4.0-0`): dpkg does not own the stamp, so an `apt upgrade` of `pi-stomp` replaces the source but leaves the stamp behind describing code that is gone — `_deployed_version` drops it when the recorded package no longer matches, and the display falls back to the package version until the next deploy. |
| Test | `tests/v3/test_system_menu.py` (`test_system_info_load_deployed_stamp`, `test_deployed_version_reads_the_stamp`) | Stamp wins over dpkg and suppresses the drift check; a missing stamp reads empty so the dpkg path stays reachable. |
| Test fixture honours `text=` | `tests/integration/conftest.py` (`_fixture_check_output`) | Upstream 3.4.0's stack fixture patched `subprocess.check_output` to return bytes for every call, while `JackMute.is_muted()` asks for `text=True` and then does a string test — `TypeError: a bytes-like object is required` in ~23 wifi/Bluetooth tests, on any machine. The replacement returns str when `text`/`encoding`/`universal_newlines` is set, and answers a `jack_lsp` query with a monitor link present (not muted), which is how a fresh stack boots. Belongs upstream; carried here so the crash does not mask real failures. |
| `update.sh` | `update.sh` (new) | One command for the whole update: device packages first (they own the venv, the systemd unit, mod-host and MOD-UI), then merge `upstream/main`, `uv sync`, the test and `pyright` gate, then `deploy.sh` — because an `apt upgrade` of `pi-stomp` overwrites `/opt/pistomp/pi-stomp`, which is this fork's deployed code. Refuses a dirty tree; `--no-packages`, `--no-merge`, `--no-tests`. |
| One LCD push per tick | `pistomp/lcd320x240.py` (`_poll_updates`) | The tick runs inside `with self.pstack.batch():`, and the `pstack.poll_updates()` that sat halfway through it is gone — batch's exit flushes once, after every widget has ticked. Before, each widget that dirtied a few pixels cleared `INLINE_BUDGET_MS` (8 ms) on its own and pushed immediately, so four moving widgets paid the 0.27 ms fixed per-push cost four times. The budget was never wrong per push; the decision was simply made per push instead of per tick. Costs up to one tick (10 ms) of latency for an update that previously appeared inline. |
| Skip a repeated address window | `uilib/lcd_ili9341.py` (`_block_fast`, `_last_window`) | The panel keeps its address window until it is changed, and `RAM_WRITE` rewinds the pointer to the window origin — so a push of the same rect needs the data write alone. Four of the six `os.write`s a push makes are CASET/PASET. Worthless on its own when several different rects move per frame, but once the tick coalesces into one union box that box repeats frame after frame and the cache hits every time. Invalidated by `clear()`, by the `data is None` path that falls through to Adafruit's `_block`, and at construction. |
| Long names scroll in the file browser | `uilib/text.py` (`ScrollingText.scroll_span`, `apply_scroll`, `scroll_unselected`), `uilib/menu.py` (`Menu.scrolling_rows`, `Menu.tick`), `plugins/back_menu.py` | A model or IR name routinely outruns its row and was simply cut off. `ScrollingText` already ping-pong scrolled, but only the selected row and only on its own timer. Now `Menu.tick` drives every overflowing row from **one clock**: same speed everywhere, travel set by the longest name. Out, a row leaves 0 with the rest and parks at its own end; back, every row leaves its end on the same beat and parks at 0 — clamping only the outbound leg left the short rows standing still while the long one caught up, which read as staggered. A dozen rows each on a separate timer is unreadable. `Menu.scrolling_rows` opts a menu in (off by default: a row in motion is a dirty rect every tick) and `BackMenu`, which draws the file browser, turns it on. `Dialog.tick` is a no-op, so nothing would move without `Menu.tick`; only the panel on top of the stack is ticked, so a buried menu costs nothing. The anchor resets when the menu rebuilds, and after a stall over 250ms, so motion restarts rather than jumping. Rows with a badge keep the plain widget. The 2s opening pause leaves snapshots unchanged. |
| Upstream's file picker adopted | `plugins/file_picker.py` (upstream), `plugins/file_browser.py` (deleted), `modalapi/user_files.py`, `modalapi/websocket_bridge.py`, `common/parameter.py`, `modalapi/plugin.py` | Upstream rebuilt file browsing independently in 3.4.2+ (PR #326), so this fork's own browser was dropped rather than carried alongside it: `path_choices` on `Parameter`, `_file_parameters` in `pedalboard.py` and `plugins/file_browser.py` are gone, and paths now travel as LV2 Path properties (`send_path_property`, type `p`) instead of strings. What upstream has no equivalent for is kept: `patch_uri` and `_patch_parameters`, which Surge XT and Shortcircuit XT are built on, `apply_patch_value` minus its file branch, and `send_patch_string` / `send_patch_param`, which the Shortcircuit window calls directly. One snapshot (`test_file_picker/test_visuals/back_in_window`) was reaccepted: four corner pixels of the button outline differ by one in the blue channel, from the retained LCD batching. |
| Startup backoff test records only its own thread | `tests/test_failfast_startup.py` (`_sleep_recorder`) | `patch("modalapi.modhandler.time.sleep")` looks module-scoped but sets the attribute on the stdlib `time` module, so every thread alive during the block is recorded. A leaked worker's 1 ms backoff turned `[0.25, 0.25]` into `[0.001, 0.25, 0.25]` at random, and since `update.sh` gates the deploy on the suite, a flake here blocked deploying. The recorder keeps only sleeps from the thread that created it. Upstream's bug; a candidate for the PR. |
| Presets row on parameter windows | `plugins/parameter_window.py` (`_has_presets`, `open_presets`, `_load_preset`, `_PresetRow`), `tests/v3/test_plugin_presets_row.py` | Any plugin mod-ui lists presets for, whoever made it, gets a "Presets" row at the top of its list on the device display, above the file rows and the parameter rows and drawn like a file row; clicking it lists the presets and picking one loads it through mod-ui, and the row then shows the chosen name. mod-ui never says which preset a plugin booted with, so it reads "None" until one is picked rather than guessing (`plugin_presets`, `load_plugin_preset` in `modhandler.py`). The row has twice been lost by resolving a `parameter_window.py` conflict in upstream's favour, so its test lives in a file upstream does not have and cannot take away. |
| MOD-UI follows linked directories | `tools/patch_modui_symlinks.py` (new), `deploy.sh` | MOD-UI's `FilesList` indexes user files with `os.walk`, which lists a symlinked directory but never descends into it — so models kept in a plugin bundle and linked into `user-files` are invisible to the web GUI, while the display (which scans the disk with `os.scandir`) shows them. The patch swaps that one walk for a loop-safe equivalent that follows links, visiting each real path once so a link pointing back up its own tree terminates. It is anchored on the exact stock line and refuses to touch a `webserver.py` it does not recognise, keeps a `.pistomp-orig` backup, compiles the result before writing it, and is a no-op when already applied. `deploy.sh` runs it after every rsync and restarts `mod-ui` only when it changed something — MOD-UI is a separate package, so its next upgrade reverts the patch. `--check` reports, `--restore` puts the stock file back. Exit codes: 0 already patched, 10 patched now, 2 refused. MOD-UI has written that walk two ways — the older one inlines the join, 3.4.2 assigns `basepath` first — so both are anchored, each with the line above it, since the file now holds two other `os.walk` calls (pedalboard zip import, HTML digest) that must not be touched. A third form refuses and names what it tried. |
| MOD-UI zooms to fit the plugins | `tools/patch_modui_fit.py` (new), `deploy.sh` | Adds `fitContent` to MOD-UI's `pedalboard.js`: zooms and centres on the bounding box of all plugins, never past MOD-UI's max zoom. Runs ~0.3 s after a pedalboard loads, on the **F** key (not while typing) and on a new fit button in the bottom bar left of the transport (stop/BPM) icon, whose lit state is auto-fit (refits when plugins or window change; remembered in the browser). Static JS only, so no mod-ui restart; reload the page with Ctrl+F5. `--check`, `--restore`; an upgrade of MOD-UI reverts it, deploy reapplies it. |
| Bench for the above | `tools/bench_push_modes.py` (new) | Drives the real panel at a simulated 100 Hz under four strategies — `current`, `coalesce`, `window`, `both` — reporting ms/frame, `os.write`s/s, KB/s, SPI and DMA interrupts/s and context switches/s. `--rects N` sets how many widgets move per frame, which is what decides whether coalescing or the window cache carries the win. Needs the LCD free (stop the service) and the venv python: `SDL_VIDEODRIVER=dummy /opt/pistomp/venvs/pi-stomp/bin/python tools/bench_push_modes.py --rects 4`. |

## How the code gets onto the pedal

Four places hold code, and two of them write to the same directory:

| Where | What | Written by |
|---|---|---|
| `~/git/maarthome/pi-stomp` on the dev Pi | the only git checkout, branch `My_Changes` | you, and `git pull` |
| `/opt/pistomp/pi-stomp` on the pedal | the running fork - no git here at all | `deploy.sh` (rsync), **and** the `pi-stomp` .deb |
| `/opt/pistomp/venvs/pi-stomp` | the service's python venv | the `pi-stomp` .deb |
| `/opt/pistomp/venvs/mod-ui` | MOD-UI, a separate package | the `mod-ui` .deb |

The trap is row two. `apt upgrade` of `pi-stomp` installs into `/opt/pistomp/pi-stomp`, the same
tree `deploy.sh` rsyncs into - so a package upgrade silently replaces this fork with stock
pi-Stomp. The display loses the file browser, the Surge and Shortcircuit screens, everything.
Nothing warns you; the pedal just behaves like a fresh one.

So packages always go first, deploy always goes last. `update.sh` does exactly that:

1. ssh to the pedal, `apt-get update && apt-get -y upgrade` (this is where MOD-UI moves too)
2. merge `upstream/main` into `My_Changes`
3. `uv sync`
4. `pyright` and the full test suite, as a gate - a failure stops the run before anything deploys
5. `./deploy.sh`

```
tmux new -A -s build
```

```
cd ~/git/maarthome/pi-stomp && git pull && git status --short && ./update.sh
```

`update.sh` refuses a dirty tree, hence the `git status`. `--no-packages` skips step 1,
`--no-merge` step 2, `--no-tests` step 4.

**The System menu's "Updates and Recovery"** starts the `pistomp-recovery` service, which lives in
the `pi-gen-pistomp` image rather than in this repo. It takes the normal stack down to do its work.
Whatever it refreshes, if it touches the `pi-stomp` package then `/opt/pistomp/pi-stomp` is stock
afterwards - so follow it with `./update.sh --no-packages`, which merges, gates and redeploys
without repeating the apt step.

**MOD-UI is a separate package** in its own venv. It is not this fork and `deploy.sh` never touches
it, so any local change to it (see the symlink note below, if we make one) is reverted by its next
upgrade and has to be reapplied.

### LCD push cost

Measured on the pedal (Pi 5, SPI 50 MHz actual — `pistompcore.py` asks for 66.67 MHz and the RP1 divides 200 MHz
by an even integer, so the ladder is 100/50/33.3/25/20 and the request lands on 50). Four 64x18 widgets moving at
100 Hz:

| | ms/frame | writes/s | SPI irq/s | ctxt/s |
|---|---|---|---|---|
| before | 2.71 | 2400 | 6000 | 7125 |
| coalesced tick | 1.94 | 600 | 1500 | 1729 |
| window cache alone | 2.56 | 2400 | 6000 | 6976 |
| both | **1.83** | **200** | **300** | **735** |

A third off the frame time, and an order of magnitude off the syscalls and interrupts. The per-push fixed cost
falls out of the first two rows at 0.246 ms, against the 0.2727 ms already fitted for the Pi 5 in
`uilib/spi_timing.py`.

The clock is not the lever: 9,216 bytes a frame is 1.47 ms on the wire at 50 MHz, and the only step up the Pi 5's
divisor ladder is 100 MHz — ten times the ILI9341's specified 10 MHz write clock, where 50 is already five times
over and getting away with it on short wiring.

Background: a plugin's parameter list is built only from its LV2 control input ports that are also stored in the
saved pedalboard. Pinned parameters (`pinned_params`) are drawn as arc rings, the rest as a scrolling list of
horizontal sliders; an empty `pinned_params=()` means no rings at all.

## 2. Procedures

### Get and deploy

```
cd ~/git/maarthome
git clone https://github.com/maarthome/pi-stomp.git
cd pi-stomp
git checkout My_Changes
git remote add upstream https://github.com/TreeFallSound/pi-stomp.git
./deploy-pi-stomp.sh   # rsync to /home/pistomp/pi-stomp on the pi-Stomp, restarts mod-ala-pi-stomp
```

`build-pi-stomp.sh` and `deploy-pi-stomp.sh` are the uniform pair every repo under
`~/git/maarthome/` has: no arguments means all devices this repo supports (here only the
pi-Stomp), and `-?` lists the options, with the install paths in the deploy one. Both are
thin: there is nothing to compile, so `build-pi-stomp.sh` does `uv sync`, `pyright` and
`pytest`, and `deploy-pi-stomp.sh` calls upstream's `deploy.sh`, which keeps the rsync
exclude list, the version stamp and the MOD-UI patches in one place and current. Running
`./deploy.sh` directly still works and does the same thing.

`deploy.sh` overwrites the source on the device (`--delete`); do not edit files there. Logs:

```
ssh pistomp@pistomp.local "journalctl -u mod-ala-pi-stomp -f"
```

### Run the tests

Upstream's wifi and Bluetooth menu tests are broken in 3.4.0 beyond the `text=` crash above (missing
`disconnect` calls, an extra `ScanCmd`, stale snapshots). Verified by applying only the fixture fix to a clean
`upstream/main` checkout: the same 37 failures appear there, so they are not mine and not this fork's. Everything
else passes — 1625 tests. To gate a deploy on a suite that is actually green:

```
uv run pytest -q --ignore=tests/v3/test_wifi_menu.py --ignore=tests/v3/test_bluetooth_menu.py --ignore=tests/v3/test_wifi_menu_navigation.py && uv run pyright
```

Drop the `--ignore` flags once upstream fixes those files, and check them then — they do cover real UI.

### Merging upstream: never lose working behaviour

Functionality that already works stays working. When a conflict is resolved by taking upstream's whole file, diff
that file against this fork's pre-merge version *before* committing and list what of ours it drops:

```
git diff ORIG_HEAD -- plugins/parameter_window.py | grep '^-' | grep -v '^---'
```

Re-apply every one of those, or ask first if keeping one is genuinely impossible. Re-applying from memory is how
the Presets row was dropped twice.

### Update order: packages first, then deploy

The `pi-stomp` .deb installs to `/opt/pistomp/pi-stomp/`, the same tree `deploy.sh` rsyncs into. Updating packages
(recovery menu's Update-packages, or `apt upgrade`) therefore **replaces this fork's code with upstream's packaged
source**, and the pedal runs stock until the next deploy. Packages first, fork second:

`./update.sh` does the whole thing in that order:

```
cd ~/git/maarthome/pi-stomp && git pull && ./update.sh
```

It refuses to start on a dirty tree, upgrades packages on the device, merges and pushes `upstream/main`, runs
`uv sync`, gates on the tests and `pyright` (verbose, so each test name and the percentage scroll past as it
goes), then calls `deploy.sh`. Stops on a merge conflict and tells you to
resolve and re-run with `--no-merge`. Flags: `--no-packages`, `--no-merge`, `--no-tests`, `--help`.

The package is what carries venv dependencies, the systemd unit, mod-host and MOD-UI; `deploy.sh` only rsyncs
Python and cannot install a new dependency (3.4.0's `dbus-fast` is why the service once failed to start). Doing
the two steps by hand is the same thing:

```
ssh pistomp@pistomp.local "sudo DEBIAN_FRONTEND=noninteractive apt-get update && sudo DEBIAN_FRONTEND=noninteractive apt-get -y upgrade"
cd ~/git/maarthome/pi-stomp && git fetch upstream && git merge upstream/main && uv sync && ./deploy.sh
```

Don't take a package update right before playing: between the upgrade and the deploy the pedal runs stock
upstream source, without the changes in section 1.

### Check which version is on the pedal

System Info shows what `deploy.sh` stamped. To read it from a shell instead:

```
ssh pistomp@pistomp.local 'cat /home/pistomp/pi-stomp/.deployed-version'
```

Empty or missing means the pedal is running packaged source, so the display falls back to `dpkg-query` — which
reports the image's version (e.g. `3.3.3-0`), not this tree's. A real release still needs the version bump in
`pi-gen-pistomp`.

After updating packages on the pedal, the display shows the package version again until you re-deploy — the
upgrade replaced the source tree, so the stamp is deliberately ignored.

A bare short sha (`68bb1757`) instead of a `v...-g...` string means this clone has no tags; fetch them:

```
git fetch upstream --tags && git push origin --tags
```

The `Build:` line is separate and is not affected by deploying: it comes from `/home/pistomp/.osbuild` on the
device and describes the OS image, not this source tree.

### Change the Surge XT parameter list or order

Edit `_KNOBS` in `plugins/surge_xt/__init__.py` (storage id, label, default; the order is the display order), then
`./deploy.sh`. No re-adding of the plugin and no pedalboard re-save are needed; the list is built from this table.

### Choose rings or sliders for a plugin

```
python3 tools/plugin_rings.py "Surge XT.lv2" all      # all rings
python3 tools/plugin_rings.py "Surge XT.lv2" first4   # first 4 rings, rest sliders
python3 tools/plugin_rings.py "Surge XT.lv2" off      # all horizontal sliders (default)
python3 tools/plugin_rings.py "Surge XT.lv2" on       # remove the override
python3 tools/plugin_rings.py "Surge XT.lv2" status
git commit -am "Surge XT: <layout>" && git push
./deploy.sh
```

The bundle name is looked up in `~/.lv2` and the system LV2 folders on the dev Pi (or give a path); the plugin URI is
read from its `manifest.ttl`. For `all`, symbols and names come from the installed bundle's TTL.

### Change which encoder goes back

Edit `_BACK_TWEAK_ID` in `plugins/base.py` (1-3), commit, `./deploy.sh`. To disable the feature, remove the
`isinstance(event, SwitchEvent) ... _BACK_TWEAK_ID` branch in `PluginPanel.on_event`.

### Change when the window goes full width

The condition in `_window_size()` in `plugins/parameter_window.py` (full width for no rings or 4+ rings).

### Which plugins keep their own edit screens

22 plugins register their own panel class (`panel_cls`): the compressors, EQs, GxCabinet, TAP Reverberator, Mixer, Notes. 22 registrations pick their rings by hand (`pinned_params`): System Compressor, Collision Drive, C* AmpVTS, BollieDelay (+XT), TAP Dynamics, TAP Chorus/Flanger, Gx Amp, Valve, Kuiza, Musical Delay, String Machine, ePiano, Degrade, CAPS Noisegate, 3 Band EQ, 3 Band Splitter, MDA MultiBand, MDA Bandisto, NAM. All other plugins use the slider default. To list them from the code:

```
grep -rn "panel_cls=\|pinned_params=" plugins | grep -v "^plugins/.*def "
```

To give another plugin rings, add a `register(URI, customization=PluginCustomization(pinned_params=(PinnedParam(Symbol("..."), "Label"), ...)))` in `plugins/pinned_params.py`, or use `tools/plugin_rings.py`.

### Take over upstream updates

```
git fetch upstream
git merge upstream/main
```

Conflicts can only occur in `plugins/base.py`, `plugins/parameter_window.py` and `plugins/pinned_params.py`
(my changes are small, in `PluginPanel.on_event`, `_window_size()` and the `plugin-rings` blocks). Then:

```
uv sync && uv run pytest && uv run pyright
./deploy.sh
```

Project rules (see `CLAUDE.md`): pyright zero errors, no `getattr`/`hasattr`, AGPL header on production python files, rare short comments.

### Shortcircuit XT macros: knobs, display and MIDI

- Edit: open Shortcircuit XT on the pi-Stomp; the macros are in the parameter list with their names.
- pi-Stomp knob or footswitch, or an external MIDI controller: in MOD-UI hover over the Shortcircuit XT pedal,
  click the gear (settings), click the address button next to the macro, choose the knob, or MIDI and then
  MIDI learn and move the controller. pi-Stomp picks up the assignment without a reload.

### Not yet verified

The full test suite was not run when these changes were written; pyright on the changed files is clean and `tests/test_shortcircuit_xt.py` passed in isolation (no dependencies available there). Run these once on the dev Pi.
Existing LCD snapshots of plugins that used the old ring heuristic will differ; check them and accept with `--snapshot-update`.

```
uv run pytest
uv run pyright
```
