# Device profiles

`galaxy_companion/device.py` decides which device is running and what Galaxy
Companion may drive on it. The UI, the session backend
(`galaxy-companion-hardware`), the S Pen pairing service and the privileged
helpers (boot switch, updater, keyboard diagnostics) all read the same result.

A profile is a JSON file named after the device. It only describes hardware;
it never runs code. Profiles are searched in:

1. `/etc/galaxy-companion/devices/` for local overrides
2. `/usr/share/galaxy-companion/devices/`, shipped here or by a device port's own package

## A minimal profile

A phone with a vibration motor:

```json
{
  "id": "star2lte",
  "name": "Galaxy S9+",
  "model": "SM-G965F",
  "form_factor": "phone",
  "soc": "Samsung Exynos 9810",
  "match": {"compatible": ["samsung,star2lte"], "model": ["Samsung Galaxy S9+ (SM-G965F)"]},
  "features": ["haptics"],
  "haptics": {"vibrator_input": "max77693-haptic", "fixed_intensity": false}
}
```

[`gts9uwifi.json`](../packaging/galaxy-companion/usr/share/galaxy-companion/devices/gts9uwifi.json)
is the complete example: S Pen sysfs attributes and Bluetooth, keyboard cover
models and their protocol IDs, flashlight helper, boot partitions, dual boot and
the port's release repository.

Without a profile the app still detects a vibration motor, fprintd and a Wacom
EMR digitizer. Features that need exact knowledge of the board (keyboard covers,
the S Pen silo, dual boot, updates) stay off rather than guess.

## Matching

1. `GALAXY_COMPANION_DEVICE=<id>` forces a profile (tests, trying a profile).
2. Otherwise the first profile whose `match.compatible` shares a string with
   `/sys/firmware/devicetree/base/compatible`.
3. Otherwise the first whose `match.model` equals the device tree `model`.
4. Otherwise the device is *generic*: its name is the device tree model, and it
   gets only auto-detected features.

Directories, highest precedence first; the first file seen for an `id` wins:
`$GALAXY_COMPANION_DEVICES_DIR`, `/etc/galaxy-companion/devices`,
`/usr/share/galaxy-companion/devices`. A device port can ship its profile in its
own package, under `/usr/share/galaxy-companion/devices/<id>.json`.

## Features

| Feature | What it enables | Auto-detected |
|---|---|---|
| `spen` | S Pen digitizer button events | Wacom EMR Digitizer input |
| `spen-dock` | silo attributes: docked, orientation, charging, hover rejection, digitizer off when docked | no |
| `spen-remote` | Bluetooth LE remote: air actions, pointer mode, battery, docked pairing | no |
| `keyboard-cover` | pogo Book Cover keyboards: special key remapping, diagnostics | no |
| `haptics` | FF_RUMBLE vibration motor: on-screen keyboard and notification feedback | known motor names |
| `fingerprint` | fprintd enrollment page | fprintd installed |
| `flashlight` | Quick Settings toggle with brightness, and the "Toggle the flashlight" action | no |
| `dual-boot` | Android/Linux switching, with the Dualboot Android app ([dual-boot.md](dual-boot.md)) | no |
| `updates` | whole-port updates published as GitHub releases | no |
| `notification-led` | LED page: rules for a multicolour status LED (notifications per app, battery, charging, media), quiet hours | no |
| `charge-limit` | "Other" page: stop charging at a chosen level | no |
| `bixby-key` | "Other" page: single, double and long press of the Bixby button, with the S Pen's actions | no |
| `stock-firmware` | Stock firmware page: Samsung's firmware for the parts of a port taken from it ([below](#stock-firmware)) | no |
| `usb-gadget` | USB Gadgets page: what the device is to a computer, through the port's gadget daemon ([below](#usb-gadgets)) | the daemon on the bus |
| `sleep-options` | "Other" page: lock the screen when sleeping, Wi-Fi while asleep ([below](#sleep-options)) | no |

`updates` with `"backend": "pacman"` instead of a GitHub repository gives the
System updates page ([below](#system-updates-through-pacman)); a `fingerprint`
profile with a `fingerprint.sensor` enrolls full screen
([below](#under-display-fingerprint-readers)).

The S Pen page appears with `spen` plus `spen-dock` or `spen-remote`: a bare
digitizer has nothing to configure. A leading minus (`"-haptics"`) removes a
feature that would otherwise be detected.

## Fields

All sections are optional; only the ones a listed feature needs are read.

```jsonc
{
  "id": "gts9uwifi",                 // file name without .json
  "name": "Galaxy Tab S9 Ultra",     // shown in the UI
  "model": "SM-X910",
  "form_factor": "tablet",           // "phone" or "foldable": the home page icon
  "soc": "Qualcomm Snapdragon 8 Gen 2 for Galaxy (SM8550)",  // About → Details
  "match": {"compatible": ["samsung,gts9uwifi"], "model": ["Samsung Galaxy Tab S9 Ultra Wi-Fi"]},
  "features": ["spen", "spen-dock", "..."],
  "port": {"name": "...", "website": "...", "issues": "..."},  // About credits

  "spen": {
    "digitizer_input": "Wacom EMR Digitizer",  // evdev name with BTN_STYLUS
    "dock_attribute": "pen_docked",            // /sys/bus/i2c/devices/*/<this>
    "ble_reset_attribute": "pen_ble_reset",
    "battery_supply": "gts9u-spen",            // /sys/class/power_supply/<this>
    "pointer_aspect": 1.6                      // panel width / height
  },
  "keyboard_cover": {
    "input_prefix": "Book Cover Keyboard",     // evdev name the backend grabs
    "pogo_driver": "samsung-gts9u-stm32-pogo", // /sys/bus/i2c/drivers/<this>
    "firmware_service": "...", "firmware_file": "...",  // diagnostics only
    "models": [{"model": "EF-DX920", "name": "...", "protocol": 214,
                "ai_key": true, "touchpad": false}]
  },
  "haptics": {"vibrator_input": "gpio-vibrator", "fixed_intensity": true},
  "flashlight": {"led": "white:flash",                      // the torch LED (default)
                 "helper": "/usr/bin/gts9u-flashlight",      // a port's own; optional
                 "schema": "io.github.agcarbajo.GTS9UFlashlight",
                 "icon": "gts9u-flashlight-symbolic"},
  "dual_boot": {"partitions": [{"name": "boot", "size": 100663296, "fallback": "/dev/sda21"},
                               "init_boot", "vendor_boot", "dtbo"],  // or just names
                "kernel_partition": "boot",
                "linux_root": "linuxroot",            // Linux's root, mounted by the Android app
                "android_devices": ["gts9uwifi"],     // ro.product.device
                "android_data": "userdata",
                "sets_dir": "/var/lib/gts9u-boot-sets",
                "backups_dir": "/var/lib/gts9u-boot-backups",
                "noask_rule": "/etc/polkit-1/rules.d/49-gts9u-boot-switch.rules"},
                // see dual-boot.md; a port with updates but no dual boot lists
                // its partitions as a top-level "boot_partitions" instead
  "notification_led": {"led": "rgb:status",          // /sys/class/leds/<this>
                       "default_trigger": "..."},   // given back when the rules are off
  "bixby_key": {"input": "gpio-keys", "code": 212},  // evdev name and key code; read, never grabbed
  "device_image": {"product_code_file": "/path/to/product-code"},  // optional, see "Device image"
  "charge_limit": {"method": "charge-behaviour",     // or "threshold"
                   "battery": "max170xx_battery",    // /sys/class/power_supply/<this>
                   "charger": "max77705-charger",    // has charge_behaviour (that method)
                   "levels": [60, 65, 70, 75, 80, 85, 90, 95]},  // optional
  "updates": {"repository": "owner/repo", "device": "gts9uwifi",
              "identity_file": "/usr/lib/gts9u-release.json",
              "asset_pattern": "regex of the installation ZIP name",
              "format_marker": "gts9u-update-format",
              "bootstrap_asset": "gts9u-update.pyz",
              "root_label": "UBTS9U_UFS",
              "required_packages": ["ubuntu-gts9u-device", "ubuntu-gts9u-hardware"],
              "offline_unit": "gts9u-offline-update.service",
              "lock": "/run/lock/gts9u-boot.lock"},
  // or, for a port that ships as an Arch Linux package repository:
  // "updates": {"backend": "pacman", "meta_package": "gts7xl-device"},
  "stock_firmware": {"keep": ["vendor", "system"],          // images to keep from super
                     "after": ["/usr/local/sbin/gts7xl-stock-blobs"]},  // hooks, run as root
  "usb_gadget": {"bus_name": "org.gts7xl.Gadget",           // system bus name of the daemon
                 "object_path": "/org/gts7xl/Gadget",       // default: from bus_name
                 "interface": "org.gts7xl.Gadget"},         // default: bus_name
  "fingerprint": {"sensor": {"x": 0.9502, "y": 0.5,         // centre, fractions of the panel
                             "diameter": 0.0341},           // fraction of its long side
                  "native": "landscape",                    // orientation x/y are given in
                  "animations": "/var/lib/gts7xl-fp-ui"},   // the maker's Lottie files, optional
  "sleep": {"wifi_config": "/etc/gts7xl/sleep.conf"}        // see "Sleep options"
}
```

`scripts/test-device-profiles.py` validates every shipped profile, the matching
rules and the pages the real window builds for each device.

## Vibration motors

`device.VIBRATOR_NAMES` and `70-galaxy-companion-uinput.rules` list the same motor
names, so the desktop user can open them: `gpio-vibrator`, `pwm-vibrator`,
`regulator-haptic`, `max77693-haptic`, `max77843-haptic`, `max8997-haptic`. A motor
with another name needs both a profile (`haptics.vibrator_input`) and a udev rule
from the device port granting the `input` group access.

## Adding a device

1. Write `<id>.json` with `match`, `name` and the features the port's kernel
   provides, and try it before packaging it:

   ```bash
   GALAXY_COMPANION_DEVICES_DIR=~/profiles galaxy-companion
   GALAXY_COMPANION_DEVICE=<id> galaxy-companion   # force this profile
   ```
2. Check About → Troubleshooting: it lists the profile file and the features.
3. Ship it in the port's package or send it here under
   `packaging/galaxy-companion/usr/share/galaxy-companion/devices/`, and add the
   device to `scripts/test-device-profiles.py`.

## Charge limit

Only list `charge-limit` once stopping the charge has been seen to work on the
device; a charger that ignores the request would make the option a lie.

- `threshold`: the kernel keeps the limit (`charge_control_end_threshold` on
  the battery, plus `charge_control_start_threshold` when present).
- `charge-behaviour`: the charger only accepts `inhibit-charge` / `auto`
  (`charge_behaviour`). `galaxy-companion-charge-limit.service` polls the
  battery every minute, stops at the limit and resumes 5 points below; stopping
  the service always resumes charging.

## Flashlight

A torch is an LED class device (`white:flash` unless the profile names
another) whose brightness the video group may write
(`70-galaxy-companion-flashlight.rules` does that for every `*:flash` and
`*:torch` LED). With just `{"led": ...}`, Galaxy Companion drives it:
`galaxy-companion-flashlight on [1-255]|off|toggle|status|path`, the
"Toggle the flashlight" button action, and a Quick Settings toggle with a
brightness slider (`flashlight@agcarbajo.github.io`, enabled once at login;
the brightness is in `io.github.agcarbajo.GalaxyCompanion.Flashlight`). Its
icon, `galaxy-companion-flashlight-symbolic`, is the Tab S9 Ultra port's. A
port that has its own tile names its `helper` and `schema` instead, and the
Galaxy Companion tile is then not enabled (the Tab S9 Ultra).

## Device image

The Home page shows Samsung's own picture of the device. It comes from the
public product store Samsung Account uses for a device's picture
(`device_image.py`): `https://resources.samsungosp.com/v1/products/<code>.json`
names the PNGs for a full product code or a bare model, with no account,
registration or token. It is downloaded once into
`~/.cache/galaxy-companion/device-image/`; the generic icon stays when Samsung
cannot be reached. `official-device-image` (GSettings) turns it off.

Samsung keeps several colours per model, and a device's own colour is in its
factory product code (`SM-T970NDBEEUX`), on its EFS partition in
`imei/prodcode.dat` (One UI reads it as `ril.product_code`). EFS is root-only,
so `galaxy-companion-product-code.service` copies it once to
`/var/lib/galaxy-companion/product-code`: it mounts `sec_efs` (or `efs`)
read-only without journal replay, reads the file and unmounts. The store keeps
a colour under some markets' codes only, often not the device's own, so the
colour is looked for in the device's own code, then in the same code with
another market's three letters (`SM-X910NZEIEUX` -> `SM-X910NZEIEUB`), then in
the default product's code with the device's colour letters in it
(`SM-T970NZKECHN` -> `SM-T970NDBECHN`), in its market and in the others. That
can take a few dozen small requests, once; the picture is cached under the
product code. On a device without a profile the product code also gives the
model number (the store's answer tells where the model ends). No product
code, or a colour the store lacks: the model's default picture; no picture at
all: the generic icon for the device's form factor. A port that keeps the code
elsewhere names the file in `device_image.product_code_file`.

## Status LED

A multicolour LED class device (`multi_intensity`). The session backend picks
the first rule that holds and drives the LED through `galaxy-companion-led`:
steady, blinking (`timer` trigger) or breathing (`pattern` trigger, a slow
blink without it). Turning the rules off restores `default_trigger`.

With "Custom conditions" on (LED page → Advanced), two more situations exist:

- **A custom signal is on**: `galaxy-companion --led-signal NAME on|off` from
  any script (D-Bus `SetLedSignal` on the session backend). NAME is the signal
  name written in the rule (letters, digits, `-` and `_`). Signals live until
  logout.
- **A command succeeds**: the backend runs it with `sh -c` as the user every
  30-3600 s (10 s timeout); the rule holds while the last run exited 0.

## Stock firmware

Some ports run a few of Samsung's own programs (a GPS daemon, a fingerprint
HAL) taken from the stock firmware, which they may not redistribute. With
`stock-firmware` and the device's `model`, the Stock firmware page downloads
the newest firmware for the device's region from Samsung's update servers
(the protocol Samsung's own tools use), or takes a file the person downloaded
(the firmware zip or its `AP_….tar.md5`), checks it, and unpacks the logical
partitions listed in `stock_firmware.keep` from its super image into
`/var/lib/galaxy-companion/stock/<name>.img`; the rest is deleted. Then every
program in `stock_firmware.after` runs as root with
`GALAXY_COMPANION_STOCK=/var/lib/galaxy-companion/stock`: that is where a port
builds its own files from the images. "Refresh device files" runs the hooks
again, for example after a port update that needs more files. Everything runs
in `galaxy-companion-stock-firmware` through pkexec, one job at a time.

## System updates through pacman

`"updates": {"backend": "pacman", "meta_package": "..."}` replaces the GitHub
release updates with the System updates page: pending updates come from
`checkupdates` (pacman-contrib, which needs fakeroot; no root), and "Update
now" runs `galaxy-companion-pacman-update` through pkexec: `pacman -Syu`, then
`pacman -S --needed <meta_package>` so everything the device needs stays
installed, then the stock firmware hooks if a firmware is stored. Galaxy
Companion's own update check stands aside on such a port and says it updates
with the system.

## USB Gadgets

The page talks to a daemon of the port that owns the USB gadget (configfs);
the profile names it in `usb_gadget`. The page appears while that name is on
the system bus. The daemon provides, on `object_path` / `interface`:

- `GetState() → s`: JSON with `functions` (name → `{"label", "enabled"}`, and
  optionally `"description"`), `storage` (`null` or `{"name", "cdrom"}`),
  `udc_state` (as in `/sys/class/udc/*/state`), `speed`, `data_role`
  (`"host"` while a device is plugged into this one) and optionally
  `network_address`.
- `SetFunctions(as)`: the functions to enable; the gadget is rebuilt.
- `SetStorage(h fd, s path, b cdrom)`: share the opened file as a disk (or a
  read-only CD-ROM); the app opens it, so only files the person can read work.
- `EjectStorage()`.
- signal `Changed(s)`: the same JSON, whenever the state changes.

The daemon decides with polkit who may change the gadget. Known function names
(`serial`, `network`, `storage`, `pen`, `keyboard`, `touchpad`, `audio`,
`midi`, `display`) get an icon, a translated explanation and the profiles on
the page; others are shown with their `label` and `description`.

## Under-display fingerprint readers

`fingerprint.sensor` says where an optical sensor under the screen is, in the
panel's `native` orientation; the KDE app maps it to the current rotation.
Adding a finger then opens a full-screen window: how much is scanned on the
side away from the sensor and what to do (touch, hold still, lift, touch again,
the edges) right above it. If `fingerprint.animations` holds the maker's
Lottie files (`fingerprint_registration_progress.json`,
`fingerprint_error_move.json`), and QtLottie is installed, those draw the
progress; otherwise a ring does. Lighting the sensor itself is the port's job
(an overlay and the panel's brightness).

## Sleep options

`sleep-options` adds a Sleep section to the "Other" page:

- Lock the screen when sleeping: the desktop's own setting (Plasma's
  `LockOnResume` in kscreenlockerrc, GNOME's `lock-enabled`), per user. With
  it off the device suspends a little sooner, as the lock screen is not built
  first.
- With `sleep.wifi_config`, Wi-Fi while asleep: the file is the port's, a
  shell-style file its sleep hook reads, and the app sets one line in it,
  `WIFI_IN_SLEEP=off` (Wi-Fi off for the sleep, back after wake) or
  `WIFI_IN_SLEEP=wow` (stay connected and wake for incoming packets), through
  `galaxy-companion-sleep` and pkexec. Other lines are kept.

