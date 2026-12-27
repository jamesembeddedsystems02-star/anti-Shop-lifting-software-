ShopGuard: offline theft alerts for small shops from existing CCTV.

## Downloads

- **ShopGuard-windows.zip**: no Python needed. Unzip and double-click `ShopGuard.exe`.
- **ShopGuard-linux.tar.gz**: no Python needed. Unpack and run `./ShopGuard`.
- **ShopGuard-android.apk**: companion app for the owner's phone. It connects to the ShopGuard computer on the shop Wi-Fi. It is a debug build, so Android will ask you to allow installing from this source.
- **Source code**: for Python users. See README.md.

With no `config.yaml` in the folder, ShopGuard runs a cartoon demo. Open http://localhost:8080 and three alerts appear within about 90 seconds.

## What it does

- **walk-out** alert: stood at a shelf, did not stop at billing, reached the exit.
- **no-bill** alert: stood at billing but no bill was recorded.
- **under-billed** alert: fewer items billed than picks counted, for example "5 picks seen, 3 items billed".
- Pick counting per person, with a box where each pick was seen.
- Check a recording: upload a past video, with an optional bills file.
- Local web page with live view, alert clips, and Real theft / False alarm buttons.
- Fully offline. The YOLOX-Tiny person detector (Apache-2.0) is included.

## Known limits

- Pick counting is a movement estimate, not an item count. Expect miscounts.
- Each camera works alone; people are not followed across cameras.
- Tested on the cartoon demo and a test photo only, not on real shop footage.
- The Android app has been built but not yet run on a phone.
