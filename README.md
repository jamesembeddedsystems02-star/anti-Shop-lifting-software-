# ShopGuard

Offline theft alerts for small shops, using the CCTV cameras the shop already has.

ShopGuard runs on one computer inside the shop. It reads the camera video, follows each
person, and sends the owner a short clip when someone picks from a shelf and leaves without
paying. No internet is needed after installation and no video leaves the shop.

It never decides that someone is a thief. It shows a clip and the owner decides.

## What it does today (version 0.4)

| Rule | When it fires | Needs |
|---|---|---|
| **walk-out** | A person stood at a shelf, did not stop at the billing counter, and reached the exit | Cameras only |
| **no-bill** | A person stood at a shelf and at the counter, but the billing system recorded no bill around that time | Cameras + bill times |
| **under-billed** | The person's bill has fewer items than the picks counted for them, for example "5 picks seen, 3 items billed" | Cameras + bill times + a products zone |

Also included:

- A web page on the shop network: live view, alerts with clips, "Real theft" / "False alarm" buttons.
- **Check a recording**: upload a past video on the web page and get alerts for it.
- **Pick counting**: a box and a number on every person, a count of how many times each one reached
  into the shelf ("P3 picks:2"), and a yellow box where each pick happened.
- A zone editor in the browser: click the shelf, billing and exit areas on the camera picture.
- Automatic reconnect when a camera drops, and automatic deletion of old clips.
- A cartoon demo video, so you can see it work before connecting a camera.

## What it does not do yet

- **Pick counting is a motion heuristic, not object recognition.** It counts reaches into the
  products zone. It does not know what was taken. Putting an item back counts as a pick, two items
  in one reach count as one, and a hand hidden behind the body or another person is missed. From
  corner cameras expect miscounts. Treat "5 picks, 3 billed" as a reason to look at the clip.
- **One bill belongs to one person.** Two people paying together on one bill will raise a no-bill
  alert for the second person.
- **Each camera works alone.** A person is not followed from one camera to another. Use a camera
  that sees the shelves, the counter and the exit together, or expect misses.
- **It has only been tested on the cartoon demo video and one test photo**, not on real shop
  footage. Expect to tune the settings in a real shop.

## Try it in your browser first

`docs/index.html` is a browser demo of the ShopGuard screen with cartoon customers. Nothing to install:
open the file, or turn on GitHub Pages for the `docs` folder to give it a public address.

## Download a ready-made build

The [Releases page](../../releases) has builds that need no Python:

- `ShopGuard-windows.zip`: unzip, then double-click `Install.bat` (see "Windows installer" below).
- `ShopGuard-linux.tar.gz`: unpack, then run `./ShopGuard`.

- `ShopGuard-android.apk`: companion app for the owner's phone (see "Android app" below).

With no `config.yaml` in the folder it runs the cartoon demo. Open `http://localhost:8080`.
To use real cameras, copy `config.example.yaml` to `config.yaml` in the same folder and edit it.

## Install from source

Needs Python 3.9 or newer on Windows, Linux or macOS.

```
pip install -r requirements.txt
```

The person detector (`models/yolox_tiny.onnx`, 20 MB) is included. If it is missing, run
`python download_models.py` once while online. After that no internet is needed.

## Try the demo first

```
python -m shopguard.demo
python -m shopguard --config demo/config.yaml
```

Open `http://localhost:8080`. The cartoon video runs for 90 seconds with four customers:

| Customer | What happens | Expected |
|---|---|---|
| 1 | 3 picks, pays for 3 items | no alert |
| 2 | 2 picks, walks straight out | walk-out alert |
| 3 | 2 picks, stands at the counter, no bill | no-bill alert |
| 4 | 5 picks, pays for 3 items | under-billed alert: "5 picks seen, 3 items billed" |

## Use it with real cameras

1. Copy `config.example.yaml` to `config.yaml`.
2. Put your camera addresses in it. Most recorders (DVR/NVR) give each camera an RTSP address
   such as `rtsp://user:password@192.168.1.10:554/...`. The recorder's manual lists the exact form.
3. Start it: `python -m shopguard --config config.yaml`
4. Open `http://<computer-address>:8080` from a phone or PC on the shop network.
5. Click **Set up zones**. For each camera draw, on the floor where people stand:
   - one or more **shelf** zones,
   - the **billing** zone in front of the counter,
   - the **exit** zone at the door.

   To count picks, also draw a **products** zone over the front of each shelf, where the goods
   are and hands reach in. Keep it off the floor where people walk.
6. Press Save. The zones are active at once.

Set a password in `config.yaml` (`web: password:`) so only you can open the page.

## Check a past recording

On the main page, under **Check a recording**:

1. Choose a video file exported from your recorder.
2. Type a camera name, for example `counter`. Use the same name for every video from that camera.
3. Press **Upload and check**.

If zones already exist for that camera name, the check starts at once. If not, the recording shows
"needs zones": press **Draw zones**, draw the shelf and exit zones (and billing) on a picture taken
from the recording, save, then press **Start check**.

Alerts from a recording appear in the Alerts list with the position in the video, for example
"At 12:34 in the recording". Notes:

- Without bills, a recording is checked with the walk-out rule, and picks are still counted and shown.
- To compare picks with bills, also choose a **bills CSV** for that video before uploading: one line
  per bill, `time,items`, with the time counted from the start of the video (`12:34,3` or `754,3`).
  The no-bill and under-billed rules are then used for that recording.
- The file must be a format OpenCV can read, such as MP4, AVI or MKV. Many recorders export their own
  format; convert those to MP4 first.
- Recordings are checked one at a time. The uploaded video is deleted after the check
  (`keep_uploads: true` keeps it). Alert clips are kept.

## Windows installer

The Windows build includes four batch files. Double-click them; they ask for nothing except
the one Windows permission prompt.

| File | What it does |
|---|---|
| `Install.bat` | Checks the download, unblocks the files, opens port 8080 in the firewall for the shop network, adds a Desktop shortcut, makes ShopGuard start with Windows, tests it, starts it and opens its page |
| `Start ShopGuard.bat` | Starts ShopGuard and opens the page |
| `Repair.bat` | Finds and fixes the usual problems by itself: a stuck program, blocked files, an unwritable data folder, a missing or damaged detector model (downloads it again), a missing Visual C++ runtime (installs it), a broken settings file (sets it aside), the firewall rule and the shortcuts. It names the program that is using port 8080 if there is one. Writes `repair-log.txt` |
| `Uninstall.bat` | Removes the shortcuts and the firewall rule. Alerts, clips and settings stay |

`ShopGuard.exe --check` runs the same self-test from a command window and also tries each camera
in `config.yaml`.

## Android app

`ShopGuard-android.apk` is a small companion app for the owner's phone. It does not analyse video.
It connects to the ShopGuard computer on the shop Wi-Fi and shows the same page: live view, alerts
with clips, zone setup and recording upload.

1. Install the APK. It is a debug build, so Android asks you to allow installing from this source.
2. Open it and type the address of the ShopGuard computer, for example `192.168.1.20`.
3. If a password is set in `config.yaml`, the app asks for it.

The menu has **Reload** and **Change address**. The phone must be on the same network as the
ShopGuard computer. The app has been built but not yet run on a phone. The source is in `android/`.

## Bill times (for the no-bill and under-billed rules)

Turn it on with `rules: use_bills: true`. Then give ShopGuard the time of each bill in either way:

- **File:** have the billing software append lines to `data/bills.csv`:

  ```
  time,items
  2026-12-27T10:15:30,3
  ```

- **Local call:** after each bill, send `POST http://<computer>:8080/api/bill` with `{"items": 3}`.

For live cameras the time must be a full date and time (or left out in the local call, which means
"now"). Each bill is matched to the person who stood at the counter closest to that time, within
`bill_window_seconds`. If the bill has fewer items than that person's picks, the under-billed
alert fires.

## Settings that matter

| Setting | Meaning |
|---|---|
| `process_fps` | Pictures per second that are analysed. 5 is enough for walking people. |
| `detector.conf` | How sure the detector must be. Raise it if it sees people who are not there. |
| `rules.min_shelf_seconds` | How long someone must stand in a shelf zone to count as "at a shelf". |
| `rules.min_billing_seconds` | How long someone must stand at the counter to count as "paid". |
| `rules.count_picks` | Count reaches into products zones. |
| `rules.pick_min_motion` | How much of the picture must move to count as a reach. Raise it if picks are counted when nobody reaches. |
| `rules.pick_gap_seconds` | Quiet time that separates one pick from the next. |
| `rules.pick_tolerance` | How many more picks than billed items are allowed before an alert. Raise it to get fewer under-billed alerts. |
| `clip.before_seconds` / `after_seconds` | Length of the clip around the alert. |
| `retention_days` | Alerts and clips older than this are deleted. |

## Many cameras, big sites and GPU

There is no limit on the number of cameras or recordings in the software. Add as many entries
under `cameras:` as you need. What limits a site is the computer.

- **One model for all cameras.** The person detector is loaded once and shared, so memory does
  not grow with the number of cameras.
- **Watch the rate.** Under each live picture the page shows how many pictures per second are
  being analysed, for example `4.9/s · CPU`. It turns orange when it drops well below
  `process_fps`. That means the computer is full: use fewer cameras per machine, lower
  `process_fps` or `max_width`, or use a GPU.
- **GPU.** `detector: device: auto` uses a GPU when the installed ONNX Runtime supports one.
  Replace the `onnxruntime` package with `onnxruntime-gpu` (NVIDIA, needs CUDA) or
  `onnxruntime-directml` (any modern GPU on Windows). The ready-made builds are CPU-only; for a
  GPU run from source. GPU use is untested so far.
- **Large shops and warehouses.** Split the cameras over several computers, each running its own
  ShopGuard. There is no shared view across machines yet, and a person is still not followed from
  one camera to the next.

## Speed

On the 2-core test machine the detector took about 40 ms per picture. At 5 pictures a second
that suggests a few cameras per ordinary PC, but this has not been measured with real streams.
When nothing moves the detector is skipped.

## Roadmap

1. Test and tune on real shop footage. Record the false-alarm rate per day.
2. Replace the motion-based pick counting with a hand detector or pose model, and recognise the product taken.
3. Follow one person across several cameras.
4. Start on boot as a service; installer for a mini PC.

## Files

```
shopguard/detector.py   person detectors (YOLOX, HOG, motion)
shopguard/tracker.py    keeps the same number on the same person
shopguard/zones.py      shelf / billing / exit areas
shopguard/logic.py      the alert rules and bill times
shopguard/pipeline.py   one worker per camera, clip recording
shopguard/picks.py      counts reaches into the shelf per person
shopguard/store.py      alerts database and clips
shopguard/recordings.py upload and check past recordings
shopguard/web.py        dashboard and zone editor
shopguard/demo.py       cartoon demo video
```

## Privacy and law

Video of customers is personal data. Before using this in a real shop, put up a clear notice
that CCTV with automated analysis is in use, keep the retention period short, and check the
rules that apply where you are (in India, the DPDP Act and Rules).

## Licences of what is included

- YOLOX model and architecture: Apache-2.0, by Megvii (https://github.com/Megvii-BaseDetection/YOLOX).
- OpenCV, ONNX Runtime, NumPy, PyYAML: their own permissive licences.
- This project's own code has no licence file yet. Add the one you want before publishing.
